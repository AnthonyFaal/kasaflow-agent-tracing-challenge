from kasaflow.sentry_format import to_sentry_messages


def test_system_prompt_is_separated_from_conversation_messages():
    messages = [
        {"role": "system", "content": "Do not invent facts."},
        {"role": "user", "content": "What is the fee?"},
        {"role": "assistant", "content": "It is GH₵25."},
    ]
    assert to_sentry_messages(messages) == [
        {"role": "user", "parts": [{"type": "text", "content": "What is the fee?"}]},
        {"role": "assistant", "parts": [{"type": "text", "content": "It is GH₵25."}]},
    ]


def test_tool_call_and_result_are_linked_by_call_id():
    messages = [
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "call_123", "function": {"name": "quote_delivery_fee", "arguments": '{"location":"Madina"}'}}]},
        {"role": "tool", "tool_call_id": "call_123", "name": "quote_delivery_fee", "content": '{"fee_ghs":35}'},
    ]
    converted = to_sentry_messages(messages)
    assert converted[0]["parts"] == [{"type": "tool_call", "id": "call_123", "name": "quote_delivery_fee", "arguments": {"location": "Madina"}}]
    response = converted[1]["parts"][0]
    assert response["type"] == "tool_call_response" and response["id"] == "call_123" and response["content"] == '{"fee_ghs":35}'
    assert converted[1]["role"] == "tool"


def test_invalid_json_arguments_remain_visible_rather_than_vanishing():
    messages = [{"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "t", "arguments": "{oops"}}]}]
    assert to_sentry_messages(messages)[0]["parts"][0]["arguments"] == {"_invalid_json": "{oops"}


def test_text_and_tool_call_can_share_an_assistant_message():
    messages = [{"role": "assistant", "content": "Checking.", "tool_calls": [{"id": "c1", "function": {"name": "t", "arguments": "{}"}}]}]
    assert [p["type"] for p in to_sentry_messages(messages)[0]["parts"]] == ["text", "tool_call"]


def test_no_reasoning_parts_are_ever_emitted():
    messages = [{"role": "assistant", "content": "Hi", "reasoning": "secret chain of thought"}]
    assert "reasoning" not in str(to_sentry_messages(messages))
