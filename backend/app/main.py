"""FastAPI entry point for the NCU campus AI assistant.

Run (from backend/):  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from pathlib import Path

import anthropic
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .agent_llm import run_llm_agent
from . import rate_limit
from .agent_mock import run_mock_agent
from .agent_openrouter import run_openrouter_agent
from .config import BACKEND_DIR, settings
from .data_store import DataError, get_data
from .schemas import ChatRequest, ChatResponse
from .tools import _building_public

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ncu.api")

app = FastAPI(title="Campus AI Assistant API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(DataError)
async def data_error_handler(_, exc: DataError):
    log.error("data error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": f"校園資料載入失敗：{exc}"})


@app.get("/api/health")
def health():
    data = get_data()
    return {
        "status": "ok",
        "counts": {"buildings": len(data.buildings), "documents": len(data.documents), "places": len(data.places)},
    }


@app.get("/api/buildings")
def list_buildings():
    return {"buildings": [_building_public(b) for b in get_data().buildings]}


@app.get("/api/buildings/{building_id}")
def get_building(building_id: str):
    b = get_data().building_by_id.get(building_id)
    if not b:
        raise HTTPException(status_code=404, detail="找不到此建築物")
    return _building_public(b)


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request):
    message = req.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="請輸入問題")
    if len(message) > settings.max_message_chars:
        raise HTTPException(status_code=400, detail=f"問題太長了，請控制在 {settings.max_message_chars} 字以內")
    req.message = message
    limited = rate_limit.check(request)
    if limited:
        raise HTTPException(status_code=429, detail=limited)

    provider = settings.resolved_provider
    if provider == "mock":
        return run_mock_agent(req, mode="mock")

    try:
        if provider == "openrouter":
            return run_openrouter_agent(req)
        return run_llm_agent(req)
    except (anthropic.APIError, RuntimeError) as e:
        status = getattr(e, "status_code", None)
        log.error("LLM error (%s, status=%s): %s", provider, status, getattr(e, "message", e))
        if settings.fallback_to_mock_on_error:
            return run_mock_agent(req, mode="mock_fallback")
        if isinstance(e, anthropic.RateLimitError) or status == 429:
            raise HTTPException(status_code=429, detail="AI 服務目前忙碌中，請稍後再試")
        if status == 402:
            raise HTTPException(status_code=502, detail="AI 服務暫時無法使用，請稍後再試")
        if isinstance(e, anthropic.AuthenticationError) or status == 401:
            raise HTTPException(status_code=502, detail="AI 服務金鑰設定有誤，請聯絡管理者")
        raise HTTPException(status_code=502, detail="AI 服務暫時無法使用，請稍後再試")


# Serve the built frontend (frontend/dist) from the same server in production.
DIST = (BACKEND_DIR.parent / "frontend" / "dist").resolve()
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        candidate = (DIST / full_path).resolve()
        if full_path and candidate.is_file() and DIST in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
