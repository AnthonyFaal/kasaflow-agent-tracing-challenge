from __future__ import annotations

import os

# Hermetic by construction: never read a developer's .env or real credentials.
os.environ["KASAFLOW_SKIP_DOTENV"] = "1"
for _name in ("GROQ_API_KEY", "SENTRY_DSN", "ENABLE_FAULT_DEMO", "APP_ENV", "KASAFLOW_CAPTURE_CONTENT",
              "GROQ_INPUT_USD_PER_MILLION", "GROQ_OUTPUT_USD_PER_MILLION", "GROQ_MODEL"):
    os.environ.pop(_name, None)

import pytest
import sentry_sdk

from kasaflow import tracing
from kasaflow.config import Settings, set_settings

from .fakes import RecordingTransport

TEST_ENV = {"GROQ_API_KEY": "test-key-not-real", "APP_ENV": "test", "ENABLE_FAULT_DEMO": "true",
            "KASAFLOW_RATE_LIMIT_PER_MINUTE": "0"}


def make_settings(**env: str) -> Settings:
    return Settings.from_env({**TEST_ENV, **env})


@pytest.fixture(autouse=True)
def _isolated_settings():
    set_settings(make_settings())
    yield
    set_settings(None)


@pytest.fixture(autouse=True)
def _no_real_model_client(monkeypatch):
    """Safety net: a test must inject a fake client; it can never build a real Groq one."""
    from kasaflow import agent

    def forbidden(_settings):
        raise AssertionError("A test tried to create a real Groq client. Inject a FakeGroq instead.")

    monkeypatch.setattr(agent, "_make_client", forbidden)


@pytest.fixture
def settings_factory():
    def _build(**env: str) -> Settings:
        built = make_settings(**env)
        set_settings(built)
        return built
    return _build


@pytest.fixture
def sentry_recorder():
    """A real Sentry SDK 3.x client wired to an in-memory transport."""
    from sentry_sdk.integrations.fastapi import FastApiIntegration

    transport = RecordingTransport()
    tracing.reset_for_tests()
    sentry_sdk.init(dsn="https://publickey@o0.ingest.sentry.io/1", traces_sample_rate=1.0,
                    transport=transport, integrations=[FastApiIntegration()], environment="test")

    def flush() -> list[dict]:
        sentry_sdk.flush()
        return transport.spans

    yield flush
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)
    tracing.reset_for_tests()
