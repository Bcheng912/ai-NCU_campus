"""Offline test of the OpenRouter tool-calling loop with a scripted fake HTTP layer."""
from __future__ import annotations

import json

import pytest

from app import agent_openrouter
from app.schemas import ChatRequest


def call(id_, name, args):
    return {"id": id_, "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}


def reply(tool_calls=None, content=None):
    return {"choices": [{"message": {"role": "assistant", "content": content, "tool_calls": tool_calls,
                                     "reasoning_details": [{"type": "reasoning.text", "text": ""}]}}]}


def run_with(script, monkeypatch, message="我要申請自行車證"):
    sent = []

    def fake_complete(messages):
        sent.append([dict(m) for m in messages])
        return script.pop(0)

    monkeypatch.setattr(agent_openrouter, "_complete", fake_complete)
    return agent_openrouter.run_openrouter_agent(ChatRequest(message=message)), sent


def test_openrouter_tool_loop(monkeypatch):
    script = [
        reply([call("c1", "search_campus_info", {"query": "自行車證", "top_k": 3})]),
        reply([call("c2", "respond_to_user", {
            "intent": "task_guide", "answer": "自行車證辦理方式如下（示範資料）。",
            "location_ids": ["administration", "fake"], "source_doc_ids": ["kb_bike_permit"],
            "task_doc_id": "kb_bike_permit", "place_ids": [], "status": "ok", "follow_up_question": "",
        })]),
    ]
    r, sent = run_with(script, monkeypatch)
    assert r.mode == "openrouter" and r.intent == "task_guide"
    assert [l.building_id for l in r.locations] == ["administration"]
    assert len(r.steps) >= 4 and r.status == "ok"  # all cited data verified since 2026-11-28
    second = sent[1]
    assert second[0]["role"] == "system"
    assert second[-2]["tool_calls"][0]["id"] == "c1" and "reasoning_details" in second[-2]
    assert second[-1]["role"] == "tool" and second[-1]["tool_call_id"] == "c1"


def test_openrouter_bad_arguments_reported(monkeypatch):
    bad = {"id": "c1", "type": "function", "function": {"name": "get_building_info", "arguments": "{not json"}}
    script = [reply([bad]), reply(content="抱歉，無法查詢。")]
    r, sent = run_with(script, monkeypatch)
    assert r.tool_calls[0].ok is False
    assert "error" in json.loads(sent[1][-1]["content"])


def test_missing_key_raises(monkeypatch):
    import dataclasses
    monkeypatch.setattr(agent_openrouter, "settings", dataclasses.replace(agent_openrouter.settings, openrouter_api_key=None))
    with pytest.raises(agent_openrouter.OpenRouterError):
        agent_openrouter._complete([])
