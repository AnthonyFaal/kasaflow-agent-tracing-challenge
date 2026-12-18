import pytest

from kasaflow.config import ConfigurationError, Settings


def test_defaults_are_safe_and_pricing_is_the_verified_default_model_rate():
    s = Settings.from_env({})
    assert s.app_env == "development"
    assert s.enable_fault_demo is False  # disabled unless explicitly enabled
    assert s.groq_model == "openai/gpt-oss-20b"
    assert (s.input_usd_per_million, s.output_usd_per_million) == (0.17, 0.36)
    assert s.cached_input_usd_per_million == 0.09
    assert s.pricing_verified_on == "2026-12-14"
    assert s.traces_sample_rate == 1.0


def test_missing_groq_key_raises_clear_configuration_error():
    with pytest.raises(ConfigurationError, match="GROQ_API_KEY is missing"):
        Settings.from_env({}).require_model_credentials()


@pytest.mark.parametrize("env_name", ["production", "prod", "PRODUCTION", "live"])
def test_fault_injection_cannot_be_enabled_in_production(env_name):
    s = Settings.from_env({"APP_ENV": env_name, "ENABLE_FAULT_DEMO": "true"})
    assert s.enable_fault_demo is False
    assert s.fault_demo_blocked is True


def test_fault_demo_can_be_enabled_outside_production():
    assert Settings.from_env({"APP_ENV": "challenge", "ENABLE_FAULT_DEMO": "true"}).enable_fault_demo is True


def test_production_defaults_are_conservative():
    s = Settings.from_env({"APP_ENV": "production"})
    assert s.traces_sample_rate == 0.1
    assert s.capture_content is False
    assert Settings.from_env({"APP_ENV": "production", "KASAFLOW_CAPTURE_CONTENT": "true"}).capture_content is True


@pytest.mark.parametrize("value", ["1.5", "-0.1", "abc"])
def test_invalid_sample_rate_is_rejected(value):
    with pytest.raises(ConfigurationError):
        Settings.from_env({"SENTRY_TRACES_SAMPLE_RATE": value})


def test_default_rates_are_not_applied_to_a_different_model():
    s = Settings.from_env({"GROQ_MODEL": "some/other-model"})
    assert s.pricing_available is False  # never borrow another model's price


def test_partial_pricing_is_treated_as_unavailable():
    assert Settings.from_env({"GROQ_INPUT_USD_PER_MILLION": "0.1"}).pricing_available is False


def test_explicit_pricing_is_used_and_labelled_as_configured():
    s = Settings.from_env({"GROQ_INPUT_USD_PER_MILLION": "0.2", "GROQ_OUTPUT_USD_PER_MILLION": "0.4"})
    assert (s.input_usd_per_million, s.output_usd_per_million) == (0.2, 0.4)
    assert s.pricing_source == "operator-configured rates"


def test_negative_pricing_is_rejected():
    with pytest.raises(ConfigurationError):
        Settings.from_env({"GROQ_INPUT_USD_PER_MILLION": "-1", "GROQ_OUTPUT_USD_PER_MILLION": "1"})
