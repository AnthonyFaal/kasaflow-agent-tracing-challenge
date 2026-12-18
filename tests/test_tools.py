import json

import pytest

from kasaflow import domain, tools


def test_every_tool_has_a_schema_and_description():
    names = {t["function"]["name"] for t in tools.TOOLS}
    assert names == {"quote_delivery_fee", "get_dispatch_hours", "assess_delivery_route", "create_delivery_draft"}
    assert set(tools.TOOL_SCHEMAS) == set(tools.TOOL_DESCRIPTIONS) == names


def test_valid_call_succeeds():
    run = tools.run_tool("quote_delivery_fee", '{"location": "Madina"}')
    assert run.ok and run.result["fee_ghs"] == 35


def test_empty_arguments_are_accepted_for_tools_without_required_fields():
    assert tools.run_tool("get_dispatch_hours", "").ok


@pytest.mark.parametrize("raw", ["{not json", "[1,2]", '"text"', "null"])
def test_invalid_json_or_non_object_arguments_are_rejected(raw):
    run = tools.run_tool("quote_delivery_fee", raw)
    assert run.error_type == "InvalidToolArguments" and run.result["status"] == "error"


def test_unknown_tool_is_reported_with_available_tools():
    run = tools.run_tool("book_rider", "{}")
    assert run.error_type == "UnknownTool" and "quote_delivery_fee" in run.result["available_tools"]


@pytest.mark.parametrize("raw,fragment", [
    ("{}", "location is required"),
    ('{"location": 5}', "must be of type string"),
    ('{"location": ""}', "must not be empty"),
    ('{"location": "Madina", "discount": 100}', "not an accepted argument"),
    ('{"location": "' + "x" * 300 + '"}', "too long"),
])
def test_argument_validation_failures_are_specific(raw, fragment):
    run = tools.run_tool("quote_delivery_fee", raw)
    assert run.error_type == "InvalidToolArguments"
    assert any(fragment in problem for problem in run.result["problems"])


def test_enum_and_array_validation():
    assert tools.run_tool("get_dispatch_hours", '{"day": "funday"}').error_type == "InvalidToolArguments"
    assert tools.run_tool("assess_delivery_route", '{"legs": [{"origin": "A"}]}').error_type == "InvalidToolArguments"
    assert tools.run_tool("assess_delivery_route", '{"legs": []}').error_type == "InvalidToolArguments"


def test_route_interpretation_comes_from_explicit_user_text_not_model_arguments():
    legs = [{"origin": "Oyarifa", "destination": "Madina"}, {"origin": "Madina", "destination": "Pokuase"}]
    raw = {"legs": legs, "interpretation": "multi_stop"}

    ambiguous = tools.run_tool(
        "assess_delivery_route",
        raw,
        route_context="How long will it take from Oyarifa to Madina and Madina to Pokuase?",
    )
    explicit = tools.run_tool(
        "assess_delivery_route",
        raw,
        route_context="I want one multi-stop trip from Oyarifa to Madina and then Pokuase.",
    )

    assert ambiguous.result["status"] == "needs_clarification"
    assert "separate deliveries" in ambiguous.result["clarification_question"]
    assert explicit.result["status"] == "assessed"
    assert explicit.result["interpretation"] == "multi_stop"


def test_oversized_arguments_are_rejected():
    assert tools.run_tool("create_delivery_draft", json.dumps({"pickup": "a", "destination": "b", "parcel_description": "x" * 9000})).error_type == "InvalidToolArguments"


def test_tool_exception_is_an_explicit_error_not_a_fake_success(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("database exploded at /srv/secret/path")

    monkeypatch.setattr(domain, "quote_delivery_fee", boom)
    run = tools.run_tool("quote_delivery_fee", '{"location": "Madina"}')
    assert run.error_type == "RuntimeError" and run.result["status"] == "error"
    assert isinstance(run.exception, RuntimeError)
    assert "secret" not in json.dumps(run.result)  # internals are not passed back to the model


def test_tool_definitions_for_trace_are_json_serialisable():
    json.dumps(tools.tool_definitions_for_trace())
