"""Runtime configuration.

Settings are parsed from environment variables by :meth:`Settings.from_env`, which
never reads ``.env`` itself and never logs values. ``get_settings`` loads ``.env``
once (unless ``KASAFLOW_SKIP_DOTENV`` is set, which the test-suite uses) and caches
the result. Tests inject their own instance with :func:`set_settings`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from typing import Mapping

DEFAULT_MODEL = "openai/gpt-oss-20b"

# Groq's published rate for the default model, read from the official model page
# https://console.groq.com/docs/model/openai/gpt-oss-20b on 2026-12-14.
# These defaults apply ONLY to DEFAULT_MODEL. Any other model needs explicit rates.
DEFAULT_INPUT_USD_PER_MILLION = 0.17
DEFAULT_CACHED_INPUT_USD_PER_MILLION = 0.09
DEFAULT_OUTPUT_USD_PER_MILLION = 0.36
DEFAULT_PRICING_VERIFIED_ON = "2026-12-14"
DEFAULT_PRICING_SOURCE = "https://console.groq.com/docs/model/openai/gpt-oss-20b"

PRODUCTION_ENVIRONMENTS = frozenset({"production", "prod", "live"})
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}


class ConfigurationError(RuntimeError):
    """A setting is missing or invalid. The message is safe to show to an operator."""


def _flag(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ConfigurationError(f"{name} must be true or false, got an unrecognised value.")


def _number(env: Mapping[str, str], name: str, default: float | None) -> float | None:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number.") from exc
    if value < 0:
        raise ConfigurationError(f"{name} must not be negative.")
    return value


def _integer(env: Mapping[str, str], name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a whole number.") from exc
    if not minimum <= value <= maximum:
        raise ConfigurationError(f"{name} must be between {minimum} and {maximum}.")
    return value


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = ""
    groq_model: str = DEFAULT_MODEL
    groq_timeout_s: float = 35.0
    groq_max_retries: int = 1
    groq_reasoning_effort: str = "low"
    groq_reasoning_format: str = "hidden"  # empty string omits the parameter

    sentry_dsn: str = ""
    sentry_release: str = ""
    app_env: str = "development"
    traces_sample_rate: float = 1.0

    # Effective value: always False in production, whatever was requested.
    enable_fault_demo: bool = False
    fault_demo_blocked: bool = False
    # Whether prompt/response/tool content is attached to spans. See docs/PRIVACY_AND_SECURITY.md.
    capture_content: bool = True

    input_usd_per_million: float | None = None
    output_usd_per_million: float | None = None
    cached_input_usd_per_million: float | None = None
    pricing_verified_on: str = ""
    pricing_source: str = ""

    max_agent_iterations: int = 5
    max_tool_calls: int = 6
    rate_limit_per_minute: int = 20

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in PRODUCTION_ENVIRONMENTS

    @property
    def pricing_available(self) -> bool:
        return self.input_usd_per_million is not None and self.output_usd_per_million is not None

    def require_model_credentials(self) -> None:
        if not self.groq_api_key.strip():
            raise ConfigurationError(
                "GROQ_API_KEY is missing. Copy .env.example to .env and add your Groq API key."
            )

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        app_env = (env.get("APP_ENV") or "development").strip() or "development"
        production = app_env.lower() in PRODUCTION_ENVIRONMENTS
        model = (env.get("GROQ_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL

        sample_default = 0.1 if production else 1.0
        sample_rate = _number(env, "SENTRY_TRACES_SAMPLE_RATE", sample_default)
        assert sample_rate is not None
        if not 0.0 <= sample_rate <= 1.0:
            raise ConfigurationError("SENTRY_TRACES_SAMPLE_RATE must be between 0.0 and 1.0.")

        requested_fault = _flag(env, "ENABLE_FAULT_DEMO", False)
        # Safe default: prompts and outputs are not attached to spans in production
        # unless an operator opts in explicitly.
        capture = _flag(env, "KASAFLOW_CAPTURE_CONTENT", not production)

        in_rate = _number(env, "GROQ_INPUT_USD_PER_MILLION", None)
        out_rate = _number(env, "GROQ_OUTPUT_USD_PER_MILLION", None)
        cached_rate = _number(env, "GROQ_CACHED_INPUT_USD_PER_MILLION", None)
        verified_on = (env.get("GROQ_PRICING_VERIFIED_ON") or "").strip()
        source = (env.get("GROQ_PRICING_SOURCE") or "").strip()
        if in_rate is None and out_rate is None and model == DEFAULT_MODEL:
            in_rate = DEFAULT_INPUT_USD_PER_MILLION
            out_rate = DEFAULT_OUTPUT_USD_PER_MILLION
            cached_rate = cached_rate if cached_rate is not None else DEFAULT_CACHED_INPUT_USD_PER_MILLION
            verified_on = verified_on or DEFAULT_PRICING_VERIFIED_ON
            source = source or DEFAULT_PRICING_SOURCE
        elif in_rate is None or out_rate is None:
            # Partial or model-mismatched configuration: report cost as unavailable
            # rather than mixing in another model's rates.
            in_rate = out_rate = cached_rate = None
        else:
            if model == DEFAULT_MODEL and in_rate == DEFAULT_INPUT_USD_PER_MILLION and out_rate == DEFAULT_OUTPUT_USD_PER_MILLION:
                cached_rate = cached_rate if cached_rate is not None else DEFAULT_CACHED_INPUT_USD_PER_MILLION
                verified_on = verified_on or DEFAULT_PRICING_VERIFIED_ON
                source = source or DEFAULT_PRICING_SOURCE
            else:
                source = source or "operator-configured rates"

        return cls(
            groq_api_key=(env.get("GROQ_API_KEY") or "").strip(),
            groq_model=model,
            groq_timeout_s=_number(env, "GROQ_TIMEOUT_SECONDS", 35.0) or 35.0,
            groq_max_retries=_integer(env, "GROQ_MAX_RETRIES", 1, minimum=0, maximum=5),
            groq_reasoning_effort=(env.get("GROQ_REASONING_EFFORT") or "low").strip(),
            groq_reasoning_format=(env.get("GROQ_REASONING_FORMAT", "hidden") or "").strip(),
            sentry_dsn=(env.get("SENTRY_DSN") or "").strip(),
            sentry_release=(env.get("SENTRY_RELEASE") or "").strip(),
            app_env=app_env,
            traces_sample_rate=sample_rate,
            enable_fault_demo=requested_fault and not production,
            fault_demo_blocked=requested_fault and production,
            capture_content=capture,
            input_usd_per_million=in_rate,
            output_usd_per_million=out_rate,
            cached_input_usd_per_million=cached_rate,
            pricing_verified_on=verified_on,
            pricing_source=source,
            max_agent_iterations=_integer(env, "KASAFLOW_MAX_ITERATIONS", 5, minimum=1, maximum=10),
            max_tool_calls=_integer(env, "KASAFLOW_MAX_TOOL_CALLS", 6, minimum=1, maximum=20),
            rate_limit_per_minute=_integer(env, "KASAFLOW_RATE_LIMIT_PER_MINUTE", 20, minimum=0, maximum=10_000),
        )

    def with_overrides(self, **changes) -> "Settings":
        return replace(self, **changes)


_cached: Settings | None = None


def get_settings() -> Settings:
    global _cached
    if _cached is None:
        if not os.getenv("KASAFLOW_SKIP_DOTENV"):
            from dotenv import load_dotenv

            load_dotenv()
        _cached = Settings.from_env(os.environ)
    return _cached


def set_settings(value: Settings | None) -> None:
    """Install (or clear, with ``None``) the cached settings. Intended for tests."""
    global _cached
    _cached = value
