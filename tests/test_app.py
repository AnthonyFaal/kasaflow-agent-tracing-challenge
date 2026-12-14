from __future__ import annotations

import sys
import types

# The runtime/CI installs Groq from requirements.txt. The fallback keeps these
# route tests runnable in an offline test container; the no-key path never calls it.
try:
    import groq  # noqa: F401
except ModuleNotFoundError:
    stub = types.ModuleType("groq")
    stub.Groq = object
    sys.modules["groq"] = stub

from fastapi.testclient import TestClient

from kasaflow.main import app

client = TestClient(app)


def test_health_route_reports_configuration_without_exposing_secrets():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "model_configured" in body
    assert "sentry_configured" in body
    assert "GROQ_API_KEY" not in str(body)


def test_chat_route_returns_actionable_error_when_api_key_is_missing(settings_factory):
    settings_factory(GROQ_API_KEY="")
    response = client.post("/api/chat", json={"message": "How much to Madina?"})
    assert response.status_code == 503
    assert "GROQ_API_KEY is missing" in response.json()["detail"]


def test_static_demo_page_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "KasaFlow" in response.text
