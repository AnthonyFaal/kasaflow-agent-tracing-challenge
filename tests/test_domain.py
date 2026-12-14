from datetime import datetime, timezone

import inspect
import pytest

from kasaflow import domain
from kasaflow.domain import create_delivery_draft, get_dispatch_hours, quote_delivery_fee


@pytest.mark.parametrize("area,fee", [("Accra", 25), ("Tema", 35), ("Kasoa", 35), ("Madina", 35), ("outside Greater Accra", 60)])
def test_published_rates_are_exact(area, fee):
    result = quote_delivery_fee(area, pickup="Osu")
    assert result["status"] == "quoted" and result["fee_ghs"] == fee


@pytest.mark.parametrize("variant", ["madina", "  MADINA ", "Madina, Ghana", "Madina."])
def test_location_matching_ignores_case_and_punctuation_only(variant):
    assert quote_delivery_fee(variant)["fee_ghs"] == 35


@pytest.mark.parametrize("area", ["Adenta", "Oyarifa", "Pokuase", "Kumasi", "Madina Market Road", "", "   "])
def test_unknown_areas_never_get_a_guessed_fee(area):
    result = quote_delivery_fee(area)
    assert result["status"] == "needs_confirmation"
    assert result["fee_ghs"] is None
    assert "published_areas" in result


def test_outside_greater_accra_is_a_starting_fee_needing_confirmation():
    assert "dispatch" in quote_delivery_fee("outside Greater Accra")["message"].lower()


def test_bare_accra_asks_for_pickup_and_specific_area():
    result = quote_delivery_fee("Accra")
    assert result["precision"] == "zone_rate_only"
    assert set(result["requires_for_final_quote"]) == {"pickup_location", "specific_destination_area"}


def test_specific_town_with_pickup_is_a_complete_zone_rate():
    result = quote_delivery_fee("Madina", pickup="Osu")
    assert result["precision"] == "zone_rate" and "requires_for_final_quote" not in result


def test_production_resolver_is_isolated_from_the_fault_lab():
    import ast

    assert "fault_injection" not in inspect.signature(quote_delivery_fee).parameters
    tree = ast.parse(inspect.getsource(domain))
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("fault" in name for name in imported)
    assert "unsafe_legacy_default" not in inspect.getsource(domain)


def test_dispatch_hours_and_sunday():
    saturday_noon = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    sunday_noon = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    assert get_dispatch_hours(now=saturday_noon)["open_now"] is True
    sunday = get_dispatch_hours(day="sunday", now=sunday_noon)
    assert sunday["open_now"] is False and sunday["open_on_requested_day"] is False
    assert get_dispatch_hours(day="saturday", now=sunday_noon)["open_on_requested_day"] is True


@pytest.mark.parametrize("hour,minute,expected", [(6, 59, False), (7, 0, True), (19, 59, True), (20, 0, False)])
def test_open_now_boundaries(hour, minute, expected):
    monday = datetime(2026, 12, 14, hour, minute, tzinfo=timezone.utc)
    assert get_dispatch_hours(now=monday)["open_now"] is expected


def test_delivery_draft_is_explicitly_not_a_booking():
    result = create_delivery_draft("Osu", "Madina", "Small parcel")
    assert result["status"] == "draft_created"
    assert result["persisted"] is False and result["rider_assigned"] is False and result["payment_taken"] is False
    assert "No rider has been assigned" in result["notice"]


def test_delivery_draft_reports_missing_fields():
    result = create_delivery_draft("Osu", "  ", "")
    assert result["status"] == "needs_information"
    assert result["missing_fields"] == ["destination", "parcel_description"]


def test_draft_to_unpublished_area_flags_fee_confirmation():
    assert "fee_note" in create_delivery_draft("Osu", "Adenta", "Documents")
