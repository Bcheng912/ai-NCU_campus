"""Request / response models shared by the API and both agents."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[HistoryTurn] = Field(default_factory=list)


class Location(BaseModel):
    building_id: str
    building_name: str
    lat: float
    lng: float
    data_status: str


class Step(BaseModel):
    title: str
    description: str


class Source(BaseModel):
    id: str
    title: str
    source_name: str | None = None
    url: str | None = None
    data_status: str
    last_verified: str | None = None


class PlaceRecommendation(BaseModel):
    place_id: str
    name: str
    building_id: str
    building_name: str | None = None
    note: str | None = None
    matched_requirements: list[str] = []
    unconfirmed_requirements: list[str] = []
    unmet_requirements: list[str] = []
    attribute_status: str = "demo"


class ToolCallTrace(BaseModel):
    name: str
    input: dict
    ok: bool
    summary: str


class ChatResponse(BaseModel):
    intent: str
    answer: str
    locations: list[Location] = []
    steps: list[Step] = []
    sources: list[Source] = []
    places: list[PlaceRecommendation] = []
    status: Literal["ok", "insufficient_info", "needs_verification", "error"]
    follow_up_question: str | None = None
    data_notice: str | None = None
    tool_calls: list[ToolCallTrace] = []
    mode: str  # anthropic | foundry | mock | mock_fallback
