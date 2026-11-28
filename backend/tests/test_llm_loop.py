"""Tests the Claude tool-use loop offline with a scripted fake client.

Checks that the agent executes tool calls, feeds results back, and turns the
final `respond_to_user` call into validated JSON — without spending tokens.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

from app import agent_llm
from app.schemas import ChatRequest


def tool_use(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


class FakeMessages:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.script.pop(0)


class FakeClient:
    def __init__(self, script):
        self.messages = FakeMessages(script)
        self.beta = NS(messages=self.messages)


def run_with(script, monkeypatch, message="我要申請自行車證"):
    fake = FakeClient(script)
    monkeypatch.setattr(agent_llm, "get_client", lambda: fake)
    return agent_llm.run_llm_agent(ChatRequest(message=message)), fake


def test_tool_loop_and_structured_response(monkeypatch):
    script = [
        NS(stop_reason="tool_use", content=[tool_use("t1", "search_campus_info", {"query": "自行車證", "top_k": 3})]),
        NS(stop_reason="tool_use", content=[tool_use("t2", "respond_to_user", {
            "intent": "task_guide", "answer": "以下是自行車證的辦理方式（示範資料）。",
            "location_ids": ["administration", "made_up_building"], "source_doc_ids": ["kb_bike_permit"],
            "task_doc_id": "kb_bike_permit", "place_ids": [], "status": "ok", "follow_up_question": "",
        })]),
    ]
    r, fake = run_with(script, monkeypatch)
    assert r.intent == "task_guide"
    assert [l.building_id for l in r.locations] == ["administration"]  # hallucinated id dropped
    assert len(r.steps) >= 4 and r.status == "ok"  # all cited data verified since 2026-11-28
    assert [t.name for t in r.tool_calls] == ["search_campus_info"]
    # second request must carry the tool_result for t1
    last_user = fake.messages.calls[1]["messages"][-1]
    assert last_user["content"][0]["type"] == "tool_result" and last_user["content"][0]["tool_use_id"] == "t1"


def test_tool_error_is_returned_to_model(monkeypatch):
    script = [
        NS(stop_reason="tool_use", content=[tool_use("t1", "no_such_tool", {})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="抱歉，查詢失敗。")]),
    ]
    r, fake = run_with(script, monkeypatch)
    assert r.tool_calls[0].ok is False
    assert fake.messages.calls[1]["messages"][-1]["content"][0]["is_error"] is True
    assert r.answer == "抱歉，查詢失敗。" and r.status == "insufficient_info"


def test_refusal_is_handled(monkeypatch):
    r, _ = run_with([NS(stop_reason="refusal", content=[])], monkeypatch)
    assert r.status == "ok" and "無法協助" in r.answer
