---
title: "I used Sentry traces to debug a Ghanaian dispatch agent"
published: false
tags: devchallenge, sentrychallenge, ai, python
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

> **Before you publish:** every `[EVIDENCE REQUIRED: …]` marker below is a number, link, screenshot or observation that only you can supply from your own runs. Replace each one, or delete the sentence it supports, and delete this note. Nothing in this draft has been measured on a live model or seen in a live Sentry project yet.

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

[EVIDENCE REQUIRED: public HTTPS demo URL, and/or the demo video link or embed]

Judges can test it two ways, and neither needs a login:

1. **Hosted demo** (if the URL above is set): open it and click an example prompt such as *"How long will it take to deliver food from Oyarifa to Madina and Madina to Pokuase?"*. For safety the simulated-bug lab is disabled on a public deployment; the video shows it.
2. **Locally**: clone, `pip install -r requirements-dev.txt`, run `python -m pytest` (no keys needed), then add a free Groq key and a Sentry DSN to `.env` and run `uvicorn kasaflow.main:app`. Step-by-step prompts and expected results are in `submission/TESTING_GUIDE.md`.

## Code

[EVIDENCE REQUIRED: public repository URL, if you choose to publish one. The challenge does not require a public repo.]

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
- **Tokens and cost.** Cost is an *estimate* I attach with Sentry's custom-cost attributes, using rates I checked against Groq's official model page ($0.075 per million input tokens, $0.30 per million output tokens). I don't borrow another provider's price, and if rates aren't configured for a model, no cost is sent. Reasoning tokens are part of output tokens and are not counted twice.
- **Privacy.** Sentry's `data_collection` setting does not filter attributes you set manually, so every prompt, reply and tool payload passes through my own redaction first (phone numbers, emails, keys, bearer tokens, Ghana Card numbers, house numbers, coordinates). Content capture can be switched off entirely, which is the default in production. Hidden model reasoning is never recorded. All demo prompts are synthetic.

[EVIDENCE REQUIRED: Screenshot 02, the trace waterfall showing the HTTP request, agent, model and tool spans. File: `submission/evidence/02-trace-waterfall.png`. Caption suggestion: "One KasaFlow run in Sentry: the agent span contains two model spans with the tool span between them."]

