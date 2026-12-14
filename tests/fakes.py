"""Scripted stand-ins for the Groq client and Sentry transport. No network is ever used."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from sentry_sdk.transport import Transport


def usage(prompt: int = 100, completion: int = 20, reasoning: int = 0, cached: int = 0):
    return SimpleNamespace(
        prompt_tokens=prompt,
        completion_tokens=completion,
        completion_tokens_details=SimpleNamespace(reasoning_tokens=reasoning) if reasoning else None,
        prompt_tokens_details=SimpleNamespace(cached_tokens=cached) if cached else None,
    )


def response(text: str | None = None, calls: list[tuple[str, str, Any]] | None = None, *, usage_obj: Any = "default",
             finish: str = "stop", model: str = "openai/gpt-oss-20b", rid: str = "chatcmpl-test"):
    tool_calls = [
        SimpleNamespace(id=cid, function=SimpleNamespace(name=name, arguments=args if isinstance(args, str) else json.dumps(args)))
        for cid, name, args in (calls or [])
    ]
    message = SimpleNamespace(content=text, tool_calls=tool_calls)
    return SimpleNamespace(
        id=rid, model=model,
        choices=[SimpleNamespace(message=message, finish_reason="tool_calls" if calls else finish)],
        usage=usage() if usage_obj == "default" else usage_obj,
    )


class FakeGroq:
    """Returns scripted responses in order; an Exception instance in the script is raised."""

    def __init__(self, script: list[Any]):
        self.script = list(script)
        self.requests: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any):
        self.requests.append(kwargs)
        if not self.script:
            raise AssertionError("FakeGroq script exhausted: the agent made more model calls than expected")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class RecordingTransport(Transport):
    """Captures span envelope items so tests can assert on what Sentry would receive."""

    def __init__(self, options=None):
        super().__init__(options)
        self.spans: list[dict[str, Any]] = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            if item.type == "span":
                self.spans.extend(item.payload.json["items"])

    def flush(self, timeout, callback=None):
        pass

    def kill(self):
        pass


def attr(span: dict[str, Any], key: str, default: Any = None) -> Any:
    entry = span["attributes"].get(key)
    return entry["value"] if entry else default


def find(spans: list[dict[str, Any]], op: str) -> list[dict[str, Any]]:
    return [s for s in spans if attr(s, "sentry.op") == op]
