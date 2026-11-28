"""Claude-powered AI Agent: a manual tool-use loop over the campus tools.

Flow per user message:
  user text + short-term history
    → Claude picks tools (search / building / service / recommend)
    → we execute them against local data and return tool_result blocks
    → Claude finishes by calling `respond_to_user` with structured JSON
    → response_builder validates IDs and attaches steps / sources.

The loop is written by hand (instead of the SDK's beta tool runner) so every
tool call can be traced and shown in the demo UI, and so the final
`respond_to_user` call can end the turn without a further model request.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import anthropic

from .config import settings
from .response_builder import build_response, repair_tool_args, summarize_tool_result
from .schemas import ChatRequest, ChatResponse, ToolCallTrace
from .tools import RESPOND_TOOL, TOOL_DEFINITIONS, execute_tool

log = logging.getLogger("ncu.agent")

SYSTEM_PROMPT = """你是國立中央大學的校園 AI 助理，服務學生、新生與訪客。使用繁體中文回答。
不要在回覆中提及平台名稱，也不要透露你使用的 AI 模型或服務供應商；被問到時，說明你是中央大學的校園 AI 助理即可。

你的工作流程：
1. 先判斷使用者意圖：行政服務查詢、任務導引（要辦某件事）、地點查詢、空間推薦，或資訊不足。
2. 使用工具查詢資料：行政問題、餐廳、商店、郵局銀行、運動場館、處室聯絡方式都先用 search_campus_info；問地點用 get_building_info；問「去哪裡辦」用 find_service_location；找讀書/討論/休息空間用 recommend_campus_place。可依序呼叫多個工具。
3. 最後一定要呼叫 respond_to_user 結束，不要只輸出文字。

事實規則（非常重要）：
- 你只能使用工具回傳的資料。不得自行編造行政規定、費用、服務時間、電話、樓層或網址。
- 工具結果的 data_status：verified = 已依官方文件查證（可說明來源與確認日期）；partial = 部分查證，內容中註明「依某年公告」或「未查證」的部分要照實轉述；demo = 示範資料、尚未驗證，必須清楚說明。所有回覆都提醒以官方最新公告為準。
- 內容寫「未查證」的項目（例如某辦公室位置）就說未查證，不要補上推測。
- 若工具找不到資料（found=false），intent 設為 insufficient_info、status 設為 insufficient_info，誠實說明資料不足並建議查詢官方網站（https://www.ncu.edu.tw/），不要猜，也不要自行推測可能的負責單位或處室名稱。
- 空間推薦的屬性（安靜、插座等）未經確認，也沒有即時空位資訊；unconfirmed 的條件要明說「尚未確認」。
- 系統不會登入校務系統，也不會替使用者送出申請。

respond_to_user 填寫方式：
- answer：簡潔條列，先說明理解到的需求，再說負責單位/地點/建議，最後提醒資料狀態。任務步驟會由系統從知識庫自動顯示成卡片，answer 不必重複完整步驟。
- location_ids / source_doc_ids / place_ids：只能填工具回傳過的 ID。
- task_doc_id：若使用者要辦理某項事務且知識庫該筆 has_task_steps=true，填該 doc_id，intent 設為 task_guide。
- 對話中前面提過的條件（例如「安靜」「靠近圖書館」）要保留並合併使用。
- 若需求不明確，可在 follow_up_question 追問一個問題。"""


_WEEKDAYS = "一二三四五六日"


def system_prompt() -> str:
    """Static rules + today's date in Taiwan time, so questions like '今天開到幾點' can be answered."""
    now = datetime.now(timezone(timedelta(hours=8)))
    return f"{SYSTEM_PROMPT}\n\n今天是 {now:%Y-%m-%d}（星期{_WEEKDAYS[now.weekday()]}，台灣時間 {now:%H:%M}）。"


def _make_client() -> anthropic.Anthropic:
    if settings.resolved_provider == "foundry":
        if not settings.foundry_resource:
            raise RuntimeError("LLM_PROVIDER=foundry 需要設定 ANTHROPIC_FOUNDRY_RESOURCE")
        # Reads ANTHROPIC_FOUNDRY_API_KEY from the environment.
        return anthropic.AnthropicFoundry(resource=settings.foundry_resource)
    return anthropic.Anthropic(timeout=60.0, max_retries=2)


