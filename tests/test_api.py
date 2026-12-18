import pytest
from fastapi.testclient import TestClient

from kasaflow import agent as agent_module
from kasaflow import main
from kasaflow.agent import AgentError

from .fakes import FakeGroq, response

client = TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _reset_limiter():
    main.rate_limiter.reset()


def use_fake(monkeypatch, script):
    fake = FakeGroq(script)
    monkeypatch.setattr(agent_module, "_make_client", lambda s: fake)
    return fake


def test_health_reports_configuration_without_exposing_secrets(settings_factory):
    settings_factory(GROQ_API_KEY="super-secret-key-value", SENTRY_DSN="https://pub@o1.ingest.sentry.io/2")
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["model_configured"] is True and body["sentry_configured"] is True
    assert body["pricing"]["available"] is True and body["pricing"]["verified_on"] == "2026-12-14"
    text = str(body)
    assert "super-secret-key-value" not in text and "ingest.sentry.io" not in text


def test_health_shows_fault_demo_blocked_in_production(settings_factory):
    settings_factory(APP_ENV="production", ENABLE_FAULT_DEMO="true")
    body = client.get("/api/health").json()
    assert body["fault_demo_enabled"] is False and body["fault_demo_blocked_in_production"] is True


def test_chat_without_credentials_returns_actionable_503(settings_factory):
    settings_factory(GROQ_API_KEY="")
    response_ = client.post("/api/chat", json={"message": "How much to Madina?"})
    assert response_.status_code == 503 and "GROQ_API_KEY is missing" in response_.json()["detail"]


def test_successful_chat_end_to_end_with_a_fake_model(monkeypatch):
    use_fake(monkeypatch, [response(calls=[("c1", "quote_delivery_fee", {"location": "Madina"})]), response("Madina is GHS 35.")])
    body = client.post("/api/chat", json={"message": "How much to Madina?", "conversation_id": "browser-session-1"}).json()
    assert body["answer"] == "Madina is GHS 35." and body["conversation_id"] == "browser-session-1"
    assert body["metrics"]["tool_calls"] == 1 and body["tool_events"][0]["result"]["fee_ghs"] == 35


def test_fault_injection_is_forbidden_when_disabled(settings_factory):
    settings_factory(ENABLE_FAULT_DEMO="false")
    assert client.post("/api/chat", json={"message": "Adenta fee?", "fault_injection": True}).status_code == 403


def test_fault_injection_is_forbidden_in_production(settings_factory):
    settings_factory(APP_ENV="production", ENABLE_FAULT_DEMO="true")
    assert client.post("/api/chat", json={"message": "Adenta fee?", "fault_injection": True}).status_code == 403


@pytest.mark.parametrize("payload", [{}, {"message": "x"}, {"message": "a" * 2001}, {"message": "hello", "history": [{"role": "system", "content": "x"}]}])
def test_invalid_requests_are_rejected_with_422(payload):
    assert client.post("/api/chat", json=payload).status_code == 422


@pytest.mark.parametrize("status", [502, 503, 504])
def test_provider_errors_map_to_their_status_with_a_safe_message(monkeypatch, status):
    def boom(*_a, **_k):
        raise AgentError("The language model took too long to respond. Please try again.", status_code=status)
    monkeypatch.setattr(main, "run_agent", boom)
    r = client.post("/api/chat", json={"message": "hello there"})
    assert r.status_code == status and "Traceback" not in r.text


def test_unexpected_errors_never_leak_internals(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("secret internal path /srv/app/.env gsk_leakme")
    monkeypatch.setattr(main, "run_agent", boom)
    r = client.post("/api/chat", json={"message": "hello there"})
    assert r.status_code == 500 and "gsk_leakme" not in r.text and "/srv/app" not in r.text and "Traceback" not in r.text


def test_rate_limit_returns_429(settings_factory, monkeypatch):
    settings_factory(KASAFLOW_RATE_LIMIT_PER_MINUTE="2")
    use_fake(monkeypatch, [response("a"), response("b"), response("c")])
    codes = [client.post("/api/chat", json={"message": "hello there"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_static_interface_is_served_and_labels_the_prototype():
    page = client.get("/")
    assert page.status_code == 200 and "KasaFlow" in page.text
    lowered = page.text.lower()
    assert "demonstration" in lowered and "not a real" in lowered or "does not" in lowered
    assert client.get("/static/index.html").status_code == 200


def test_interface_contains_no_secrets_or_dsn():
    page = client.get("/").text
    for needle in ("gsk_", "ingest.sentry.io", "sk-", "Traceback", "dsn="):
        assert needle not in page
