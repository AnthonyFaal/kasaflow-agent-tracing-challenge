"""Assertions against what the REAL Sentry SDK 3.x would send (via an in-memory transport)."""

import json

import pytest

from kasaflow.agent import run_agent

from .fakes import FakeGroq, attr, find, response, usage

ADENTA = ("c1", "quote_delivery_fee", {"location": "Adenta"})


def traced(script, flush, message="How much to Madina?", **kw):
    result = run_agent(message, client=FakeGroq(script), **kw)
    return result, flush()


def by_id(spans):
    return {s["span_id"]: s for s in spans}


def test_hierarchy_matches_the_documented_agent_tracing_structure(sentry_recorder):
    script = [response(calls=[("call_1", "quote_delivery_fee", {"location": "Madina"})]),
              response(calls=[("call_2", "get_dispatch_hours", {})]), response("Done.")]
    _, spans = traced(script, sentry_recorder)
    index = by_id(spans)
    agent = find(spans, "gen_ai.invoke_agent")
    assert len(agent) == 1 and agent[0]["name"] == "invoke_agent KasaFlow Dispatch Agent"
    chats, tools_ = find(spans, "gen_ai.chat"), find(spans, "gen_ai.execute_tool")
    assert len(chats) == 3 and len(tools_) == 2  # one span per real model request / tool execution
    for child in chats + tools_:
        assert index[child["parent_span_id"]]["span_id"] == agent[0]["span_id"]
    assert [s["name"] for s in sorted(chats + tools_, key=lambda s: s["start_timestamp"])] == [
        "chat openai/gpt-oss-20b", "execute_tool quote_delivery_fee", "chat openai/gpt-oss-20b",
        "execute_tool get_dispatch_hours", "chat openai/gpt-oss-20b"]


def test_model_span_ends_before_the_tool_it_requested_starts(sentry_recorder):
    _, spans = traced([response(calls=[("c1", "get_dispatch_hours", {})]), response("ok")], sentry_recorder)
    first_chat = min(find(spans, "gen_ai.chat"), key=lambda s: s["start_timestamp"])
    tool = find(spans, "gen_ai.execute_tool")[0]
    assert first_chat["end_timestamp"] <= tool["start_timestamp"]


def test_agent_span_is_a_child_of_the_http_request_span(sentry_recorder, monkeypatch):
    from fastapi.testclient import TestClient
    from kasaflow import agent as agent_module, main
    monkeypatch.setattr(agent_module, "_make_client", lambda s: FakeGroq([response("hi")]))
    TestClient(main.app).post("/api/chat", json={"message": "hello there"})
    spans = sentry_recorder()
    http = [s for s in spans if attr(s, "sentry.op") == "http.server"][0]
    agent_span = find(spans, "gen_ai.invoke_agent")[0]
    assert agent_span["parent_span_id"] == http["span_id"] and http["is_segment"] is True


def test_chat_span_records_model_provider_tokens_and_response_metadata(sentry_recorder):
    _, spans = traced([response("hi", usage_obj=usage(120, 30, reasoning=10), model="openai/gpt-oss-20b-0810", rid="chatcmpl-9")], sentry_recorder)
    chat = find(spans, "gen_ai.chat")[0]
    assert attr(chat, "gen_ai.operation.name") == "chat" and attr(chat, "gen_ai.provider.name") == "groq"
    assert attr(chat, "gen_ai.request.model") == "openai/gpt-oss-20b"
    assert attr(chat, "gen_ai.response.model") == "openai/gpt-oss-20b-0810" and attr(chat, "gen_ai.response.id") == "chatcmpl-9"
    assert json.loads(attr(chat, "gen_ai.response.finish_reasons")) == ["stop"]
    assert attr(chat, "gen_ai.usage.input_tokens") == 120 and attr(chat, "gen_ai.usage.output_tokens") == 30
    assert attr(chat, "gen_ai.usage.total_tokens") == 150 and attr(chat, "gen_ai.usage.reasoning.output_tokens") == 10
    assert attr(chat, "gen_ai.agent.name") == "KasaFlow Dispatch Agent" and attr(chat, "kasaflow.model_latency_ms") is not None


def test_request_model_follows_configuration_not_a_hardcoded_name(sentry_recorder, settings_factory):
    s = settings_factory(GROQ_MODEL="openai/gpt-oss-120b", GROQ_INPUT_USD_PER_MILLION="0.15", GROQ_OUTPUT_USD_PER_MILLION="0.6")
    _, spans = traced([response("hi")], sentry_recorder, settings=s)
    assert find(spans, "gen_ai.chat")[0]["name"] == "chat openai/gpt-oss-120b"
    assert attr(find(spans, "gen_ai.chat")[0], "gen_ai.request.model") == "openai/gpt-oss-120b"


