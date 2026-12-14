import pytest

from kasaflow.config import Settings
from kasaflow.pricing import compute_cost

S = Settings.from_env({})


def test_cost_matches_hand_calculation():
    cost = compute_cost(S, input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost.input_usd == pytest.approx(0.075) and cost.output_usd == pytest.approx(0.30)
    assert cost.total_usd == pytest.approx(0.375)


def test_total_is_exactly_input_plus_output():
    cost = compute_cost(S, input_tokens=1234, output_tokens=567, reasoning_tokens=100, cached_tokens=200)
    assert cost.total_usd == pytest.approx(cost.input_usd + cost.output_usd, abs=1e-12)


def test_reasoning_tokens_are_a_subset_of_output_and_not_double_counted():
    plain = compute_cost(S, input_tokens=100, output_tokens=500)
    with_reasoning = compute_cost(S, input_tokens=100, output_tokens=500, reasoning_tokens=300)
    assert with_reasoning.output_usd == plain.output_usd and with_reasoning.total_usd == plain.total_usd
    assert with_reasoning.reasoning_usd == pytest.approx(300 * 0.30 / 1e6)


def test_cached_tokens_use_the_cached_rate_inside_the_input_total():
    cost = compute_cost(S, input_tokens=1000, output_tokens=0, cached_tokens=400)
    assert cost.input_usd == pytest.approx((600 * 0.075 + 400 * 0.0375) / 1e6)
    assert cost.cache_read_usd == pytest.approx(400 * 0.0375 / 1e6)


def test_cached_larger_than_input_is_clamped_never_negative():
    assert compute_cost(S, input_tokens=10, output_tokens=0, cached_tokens=90).input_usd >= 0


def test_unavailable_pricing_returns_none():
    assert compute_cost(Settings.from_env({"GROQ_MODEL": "other/model"}), input_tokens=1, output_tokens=1) is None


def test_negative_tokens_return_none():
    assert compute_cost(S, input_tokens=-1, output_tokens=1) is None
