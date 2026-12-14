# Observability: how KasaFlow uses Sentry Agent Tracing

Targets **sentry-sdk 3.x** (`>=3.1,<4.0`) and the documented
[manual instrumentation](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/)
conventions. KasaFlow uses no Sentry AI auto-integration: it calls Groq directly, so all AI spans are created by hand in `kasaflow/agent.py`.

## SDK configuration (`kasaflow/tracing.py`)

```python
sentry_sdk.init(
    dsn=settings.sentry_dsn,
    environment=settings.app_env,                    # development / challenge / production
    traces_sample_rate=settings.traces_sample_rate,  # 1.0 outside production, 0.1 in production
    integrations=[FastApiIntegration()],             # request spans + error monitoring
    data_collection={"gen_ai": {"inputs": c, "outputs": c}},  # c = KASAFLOW_CAPTURE_CONTENT
    # release=... only if SENTRY_RELEASE is set
)
```

Why the app used to crash: `send_default_pii` was removed in SDK 3.x, so `sentry_sdk.init(send_default_pii=False)` raises `TypeError: Unknown option 'send_default_pii'`. The replacement is `data_collection`. A regression test (`test_the_old_option_really_is_rejected_by_the_installed_sdk`) pins this.

`init_observability` is idempotent, does nothing without a DSN, and **never raises**: a malformed DSN (`BadDsn`) or any other init failure is logged without the value and the app keeps running untraced.

Note: `data_collection` governs what Sentry's own integrations collect. It does **not** filter attributes set manually, so KasaFlow applies its own redaction and `KASAFLOW_CAPTURE_CONTENT` switch (see below).

## Span hierarchy

```text
POST /api/chat                               http.server        (FastAPI integration)
└── invoke_agent KasaFlow Dispatch Agent     gen_ai.invoke_agent
    ├── chat openai/gpt-oss-20b              gen_ai.chat        one per model request
    ├── execute_tool quote_delivery_fee      gen_ai.execute_tool one per tool execution
    └── chat openai/gpt-oss-20b              gen_ai.chat
```

This exact shape, including parent/child links and timestamps (a `chat` span ends before the tool it requested starts), is asserted in `tests/test_tracing_spans.py` against the real SDK with an in-memory transport. The `chat` name uses `settings.groq_model`, never a hard-coded string.

## Attributes

Set **when the span starts** (so sampling can use them): `sentry.op`, `gen_ai.operation.name`, `gen_ai.provider.name` (`groq`), `gen_ai.request.model`, `gen_ai.agent.name`, `gen_ai.tool.name`.

| Span | Attributes |
|---|---|
| `invoke_agent` | `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, `gen_ai.tool.definitions`, `gen_ai.conversation.id` (from scope); custom `kasaflow.latency_ms`, `kasaflow.run.{model_calls,tool_calls,input_tokens,output_tokens}`, `kasaflow.fault_injection_enabled`, `kasaflow.limit_reached` |
| `chat` | `gen_ai.request.{model,temperature,max_tokens,reasoning.level}`, `gen_ai.system_instructions`, `gen_ai.tool.definitions`, `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.response.{model,id,finish_reasons}`, `gen_ai.usage.{input,output,total}_tokens`, `gen_ai.usage.reasoning.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.cost.*`, `kasaflow.model_latency_ms` |
| `execute_tool` | `gen_ai.tool.{name,description}`, `gen_ai.tool.call.{arguments,result}`, `kasaflow.tool_call_id`; on failure `error.type`, `sentry.status.message`; for the lab `kasaflow.fault_injected`, `kasaflow.simulated_defect` |

Complex values are JSON **strings**. Messages use `{role, parts}` with `text`, `tool_call` and `tool_call_response` parts. System prompts are kept in `gen_ai.system_instructions`, not in the messages. **Hidden model reasoning is never recorded**: only user-visible text and tool activity are (`test_hidden_reasoning_is_never_recorded`).

Run totals live under `kasaflow.run.*` rather than `gen_ai.usage.*` on the agent span on purpose: per-request usage already sits on the `chat` spans, and repeating it on the parent would risk double-counting tokens and cost in dashboards.

### Linked tool calls

The provider's `tool_call.id` is preserved end to end. In `chat #1` output: `{"type":"tool_call","id":"call_abc","name":"quote_delivery_fee","arguments":{...}}`. In `chat #2` input the tool message is `{"role":"tool","parts":[{"type":"tool_call_response","id":"call_abc",...}]}`. If a provider omits an ID, one is generated, used consistently, and flagged with `kasaflow.generated_call_id`.

