import pytest

from kasaflow import fault_lab, tools
from kasaflow.config import Settings
from kasaflow.fault_lab import FaultInjectionDisabled, assert_fault_injection_allowed, legacy_quote_delivery_fee


def test_legacy_resolver_reproduces_the_unsafe_default_and_labels_it_simulated():
    result = legacy_quote_delivery_fee("Adenta")
    assert result["fee_ghs"] == 25 and result["zone"] == "accra"
    assert result["resolution"] == "unsafe_legacy_default"
    assert result["simulated"] is True and "SIMULATED DEFECT" in result["warning"]


def test_legacy_resolver_matches_production_for_known_areas():
    assert legacy_quote_delivery_fee("Madina")["resolution"] == "exact_rate_card_match"


def test_normal_tool_path_never_uses_the_fault():
    run = tools.run_tool("quote_delivery_fee", '{"location": "Adenta"}')
    assert run.result["status"] == "needs_confirmation" and run.result["fee_ghs"] is None and run.fault_injected is False


def test_fault_path_is_only_used_when_explicitly_requested():
    run = tools.run_tool("quote_delivery_fee", '{"location": "Adenta"}', fault_injection=True)
    assert run.fault_injected is True and run.result["fee_ghs"] == 25


def test_fault_injection_is_off_by_default():
    with pytest.raises(FaultInjectionDisabled):
        assert_fault_injection_allowed(Settings.from_env({}))


def test_fault_injection_blocked_in_production_even_if_requested():
    s = Settings.from_env({"APP_ENV": "production", "ENABLE_FAULT_DEMO": "true"})
    with pytest.raises(FaultInjectionDisabled):
        assert_fault_injection_allowed(s)


def test_fault_injection_allowed_only_in_an_enabled_non_production_environment():
    assert_fault_injection_allowed(Settings.from_env({"APP_ENV": "challenge", "ENABLE_FAULT_DEMO": "true"}))


def test_before_after_difference_is_exactly_the_documented_one():
    before = legacy_quote_delivery_fee("Adenta")
    after = tools.run_tool("quote_delivery_fee", '{"location": "Adenta"}').result
    assert (before["status"], before["fee_ghs"]) == ("quoted", 25)
    assert (after["status"], after["fee_ghs"]) == ("needs_confirmation", None)
    assert fault_lab.is_fault_result(before) and not fault_lab.is_fault_result(after)
