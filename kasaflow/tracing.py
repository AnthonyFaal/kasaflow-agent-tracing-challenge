"""Sentry initialisation and small helpers for manual Agent Tracing spans.

Targets sentry-sdk 3.x. Notable differences from 2.x that this module respects:
``send_default_pii`` no longer exists (use ``data_collection``), spans are always
streamed, and manually attached span attributes are NOT filtered by
``data_collection`` - KasaFlow redacts those itself (see ``privacy.py``).
"""

from __future__ import annotations

import logging
from typing import Any

import sentry_sdk

from .config import Settings, get_settings
from .privacy import safe_json

logger = logging.getLogger("kasaflow.tracing")

AGENT_NAME = "KasaFlow Dispatch Agent"
PROVIDER_NAME = "groq"
_initialised = False


def init_observability(settings: Settings | None = None) -> bool:
    """Initialise Sentry once. Returns True when tracing is active.

    Never raises: a missing, malformed or unreachable DSN must not take the app down.
    """
    global _initialised
    settings = settings or get_settings()
    if _initialised or sentry_sdk.is_initialized():
        return True
    if not settings.sentry_dsn:
        logger.info("SENTRY_DSN is not set; running without Sentry.")
        return False
    try:
        from sentry_sdk.integrations.fastapi import FastApiIntegration

        options: dict[str, Any] = {
            "dsn": settings.sentry_dsn,
            "environment": settings.app_env,
            "traces_sample_rate": settings.traces_sample_rate,
            "integrations": [FastApiIntegration()],
            # Controls what Sentry's own integrations collect. Manual KasaFlow span
            # attributes follow KASAFLOW_CAPTURE_CONTENT instead.
            "data_collection": {"gen_ai": {"inputs": settings.capture_content, "outputs": settings.capture_content}},
        }
        if settings.sentry_release:
            options["release"] = settings.sentry_release
        sentry_sdk.init(**options)
    except Exception as exc:  # BadDsn, TypeError on an unknown option, etc.
        logger.warning("Sentry initialisation failed (%s); continuing without tracing.", type(exc).__name__)
        return False
    _initialised = True
    return True


def reset_for_tests() -> None:
    global _initialised
    _initialised = False


def mark_error(span: Any, error_type: str, message: str) -> None:
    """Set the span status and attributes Sentry uses for error widgets."""
    span.status = "error"
    span.set_attribute("error.type", error_type)
    span.set_attribute("sentry.status.message", message[:500])


def set_content(span: Any, settings: Settings, key: str, value: Any) -> None:
    """Attach prompt/response/tool content, redacted, only if content capture is on."""
    if settings.capture_content:
        span.set_attribute(key, value if isinstance(value, str) else safe_json(value))
