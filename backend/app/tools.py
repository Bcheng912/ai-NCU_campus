"""Agent tools. Each tool reads only the local structured data / knowledge base.

The same Python functions are used by the Claude agent (via tool use) and by
the offline demo agent, so both paths return identical facts.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any, Callable

from .data_store import get_data
from .retriever import Retriever

REQUIREMENT_LABELS = {
    "quiet": "安靜",
    "outlets": "有插座",
    "group_discussion": "可小組討論",
    "food_allowed": "可飲食",
    "open_late": "晚上開得晚（23:00 後或 24 小時）",
}


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    return Retriever(get_data().documents)


def _doc_summary(doc: dict[str, Any], score: float | None = None) -> dict[str, Any]:
    data = get_data()
    building = data.building_by_id.get(doc.get("building_id") or "")
    out = {
        "doc_id": doc["id"],
        "title": doc["title"],
        "category": doc.get("category"),
        "service": doc.get("service"),
        "office": doc.get("office"),
        "building_id": doc.get("building_id"),
        "building_name": building["name"] if building else None,
        "related_buildings": [
            {"building_id": rid, "name": data.building_by_id[rid]["name"]}
            for rid in doc.get("related_building_ids", []) if rid in data.building_by_id
        ],
        "content": doc.get("content"),
        "has_task_steps": bool(doc.get("steps")),
        "steps": doc.get("steps", []),
        "source_name": doc.get("source_name"),
        "source_url": doc.get("source_url"),
        "data_status": doc.get("data_status", "demo"),
        "last_verified": doc.get("last_verified"),
    }
    if score is not None:
        out["relevance"] = score
    return out


def search_campus_info(query: str, top_k: int = 3) -> dict[str, Any]:
    top_k = max(1, min(int(top_k or 3), 5))
    hits = get_retriever().search(query, top_k=top_k)
    return {
        "query": query,
        "found": bool(hits),
        "results": [_doc_summary(h["doc"], h["score"]) for h in hits],
        "note": None if hits else "知識庫中沒有找到相關資料，請勿自行推測，應告知使用者資料不足並提供官方網站。",
    }


def _building_public(b: dict[str, Any]) -> dict[str, Any]:
    return {
        "building_id": b["id"],
        "name": b["name"],
        "code": b.get("code"),
        "name_en": b.get("name_en"),
        "aliases": b.get("aliases", []),
        "category": b.get("category"),
        "description": b.get("description"),
        "lat": b["lat"],
        "lng": b["lng"],
        "coord_note": b.get("coord_note"),
        "offices": b.get("offices", []),
        "floor_plans": b.get("floor_plans", []),
        "departments": b.get("departments", []),
        "links": b.get("links", []),
        "photos": b.get("photos", []),
        "hours": b.get("hours"),
        "phone": b.get("phone"),
        "url": b.get("url"),
        "faq": b.get("faq", []),
        "data_status": b.get("data_status", "demo"),
        "verified_at": b.get("verified_at"),
    }


def get_building_info(building: str) -> dict[str, Any]:
    data = get_data()
    b = data.find_building(building)
    if not b:
        return {
            "found": False,
            "query": building,
            "available_buildings": [{"building_id": x["id"], "name": x["name"]} for x in data.buildings],
            "note": "目前資料庫未收錄此建築物，請勿自行提供位置。",
        }
    return {"found": True, **_building_public(b)}


def find_service_location(service: str) -> dict[str, Any]:
    data = get_data()
    hits = get_retriever().search(service, top_k=3)
    locations = []
    for h in hits:
        doc = h["doc"]
        b = data.building_by_id.get(doc.get("building_id") or "")
        locations.append({
            "service": doc.get("service"),
            "office": doc.get("office"),
            "building_id": b["id"] if b else None,
            "building_name": b["name"] if b else None,
            "doc_id": doc["id"],
            "data_status": doc.get("data_status", "demo"),
        })
    return {
        "service_query": service,
        "found": bool(locations),
        "locations": locations,
        "note": None if locations else "沒有找到對應的服務地點。",
    }


def recommend_campus_place(purpose: str, requirements: list[str] | None = None) -> dict[str, Any]:
    data = get_data()
    reqs = [r for r in (requirements or []) if r in REQUIREMENT_LABELS]
    candidates = []
    for p in data.places:
        purpose_match = any(k in purpose or purpose in k for k in p.get("purposes", [])) if purpose else True
        attrs = p.get("attributes", {})
        matched, unconfirmed, unmet = [], [], []
        for r in reqs:
            v = attrs.get(r, "unknown")
            (matched if v is True else unmet if v is False else unconfirmed).append(REQUIREMENT_LABELS[r])
        if not purpose_match and not matched:
            continue
        score = (2 if purpose_match else 0) + 1.0 * len(matched) + 0.3 * len(unconfirmed) - 1.5 * len(unmet)
        b = data.building_by_id.get(p["building_id"])
        candidates.append({
            "place_id": p["id"],
            "name": p["name"],
            "building_id": p["building_id"],
            "building_name": b["name"] if b else None,
            "purposes": p.get("purposes", []),
            "matched_requirements": matched,
            "unconfirmed_requirements": unconfirmed,
            "unmet_requirements": unmet,
            "note": p.get("note"),
            "attribute_status": p.get("attribute_status", "demo"),
            "score": round(score, 2),
        })
    candidates.sort(key=lambda c: c["score"], reverse=True)
    candidates = [c for c in candidates if c["score"] > 0]
    # If some places satisfy every stated condition, don't pad the list with ones that clearly don't.
    if any(not c["unmet_requirements"] for c in candidates):
        candidates = [c for c in candidates if not c["unmet_requirements"]]
    candidates = candidates[:3]
    return {
        "purpose": purpose,
        "requirements": [REQUIREMENT_LABELS[r] for r in reqs],
        "found": bool(candidates),
        "candidates": candidates,
        "note": "空間屬性已實地確認（attribute_status: verified），值為未知的屬性要照實說明；沒有即時空位資訊，回覆時必須說明。",
    }


TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "search_campus_info": search_campus_info,
    "get_building_info": get_building_info,
    "find_service_location": find_service_location,
    "recommend_campus_place": recommend_campus_place,
}


def execute_tool(name: str, tool_input: dict[str, Any]) -> dict[str, Any]:
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None:
        raise ValueError(f"未知的工具：{name}")
    return fn(**tool_input)


# ---- Claude tool definitions (JSON Schema). strict=true guarantees valid inputs.
TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_campus_info",
        "description": "搜尋中央大學校園知識庫（行政流程、服務說明、設施資訊）。回答任何行政或校園資訊問題前都應先呼叫。回傳內容含來源、資料狀態與任務步驟。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "使用者問題或搜尋關鍵字，例如『學生證 遺失 補辦』"},
                "top_k": {"type": "integer", "description": "回傳筆數，1~5"},
            },
            "required": ["query", "top_k"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_building_info",
        "description": "查詢指定建築物的詳細資料（官方大樓代碼、位置座標、處室、服務、網站）。使用者詢問某棟建築在哪裡、建築內有什麼，或給了教室編號（如 S4-625、LS-201，開頭是大樓代碼）時使用。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "building": {"type": "string", "description": "建築物 ID、名稱或大樓代碼／教室編號，例如『總圖書館』、'library'、'S4-625'"}
            },
            "required": ["building"],
            "additionalProperties": False,
        },
    },
    {
        "name": "find_service_location",
        "description": "依照使用者要辦理的事務，查詢負責單位與對應建築物 ID。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "description": "要辦理的事務名稱，例如『自行車證』"}
            },
            "required": ["service"],
            "additionalProperties": False,
        },
    },
    {
        "name": "recommend_campus_place",
        "description": "只用於推薦讀書、自習、小組討論、休息的空間（可加條件：安靜、插座、可討論、可飲食、晚上開得晚）。屬性已實地確認，但無即時空位。找餐廳、商店、郵局、運動場館或處室，請改用 search_campus_info。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "purpose": {"type": "string", "description": "空間用途，例如『讀書』『小組討論』『休息』"},
                "requirements": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(REQUIREMENT_LABELS.keys())},
                    "description": "需求條件；沒有就給空陣列",
                },
            },
            "required": ["purpose", "requirements"],
            "additionalProperties": False,
        },
    },
]

# The agent ends every turn by calling this tool; its input becomes the
# structured JSON the frontend uses to move the map and render cards.
RESPOND_TOOL: dict[str, Any] = {
    "name": "respond_to_user",
    "description": "最後一步：把整理好的回覆交給前端。每次回答都必須以呼叫此工具結束，且只能引用工具查到的 ID。",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "enum": ["service_search", "task_guide", "location_search", "place_recommendation", "general", "insufficient_info"],
            },
            "answer": {"type": "string", "description": "給使用者的繁體中文回覆，簡潔、條列，並說明資料是否為示範資料"},
            "location_ids": {"type": "array", "items": {"type": "string"}, "description": "要在地圖上標示的 building_id（只能用工具回傳過的）"},
            "source_doc_ids": {"type": "array", "items": {"type": "string"}, "description": "回覆所引用的知識庫 doc_id"},
            "task_doc_id": {"type": "string", "description": "若為任務導引，填入含步驟的 doc_id；否則空字串"},
            "place_ids": {"type": "array", "items": {"type": "string"}, "description": "推薦的 place_id；否則空陣列"},
            "status": {"type": "string", "enum": ["ok", "insufficient_info", "needs_verification"]},
            "follow_up_question": {"type": "string", "description": "需要釐清時的追問；不需要則空字串"},
        },
        "required": ["intent", "answer", "location_ids", "source_doc_ids", "task_doc_id", "place_ids", "status", "follow_up_question"],
        "additionalProperties": False,
    },
}
