from __future__ import annotations

import json
from typing import Any


def _parse_arguments(raw: Any) -> Any:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        # Keep the malformed payload visible instead of silently replacing it with {}.
        return {"_invalid_json": str(raw)[:500]}


def to_sentry_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert provider messages into Sentry's ``{role, parts}`` conversation format.

    System messages belong in ``gen_ai.system_instructions`` and are skipped here.
    Tool calls and their responses share the provider's original call ID so the
    Conversations view can pair them. Hidden model reasoning is never included.
    """
    converted: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        if role == "system":
            continue

        parts: list[dict[str, Any]] = []
        content = message.get("content")
        if isinstance(content, str) and content and role != "tool":
            parts.append({"type": "text", "content": content})

        if role == "assistant":
            for call in message.get("tool_calls") or []:
                function = call.get("function") or {}
                parts.append({
                    "type": "tool_call",
                    "id": call.get("id", ""),
                    "name": function.get("name", "unknown_tool"),
                    "arguments": _parse_arguments(function.get("arguments")),
                })
        elif role == "tool":
            parts = [{
                "type": "tool_call_response",
                "id": message.get("tool_call_id", ""),
                "name": message.get("name", "unknown_tool"),
                "content": content or "",
            }]

        if parts:
            converted.append({"role": role, "parts": parts})
    return converted
