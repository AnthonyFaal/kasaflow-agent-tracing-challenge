# Evidence capture guide

The challenge requires real traces and screenshots from your own Sentry project; naming Sentry is not enough. **Never use mock, edited or generated screenshots.** Save the files here with the suggested names.

**Before capturing:** use only synthetic prompts. Crop or blur anything private: DSN, API keys, account email, organisation name if you prefer, other projects in the sidebar. Check the visible URL bar and browser extensions. The eight requested captures are saved here; `09-fault-span-attributes.png` and `10-multi-route-clarification.png` are supplemental.

**Setup for the debugging shots:** `APP_ENV=development`, `ENABLE_FAULT_DEMO=true`, `SENTRY_TRACES_SAMPLE_RATE=1.0`, content capture on (default outside production), then start the app and wait ~30 seconds after each run for traces to appear.

| # | Suggested file | What to capture | Where | Purpose |
|---|---|---|---|---|
| 1 | `01-kasaflow-chat.png` | A successful chat: prompt *"How much to deliver to Madina?"*, GHS 35 answer, **Tool activity** expanded, metrics panel visible | The KasaFlow page | Shows the product, the tool-first design and the measured/estimate labels |
| 2 | `02-trace-waterfall.png` | The full waterfall for that run: `POST /api/chat` → `invoke_agent KasaFlow Dispatch Agent` → `chat openai/gpt-oss-20b` → `execute_tool quote_delivery_fee` → `chat …` | Sentry → **Explore → Traces** (filter `span.op:gen_ai.invoke_agent`), open the trace; also try the **AI Spans** view | Proves the hierarchy and where time goes |
| 3 | `03-model-span-tokens.png` | A `chat` span's details: request/response model, provider `groq`, input/output/total tokens, finish reason, cost | Click the span in the waterfall | Proves model calls and token usage are captured |
| 4 | `04-fault-tool-span.png` | The simulated-bug `execute_tool quote_delivery_fee` span output: `Adenta`, `zone: accra`, `fee_ghs: 25`, `fault_injected: true`; the span is flagged in the waterfall | Run **Debugging lab → Run before → after**; open the first trace | The "what went wrong" evidence. The supplemental `09-fault-span-attributes.png` shows `span.status=error` and `error.type=UnsafeLocationFallback` |
| 5 | `05-corrected-tool-span.png` | The corrected span: same arguments, result `status: needs_confirmation`, `fee_ghs: null`, status ok | The second trace from the same lab run | The "how it was fixed" evidence |
| 6 | `06-conversations.png` | A conversation with several turns (e.g. *"How much to Madina?"* then *"What about Accra instead?"*) | Sentry → **Conversations** | Bonus: shows multi-turn grouping and tool calls |
| 7 | `07-ai-agents-dashboard.png` | The AI Agents dashboard with data (Overview, Models and/or Tools tab) | Sentry → **Dashboards → AI Agents** | Aggregate latency, tokens, cost, tool errors. Capture only if populated |
| 8 | `08-evaluation-metrics.png` | Historical 2026-12-14 report: 21/24, p50/p95, tokens, estimated cost, date and model | Genuine report in `evaluation/results/` | Historical real measurements; the latest post-fix run is reported separately |
| 9 | `09-fault-span-attributes.png` | Fault-span attributes including `error.type`, `span.status`, and `kasaflow.fault_injected` | Sentry trace → faulted tool span → Attributes | Supplemental evidence for the simulated error classification |
| 10 | `10-multi-route-clarification.png` | The live multi-leg prompt, required separate-delivery vs multi-stop clarification, uncovered location, and unavailable ETA | The KasaFlow page | Supplemental evidence for route behavior |

## Tips

- Screenshots 4 and 5 are from the same lab comparison and share the same lab conversation ID and Adenta input.
- If a dashboard is empty for a few minutes after first use, wait and refresh; do not fill the gap with a mock.
- If a screenshot shows something different from what `ARTICLE_DRAFT.md` claims, change the article, not the screenshot.
- Optional extra: the Issues page entry titled *SIMULATED DEFECT: unknown district silently priced as Accra* (a `warning` event captured only in lab runs).
- Keep original, unedited screenshots in this folder; upload copies to DEV.
