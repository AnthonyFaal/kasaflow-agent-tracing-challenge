from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

import sentry_sdk
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .agent import AgentError, run_agent
from .config import ConfigurationError, get_settings
from .fault_lab import FaultInjectionDisabled
from .tracing import init_observability

logger = logging.getLogger("kasaflow")
STATIC_DIR = Path(__file__).parent / "static"

# Sentry must be initialised before the app is built so the FastAPI integration can instrument it.
init_observability(get_settings())

app = FastAPI(
    title="KasaFlow - Observable Dispatch Agent",
    description="A Ghana-focused dispatch-support prototype instrumented with Sentry Agent Tracing. Demonstration only.",
    version=__version__,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=100)
    history: list[ConversationMessage] = Field(default_factory=list, max_length=12)
    fault_injection: bool = False


class _RateLimiter:
    """Tiny in-memory sliding window per client IP. Protects a public demo's model budget."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window_s: float = 60.0) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > window_s:
            hits.popleft()
        if len(hits) >= limit:
            return False
        hits.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = _RateLimiter()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "environment": settings.app_env,
        "model": settings.groq_model,
        "provider": "Groq",
        "model_configured": bool(settings.groq_api_key),
        "sentry_configured": bool(settings.sentry_dsn),
        "fault_demo_enabled": settings.enable_fault_demo,
        "fault_demo_blocked_in_production": settings.fault_demo_blocked,
        "content_capture_enabled": settings.capture_content,
        "pricing": {
            "available": settings.pricing_available,
            "verified_on": settings.pricing_verified_on or None,
            "source": settings.pricing_source or None,
        },
    }


@app.post("/api/chat")
def chat(payload: ChatRequest, request: Request) -> dict:
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client_ip, settings.rate_limit_per_minute):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment and try again.")
    if payload.fault_injection and not settings.enable_fault_demo:
        raise HTTPException(status_code=403, detail="Fault-injection demo is disabled in this environment.")
    try:
        return run_agent(
            payload.message,
            conversation_id=payload.conversation_id,
            fault_injection=payload.fault_injection,
            conversation_history=[item.model_dump() for item in payload.history],
            settings=settings,
        )
    except ConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except FaultInjectionDisabled as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AgentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_message) from exc
    except Exception as exc:
        sentry_sdk.capture_exception(exc)
        logger.exception("Unhandled error in /api/chat")
        raise HTTPException(status_code=500, detail="Something went wrong on our side. The error has been recorded.") from exc


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception) -> JSONResponse:  # last-resort: never leak internals
    sentry_sdk.capture_exception(exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})
