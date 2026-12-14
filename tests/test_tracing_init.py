import sentry_sdk

from kasaflow import tracing
from kasaflow.config import Settings

DSN = "https://publickey@o0.ingest.sentry.io/1"


def test_app_starts_without_a_dsn_and_reports_tracing_inactive():
    assert tracing.init_observability(Settings.from_env({})) is False
    assert not sentry_sdk.is_initialized()


def test_init_succeeds_with_sdk_3x_options_and_is_idempotent(monkeypatch):
    calls = []
    real = sentry_sdk.init
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: (calls.append(kw), real(**kw))[1])
    tracing.reset_for_tests()
    s = Settings.from_env({"SENTRY_DSN": DSN, "APP_ENV": "challenge"})
    try:
        assert tracing.init_observability(s) is True and tracing.init_observability(s) is True
        assert len(calls) == 1  # never initialised twice
        options = calls[0]
        assert "send_default_pii" not in options  # removed in SDK 3.x: caused the original startup TypeError
        assert options["environment"] == "challenge" and options["traces_sample_rate"] == 1.0
        assert options["data_collection"] == {"gen_ai": {"inputs": True, "outputs": True}}
    finally:
        sentry_sdk.get_client().close()
        sentry_sdk.get_global_scope().set_client(None)
        tracing.reset_for_tests()


def test_malformed_dsn_does_not_crash_the_app():
    tracing.reset_for_tests()
    assert tracing.init_observability(Settings.from_env({"SENTRY_DSN": "not-a-dsn"})) is False


def test_sample_rate_and_content_capture_follow_configuration(monkeypatch):
    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: seen.update(kw))
    tracing.reset_for_tests()
    tracing.init_observability(Settings.from_env({"SENTRY_DSN": DSN, "APP_ENV": "production", "SENTRY_TRACES_SAMPLE_RATE": "0.25"}))
    assert seen["traces_sample_rate"] == 0.25
    assert seen["data_collection"]["gen_ai"] == {"inputs": False, "outputs": False}  # production default
    tracing.reset_for_tests()


def test_the_old_option_really_is_rejected_by_the_installed_sdk():
    # Documents the root cause of the original failure so a dependency change is noticed.
    import pytest
    with pytest.raises(TypeError, match="send_default_pii"):
        sentry_sdk.Client(dsn=DSN, send_default_pii=False)
