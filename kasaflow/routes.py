"""Deterministic route understanding.

KasaFlow has no live routing, traffic or dispatch-ETA provider. This module therefore
*structures* a route request (which legs, in which order, which places are on the rate
card) and states plainly that no ETA, distance or arrival time is available. It never
produces a number of minutes or kilometres.
"""

from __future__ import annotations

import re
from typing import Any

from .domain import resolve_zone

MAX_LEGS = 5
ETA_REASON = "No live routing, traffic or dispatch ETA provider is connected to this prototype."

_ARROWS = re.compile(r"\s*(?:->|-->|=>|→|–>)\s*")
_FROM = re.compile(r"(?i)\bfrom\b")
_CONJUNCTION = re.compile(r"(?i)\s*(?:;|&|\band then\b|\bafter that\b|\bthen\b|\bplus\b|\band\b)\s*")
_TO = re.compile(r"(?i)\s+\bto\b\s+")
_INTERPRETATION_SIGNAL = re.compile(
    r"\b(?:(?P<separate>separate(?:\s+(?:deliver(?:y|ies)|trips?|legs?))?)|"
    r"(?P<multi>multi[\s-]?stop|(?:one|single)\s+(?:multi[\s-]?stop\s+)?trip))\b",
    re.IGNORECASE,
)


def explicit_route_interpretation(text: str | None) -> str:
    """Derive route interpretation only from explicit wording in the user's request."""
    interpretation = "unspecified"
    for match in _INTERPRETATION_SIGNAL.finditer(text or ""):
        prefix = (text or "")[:match.start()].rstrip()
        if re.search(r"\b(?:(?:do\s+not|don't|never|not|no)\s+)(?:(?:a|an|the)\s+)?$", prefix, re.IGNORECASE):
            continue
        interpretation = "separate_deliveries" if match.group("separate") else "multi_stop"
    return interpretation


# Words that belong to the customer's sentence rather than to a place name.
_LEAD_STOP = {
    "how", "long", "will", "would", "can", "could", "it", "take", "takes", "to", "deliver", "delivery", "send",
    "carry", "ship", "move", "dispatch", "food", "parcel", "package", "item", "items", "order", "the", "a", "an",
    "my", "for", "you", "i", "we", "want", "need", "please", "what", "much", "does", "is", "do", "cost", "costs",
    "price", "time", "fee", "get", "something", "some", "goods", "trip", "route", "rider", "bike", "me", "of",
    "and", "from", "go", "going", "when", "pay", "be", "there", "eta", "arrive", "reach",
}
_TAIL_STOP = {
    "please", "now", "today", "tomorrow", "tonight", "how", "what", "when", "and", "then", "cost", "costs",
    "much", "long", "fee", "price", "eta", "take", "takes", "will", "would", "can", "could", "is", "do", "does",
    "with", "using", "by", "via",
}


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip(" \t\r\n.,;:!?\"'()[]")).strip()


def _trim_origin(text: str) -> str:
    """Keep trailing place-name words, dropping sentence lead-in such as 'deliver food'."""
    words = _tidy(text).split()
    kept: list[str] = []
    for word in reversed(words):
        if word.lower().strip(",.") in _LEAD_STOP and kept:
            break
        if word.lower().strip(",.") in _LEAD_STOP:
            continue
        kept.append(word)
    return _tidy(" ".join(reversed(kept)))


def _trim_destination(text: str) -> str:
    words = _tidy(text).split()
    kept: list[str] = []
    for word in words:
        if word.lower().strip(",.") in _TAIL_STOP and kept:
            break
        kept.append(word)
    return _tidy(" ".join(kept))


def parse_route_request(text: str) -> dict[str, Any]:
    """Parse free text such as 'from A to B and B to C' into legs.

    Returns ``{"legs": [{"origin", "destination"}...], "stops": [...] | None,
    "unparsed": [...]}``. ``stops`` is set when one phrase named three or more
    places in sequence (A to B to C).
    """
    normalised = _ARROWS.sub(" to ", text or "")
    has_from = bool(_FROM.search(normalised))
    chunks = _FROM.split(normalised)
    if has_from:
        chunks = chunks[1:]  # text before the first "from" is lead-in

    legs: list[dict[str, str]] = []
    stops: list[str] | None = None
    unparsed: list[str] = []

    for chunk in chunks:
        for segment in _CONJUNCTION.split(chunk):
            segment = _tidy(segment)
            if not segment:
                continue
            parts = _TO.split(segment)
            if len(parts) < 2:
                if has_from or legs:
                    unparsed.append(segment)
                continue
            if not has_from:
                parts[0] = _trim_origin(parts[0])
            parts = [_tidy(p) for p in parts]
            parts[-1] = _trim_destination(parts[-1])
            parts = [p for p in parts if p]
            if len(parts) == 2:
                legs.append({"origin": parts[0], "destination": parts[1]})
            elif len(parts) >= 3:
                stops = parts
                legs.extend({"origin": a, "destination": b} for a, b in zip(parts, parts[1:]))
    return {"legs": legs, "stops": stops, "unparsed": unparsed}


def _is_chained(legs: list[dict[str, str]]) -> bool:
    return len(legs) > 1 and all(
        legs[i]["destination"].casefold() == legs[i + 1]["origin"].casefold() for i in range(len(legs) - 1)
    )


