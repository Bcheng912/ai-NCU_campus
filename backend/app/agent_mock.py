"""Offline demo agent (no LLM).

Runs when no API key is configured, or as a backup if the LLM call fails,
so the demo never goes blank. It uses keyword-based intent detection but
calls exactly the same tools and response builder as the Claude agent.
The UI labels its answers as "離線示範模式".
"""
from __future__ import annotations

from typing import Any

from .data_store import get_data
from .response_builder import build_response, summarize_tool_result
from .schemas import ChatRequest, ChatResponse, ToolCallTrace
from .tools import execute_tool

LOCATION_WORDS = ["在哪", "哪裡", "位置", "怎麼去", "怎麼走", "地圖", "在什麼地方", "導航", "哪一棟", "哪棟"]
PURPOSE_WORDS = {
    "讀書": ["讀書", "自習", "念書", "唸書", "k書", "看書", "寫作業"],
    "小組討論": ["討論", "小組", "開會", "報告"],
    "休息": ["休息", "放空", "睡", "坐一下"],
}
REQUIREMENT_WORDS = {
    "quiet": ["安靜", "靜", "不吵"],
    "outlets": ["插座", "充電", "插頭"],
    "group_discussion": ["討論", "小組"],
    "food_allowed": ["吃東西", "飲食", "吃飯", "喝飲料"],
    "open_late": ["熬夜", "深夜", "晚上", "24小時", "通宵", "半夜"],
}


def _purpose(text: str) -> str | None:
    t = text.lower()
    for purpose, words in PURPOSE_WORDS.items():
        if any(w in t for w in words):
            return purpose
    return None


def _requirements(text: str) -> list[str]:
    return [r for r, words in REQUIREMENT_WORDS.items() if any(w in text for w in words)]


class _Runner:
    def __init__(self, mode: str):
        self.mode = mode
        self.traces: list[ToolCallTrace] = []

    def call(self, name: str, **kwargs: Any) -> dict[str, Any]:
        result = execute_tool(name, kwargs)
        self.traces.append(ToolCallTrace(name=name, input=kwargs, ok=True, summary=summarize_tool_result(name, result)))
        return result


