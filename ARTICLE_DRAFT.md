---
title: "I used Sentry traces to debug a Ghanaian dispatch agent"
published: true
canonical_url: https://dev.to/faal/i-used-sentry-traces-to-debug-a-ghanaian-dispatch-agent-34om
tags: devchallenge, sentrychallenge, ai, python
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

## What I Built

KasaFlow is a dispatch-support agent for a **fictional** delivery service in Ghana. A customer can ask, in English or Twi, what delivery to Madina costs, whether dispatch is open on Sunday, or how a multi-leg errand would work, and can have a sample delivery request drafted.

It runs on `openai/gpt-oss-20b` through Groq's Python SDK, in a small hand-written agent loop (no agent framework). The model decides *which* tool to call; it never decides a price. Four deterministic Python tools hold the business rules:

- `quote_delivery_fee`: looks up an explicit rate card (Accra GHS 25; Tema, Kasoa, Madina GHS 35; outside Greater Accra from GHS 60). Any district not on the card returns `needs_confirmation` and **no fee**.
- `assess_delivery_route`: turns "from Oyarifa to Madina and Madina to Pokuase" into two legs, flags places missing from the rate card, and states plainly that no ETA exists.
- `get_dispatch_hours`: Monday to Saturday, 07:00–20:00 Africa/Accra, plus "open on this day?" and "open now?".
- `create_delivery_draft`: a non-persistent demo draft.

The Ghana context shaped the design. Customers often name neighbourhoods rather than formal zones, so the dangerous failure is a plausible-looking wrong price, not a crash. That is the failure I wanted to be able to *see*.

Honest limits: the rate card is a demo for a fictional company, not any real firm's prices. KasaFlow assigns no riders, takes no payments, books nothing and saves nothing. There is no live routing or traffic provider, so it never states a delivery time. Twi output is a prototype that has not been reviewed by a professional translator.

## Demo

[Watch the KasaFlow demo video](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/kasaflow-debugging-demo.webm) (short WebM). The clip demonstrates a fee lookup and the simulated before/after debugging lab. The live Sentry trace views are shown in the screenshots below.

There is no public live app deployment. Judges can run the demo locally, and neither the tests nor app startup requires a Sentry account:

1. Clone the repository and run `pip install -r requirements-dev.txt`, then `python -m pytest` (no keys needed).
2. To use live chat and traces, add a Groq key and Sentry DSN to `.env`, then run `uvicorn kasaflow.main:app`. Step-by-step prompts and expected results are in `submission/TESTING_GUIDE.md`.

![KasaFlow fee lookup and run metrics](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/01-kasaflow-chat.png)

## Code

[Public source repository](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge).

## How I Traced My Agent with Sentry

**SDK.** `sentry-sdk` 3.x with the FastAPI integration, so each chat request gets an HTTP span and unhandled errors are captured. Because I call Groq directly there is no auto-instrumentation for the model, so I followed Sentry's manual Agent Tracing conventions. One thing bit me immediately: SDK 3.x removed `send_default_pii`, and my old `init()` call crashed the app at startup with `TypeError: Unknown option 'send_default_pii'`. The 3.x replacement is the `data_collection` option, and a regression test now pins that behaviour.

**One run, one tree.** Every request produces:

```text
POST /api/chat
└── invoke_agent KasaFlow Dispatch Agent
    ├── chat openai/gpt-oss-20b
    ├── execute_tool quote_delivery_fee
    └── chat openai/gpt-oss-20b
```

- **Agent span** (`gen_ai.invoke_agent`): wraps the whole run and carries the user's input, the final answer and the tool definitions.
- **Model spans** (`gen_ai.chat`): one per real model request, named from the configured model rather than a hard-coded string. Each records provider, requested and responding model, response ID, finish reason, and provider-reported input, output and reasoning token counts. I close the model span *before* running the requested tool, so model latency never includes tool time.
- **Tool spans** (`gen_ai.execute_tool`): one per execution, with the validated arguments and the structured result as JSON. Failures set the span to `error` with an `error.type` (`InvalidToolArguments`, `UnknownTool`, `RepeatedToolCall`, or the exception class).
- **Linked calls.** Messages use Sentry's `{role, parts}` format, and the provider's tool-call ID is kept on both the model's `tool_call` part and the later `tool_call_response`, so the two line up in the trace.
- **Conversations.** The browser keeps one session ID, and every AI span in a run carries it as `gen_ai.conversation.id`, so a multi-turn chat can be viewed as one conversation.
- **Tokens and cost.** Cost is an *estimate* I attach with Sentry's custom-cost attributes, using rates checked against Groq's official model page on 2026-12-14 ($0.17 per million input tokens, $0.09 cached input, $0.36 output). I don't borrow another provider's price, and if rates aren't configured for a model, no cost is sent. Reasoning tokens are part of output tokens and are not counted twice.
- **Privacy.** Sentry's `data_collection` setting does not filter attributes you set manually, so every prompt, reply and tool payload passes through my own redaction first (phone numbers, emails, keys, bearer tokens, Ghana Card numbers, house numbers, coordinates). Content capture can be switched off entirely, which is the default in production. Hidden model reasoning is never recorded. All demo prompts are synthetic.