[EVIDENCE REQUIRED: Screenshot 03, a model span's details showing the real model name and token counts. File: `submission/evidence/03-model-span-tokens.png`.]

## What the Traces Showed

### 1. How the agent performs

By design, a fee question is two model requests with one tool call between them: the first request asks for `quote_delivery_fee`, the second turns the tool's result into a sentence. I wrote a 24-prompt synthetic evaluation (fees, unknown and ambiguous areas, hours, English and Twi, multi-turn follow-ups, multi-leg routes, prompt-injection attempts) and ran it against the live model. [EVIDENCE REQUIRED: confirm you ran `python -m scripts.evaluate --run`; keep the results files.]

| Measure | Result |
|---|---|
| Prompts passed | [EVIDENCE REQUIRED: from `evaluation/results/*.md`] |
| End-to-end latency p50 / p95 | [EVIDENCE REQUIRED] ms / [EVIDENCE REQUIRED] ms |
| Model-call latency p50 / p95 | [EVIDENCE REQUIRED] |
| Input / output tokens (total) | [EVIDENCE REQUIRED] / [EVIDENCE REQUIRED] |
| Estimated cost (total, from configured rates) | [EVIDENCE REQUIRED] |

Latency is measured, tokens are provider-reported, and cost is an estimate, not an invoice. [EVIDENCE REQUIRED: one sentence on what dominated latency and tokens in the Models and Tools dashboards, for example which span was slowest. Write it only after looking.]

### 2. What went wrong

To make the debugging story reproducible without claiming a real customer incident, I added an **isolated, deliberately simulated** defect: a legacy resolver that silently prices any unrecognised district as Accra. It lives in its own module, is off by default, can't be enabled in production, and is labelled *SIMULATED BUG · NOT A REAL PRICE* in the UI.

I then asked for a delivery fee from Adenta, a district that is not on the rate card. [EVIDENCE REQUIRED: what the agent actually answered in your run; with the simulated defect on, the tool returns GHS 25.]

The final message alone cannot tell you why. The trace can. The `execute_tool quote_delivery_fee` span should show:

```text
input   {"location": "Adenta"}
output  {"status": "quoted", "zone": "accra", "fee_ghs": 25,
         "resolution": "unsafe_legacy_default", "simulated": true}
```

So was it the model inventing GHS 25? The trace is how to tell. The second model span's input contains the tool result carrying `fee_ghs: 25`, so the model is repeating what the tool told it. The input said Adenta; the tool's own output classified it as Accra. That mismatch inside a successful-looking tool call is the bug: a tool-resolution defect, not a model hallucination. [EVIDENCE REQUIRED: confirm in your captured trace that the second `chat` span's input contains the `tool_call_response` with `fee_ghs: 25` and that the final answer matches it. Adjust this paragraph to what you actually see.]

[EVIDENCE REQUIRED: Screenshot 04, the fault-injected tool span with its input, output and `error` status. File: `submission/evidence/04-fault-tool-span.png`.]

Reading the code for this project also turned up problems that no trace showed me. I found them by review and fixed them with regression tests:

- Invalid JSON in a tool call's arguments was silently replaced with `{}`, so a malformed call ran as a call with an empty location and returned a plausible-looking result. Failures should be visible, not smoothed over.
- Missing token usage was treated as zero, which makes a failed measurement look like a free run.
- My configured prices ($0.17 / $0.36 per million) did not match Groq's published $0.075 / $0.30, so the cost attributes would have been wrong.

### 3. How I fixed it

The simulated defect is the old behaviour; the fix is the current production resolver. It matches only explicit, documented names. Anything else returns `needs_confirmation` with `fee_ghs: null` and a list of the published areas, and the system prompt tells the model that this result means *no fee*. I also moved the legacy behaviour out of the production module entirely, so `domain.py` can't be flipped into it by a flag.

| | Before (simulated) | After (production) |
|---|---|---|
| Input | `Adenta` | `Adenta` |
| Tool output | `zone: accra`, `fee_ghs: 25` | `status: needs_confirmation`, `fee_ghs: null` |
| Span status | `error` (`UnsafeLocationFallback`) | `ok` |
| Intended agent answer | quotes GHS 25 | says dispatch must confirm, gives no price |

[EVIDENCE REQUIRED: Screenshot 05, the corrected tool span returning `needs_confirmation`, and confirm the agent's real answer matches the last row. File: `submission/evidence/05-corrected-tool-span.png`.]

The same thinking produced the route tool. A message like *"How long will it take to deliver food from Oyarifa to Madina and Madina to Pokuase?"* needed more than a generic reply. The agent now splits it into two legs, notes that Oyarifa and Pokuase aren't on the rate card, asks whether the legs are separate deliveries or one multi-stop trip, and says no ETA is available instead of inventing minutes. [EVIDENCE REQUIRED: confirm the live agent behaves this way for that prompt.]

## Traces and Screenshots

[EVIDENCE REQUIRED: replace each line with the real image and keep the caption.]

1. `01-kasaflow-chat.png`: KasaFlow answering a Madina fee question, with tool activity and the metrics panel.
2. `02-trace-waterfall.png`: the request → agent → model/tool waterfall. It shows the hierarchy and where time went.
3. `03-model-span-tokens.png`: a model span with the requested and responding model and provider-reported token counts.
4. `04-fault-tool-span.png`: the simulated-bug tool span: input `Adenta`, output `accra` / 25, error status.
5. `05-corrected-tool-span.png`: the same input after the fix: `needs_confirmation`, no fee.
6. `06-conversations.png`: a multi-turn session in the Conversations view.
7. `07-ai-agents-dashboard.png`: the AI Agents Overview, Models or Tools dashboard, if populated.
8. `08-evaluation-metrics.png`: the evaluation summary produced by `python -m scripts.evaluate --run`.

## Bonus

**Conversations.** [EVIDENCE REQUIRED: what the Conversations view showed for a multi-turn session, for example a follow-up like "What about Accra instead?", and whether the tool call and its result were paired. Describe only what you saw.]

**Broken tool calls.** Sentry's Tools view counts tool spans with an `error` status. I deliberately mark three kinds as errors: invalid arguments, unknown tools and repeated identical calls. The first two go back to the model as explicit `{"status": "error"}` results rather than fabricated successes. [EVIDENCE REQUIRED: only if you saw a real broken tool call in a live trace, describe it here; otherwise delete this paragraph's last claim and keep the regression-test claim above.]

**Wasted tokens.** Each model request re-sends the full system prompt and tool definitions, and a tool-using run makes two requests, so much of the input is the same static text paid for twice. [EVIDENCE REQUIRED: compare the input-token counts of the first and second `chat` spans in one run and state the measured figures before claiming anything about waste.]

**What changed because of this.** The "right-looking result, wrong meaning" failure pushed me to put business rules in tools the model cannot argue with, to mark suspicious tool results as span errors, and to refuse to turn a failed or missing measurement into a zero. Those habits, more than any single span, are what I'd carry into the next agent.
