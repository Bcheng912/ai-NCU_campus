"""Simple in-memory rate limiting for the public AI endpoint.

Protects the LLM budget when the site is exposed on the internet:
- per visitor: at most PER_IP_LIMIT questions per PER_IP_WINDOW seconds;
- whole site: at most DAILY_LIMIT AI questions per day (Taiwan time).
Limits reset when the server restarts, which is fine for a demo deployment.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Request

PER_IP_LIMIT = int(os.getenv("RATE_LIMIT_PER_IP", "15"))
PER_IP_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "600"))
DAILY_LIMIT = int(os.getenv("RATE_LIMIT_DAILY", "600"))

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)
_day = {"date": None, "count": 0}
_TW = timezone(timedelta(hours=8))


TRUST_PROXY_HEADERS = os.getenv("TRUST_PROXY_HEADERS", "").strip().lower() in {"1", "true", "yes", "on"}


def client_ip(request: Request) -> str:
    """Find the visitor's IP.

    - Cloudflare Tunnel (local): requests arrive from 127.0.0.1 and the real IP
      is in CF-Connecting-IP, so that header is trusted only for local peers.
    - Cloud hosting (Render etc., TRUST_PROXY_HEADERS=1): every request comes
      through the platform's proxy, so read its forwarding headers. A visitor
      who forges these can only dodge the per-IP limit; the daily cap still holds.
    """
    peer = request.client.host if request.client else "unknown"
    h = request.headers
    if TRUST_PROXY_HEADERS:
        forwarded = (h.get("x-forwarded-for") or "").split(",")[0].strip()
        return h.get("cf-connecting-ip") or h.get("true-client-ip") or forwarded or peer
    if peer in {"127.0.0.1", "::1"}:
        return h.get("cf-connecting-ip") or peer
    return peer


def check(request: Request) -> str | None:
    """Return an error message if the request should be rejected, else None."""
    ip = client_ip(request)
    now = time.time()
    today = datetime.now(_TW).date()
    with _lock:
        if _day["date"] != today:
            _day["date"], _day["count"] = today, 0
        if _day["count"] >= DAILY_LIMIT:
            return "今天的 AI 提問次數已達上限，請明天再試。"
        q = _hits[ip]
        while q and now - q[0] > PER_IP_WINDOW:
            q.popleft()
        if len(q) >= PER_IP_LIMIT:
            wait = int(PER_IP_WINDOW - (now - q[0])) // 60 + 1
            return f"提問太頻繁了，請約 {wait} 分鐘後再試。"
        q.append(now)
        _day["count"] += 1
    return None
