"""Tool registry: definitions the model sees, argument validation, and execution.

Every outcome is explicit. A tool that fails returns ``{"status": "error", ...}`` with a
machine-readable ``error_type`` so the failure is visible to the model, to Sentry and to
tests. A failed call is never turned into a made-up success.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from . import domain, fault_lab, routes

MAX_ARGUMENT_BYTES = 4000

QUOTE = "quote_delivery_fee"
HOURS = "get_dispatch_hours"
ROUTE = "assess_delivery_route"
DRAFT = "create_delivery_draft"

_STR = {"type": "string", "minLength": 1, "maxLength": 200}

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": QUOTE,
            "description": (
                "Look up the published delivery fee for ONE explicitly named area. Never estimate a fee yourself. "
                "If the area is not on the rate card the tool returns needs_confirmation with no fee. "
                "For a multi-leg route call this once per destination."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {**_STR, "description": "The destination area exactly as the customer named it, e.g. Madina."},
                    "pickup": {"type": "string", "maxLength": 200, "description": "Pickup area, only if the customer gave one."},
                },
                "required": ["location"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": HOURS,
            "description": "Return dispatch opening days and hours, whether dispatch is open right now, and optionally whether it is open on a given day.",
            "parameters": {
                "type": "object",
                "properties": {
                    "day": {
                        "type": "string",
                        "enum": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
                        "description": "Weekday the customer asked about, if any.",
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": ROUTE,
            "description": (
                "Structure a delivery route request into legs. Use it whenever the customer names a pickup and a destination, "
                "several legs, a multi-stop trip, or asks how long a delivery takes. It reports which places are on the rate card "
                "and states that no ETA is available. It never returns minutes or distances and never prices."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "legs": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 5,
                        "description": "One entry per pickup->destination leg, in the order the customer gave them.",
                        "items": {
                            "type": "object",
                            "properties": {"origin": {"type": "string", "maxLength": 200}, "destination": {"type": "string", "maxLength": 200}},
                            "required": ["origin", "destination"],
                            "additionalProperties": False,
                        },
                    },
                    "route_text": {"type": "string", "maxLength": 500, "description": "The customer's own wording of the route, used if legs cannot be extracted."},
                    "interpretation": {
                        "type": "string",
                        "enum": ["separate_deliveries", "multi_stop", "unspecified"],
                        "description": "The application derives this from explicit wording in the customer's request; do not infer it from the route shape.",
                    },
                    "eta_requested": {"type": "boolean", "description": "True if the customer asked how long it will take."},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": DRAFT,
            "description": "Prepare a non-persistent DEMO delivery draft. It does not book a rider, assign anyone or take payment.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pickup": {**_STR},
                    "destination": {**_STR},
                    "parcel_description": {"type": "string", "minLength": 1, "maxLength": 300},
                },
                "required": ["pickup", "destination", "parcel_description"],
                "additionalProperties": False,
            },
        },
    },
]

TOOL_DESCRIPTIONS = {t["function"]["name"]: t["function"]["description"] for t in TOOLS}
TOOL_SCHEMAS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}


def tool_definitions_for_trace() -> list[dict[str, Any]]:
    return [
        {"name": t["function"]["name"], "description": t["function"]["description"], "parameters": t["function"]["parameters"]}
        for t in TOOLS
    ]


# ---------------------------------------------------------------- validation
_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,), "boolean": (bool,), "array": (list,), "object": (dict,),
    "integer": (int,), "number": (int, float),
}


def validate_arguments(schema: dict[str, Any], value: Any, path: str = "arguments") -> list[str]:
    """Validate ``value`` against the small JSON-Schema subset the tools use."""
    errors: list[str] = []
    expected = schema.get("type")
    if expected:
        python_types = _JSON_TYPES[expected]
        if not isinstance(value, python_types) or (expected in ("integer", "number") and isinstance(value, bool)):
            return [f"{path} must be of type {expected}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path} must be one of {schema['enum']}")
    if expected == "string":
        if len(value.strip()) < schema.get("minLength", 0):
            errors.append(f"{path} must not be empty")
        if len(value) > schema.get("maxLength", 10**9):
            errors.append(f"{path} is too long (max {schema['maxLength']})")
    elif expected == "array":
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path} needs at least {schema['minItems']} item(s)")
        if len(value) > schema.get("maxItems", 10**9):
            errors.append(f"{path} has too many items (max {schema['maxItems']})")
        for index, item in enumerate(value):
            errors.extend(validate_arguments(schema.get("items", {}), item, f"{path}[{index}]"))
    elif expected == "object":
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{path}.{name} is required")
        if schema.get("additionalProperties") is False:
            for name in value:
                if name not in properties:
                    errors.append(f"{path}.{name} is not an accepted argument")
        for name, item in value.items():
            if name in properties:
                errors.extend(validate_arguments(properties[name], item, f"{path}.{name}"))
    return errors


# ----------------------------------------------------------------- execution
@dataclass
class ToolRun:
    name: str
    raw_arguments: str
    arguments: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None
    fault_injected: bool = False
    exception: BaseException | None = field(default=None, repr=False)

    @property
    def ok(self) -> bool:
        return self.error_type is None


def _error(run: ToolRun, error_type: str, message: str, **extra: Any) -> ToolRun:
    run.error_type = error_type
    run.error_message = message
    run.result = {"status": "error", "error": error_type, "message": message, **extra}
    return run


def _handler(name: str, fault_injection: bool, route_context: str | None) -> Callable[[dict[str, Any]], dict[str, Any]] | None:
    if name == QUOTE:
        resolver = fault_lab.legacy_quote_delivery_fee if fault_injection else domain.quote_delivery_fee
        return lambda a: resolver(a["location"], a.get("pickup"))
    if name == HOURS:
        return lambda a: domain.get_dispatch_hours(a.get("day"))
    if name == ROUTE:
        return lambda a: routes.assess_delivery_route(
            legs=a.get("legs"), route_text=a.get("route_text"),
            interpretation=routes.explicit_route_interpretation(route_context),
            eta_requested=bool(a.get("eta_requested", False)),
        )
    if name == DRAFT:
        return lambda a: domain.create_delivery_draft(a["pickup"], a["destination"], a["parcel_description"])
    return None


def run_tool(
    name: str,
    raw_arguments: str | dict[str, Any] | None,
    *,
    fault_injection: bool = False,
    route_context: str | None = None,
) -> ToolRun:
    """Parse, validate and execute one tool call, returning an explicit :class:`ToolRun`."""
    raw_text = raw_arguments if isinstance(raw_arguments, str) else json.dumps(raw_arguments or {})
    run = ToolRun(name=name, raw_arguments=raw_text or "")

    handler = _handler(name, fault_injection, route_context)
    if handler is None:
        return _error(run, "UnknownTool", f"Unknown tool '{name}'.", available_tools=sorted(TOOL_SCHEMAS))

    if len(run.raw_arguments.encode("utf-8", "ignore")) > MAX_ARGUMENT_BYTES:
        return _error(run, "InvalidToolArguments", "Tool arguments are too large.")
    try:
        arguments = json.loads(run.raw_arguments) if run.raw_arguments.strip() else {}
    except json.JSONDecodeError:
        return _error(run, "InvalidToolArguments", "Tool arguments were not valid JSON.")
    if not isinstance(arguments, dict):
        return _error(run, "InvalidToolArguments", "Tool arguments must be a JSON object.")
    run.arguments = arguments

    problems = validate_arguments(TOOL_SCHEMAS[name], arguments)
    if problems:
        return _error(run, "InvalidToolArguments", "Tool arguments failed validation.", problems=problems)

    try:
        run.result = handler(arguments)
    except Exception as exc:  # business-logic bug: surfaced, never faked as success
        run.exception = exc
        return _error(run, type(exc).__name__, "The tool failed while running.")
    if fault_lab.is_fault_result(run.result):
        run.fault_injected = True
    return run