The trace waterfall shows the HTTP request, agent, model and tool spans:

![Sentry trace waterfall](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/02-trace-waterfall.png)

![Model span with provider and token details](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/03-model-span-tokens.png)

## What the Traces Showed

### 1. How the agent performs

By design, a fee question is two model requests with one tool call between them: the first request asks for `quote_delivery_fee`, the second turns the tool's result into a sentence. I wrote a 24-prompt synthetic evaluation (fees, unknown and ambiguous areas, hours, English and Twi, multi-turn follow-ups, multi-leg routes, prompt-injection attempts) and ran it against the live model. With the configured `openai/gpt-oss-20b`, the best post-fix run is [saved in the repository](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T173808Z-openai-gpt-oss-20b.md): 14 prompts completed and passed, while 10 were blocked by provider-busy errors. The fee category passed 5/5 and the multi-route category passed 3/3. Two later full retries, at 17:42 and 18:00 UTC, were [blocked on all 24 prompts](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T180042Z-openai-gpt-oss-20b.md).

I also tried the active `openai/gpt-oss-120b` model as a supplemental check, without changing the app's default. An [18:14 run](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T181421Z-openai-gpt-oss-120b.md) passed 22/24 but exposed that the model could choose a multi-stop interpretation without the customer saying so. I changed the tool boundary to derive that choice from the customer's wording; the [post-fix 18:29 run](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T182926Z-openai-gpt-oss-120b.md) passed 18/24, including all three multi-route prompts, while six calls were provider-busy. A slower 18:39 retry was [provider-busy on all 24 prompts](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T183937Z-openai-gpt-oss-120b.md). No model produced a clean all-24 run.

| Measure | Result |
|---|---|
| Prompts passed | 14 / 24 in the 17:38 run (14 completed and passed; 10 provider-busy errors); the 17:42 and 18:00 retries each completed 0 / 24 |
| Supplemental `openai/gpt-oss-120b` | 18 / 24 after the route fix (18:29 UTC; all three multi-route prompts passed, six provider-busy errors); the 18:39 retry completed 0 / 24 |
| End-to-end latency p50 / p95 | 4,617.6 ms / 19,857.8 ms |
| Model-call latency p50 / p95 | 4,613.4 ms / 19,845.7 ms |
| Input / output / total tokens | 52,260 / 1,577 / 53,837 |
| Estimated cost (from configured $0.17 input / $0.36 output rates) | $0.007916 |

The latency, token and cost totals cover only the 14 completed `gpt-oss-20b` agent runs in the 17:38 report, not the provider-busy failures or later retries. The `gpt-oss-120b` reports deliberately show no cost: I did not configure or verify that model's rates, so reusing the 20b rates would be misleading. Latency is measured, tokens are provider-reported, and cost is an estimate only when model-specific rates are available. In the captured Madina trace, the two model spans took about 1.14 seconds and 893 milliseconds while the fee tool took about 1 millisecond; model calls dominated that run's latency. The app reported 3,119 input and 97 output tokens for that same run.

### 2. What went wrong

To make the debugging story reproducible without claiming a real customer incident, I added an **isolated, deliberately simulated** defect: a legacy resolver that silently prices any unrecognised district as Accra. It lives in its own module, is off by default, can't be enabled in production, and is labelled *SIMULATED BUG · NOT A REAL PRICE* in the UI.

I then asked for a delivery fee from Adenta, a district that is not on the rate card. In the captured simulated run, the tool incorrectly returned the Accra zone rate of GHS 25. The agent's final answer in that run did not repeat the number; it asked for pickup and destination details. The app's separate before-card still exposed the bad GHS 25 rate.

The final message alone cannot tell you why. The trace can. The `execute_tool quote_delivery_fee` span should show:

```text
input   {"location": "Adenta"}
output  {"status": "quoted", "zone": "accra", "fee_ghs": 25,
         "resolution": "unsafe_legacy_default", "simulated": true}
```

So was the model inventing GHS 25? The raw `gen_ai.input.messages` attribute on the second model span contains the linked `tool_call_response` with `fee_ghs: 25`. In this run the final answer instead asked for more details; the input said Adenta while the tool's own output classified it as Accra. That mismatch is a tool-resolution defect, regardless of whether the model repeats the bad fee.

