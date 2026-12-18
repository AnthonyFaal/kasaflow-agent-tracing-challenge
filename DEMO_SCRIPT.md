# Demo video script (target 85–90 seconds)

**Goal:** show the product *and* Sentry's value: a trace is what lets you see why an agent gave a wrong answer.

**Before recording:** run locally with `APP_ENV=development`, `ENABLE_FAULT_DEMO=true`, a real Groq key and Sentry DSN. Open the app in one window and Sentry (Explore → Traces, filtered `span.op:gen_ai.invoke_agent`) in another. Use synthetic prompts only. Hide `.env`, API keys, your DSN, account emails and the browser's saved-password UI. Scene 7 should use the post-fix partial report from 2026-12-18; disclose that 14 prompts passed and 10 were blocked by provider-busy errors. A later slower retry was blocked on all 24 prompts. Do not describe either as a clean 24/24 run. Narration is about 215 words.

| Time | On screen | Voice-over |
|---|---|---|
| **0:00–0:10** Context | KasaFlow home page: the amber *demonstration prototype* banner and the demo rate card. | "KasaFlow is a dispatch-support agent for a fictional Ghanaian delivery service. The model never decides a price: fees, hours and routes come from tools, and Sentry traces every step." |
| **0:10–0:25** Normal run | Click the example **"How much to deliver to Madina?"**. Show the answer (GHS 35), expand **Tool activity**, point at the metrics panel (latency *measured*, tokens *provider-reported*, cost *estimate*). | "A customer asks about Madina. The agent calls `quote_delivery_fee`, the tool returns GHS 35, and the model words the answer. This panel shows latency, tokens and an estimated cost for the run." |
| **0:25–0:40** The trace | Switch to Sentry, open that trace. Show the waterfall: **invoke_agent → chat → execute_tool → chat**. Click the first `chat` span (model, tokens), then the tool span (arguments and result). | "Here's the same run in Sentry. One agent span, two model spans, and the tool call between them, with real token counts and the exact tool input and output." |
| **0:40–0:55** Reproduce the bug | Back in the app, **Debugging lab → ▶ Run before → after comparison**. Pause on the **Before** card (orange *SIMULATED BUG · NOT A REAL PRICE*): input Adenta, zone `accra`, GHS 25. | "Now a simulated bug: an old resolver silently prices an unknown district as Accra. The tool returns GHS 25, and the agent repeats that zone rate while still asking for trip details. This is a reproduction, not a real incident." |
| **0:55–1:10** Diagnose in Sentry | Open the failed run's trace, click the `execute_tool quote_delivery_fee` span: status **error**, `error.type UnsafeLocationFallback`, arguments `{"location":"Adenta"}`, result `zone: accra, fee_ghs: 25`. Then show the second `chat` span's input containing that tool result. | "The final answer looks fine, but the trace doesn't lie. Input: Adenta. Output: Accra, 25. The model just repeated what the tool said. This is a tool bug, not a hallucination." |
| **1:10–1:20** The fix | Back to the app: the **After** card: `needs_confirmation`, *No fee quoted*. In Sentry, open the corrected tool span (status ok). | "After the fix the same input returns needs-confirmation and no fee. The agent now tells the customer dispatch must confirm." |
| **1:20–1:30** Close | Quick cut: type **"How long will it take to deliver food from Oyarifa to Madina and Madina to Pokuase?"**; show the route card (two legs, separate-vs-multi-stop clarification, "ETA: not available"). Then the evaluation summary: **14/24 passed; p50 4,617.6 ms / p95 19,857.8 ms; 53,837 tokens; estimated $0.007916.** | "It also splits multi-leg routes, asks how the legs should be treated, and refuses to invent delivery times. In the latest post-fix evaluation, 14 of 24 prompts completed and passed; ten were blocked by provider-busy errors. Median latency was 4.6 seconds over the completed runs, with 53,837 tokens and about 0.8 cents estimated. Trace your agents, and trust the tool outputs, not just the final answer." |

## Evaluation figures

The figures above are from `evaluation/results/20261218T173808Z-openai-gpt-oss-20b.md`. The totals describe 14 completed agent runs; ten prompts failed with provider-busy errors. A later retry at `evaluation/results/20261218T174231Z-openai-gpt-oss-20b.md` was blocked on all 24 prompts. Do not present 14/24 as a clean pass or apply its latency and token totals to all 24 prompts.

## Timing and cuts

If you run long, drop scene 7's route demo (keep the evaluation line) or shorten scene 2. Keep scenes 4–6 (bug → trace → fix): that is the heart of the entry.

## Checklist before upload

- [ ] Prompts typed are exactly the ones above; all synthetic.
- [ ] No API key, DSN, `.env` or personal email visible at any point.
- [ ] Sentry shows the real trace for both the faulty and the corrected run.
- [ ] Spoken numbers match the evaluation report.
- [ ] Video length 60–90 seconds.

**Suggested title:** "KasaFlow: tracing and fixing a Ghanaian dispatch agent with Sentry"