def test_cost_attributes_are_numeric_consistent_and_do_not_double_count_reasoning(sentry_recorder):
    _, spans = traced([response("hi", usage_obj=usage(1000, 500, reasoning=200, cached=100))], sentry_recorder)
    chat = find(spans, "gen_ai.chat")[0]
    total, inp, out = (attr(chat, f"gen_ai.cost.{k}") for k in ("total_tokens", "input_tokens", "output_tokens"))
    assert all(isinstance(v, float) for v in (total, inp, out))
    assert total == pytest.approx(inp + out, abs=1e-12)
    assert out == pytest.approx(500 * 0.30 / 1e6)  # reasoning tokens are inside output_tokens, not added again
    assert attr(chat, "gen_ai.cost.reasoning.output_tokens") == pytest.approx(200 * 0.30 / 1e6)
    assert attr(chat, "gen_ai.cost.cache_read.input_tokens") == pytest.approx(100 * 0.0375 / 1e6)


def test_no_cost_attributes_when_pricing_is_unavailable(sentry_recorder, settings_factory):
    s = settings_factory(GROQ_MODEL="other/model")
    _, spans = traced([response("hi")], sentry_recorder, settings=s)
    assert attr(find(spans, "gen_ai.chat")[0], "gen_ai.cost.total_tokens") is None


def test_no_usage_attributes_when_provider_reports_none(sentry_recorder):
    _, spans = traced([response("hi", usage_obj=None)], sentry_recorder)
    chat = find(spans, "gen_ai.chat")[0]
    assert attr(chat, "gen_ai.usage.input_tokens") is None and attr(chat, "kasaflow.usage_reported") is False


def test_tool_span_has_name_arguments_result_and_the_original_call_id(sentry_recorder):
    _, spans = traced([response(calls=[("call_abc", "quote_delivery_fee", {"location": "Madina"})]), response("ok")], sentry_recorder)
    tool = find(spans, "gen_ai.execute_tool")[0]
    assert tool["name"] == "execute_tool quote_delivery_fee" and attr(tool, "gen_ai.tool.name") == "quote_delivery_fee"
    assert json.loads(attr(tool, "gen_ai.tool.call.arguments")) == {"location": "Madina"}
    assert json.loads(attr(tool, "gen_ai.tool.call.result"))["fee_ghs"] == 35
    assert attr(tool, "kasaflow.tool_call_id") == "call_abc" and tool["status"] == "ok"


def test_tool_call_and_response_share_the_same_id_in_sentry_messages(sentry_recorder):
    _, spans = traced([response(calls=[("call_abc", "quote_delivery_fee", {"location": "Madina"})]), response("ok")], sentry_recorder)
    first, second = sorted(find(spans, "gen_ai.chat"), key=lambda s: s["start_timestamp"])
    out_calls = [p for m in json.loads(attr(first, "gen_ai.output.messages")) for p in m["parts"] if p["type"] == "tool_call"]
    in_resp = [p for m in json.loads(attr(second, "gen_ai.input.messages")) for p in m["parts"] if p["type"] == "tool_call_response"]
    assert out_calls[0]["id"] == in_resp[0]["id"] == "call_abc" and out_calls[0]["name"] == "quote_delivery_fee"


def test_messages_use_the_role_parts_format_and_system_prompt_is_separate(sentry_recorder):
    _, spans = traced([response("hi")], sentry_recorder, conversation_history=[{"role": "user", "content": "earlier"}])
    chat = find(spans, "gen_ai.chat")[0]
    messages = json.loads(attr(chat, "gen_ai.input.messages"))
    assert all("parts" in m and m["role"] in {"user", "assistant", "tool"} for m in messages)
    assert "KasaFlow" in attr(chat, "gen_ai.system_instructions") and "KasaFlow" not in json.dumps(messages)
    assert json.loads(attr(chat, "gen_ai.tool.definitions"))[0]["name"] == "quote_delivery_fee"


def test_fault_injected_tool_span_is_marked_error_and_clearly_simulated(sentry_recorder):
    _, spans = traced([response(calls=[ADENTA]), response("GHS 25")], sentry_recorder, fault_injection=True)
    tool = find(spans, "gen_ai.execute_tool")[0]
    assert tool["status"] == "error" and attr(tool, "error.type") == "UnsafeLocationFallback"
    assert attr(tool, "kasaflow.fault_injected") is True and "SIMULATED" in attr(tool, "sentry.status.message")
    assert json.loads(attr(tool, "gen_ai.tool.call.arguments")) == {"location": "Adenta"}
    result = json.loads(attr(tool, "gen_ai.tool.call.result"))
    assert result["zone"] == "accra" and result["fee_ghs"] == 25 and result["simulated"] is True


def test_corrected_tool_span_shows_needs_confirmation_and_is_not_an_error(sentry_recorder):
    _, spans = traced([response(calls=[ADENTA]), response("Dispatch must confirm.")], sentry_recorder)
    tool = find(spans, "gen_ai.execute_tool")[0]
    assert tool["status"] == "ok" and attr(tool, "kasaflow.fault_injected") is None
    result = json.loads(attr(tool, "gen_ai.tool.call.result"))
    assert result["status"] == "needs_confirmation" and result["fee_ghs"] is None