def _eta(requested: bool) -> dict[str, Any]:
    return {
        "available": False,
        "requested": requested,
        "minutes": None,
        "distance_km": None,
        "reason": ETA_REASON,
        "next_step": "Dispatch must confirm any time estimate. Do not invent minutes, distances or arrival times.",
    }


def assess_delivery_route(
    *,
    legs: list[dict[str, Any]] | None = None,
    route_text: str | None = None,
    interpretation: str = "unspecified",
    eta_requested: bool = False,
) -> dict[str, Any]:
    """Structure a route request. Never returns an invented ETA or distance."""
    parsed_stops: list[str] | None = None
    unparsed: list[str] = []
    cleaned: list[dict[str, str]] = []

    if legs:
        for leg in legs:
            origin = _tidy(str((leg or {}).get("origin") or ""))
            destination = _tidy(str((leg or {}).get("destination") or ""))
            cleaned.append({"origin": origin, "destination": destination})
    elif route_text and route_text.strip():
        parsed = parse_route_request(route_text)
        cleaned = parsed["legs"]
        parsed_stops = parsed["stops"]
        unparsed = parsed["unparsed"]

    if parsed_stops and interpretation == "unspecified":
        interpretation = "multi_stop"  # one phrase named A to B to C: clearly a single multi-stop trip

    base = {"eta": _eta(eta_requested), "dispatch_confirmation_required": True}

    if not cleaned:
        return {
            **base,
            "status": "needs_information",
            "missing": ["origin", "destination"],
            "legs": [],
            "message": "I could not identify a pickup and a destination. Ask the customer where the delivery starts and ends.",
        }
    if len(cleaned) > MAX_LEGS:
        return {
            **base,
            "status": "needs_information",
            "missing": ["fewer_legs"],
            "legs": [],
            "message": f"At most {MAX_LEGS} legs can be assessed at once. Ask the customer to split the request.",
        }

    missing: list[str] = []
    issues: list[str] = []
    out_legs: list[dict[str, Any]] = []
    for index, leg in enumerate(cleaned, start=1):
        if not leg["origin"]:
            missing.append(f"leg_{index}_origin")
        if not leg["destination"]:
            missing.append(f"leg_{index}_destination")
        if leg["origin"] and leg["destination"] and leg["origin"].casefold() == leg["destination"].casefold():
            issues.append(f"leg_{index}_origin_equals_destination")
        origin_zone = resolve_zone(leg["origin"]) if leg["origin"] else None
        destination_zone = resolve_zone(leg["destination"]) if leg["destination"] else None
        out_legs.append({
            "leg": index,
            "origin": leg["origin"] or None,
            "destination": leg["destination"] or None,
            "origin_on_rate_card": origin_zone is not None,
            "destination_on_rate_card": destination_zone is not None,
            "destination_zone": destination_zone.label if destination_zone else None,
            "fee_lookup": "Call quote_delivery_fee for the destination; the route tool never prices.",
            "eta": _eta(eta_requested),
        })

    if missing:
        return {
            **base,
            "status": "needs_information",
            "missing": missing,
            "legs": out_legs,
            "message": "Some legs are missing a pickup or destination. Ask only for the missing items.",
        }

    chained = _is_chained(cleaned) or parsed_stops is not None
    result: dict[str, Any] = {
        **base,
        "legs": out_legs,
        "leg_count": len(out_legs),
        "chained": chained,
        "issues": issues,
        "unparsed_fragments": unparsed,
        "uncovered_locations": sorted({
            place for leg in out_legs for place, covered in
            ((leg["origin"], leg["origin_on_rate_card"]), (leg["destination"], leg["destination_on_rate_card"]))
            if place and not covered
        }),
    }

    if len(out_legs) == 1:
        result["interpretation"] = "single_delivery"
        result["route_sequence"] = [cleaned[0]["origin"], cleaned[0]["destination"]]
    elif interpretation in {"separate_deliveries", "multi_stop"}:
        result["interpretation"] = interpretation
    elif chained:
        result["interpretation"] = "unspecified"
    else:
        result["interpretation"] = "separate_deliveries"
        result["assumption"] = "Legs do not connect, so they are treated as separate deliveries."

    if len(out_legs) > 1:
        if result["interpretation"] == "multi_stop" and chained:
            stops = [cleaned[0]["origin"], *[leg["destination"] for leg in cleaned]]
            result["route_sequence"] = stops
        else:
            result["route_sequence"] = [f"{leg['origin']} -> {leg['destination']}" for leg in cleaned]

    ambiguous = result["interpretation"] == "unspecified"
    result["status"] = "needs_clarification" if (ambiguous or unparsed) else "assessed"
    if ambiguous:
        stops = [cleaned[0]["origin"], *[leg["destination"] for leg in cleaned]]
        result["clarification_question"] = (
            "Do you want these as separate deliveries, or one multi-stop delivery "
            f"({' -> '.join(stops)})?"
        )
    if unparsed:
        result["clarification_question"] = (
            "I could not place these parts of the request on a route: "
            + "; ".join(unparsed)
            + ". Could you give the pickup and destination for each?"
        )
    result["message"] = (
        "Legs identified. No ETA or distance is available because no live routing or dispatch provider "
        "is connected; dispatch must confirm any estimate."
    )
    return result
