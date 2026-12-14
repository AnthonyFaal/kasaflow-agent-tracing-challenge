import pytest

from kasaflow.routes import assess_delivery_route, parse_route_request

EXAMPLE = "How long will it take to deliver food from Oyarifa to Madina and Madina to Pokuase?"


def test_user_example_is_split_into_two_legs():
    parsed = parse_route_request(EXAMPLE)
    assert parsed["legs"] == [{"origin": "Oyarifa", "destination": "Madina"}, {"origin": "Madina", "destination": "Pokuase"}]


def test_example_asks_which_interpretation_and_never_invents_an_eta():
    result = assess_delivery_route(route_text=EXAMPLE, eta_requested=True)
    assert result["status"] == "needs_clarification"
    assert "multi-stop" in result["clarification_question"] and "Oyarifa -> Madina -> Pokuase" in result["clarification_question"]
    assert result["eta"]["available"] is False and result["eta"]["minutes"] is None and result["eta"]["distance_km"] is None
    assert all(leg["eta"]["minutes"] is None for leg in result["legs"])
    assert result["dispatch_confirmation_required"] is True
    assert result["uncovered_locations"] == ["Oyarifa", "Pokuase"]


def test_single_leg_is_assessed_without_clarification():
    result = assess_delivery_route(route_text="from Osu to Madina")
    assert result["status"] == "assessed" and result["interpretation"] == "single_delivery"
    assert result["legs"][0]["destination_on_rate_card"] is True and result["legs"][0]["origin_on_rate_card"] is False


def test_multi_stop_phrase_is_recognised_without_asking():
    result = assess_delivery_route(route_text="from Osu to Madina to Tema")
    assert result["status"] == "assessed" and result["interpretation"] == "multi_stop"
    assert result["route_sequence"] == ["Osu", "Madina", "Tema"]


def test_explicit_interpretation_resolves_the_ambiguity():
    legs = [{"origin": "Oyarifa", "destination": "Madina"}, {"origin": "Madina", "destination": "Pokuase"}]
    separate = assess_delivery_route(legs=legs, interpretation="separate_deliveries")
    multi = assess_delivery_route(legs=legs, interpretation="multi_stop")
    assert separate["status"] == multi["status"] == "assessed"
    assert multi["route_sequence"] == ["Oyarifa", "Madina", "Pokuase"]
    assert separate["route_sequence"] == ["Oyarifa -> Madina", "Madina -> Pokuase"]


def test_unconnected_legs_are_treated_as_separate_deliveries_with_a_stated_assumption():
    result = assess_delivery_route(route_text="Osu to Tema and Kasoa to Madina")
    assert result["status"] == "assessed" and result["interpretation"] == "separate_deliveries" and "assumption" in result


@pytest.mark.parametrize("text", ["to Madina", "How long will it take?", ""])
def test_missing_origin_or_route_asks_for_information(text):
    assert assess_delivery_route(route_text=text)["status"] == "needs_information"


def test_structured_leg_with_blank_origin_reports_what_is_missing():
    result = assess_delivery_route(legs=[{"origin": " ", "destination": "Madina"}])
    assert result["status"] == "needs_information" and result["missing"] == ["leg_1_origin"]


def test_same_origin_and_destination_is_flagged():
    assert "leg_1_origin_equals_destination" in assess_delivery_route(legs=[{"origin": "Madina", "destination": "madina"}])["issues"]


def test_too_many_legs_are_rejected():
    legs = [{"origin": f"A{i}", "destination": f"B{i}"} for i in range(6)]
    assert assess_delivery_route(legs=legs)["status"] == "needs_information"


def test_unparseable_fragment_triggers_a_clarification():
    result = assess_delivery_route(route_text="from Osu to Madina and Tema")
    assert result["status"] == "needs_clarification" and "Tema" in result["clarification_question"]


def test_route_tool_never_returns_a_fee():
    assert "fee_ghs" not in str(assess_delivery_route(route_text="from Osu to Madina"))