## Token usage

`gen_ai.usage.input_tokens` is the provider's `prompt_tokens` (includes cached tokens) and `output_tokens` is `completion_tokens` (includes reasoning tokens); cached and reasoning counts are subsets and are never added again. If the provider returns no usage, no usage or cost attributes are set and the UI shows "not reported" rather than zero.

## Cost

Cost is an **estimate** from configured per-token rates (`pricing.py`), attached with Sentry's [custom-cost attributes](https://docs.sentry.io/product/agents/costs/#send-custom-costs) so Sentry uses Groq's rate instead of looking up a different provider's price for the same open-weight model:

```text
gen_ai.cost.total_tokens                = input + output          (required)
gen_ai.cost.input_tokens                = (in - cached) * in_rate + cached * cached_rate
gen_ai.cost.output_tokens               = out * out_rate          (already includes reasoning)
gen_ai.cost.reasoning.output_tokens     = reasoning * out_rate    (a portion of output, not added)
gen_ai.cost.cache_read.input_tokens     = cached * cached_rate    (a portion of input, not added)
```

All values are USD floats. Default rates for `openai/gpt-oss-20b` are Groq's published $0.075 / $0.0375 (cached) / $0.30 per million tokens, read from the official model page on 2026-12-13. They are not applied to any other model. If pricing is unavailable, `gen_ai.cost.*` is omitted and Sentry may fall back to its own price tables, so treat dashboard cost for non-default models with care. Tests assert `total == input + output` and that reasoning is not double counted.

## Conversations

`sentry_sdk.ai.set_conversation_id(id)` is called at the start of each run with the browser session's ID and removed when the run ends. Every AI span in the run gets `gen_ai.conversation.id`, so multiple turns from one browser tab appear as one conversation. Lab runs use their own `kf-lab-…` conversation so they do not pollute a chat. Titles are derived by Sentry from the first user message, so content capture must be on for readable titles.

## Privacy

See [`PRIVACY_AND_SECURITY.md`](PRIVACY_AND_SECURITY.md). In short: manual attributes are redacted by `privacy.safe_json`; `KASAFLOW_CAPTURE_CONTENT=false` removes all content attributes and leaves metadata.

## The injected fault in the trace

With the lab enabled and requested, the tool span looks like this (values from the code path, asserted in tests):

```text
execute_tool quote_delivery_fee            status=error
  gen_ai.tool.call.arguments  {"location": "Adenta"}
  gen_ai.tool.call.result     {"status":"quoted","zone":"accra","fee_ghs":25,
                               "resolution":"unsafe_legacy_default","simulated":true,...}
  error.type                  UnsafeLocationFallback
  sentry.status.message       SIMULATED DEFECT: unknown district silently priced as Accra
  kasaflow.fault_injected     true
```

A `warning` message event is also captured so the simulated defect appears in Issues. The corrected run has the same arguments and `{"status":"needs_confirmation","fee_ghs":null,...}` with status `ok`.

## Troubleshooting

| Symptom | Check |
|---|---|
| No traces | `/api/health` → `sentry_configured`; DSN correct; `traces_sample_rate` not 0; call `sentry_sdk.flush()` in short scripts |
| `TypeError: Unknown option` at startup | You are passing an SDK 2.x option to 3.x. Use `data_collection` instead of `send_default_pii` |
| Spans exist but no tool/model detail | `KASAFLOW_CAPTURE_CONTENT` is false (default in production) |
| Cost is zero/odd in dashboards | Model not in Sentry's price tables and no valid `GROQ_*_USD_PER_MILLION`; see Cost |
| Conversation view empty | `gen_ai.conversation.id` is only set on AI spans; ensure the browser sends a stable `conversation_id` |
| Tracing silently off | Check the log for `Sentry initialisation failed (BadDsn)`; the app continues by design |