def run_mock_agent(req: ChatRequest, mode: str = "mock") -> ChatResponse:
    data = get_data()
    run = _Runner(mode)
    msg = req.message.strip()

    # Short-term memory: a follow-up like "希望安靜一點" inherits the earlier purpose.
    prev_user = [t.content for t in req.history if t.role == "user"]
    purpose = _purpose(msg)
    reqs = _requirements(msg)
    if not purpose and reqs and prev_user:
        for earlier in reversed(prev_user[-3:]):
            if _purpose(earlier):
                purpose = _purpose(earlier)
                reqs = list(dict.fromkeys(_requirements(earlier) + reqs))
                break

    building = data.find_building(msg)
    asks_location = any(w in msg for w in LOCATION_WORDS)

    # 1) Location search
    if building and (asks_location or len(msg) <= len(building["name"]) + 2):
        info = run.call("get_building_info", building=building["id"])
        lines = [
            f"已在地圖上標示「{info['name']}」" + (f"（大樓代碼 {info['code']}）。" if info.get("code") else "。"),
            f"- 簡介：{info['description']}",
            f"- 位置：{info['coord_note']}",
        ]
        if info["offices"]:
            lines.append("- 已收錄處室：" + "、".join(o["name"] for o in info["offices"]))
        lines.append(f"- 開放時間：{info['hours']}" if info["hours"] else "- 開放時間：目前沒有已查證的資料，請查詢官方網站。")
        if info["phone"]:
            lines.append(f"- 電話：{info['phone']}")
        return build_response(
            intent="location_search", answer="\n".join(lines), location_ids=[info["building_id"]],
            source_doc_ids=[], task_doc_id=None, place_ids=[], status="needs_verification",
            follow_up_question=None, tool_calls=run.traces, mode=mode,
        )

    # 2) Place recommendation
    if purpose and not run_has_service_keyword(msg):
        rec = run.call("recommend_campus_place", purpose=purpose, requirements=reqs)
        if not rec["found"]:
            return _insufficient(run, mode, f"目前資料中沒有符合「{purpose}」的空間。")
        lines = [f"依照您的需求（用途：{purpose}" + (f"；條件：{'、'.join(rec['requirements'])}" if rec["requirements"] else "") + "），推薦以下地點："]
        for i, c in enumerate(rec["candidates"], 1):
            detail = []
            if c["matched_requirements"]:
                detail.append("符合：" + "、".join(c["matched_requirements"]))
            if c["unconfirmed_requirements"]:
                detail.append("尚未確認：" + "、".join(c["unconfirmed_requirements"]))
            if c["unmet_requirements"]:
                detail.append("可能不符合：" + "、".join(c["unmet_requirements"]))
            lines.append(f"{i}. {c['name']}（{c['building_name']}）" + (f" — {'；'.join(detail)}" if detail else ""))
        lines.append("提醒：空間屬性已實地確認，但沒有即時空位資訊，現場狀況可能不同。")
        follow = None if reqs else "您比較在意安靜、插座，還是可以討論？"
        return build_response(
            intent="place_recommendation", answer="\n".join(lines), location_ids=[],
            source_doc_ids=[], task_doc_id=None, place_ids=[c["place_id"] for c in rec["candidates"]],
            status="needs_verification", follow_up_question=follow, tool_calls=run.traces, mode=mode,
            place_details={c["place_id"]: c for c in rec["candidates"]},
        )

    # 3) Administrative service / task guidance via RAG
    search = run.call("search_campus_info", query=msg, top_k=3)
    if not search["found"]:
        if building:  # e.g. "行政大樓有什麼" → still show the building
            return run_mock_agent(ChatRequest(message=f"{building['name']}在哪裡", history=[]), mode)
        return _insufficient(run, mode, "目前知識庫沒有收錄這個問題的相關資料，我不會自行推測行政規定。")

    top = search["results"][0]
    if top["has_task_steps"]:
        svc = run.call("find_service_location", service=top["service"])
        loc = next((l for l in svc["locations"] if l["doc_id"] == top["doc_id"]), None)
        lines = [
            f"理解您的需求：{top['service']}。",
            f"- 可能的負責單位：{top['office']}",
            f"- 相關地點：{loc['building_name']}（已在地圖標示）" if loc and loc["building_name"] else "- 相關地點：辦公室位置尚未查證",
            f"- 說明：{top['content']}",
            "下方為整理後的辦理步驟卡片；費用、文件與服務時間請以官方公告為準。",
        ]
        return build_response(
            intent="task_guide", answer="\n".join(lines),
            location_ids=[top["building_id"]] if top["building_id"] else [],
            source_doc_ids=[top["doc_id"]], task_doc_id=top["doc_id"], place_ids=[],
            status="needs_verification", follow_up_question=None, tool_calls=run.traces, mode=mode,
        )

    lines = [f"找到相關資訊：{top['title']}", f"- {top['content']}"]
    place_names = [n for n in [top["building_name"], *(r["name"] for r in top["related_buildings"])] if n]
    if place_names:
        lines.append(f"- 相關地點：{'、'.join(place_names)}（已在地圖標示）")
    return build_response(
        intent="service_search", answer="\n".join(lines),
        location_ids=([top["building_id"]] if top["building_id"] else []) + [r["building_id"] for r in top["related_buildings"]],
        source_doc_ids=[r["doc_id"] for r in search["results"][:2]], task_doc_id=None, place_ids=[],
        status="needs_verification", follow_up_question=None, tool_calls=run.traces, mode=mode,
    )


def run_has_service_keyword(msg: str) -> bool:
    """Avoid treating '我要去圖書館借書' style service questions as place recommendations."""
    return any(k in msg for k in ["補辦", "申請", "辦理", "借書", "還書", "證"])


def _insufficient(run: _Runner, mode: str, reason: str) -> ChatResponse:
    return build_response(
        intent="insufficient_info",
        answer=f"{reason}\n建議直接查詢中央大學官方網站，或洽詢相關處室。",
        location_ids=[], source_doc_ids=[], task_doc_id=None, place_ids=[],
        status="insufficient_info", follow_up_question=None, tool_calls=run.traces, mode=mode,
    )
