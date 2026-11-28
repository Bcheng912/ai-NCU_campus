"""AI Agent over OpenRouter (OpenAI-compatible Chat Completions + function calling).

Same flow as agent_llm.py: the model picks campus tools, we execute them
locally, and the turn ends when it calls `respond_to_user`. The tools,
system prompt and response guardrails are shared with the Claude agent, so
the two paths only differ in the wire format.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from .agent_llm import system_prompt
from .config import settings
from .response_builder import build_response, repair_tool_args, summarize_tool_result
from .schemas import ChatRequest, ChatResponse, ToolCallTrace
from .tools import RESPOND_TOOL, TOOL_DEFINITIONS, execute_tool

log = logging.getLogger("ncu.agent.openrouter")

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _to_openai_tool(tool: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": tool["input_schema"],
        },
    }


OPENAI_TOOLS = [_to_openai_tool(t) for t in [*TOOL_DEFINITIONS, RESPOND_TOOL]]


def _complete(messages: list[dict[str, Any]]) -> dict[str, Any]:
    if not settings.openrouter_api_key:
        raise OpenRouterError("未設定 OPENROUTER_API_KEY")
    payload = {
        "model": settings.openrouter_model,
        "messages": messages,
        "tools": OPENAI_TOOLS,
        "tool_choice": "auto",
        "max_tokens": 4000,
        "reasoning": {"effort": settings.effort},
    }
    try:
        resp = httpx.post(
            OPENROUTER_URL,
            headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
            json=payload,
            timeout=60.0,
        )
    except httpx.HTTPError as e:
        raise OpenRouterError(f"無法連線到 OpenRouter：{e.__class__.__name__}") from e
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 400 or "error" in body:
        err = body.get("error") or {}
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise OpenRouterError(msg or f"HTTP {resp.status_code}", resp.status_code if resp.status_code >= 400 else err.get("code"))
    if not body.get("choices"):
        raise OpenRouterError("OpenRouter 回傳格式不正確（沒有 choices）")
    return body


def run_openrouter_agent(req: ChatRequest) -> ChatResponse:
    mode = "openrouter"
    history = req.history[-settings.max_history_turns * 2 :]
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt()}]
    messages += [{"role": t.role, "content": t.content} for t in history]
    messages.append({"role": "user", "content": req.message})

    traces: list[ToolCallTrace] = []
    seen_docs: list[str] = []
    seen_buildings: list[str] = []
    place_details: dict[str, dict[str, Any]] = {}
    last_text = ""

    for _ in range(settings.max_agent_steps):
        choice = _complete(messages)["choices"][0]
        msg = choice.get("message") or {}
        if msg.get("content"):
            last_text = msg["content"]
        tool_calls = msg.get("tool_calls") or []

        final = next((tc for tc in tool_calls if tc["function"]["name"] == RESPOND_TOOL["name"]), None)
        if final is not None:
            try:
                args = json.loads(final["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            args = repair_tool_args(args)
            return build_response(
                intent=args.get("intent", "general"),
                answer=args.get("answer") or last_text or "（模型沒有提供文字回覆）",
                location_ids=list(args.get("location_ids") or []),
                source_doc_ids=list(args.get("source_doc_ids") or []),
                task_doc_id=args.get("task_doc_id") or None,
                place_ids=list(args.get("place_ids") or []),
                status=args.get("status", "ok"),
                follow_up_question=args.get("follow_up_question") or None,
                tool_calls=traces, mode=mode, place_details=place_details,
            )

        if not tool_calls:
            break

        # Echo the assistant turn back unchanged (incl. reasoning_details, which
        # reasoning models need to continue across tool calls).
        messages.append({k: v for k, v in msg.items() if k in {"role", "content", "tool_calls", "reasoning_details"}})
        for tc in tool_calls:
            name = tc["function"]["name"]
            tool_input: dict[str, Any] = {}
            try:
                tool_input = json.loads(tc["function"].get("arguments") or "{}")
                result = execute_tool(name, tool_input)
                ok = True
            except Exception as e:  # bad JSON / unknown tool / bad args → tell the model
                log.warning("tool %s failed: %s", name, e)
                result, ok = {"error": str(e)}, False
            traces.append(ToolCallTrace(
                name=name, input=tool_input, ok=ok,
                summary=summarize_tool_result(name, result) if ok else f"錯誤：{result['error']}",
            ))
            seen_docs += [r["doc_id"] for r in result.get("results", [])]
            if result.get("building_id"):
                seen_buildings.append(result["building_id"])
            for c in result.get("candidates", []):
                place_details[c["place_id"]] = c
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, ensure_ascii=False)})

    return build_response(
        intent="general",
        answer=last_text or "抱歉，我暫時無法整理出完整回覆，請換個方式描述您的需求。",
        location_ids=seen_buildings, source_doc_ids=seen_docs, task_doc_id=None, place_ids=[],
        status="needs_verification" if seen_docs else "insufficient_info",
        follow_up_question=None, tool_calls=traces, mode=mode, place_details=place_details,
    )