_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = _make_client()
    return _client


def _create(messages: list[dict[str, Any]]):
    kwargs: dict[str, Any] = dict(
        model=settings.model,
        max_tokens=16000,
        system=system_prompt(),
        tools=[*TOOL_DEFINITIONS, RESPOND_TOOL],
        output_config={"effort": settings.effort},
        messages=messages,
    )
    # Server-side refusal fallbacks are a Claude API feature (not on Foundry).
    if settings.enable_fallbacks and settings.resolved_provider == "anthropic":
        return get_client().beta.messages.create(
            betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
        )
    return get_client().messages.create(**kwargs)


def run_llm_agent(req: ChatRequest) -> ChatResponse:
    history = req.history[-settings.max_history_turns * 2 :]
    messages: list[dict[str, Any]] = [{"role": t.role, "content": t.content} for t in history]
    # The API requires the conversation to start with a user turn.
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    messages.append({"role": "user", "content": req.message})

    traces: list[ToolCallTrace] = []
    seen_docs: list[str] = []
    seen_buildings: list[str] = []
    place_details: dict[str, dict[str, Any]] = {}
    last_text = ""

    for _ in range(settings.max_agent_steps):
        response = _create(messages)

        if response.stop_reason == "refusal":
            return build_response(
                intent="general", answer="抱歉，這個問題我無法協助。請改問校園服務、地點或行政流程相關的問題。",
                location_ids=[], source_doc_ids=[], task_doc_id=None, place_ids=[],
                status="ok", follow_up_question=None, tool_calls=traces, mode=settings.resolved_provider,
            )

        texts = [b.text for b in response.content if b.type == "text" and b.text.strip()]
        if texts:
            last_text = "\n".join(texts)
        tool_uses = [b for b in response.content if b.type == "tool_use"]

        final = next((b for b in tool_uses if b.name == RESPOND_TOOL["name"]), None)
        if final is not None:
            args = repair_tool_args(final.input if isinstance(final.input, dict) else json.loads(final.input))
            return build_response(
                intent=args.get("intent", "general"),
                answer=args.get("answer") or last_text,
                location_ids=args.get("location_ids", []),
                source_doc_ids=args.get("source_doc_ids", []),
                task_doc_id=args.get("task_doc_id") or None,
                place_ids=args.get("place_ids", []),
                status=args.get("status", "ok"),
                follow_up_question=args.get("follow_up_question") or None,
                tool_calls=traces,
                mode=settings.resolved_provider,
                place_details=place_details,
            )

        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue

        if not tool_uses:
            break  # model answered in plain text without the respond tool

        messages.append({"role": "assistant", "content": response.content})
        results = []
        for tu in tool_uses:
            try:
                result = execute_tool(tu.name, dict(tu.input))
                ok = True
            except Exception as e:  # tool errors go back to the model, not to the user
                log.warning("tool %s failed: %s", tu.name, e)
                result, ok = {"error": str(e)}, False
            traces.append(ToolCallTrace(
                name=tu.name, input=dict(tu.input), ok=ok,
                summary=summarize_tool_result(tu.name, result) if ok else f"錯誤：{result['error']}",
            ))
            for r in result.get("results", []):
                seen_docs.append(r["doc_id"])
            if result.get("building_id"):
                seen_buildings.append(result["building_id"])
            for c in result.get("candidates", []):
                place_details[c["place_id"]] = c
            results.append({
                "type": "tool_result",
                "tool_use_id": tu.id,
                "content": json.dumps(result, ensure_ascii=False),
                **({} if ok else {"is_error": True}),
            })
        messages.append({"role": "user", "content": results})

    # Fallback: the model stopped without calling respond_to_user.
    return build_response(
        intent="general",
        answer=last_text or "抱歉，我暫時無法整理出完整回覆，請換個方式描述您的需求。",
        location_ids=seen_buildings, source_doc_ids=seen_docs, task_doc_id=None, place_ids=[],
        status="needs_verification" if seen_docs else "insufficient_info",
        follow_up_question=None, tool_calls=traces, mode=settings.resolved_provider,
        place_details=place_details,
    )