![Simulated faulty tool span](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/04-fault-tool-span.png)

![Fault span error attributes](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/09-fault-span-attributes.png)

Reading the code for this project also turned up problems that no trace showed me. I found them by review and fixed them with regression tests:

- Invalid JSON in a tool call's arguments was silently replaced with `{}`, so a malformed call ran as a call with an empty location and returned a plausible-looking result. Failures should be visible, not smoothed over.
- Missing token usage was treated as zero, which makes a failed measurement look like a free run.
- The repository was checked against the official Groq page and corrected to the current $0.17 input / $0.09 cached input / $0.36 output rates, with the verified date and source retained in configuration.

### 3. How I fixed it

The simulated defect is the old behaviour; the fix is the current production resolver. It matches only explicit, documented names. Anything else returns `needs_confirmation` with `fee_ghs: null` and a list of the published areas, and the system prompt tells the model that this result means *no fee*. I also moved the legacy behaviour out of the production module entirely, so `domain.py` can't be flipped into it by a flag.

| | Before (simulated) | After (production) |
|---|---|---|
| Input | `Adenta` | `Adenta` |
| Tool output | `zone: accra`, `fee_ghs: 25` | `status: needs_confirmation`, `fee_ghs: null` |
| Span status | `error` (`UnsafeLocationFallback`) | `ok` |
| Intended agent answer | quotes GHS 25 | says dispatch must confirm, gives no price |

![Corrected tool span: unknown area requires dispatch confirmation](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/05-corrected-tool-span.png)

The same thinking produced the route tool. On 2026-12-18 I tested *"How long will it take to deliver food from Oyarifa to Madina and Madina to Pokuase?"* in the live app. It listed both legs, flagged Pokuase as outside the rate card, stated that an ETA is unavailable, and asked whether the legs were separate deliveries or one multi-stop delivery. A later 120b evaluation exposed that the model could select an interpretation without the customer's confirmation. The application now derives that value from explicit customer wording; the post-fix run passed all three multi-route prompts.

![Live multi-leg route response, clarification and unavailable ETA](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/10-multi-route-clarification.png)

## Traces and Screenshots

These genuine captures are embedded below from `submission/evidence/`:

1. `01-kasaflow-chat.png`: KasaFlow answering a Madina fee question, with tool activity and the metrics panel.
2. `02-trace-waterfall.png`: the request → agent → model/tool waterfall. It shows the hierarchy and where time went.
3. `03-model-span-tokens.png`: a model span with the requested and responding model and provider-reported token counts.
4. `04-fault-tool-span.png` and `09-fault-span-attributes.png`: simulated-bug tool output plus its Sentry error attributes.
5. `05-corrected-tool-span.png`: the same input after the fix: `needs_confirmation`, no fee.
6. `06-conversations.png`: a multi-turn session in the Conversations view.
7. `07-ai-agents-dashboard.png`: the AI Agents Overview, Models or Tools dashboard, if populated.
8. `08-evaluation-metrics.png`: the evaluation summary produced by `python -m scripts.evaluate --run`.

![Sentry multi-turn conversation](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/06-conversations.png)

![Sentry AI Agents dashboard](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/07-ai-agents-dashboard.png)

The image below is the historical 2026-12-14 21/24 report. The best configured-model run is [linked here](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T173808Z-openai-gpt-oss-20b.md). The [latest 20b attempt](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T180042Z-openai-gpt-oss-20b.md) and [latest 120b attempt](https://github.com/AnthonyFaal/kasaflow-agent-tracing-challenge/blob/main/evaluation/results/20261218T183937Z-openai-gpt-oss-120b.md) were provider-busy on all 24 prompts.

![Historical evaluation metrics (2026-12-14)](https://raw.githubusercontent.com/AnthonyFaal/kasaflow-agent-tracing-challenge/main/submission/evidence/08-evaluation-metrics.png)

## Bonus

**Conversations.** The captured Sentry conversation shows a Madina fee question followed by "What about Accra instead?", with a fee-tool call in each turn. The view reports four model calls, about 6.5K tokens, two traces and no errors.

**Broken tool calls.** The live error shown here is the deliberately simulated location defect, not an invalid-arguments, unknown-tool or repeated-call event. Those other error paths are covered by regression tests; I did not observe them in the captured live traces.

**Input-token repetition.** This project records provider-reported usage on each model span, but the available capture does not show exact input-token counts for both spans side by side. I therefore do not claim a measured amount of repeated or wasted tokens; that optimization would need a per-call comparison.

**What changed because of this.** The "right-looking result, wrong meaning" failure pushed me to put business rules in tools the model cannot argue with, to mark suspicious tool results as span errors, and to refuse to turn a failed or missing measurement into a zero. Those habits, more than any single span, are what I'd carry into the next agent.
