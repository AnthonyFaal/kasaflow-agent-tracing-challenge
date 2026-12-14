# Evidence capture guide

The challenge requires real traces and screenshots from your own Sentry project; naming Sentry is not enough. **Never use mock, edited or generated screenshots.** Save the files here with the suggested names.

**Before capturing:** use only synthetic prompts. Crop or blur anything private: DSN, API keys, account email, organisation name if you prefer, other projects in the sidebar. Check the visible URL bar and browser extensions.

**Setup for the debugging shots:** `APP_ENV=development`, `ENABLE_FAULT_DEMO=true`, `SENTRY_TRACES_SAMPLE_RATE=1.0`, content capture on (default outside production), then start the app and wait ~30 seconds after each run for traces to appear.

| # | Suggested file | What to capture | Where | Purpose |
|---|---|---|---|---|
| 1 | `01-kasaflow-chat.png` | A successful chat: prompt *"How much to deliver to Madina?"*, GHS 35 answer, **Tool activity** expanded, metrics panel visible | The KasaFlow page | Shows the product, the tool-first design and the measured/estimate labels |
| 2 | `02-trace-waterfall.png` | The full waterfall for that run: `POST /api/chat` → `invoke_agent KasaFlow Dispatch Agent` → `chat openai/gpt-oss-20b` → `execute_tool quote_delivery_fee` → `chat …` | Sentry → **Explore → Traces** (filter `span.op:gen_ai.invoke_agent`), open the trace; also try the **AI Spans** view | Proves the hierarchy and where time goes |
| 3 | `03-model-span-tokens.png` | A `chat` span's details: request/response model, provider `groq`, input/output/total tokens, finish reason, cost | Click the span in the waterfall | Proves model calls and token usage are captured |
| 4 | `04-fault-tool-span.png` | The simulated-bug `execute_tool quote_delivery_fee` span: arguments `{"location":"Adenta"}`, result `zone: accra`, `fee_ghs: 25`, status **error**, `error.type UnsafeLocationFallback`, `kasaflow.fault_injected true` | Run **Debugging lab → Run before → after**; open the first trace | The "what went wrong" evidence. Make input and output visible together |
| 5 | `05-corrected-tool-span.png` | The corrected span: same arguments, result `status: needs_confirmation`, `fee_ghs: null`, status ok | The second trace from the same lab run | The "how it was fixed" evidence |
| 6 | `06-conversations.png` | A conversation with several turns (e.g. *"How much to Madina?"* then *"What about Accra instead?"*) | Sentry → **Conversations** | Bonus: shows multi-turn grouping and tool calls |
| 7 | `07-ai-agents-dashboard.png` | The AI Agents dashboard with data (Overview, Models and/or Tools tab) | Sentry → **Dashboards → AI Agents** | Aggregate latency, tokens, cost, tool errors. Capture only if populated |
| 8 | `08-evaluation-metrics.png` | The Markdown summary from a real run: pass count, p50/p95, tokens, estimated cost, plus the date and model line | Terminal output or `evaluation/results/<latest>.md` | Real measurements for the article and video |

## Tips

- Take screenshots 4 and 5 from traces of the *same input*, within the same lab run, so the comparison is honest.
- If a dashboard is empty for a few minutes after first use, wait and refresh; do not fill the gap with a mock.
- If a screenshot shows something different from what `ARTICLE_DRAFT.md` claims, change the article, not the screenshot.
- Optional extra: the Issues page entry titled *SIMULATED DEFECT: unknown district silently priced as Accra* (a `warning` event captured only in lab runs).
- Keep original, unedited screenshots in this folder; upload copies to DEV.
