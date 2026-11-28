"""Turns an agent's draft answer into the validated JSON sent to the frontend.

Guardrails live here, not in the prompt alone:
- building / doc / place IDs that do not exist in the data are dropped;
- task steps always come from the knowledge base, never from the model;
- any answer that relies on demo data is flagged `needs_verification`.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .data_store import get_data
from .schemas import ChatResponse, Location, PlaceRecommendation, Source, Step, ToolCallTrace

DEMO_NOTICE = "本回覆引用的校園資料為『示範資料』，尚未經官方驗證；辦理前請以中央大學官方公告為準。"
PARTIAL_NOTICE = "本回覆部分內容已依官方文件查證（見資訊來源與確認日期），但仍有部分資訊來自較舊公告或尚未查證；辦理前請以官方最新公告為準。"
INSUFFICIENT_NOTICE = "目前知識庫沒有收錄足夠的資料，系統不會自行推測行政規定。建議查詢中央大學官方網站：https://www.ncu.edu.tw/"


def build_response(
    *,
    intent: str,
    answer: str,
    location_ids: list[str],
    source_doc_ids: list[str],
    task_doc_id: str | None,
    place_ids: list[str],
    status: str,
    follow_up_question: str | None,
    tool_calls: list[ToolCallTrace],
    mode: str,
    place_details: dict[str, dict[str, Any]] | None = None,
) -> ChatResponse:
    data = get_data()

    # Places → also put their buildings on the map.
    places: list[PlaceRecommendation] = []
    for pid in dict.fromkeys(place_ids):
        p = data.place_by_id.get(pid)
        if not p:
            continue
        detail = (place_details or {}).get(pid, {})
        b = data.building_by_id.get(p["building_id"])
        places.append(PlaceRecommendation(
            place_id=p["id"],
            name=p["name"],
            building_id=p["building_id"],
            building_name=b["name"] if b else None,
            note=p.get("note"),
            matched_requirements=detail.get("matched_requirements", []),
            unconfirmed_requirements=detail.get("unconfirmed_requirements", []),
            unmet_requirements=detail.get("unmet_requirements", []),
            attribute_status=p.get("attribute_status", "demo"),
        ))
        location_ids = [*location_ids, p["building_id"]]

    locations: list[Location] = []
    for bid in dict.fromkeys(location_ids):
        b = data.building_by_id.get(bid)
        if b:
            locations.append(Location(
                building_id=b["id"], building_name=b["name"], lat=b["lat"], lng=b["lng"],
                data_status=b.get("data_status", "demo"),
            ))

    doc_ids = list(source_doc_ids)
    steps: list[Step] = []
    task_doc = data.document_by_id.get(task_doc_id or "")
    if task_doc and task_doc.get("steps"):
        steps = [Step(**s) for s in task_doc["steps"]]
        doc_ids.append(task_doc["id"])

    sources: list[Source] = []
    for did in dict.fromkeys(doc_ids):
        d = data.document_by_id.get(did)
        if d:
            sources.append(Source(
                id=d["id"], title=d["title"], source_name=d.get("source_name"),
                url=d.get("source_url"), data_status=d.get("data_status", "demo"),
                last_verified=d.get("last_verified"),
            ))

    statuses = [s.data_status for s in sources] + [l.data_status for l in locations] + [p.attribute_status for p in places]

    if status == "insufficient_info" or intent == "insufficient_info":
        final_status, notice = "insufficient_info", INSUFFICIENT_NOTICE
    elif any(s == "demo" for s in statuses):
        final_status, notice = "needs_verification", DEMO_NOTICE
    elif any(s != "verified" for s in statuses):
        final_status, notice = "needs_verification", PARTIAL_NOTICE
    else:
        final_status, notice = "ok", None

    return ChatResponse(
        intent=intent,
        answer=answer.strip(),
        locations=locations,
        steps=steps,
        sources=sources,
        places=places,
        status=final_status,
        follow_up_question=follow_up_question or None,
        data_notice=notice,
        tool_calls=tool_calls,
        mode=mode,
    )


_PARAM_RE = re.compile(r'<parameter name="(\w+)">(.*?)(?=</parameter>|<parameter name=|$)', re.S)


def repair_tool_args(args: dict[str, Any]) -> dict[str, Any]:
    """Smaller models sometimes leak the remaining tool parameters into the
    `answer` string as XML (`...</answer><parameter name="location_ids">[...]`).
    Recover those fields and trim the answer so the map still moves."""
    answer = args.get("answer")
    if not isinstance(answer, str) or not ("<parameter" in answer or "</answer>" in answer):
        return args
    fixed = dict(args)
    for key, raw in _PARAM_RE.findall(answer):
        raw = raw.strip()
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            value = raw
        if not fixed.get(key):
            fixed[key] = value
    fixed["answer"] = re.split(r"</answer>|<parameter name=", answer, maxsplit=1)[0].strip()
    return fixed


def summarize_tool_result(name: str, result: dict[str, Any]) -> str:
    if name == "search_campus_info":
        titles = [r["title"] for r in result.get("results", [])]
        return f"找到 {len(titles)} 筆：" + "、".join(titles) if titles else "知識庫無相關資料"
    if name == "get_building_info":
        return f"建築物：{result['name']}" if result.get("found") else "未收錄此建築物"
    if name == "find_service_location":
        locs = [f"{l['office']}@{l['building_name']}" for l in result.get("locations", [])]
        return "；".join(locs) if locs else "沒有對應服務地點"
    if name == "recommend_campus_place":
        names = [c["name"] for c in result.get("candidates", [])]
        return f"候選 {len(names)} 處：" + "、".join(names) if names else "沒有符合的空間"
    return "完成"
