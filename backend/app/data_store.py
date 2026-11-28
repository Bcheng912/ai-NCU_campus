"""Loads the structured campus data (buildings, knowledge base, places)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import DATA_DIR


class DataError(RuntimeError):
    pass


def _load(path: Path, key: str) -> list[dict[str, Any]]:
    try:
        with path.open(encoding="utf-8") as f:
            payload = json.load(f)
    except FileNotFoundError as e:
        raise DataError(f"找不到資料檔：{path.name}") from e
    except json.JSONDecodeError as e:
        raise DataError(f"資料檔格式錯誤：{path.name}（第 {e.lineno} 行）") from e
    items = payload.get(key)
    if not isinstance(items, list):
        raise DataError(f"{path.name} 缺少 '{key}' 陣列")
    ids = [item.get("id") for item in items]
    if len(ids) != len(set(ids)) or any(not i for i in ids):
        raise DataError(f"{path.name} 的 id 必須存在且不可重複")
    return items


class CampusData:
    def __init__(self, data_dir: Path = DATA_DIR):
        self.buildings = _load(data_dir / "buildings.json", "buildings")
        self.documents = _load(data_dir / "knowledge.json", "documents")
        self.places = _load(data_dir / "places.json", "places")
        self.building_by_id = {b["id"]: b for b in self.buildings}
        self.document_by_id = {d["id"]: d for d in self.documents}
        self.place_by_id = {p["id"]: p for p in self.places}
        # First building listed for a code wins (TR → 教學研究綜合大樓, not 大禮堂).
        self._codes: dict[str, dict[str, Any]] = {}
        for b in self.buildings:
            if b.get("code"):
                self._codes.setdefault(b["code"].upper(), b)
        self._validate_refs()

    def _validate_refs(self) -> None:
        for item in [*self.documents, *self.places]:
            bid = item.get("building_id")
            if bid and bid not in self.building_by_id:
                raise DataError(f"{item['id']} 參照了不存在的 building_id：{bid}")

    def find_by_code(self, text: str) -> dict[str, Any] | None:
        """Match an official building code, e.g. 'S4-625', 'E6 102', 'LS'.

        Codes are short (A, I, S4...), so they only match when not glued to other
        Latin letters; longer codes are tried first so 'S4' wins over 'S'.
        """
        upper = text.upper()
        for code in sorted(self._codes, key=len, reverse=True):
            if re.search(rf"(?<![A-Z]){re.escape(code)}(?![A-Z])", upper):
                return self._codes[code]
        return None

    def find_building(self, name_or_id: str) -> dict[str, Any] | None:
        """Resolve a building by id, exact alias, alias contained in the text, or building code."""
        if not name_or_id:
            return None
        text = name_or_id.strip().lower()
        if text in self.building_by_id:
            return self.building_by_id[text]
        best, best_len = None, 0
        for b in self.buildings:
            for alias in [b["name"], *b.get("aliases", [])]:
                a = alias.lower()
                if a == text:
                    return b
                # longest alias mentioned inside the query wins (總圖書館 over 圖書館)
                if (a in text or (len(text) >= 2 and text in a)) and len(a) > best_len:
                    best, best_len = b, len(a)
        return best or self.find_by_code(name_or_id)


@lru_cache(maxsize=1)
def get_data() -> CampusData:
    return CampusData()