@pytest.mark.parametrize("call,expected", [(("c1", "quote_delivery_fee", "{bad"), "InvalidToolArguments"), (("c1", "book_rider", {}), "UnknownTool")])
def test_failed_tool_calls_are_error_spans_with_an_error_type(sentry_recorder, call, expected):
    _, spans = traced([response(calls=[call]), response("sorry")], sentry_recorder)
    tool = find(spans, "gen_ai.execute_tool")[0]
    assert tool["status"] == "error" and attr(tool, "error.type") == expected


def test_tool_exception_is_an_error_span_with_the_exception_class(sentry_recorder, monkeypatch):
    from kasaflow import domain
    monkeypatch.setattr(domain, "quote_delivery_fee", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    _, spans = traced([response(calls=[("c1", "quote_delivery_fee", {"location": "Madina"})]), response("sorry")], sentry_recorder)
    tool = find(spans, "gen_ai.execute_tool")[0]
    assert tool["status"] == "error" and attr(tool, "error.type") == "ValueError"


def test_provider_failure_marks_the_model_and_agent_spans_as_errors(sentry_recorder):
    from .test_agent import APITimeoutError
    from kasaflow.agent import AgentError
    with pytest.raises(AgentError):
        run_agent("hi", client=FakeGroq([APITimeoutError("slow")]))
    spans = sentry_recorder()
    assert find(spans, "gen_ai.chat")[0]["status"] == "error" and find(spans, "gen_ai.invoke_agent")[0]["status"] == "error"
    assert attr(find(spans, "gen_ai.chat")[0], "error.type") == "APITimeoutError"


def test_conversation_id_is_set_on_every_ai_span_and_is_stable_across_turns(sentry_recorder):
    run_agent("turn one", client=FakeGroq([response("a")]), conversation_id="session-abcdef123")
    run_agent("turn two", client=FakeGroq([response(calls=[("c1", "get_dispatch_hours", {})]), response("b")]), conversation_id="session-abcdef123")
    spans = sentry_recorder()
    ai = [s for s in spans if (attr(s, "sentry.op") or "").startswith("gen_ai.")]
    assert len(ai) == 6 and {attr(s, "gen_ai.conversation.id") for s in ai} == {"session-abcdef123"}


def test_conversation_id_does_not_leak_into_the_next_request(sentry_recorder):
    run_agent("one", client=FakeGroq([response("a")]), conversation_id="session-abcdef123")
    import sentry_sdk
    assert sentry_sdk.get_current_scope().get_conversation_id() is None


def test_sensitive_data_is_redacted_before_it_reaches_span_attributes(sentry_recorder):
    message = "Call me on 0241234567 or kofi@example.com, key gsk_abcdefghijklmnop1234, House No. 12B"
    adenta_with_phone = ("c1", "create_delivery_draft", {"pickup": "Osu", "destination": "Madina", "parcel_description": "gift for 0241234567"})
    _, spans = traced([response(calls=[adenta_with_phone]), response("Drafted.")], sentry_recorder, message=message)
    blob = json.dumps([s["attributes"] for s in spans])
    for secret in ("0241234567", "kofi@example.com", "gsk_abcdefghijklmnop1234", "12B"):
        assert secret not in blob
    assert "[REDACTED_PHONE]" in blob and "[REDACTED_EMAIL]" in blob


def test_content_capture_can_be_disabled_and_metadata_is_still_recorded(sentry_recorder, settings_factory):
    s = settings_factory(KASAFLOW_CAPTURE_CONTENT="false")
    _, spans = traced([response(calls=[("c1", "quote_delivery_fee", {"location": "Madina"})]), response("GHS 35")], sentry_recorder, settings=s)
    for span in spans:
        for key in ("gen_ai.input.messages", "gen_ai.output.messages", "gen_ai.tool.call.arguments", "gen_ai.tool.call.result"):
            assert attr(span, key) is None
    assert attr(find(spans, "gen_ai.chat")[0], "gen_ai.usage.input_tokens") == 100
    assert attr(find(spans, "gen_ai.execute_tool")[0], "gen_ai.tool.name") == "quote_delivery_fee"


def test_hidden_reasoning_is_never_recorded(sentry_recorder):
    resp = response("The answer")
    resp.choices[0].message.reasoning = "SECRET CHAIN OF THOUGHT"
    _, spans = traced([resp], sentry_recorder)
    assert "SECRET CHAIN OF THOUGHT" not in json.dumps([s["attributes"] for s in spans])


def test_agent_span_carries_run_totals_in_a_custom_namespace_to_avoid_double_counting(sentry_recorder):
    _, spans = traced([response(calls=[("c1", "get_dispatch_hours", {})], usage_obj=usage(100, 20)), response("ok", usage_obj=usage(120, 30))], sentry_recorder)
    agent_span = find(spans, "gen_ai.invoke_agent")[0]
    assert attr(agent_span, "gen_ai.usage.input_tokens") is None
    assert attr(agent_span, "kasaflow.run.input_tokens") == 220 and attr(agent_span, "kasaflow.run.output_tokens") == 50
    assert attr(agent_span, "kasaflow.run.tool_calls") == 1 and attr(agent_span, "kasaflow.run.model_calls") == 2
