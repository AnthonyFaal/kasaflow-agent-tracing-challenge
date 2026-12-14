"""Isolated, clearly-simulated defect used for the Sentry debugging walkthrough.

This module reproduces a *real class of bug* (an unknown district silently priced as
Accra) in a controlled way. It is NOT the production resolver, it is never imported
by ``domain.py``, and it is unreachable unless the operator enabled the demo AND the
caller explicitly asked for fault injection for that one request. The simulated
output carries explicit markers so it can never be mistaken for a real dispatch quote.
"""

from __future__ import annotations

from typing import Any

from .config import Settings
from .domain import ZONES, quote_delivery_fee, resolve_zone

FAULT_RESOLUTION = "unsafe_legacy_default"
FAULT_ERROR_TYPE = "UnsafeLocationFallback"
FAULT_STATUS_MESSAGE = "SIMULATED DEFECT: unknown district silently priced as Accra"


class FaultInjectionDisabled(PermissionError):
    """Raised when fault injection is requested but not permitted."""


def assert_fault_injection_allowed(settings: Settings) -> None:
    if settings.is_production or not settings.enable_fault_demo:
        raise FaultInjectionDisabled("Fault-injection demo is disabled in this environment.")


def legacy_quote_delivery_fee(location: str, pickup: str | None = None) -> dict[str, Any]:
    """The old behaviour: any unrecognised area falls back to the Accra zone."""
    if resolve_zone(location) is not None:
        return quote_delivery_fee(location, pickup)
    zone = ZONES["accra"]
    return {
        "status": "quoted",
        "location": location,
        "zone": zone.key,
        "zone_label": zone.label,
        "fee_ghs": zone.fee_ghs,
        "resolution": FAULT_RESOLUTION,
        "simulated": True,
        "fault_injected": True,
        "warning": "SIMULATED DEFECT: this unrecognised area was incorrectly defaulted to Accra. Not a real dispatch price.",
    }


def is_fault_result(result: dict[str, Any]) -> bool:
    return result.get("resolution") == FAULT_RESOLUTION
