"""Deterministic KasaFlow business rules.

Everything here is a *demonstration* rate card for a fictional delivery service, not
verified pricing for a real company. The model never decides prices: it can only ask
these functions. This module contains no fault-injection code; the simulated legacy
bug lives in ``fault_lab.py`` so the production resolver cannot be switched into it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

DEMO_NOTICE = "Demonstration rate card for a fictional service; not a real company's prices."


@dataclass(frozen=True)
class Zone:
    key: str
    label: str
    fee_ghs: int
    coverage_note: str


ZONES: dict[str, Zone] = {
    "accra": Zone("accra", "Accra", 25, "Standard Accra delivery zone."),
    "tema": Zone("tema", "Tema", 35, "Published fee for Tema."),
    "kasoa": Zone("kasoa", "Kasoa", 35, "Published fee for Kasoa."),
    "madina": Zone("madina", "Madina", 35, "Published fee for Madina."),
    "outside_greater_accra": Zone(
        "outside_greater_accra",
        "Outside Greater Accra",
        60,
        "Starting fee only. Final price requires dispatch confirmation.",
    ),
}

# Exact, documented names only. Nearby districts (Adenta, Oyarifa, Pokuase...) are
# deliberately absent: they must never inherit a neighbour's price.
AREA_TO_ZONE: dict[str, str] = {
    "accra": "accra",
    "tema": "tema",
    "kasoa": "kasoa",
    "madina": "madina",
    "outside greater accra": "outside_greater_accra",
    "outside greater accra region": "outside_greater_accra",
    "outside accra region": "outside_greater_accra",
}

# Zone names that cover a wide area, so a bare mention is not enough for a final quote.
BROAD_ZONES = frozenset({"accra", "outside_greater_accra"})

PUBLISHED_AREAS = ["Accra", "Tema", "Kasoa", "Madina", "Outside Greater Accra"]

OPEN_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday")
OPENS = "07:00"
CLOSES = "20:00"
TIMEZONE = "Africa/Accra"


def normalize_location(value: str) -> str:
    cleaned = value.casefold().replace(",", " ").replace(".", " ").replace("-", " ")
    words = cleaned.split()
    if words and words[-1] == "ghana":
        words = words[:-1]
    return " ".join(words)


def resolve_zone(location: str) -> Zone | None:
    """Exact rate-card lookup. Returns ``None`` for anything not explicitly published."""
    key = AREA_TO_ZONE.get(normalize_location(location or ""))
    return ZONES[key] if key else None


def needs_confirmation_result(location: str) -> dict[str, Any]:
    return {
        "status": "needs_confirmation",
        "location": location,
        "fee_ghs": None,
        "resolution": "no_exact_zone_match",
        "published_areas": PUBLISHED_AREAS,
        "message": (
            "That area is not on the published rate card, so no fee can be quoted. "
            "Dispatch must confirm the price; do not guess or reuse a neighbouring area's fee."
        ),
    }


def quote_delivery_fee(location: str, pickup: str | None = None) -> dict[str, Any]:
    """Return a fee only for an explicitly published delivery zone."""
    zone = resolve_zone(location)
    if zone is None:
        result = needs_confirmation_result(location)
        result["demo_notice"] = DEMO_NOTICE
        return result

    result: dict[str, Any] = {
        "status": "quoted",
        "location": location,
        "zone": zone.key,
        "zone_label": zone.label,
        "fee_ghs": zone.fee_ghs,
        "resolution": "exact_rate_card_match",
        "coverage_note": zone.coverage_note,
        "pickup_provided": bool(pickup and pickup.strip()),
        "demo_notice": DEMO_NOTICE,
    }
    required: list[str] = []
    if not result["pickup_provided"]:
        required.append("pickup_location")
    if zone.key in BROAD_ZONES:
        required.append("specific_destination_area")
    if required:
        result["precision"] = "zone_rate_only"
        result["requires_for_final_quote"] = required
        result["message"] = (
            f"This is the published {zone.label} zone rate, not a final quote for a specific trip. "
            "Ask for the missing details before treating it as final."
        )
    else:
        result["precision"] = "zone_rate"
    if zone.key == "outside_greater_accra":
        result["message"] = "This is a starting fee; dispatch must confirm the final price."
    return result


def get_dispatch_hours(day: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Opening hours, an optional per-day answer, and whether dispatch is open right now.

    Africa/Accra is UTC+0 all year (no daylight saving), so UTC is used for "now".
    """
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    weekday = current.strftime("%A").lower()
    minutes = current.hour * 60 + current.minute
    open_now = weekday in OPEN_DAYS and 7 * 60 <= minutes < 20 * 60
    result: dict[str, Any] = {
        "days": "Monday to Saturday",
        "opens": OPENS,
        "closes": CLOSES,
        "closed_days": ["Sunday"],
        "timezone": TIMEZONE,
        "accra_time_now": current.strftime("%A %H:%M"),
        "open_now": open_now,
    }
    if day:
        requested = day.strip().lower()
        result["requested_day"] = requested
        result["open_on_requested_day"] = requested in OPEN_DAYS
    return result


def create_delivery_draft(pickup: str, destination: str, parcel_description: str) -> dict[str, Any]:
    """Create a non-persistent demo draft; this never books a rider or takes payment."""
    fields = {
        "pickup": (pickup or "").strip(),
        "destination": (destination or "").strip(),
        "parcel_description": (parcel_description or "").strip(),
    }
    missing = [name for name, value in fields.items() if not value]
    if missing:
        return {"status": "needs_information", "missing_fields": missing}
    result: dict[str, Any] = {
        "status": "draft_created",
        "draft_id": f"KF-{uuid.uuid4().hex[:8].upper()}",
        **fields,
        "persisted": False,
        "rider_assigned": False,
        "payment_taken": False,
        "notice": "Demo draft only. No rider has been assigned, nothing was booked and no payment was taken.",
    }
    if resolve_zone(fields["destination"]) is None:
        result["fee_note"] = "Destination is not on the published rate card; dispatch must confirm the fee."
    return result
