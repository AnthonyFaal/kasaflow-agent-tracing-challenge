# KasaFlow: an observable dispatch agent

KasaFlow is a Ghana-focused, English/Twi dispatch-support agent for a **fictional** delivery service. It answers fee and opening-hours questions, structures multi-leg delivery routes, and prepares non-persistent sample delivery drafts. Every model call and tool execution is traced with **Sentry Agent Tracing**, and the repo includes a reproducible debugging lab that shows how a trace exposes a tool-level pricing bug.

Built for the [DEV × Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).

> **This is a demonstration prototype, not a dispatch service.** It does not assign riders, take payments or book deliveries, and drafts are never saved. The rate card is a set of **demo values for a fictional company**, not verified prices for any real business. There is no live routing, traffic or ETA provider, so KasaFlow never states a delivery time or distance. Twi output is a prototype and has not been professionally validated. Use synthetic data only.

## Demo rate card (fictional)

| Area | Fee |
|---|---:|
| Accra | GHS 25 |
| Tema | GHS 35 |
| Kasoa | GHS 35 |
| Madina | GHS 35 |
| Outside Greater Accra | From GHS 60, subject to dispatch confirmation |

Operating hours: Monday to Saturday, 07:00–20:00 (Africa/Accra). Any other district is **not priced**: the agent must say dispatch has to confirm.

## Features

- **Deterministic business tools.** Fees, hours, routes and drafts come from Python functions. The model can only ask them; it never decides a price.
- **Route understanding.** "From Oyarifa to Madina and Madina to Pokuase" becomes two legs; the agent flags locations missing from the rate card, asks whether the legs are separate deliveries or one multi-stop delivery, and states that no ETA is available rather than inventing one.
- **Safe tool loop.** Tool arguments are validated before any business logic runs. Invalid JSON, unknown tools, missing arguments, wrong types, tool exceptions, repeated identical calls, runaway loops, empty replies, provider timeouts and malformed responses are all handled explicitly and visible in Sentry.
- **Complete agent traces.** One `invoke_agent` span per run, one `chat` span per model request, one `execute_tool` span per tool execution, with tokens, cost, finish reasons, linked tool-call IDs and a stable conversation ID.
- **Privacy layer.** Phones, emails, API keys, bearer tokens, passwords, Ghana Card numbers, digital addresses, coordinates and house numbers are redacted before any manual span attribute is set. Content capture can be switched off entirely.
- **Debugging lab.** A clearly labelled, isolated, opt-in *simulated* bug (unknown district silently priced as Accra) and its fix, run side by side.
- **Evaluation suite.** 24 synthetic prompts with deterministic checks, p50/p95 latency, token totals and an estimated cost, written as JSON and Markdown.

## Architecture

```mermaid
flowchart LR
  UI[Browser UI] -->|POST /api/chat| API[FastAPI]
  API --> Agent[Agent loop]
  Agent -->|chat.completions| Groq[(Groq<br/>openai/gpt-oss-20b)]
  Agent --> Tools[Tool registry<br/>validate + execute]
  Tools --> Domain[domain.py<br/>rate card, hours, drafts]
  Tools --> Routes[routes.py<br/>route legs, no ETA]
  Tools -. only when lab enabled .-> Fault[fault_lab.py<br/>SIMULATED bug]
  Agent -. spans .-> Sentry[(Sentry)]
  API -. request span .-> Sentry
```

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Sentry specifics: [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md).

## Technology

Python 3.11 · FastAPI · Groq Python SDK 1.x (`openai/gpt-oss-20b`) · Sentry Python SDK 3.x with manual Agent Tracing · plain HTML/CSS/JS front end (no framework).

## Screenshots

The authentic captures from the running app and Sentry project are bundled below. The evaluation image is the historical 21/24 run; its three provider-busy failures are shown in the report. See [`submission/evidence/README.md`](submission/evidence/README.md) for capture details.

| Evidence | File |
|---|---|
| KasaFlow fee answer, tool activity and run metrics | `submission/evidence/01-kasaflow-chat.png` |
| Sentry trace waterfall | `submission/evidence/02-trace-waterfall.png` |
| Model span and provider token details | `submission/evidence/03-model-span-tokens.png` |
| Simulated faulty tool output | `submission/evidence/04-fault-tool-span.png` |
| Corrected tool output from the same lab comparison | `submission/evidence/05-corrected-tool-span.png` |
| Multi-turn Sentry conversation | `submission/evidence/06-conversations.png` |
| Populated AI Agents dashboard | `submission/evidence/07-ai-agents-dashboard.png` |
| Genuine evaluation summary (21/24; provider errors disclosed) | `submission/evidence/08-evaluation-metrics.png` |
| Supplemental fault-span attributes (`UnsafeLocationFallback`) | `submission/evidence/09-fault-span-attributes.png` |
| Live multi-leg route clarification and unavailable ETA | `submission/evidence/10-multi-route-clarification.png` |

The short local demo recording is [`submission/kasaflow-debugging-demo.webm`](submission/kasaflow-debugging-demo.webm).

## Requirements

- Python 3.11 (3.12 also passes the test suite)
- A [Groq API key](https://console.groq.com/keys) for live chat (not needed for tests)
- A Sentry project of platform *Python* for traces (optional; the app runs without a DSN)

## Setup (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
notepad .env
```

macOS/Linux: `python3.11 -m venv .venv && source .venv/bin/activate`, then the same `pip` commands and `cp .env.example .env`.

## Configuration

Edit `.env` (it is git-ignored; never commit it). The two values that matter first:

```ini
GROQ_API_KEY=gsk_...        # your key
SENTRY_DSN=https://...      # your project's DSN (optional)
APP_ENV=development
ENABLE_FAULT_DEMO=true      # only for the debugging lab, never in production
```

All options are documented in [`.env.example`](.env.example). Behaviour worth knowing:

| Setting | Default | Notes |
|---|---|---|
| `APP_ENV` | `development` | `production`/`prod`/`live` switches on safe defaults below |
| `SENTRY_TRACES_SAMPLE_RATE` | `1.0`, or `0.1` in production | Must be 0.0–1.0 |
| `KASAFLOW_CAPTURE_CONTENT` | `true`, or `false` in production | Attach redacted prompts/replies/tool I/O to spans |
| `ENABLE_FAULT_DEMO` | `false` | Ignored (forced off) in production |
| `GROQ_*_USD_PER_MILLION` | Groq's published rate for the default model | Not applied to any other model; see Cost below |

## Run locally

```powershell
uvicorn kasaflow.main:app --reload
```

Open <http://127.0.0.1:8000>. `/api/health` shows what is configured (never the secrets). With no Groq key the chat returns a clear 503 telling you to set `GROQ_API_KEY`; with no DSN the app runs and simply sends no traces.

## Run the tests

```powershell
python -m pytest
```

214 deterministic tests; they need **no Groq key and no Sentry DSN**, make no network calls (a fixture forbids creating a real Groq client), and use the real Sentry SDK with an in-memory transport to assert on the spans it would send.

## Live evaluation (spends tokens)

```powershell
python -m scripts.evaluate --dry-run     # validate the 24-prompt set, no network
python -m scripts.evaluate --run         # live run against the configured model
python -m scripts.evaluate --run --pause 8   # throttle if your Groq tier is rate-limited
```

Results land in `evaluation/results/` as JSON plus a Markdown summary. The script does nothing live unless you pass `--run`. Methodology: [`docs/EVALUATION.md`](docs/EVALUATION.md). Genuine 2026-12-14 and 2026-12-18 runs are bundled with provider and pricing metadata. The configured `openai/gpt-oss-20b` post-fix partial run [passed 14/24](evaluation/results/20261218T173808Z-openai-gpt-oss-20b.md); 10 prompts were provider-busy. A supplemental `openai/gpt-oss-120b` run [passed 18/24 after the route-interpretation fix](evaluation/results/20261218T182926Z-openai-gpt-oss-120b.md), including all three multi-route prompts; six calls were provider-busy. The latest 20b [attempt](evaluation/results/20261218T180042Z-openai-gpt-oss-20b.md) and 120b [attempt](evaluation/results/20261218T183937Z-openai-gpt-oss-120b.md) were provider-busy on all 24, so there is no clean full-suite live result.

## Sentry setup

1. Create a Sentry project (platform **Python**) and copy its DSN into `.env` as `SENTRY_DSN`.
2. Start the app and send a few prompts from the browser.
3. Open the traces (next section). The free Developer plan includes Agent Tracing.

## Finding the traces in Sentry

| Where | What you will see |
|---|---|
| **Dashboards → AI Agents** (Overview, Models, Tools) | Runs, model usage/latency, tool call counts and errors, cost |
| **Explore → Traces**, filter `span.op:gen_ai.invoke_agent` | The request → agent → model/tool waterfall |
| **AI Spans** view of a trace | The waterfall filtered to agent, model and tool spans |
| **Conversations** | A multi-turn browser session replayed as one conversation |

Expected structure of one run:

```text
POST /api/chat
└── invoke_agent KasaFlow Dispatch Agent
    ├── chat openai/gpt-oss-20b
    ├── execute_tool quote_delivery_fee
    └── chat openai/gpt-oss-20b
```

## The debugging demonstration

The story: an old resolver treated any unrecognised district as Accra and returned GHS 25. The fix refuses to guess. KasaFlow reproduces this **in isolation, as a simulation**; it is not a claim of a real customer incident.

1. Set `ENABLE_FAULT_DEMO=true` and `APP_ENV=development` (or any non-production value), then start the app.
2. In **Debugging lab**, click **▶ Run before → after comparison** (input: *"I am in Adenta…"*).
3. **Before** (marked *SIMULATED BUG · NOT A REAL PRICE*): input `Adenta` → `zone: accra`, `fee_ghs: 25`, `resolution: unsafe_legacy_default`. In Sentry that tool span has status `error`, `error.type=UnsafeLocationFallback` and `kasaflow.fault_injected=true`.
4. **After**: the same input → `status: needs_confirmation`, `fee_ghs: null`. The span is not an error.
5. In Sentry, open both traces and compare the two `execute_tool quote_delivery_fee` spans' `gen_ai.tool.call.arguments` and `gen_ai.tool.call.result`.

Safety: the fault code lives in `kasaflow/fault_lab.py`, which `domain.py` never imports. It runs only when the operator enabled it **and** that single request asked for it, and it cannot be enabled in production.

## Cost reporting

Costs are an **estimate** computed from per-token rates and attached using Sentry's custom-cost attributes. For `openai/gpt-oss-20b` the defaults are Groq's published **$0.17 / 1M input, $0.09 / 1M cached input, $0.36 / 1M output**, read from the [official model page](https://console.groq.com/docs/model/openai/gpt-oss-20b) on 2026-12-14. For any other model, set both input and output rates yourself or cost is reported as *unavailable*. Re-check Groq's page before quoting a figure.

## Deployment

The `Dockerfile` copies only the `kasaflow/` package, runs as a non-root user and defaults to `APP_ENV=production` (fault lab off, content capture off, 10% trace sampling). Provide secrets as runtime environment variables on your host; they are never baked into the image.

```powershell
docker build -t kasaflow .
docker run -p 8000:8000 -e GROQ_API_KEY=... -e SENTRY_DSN=... kasaflow
```

For a public judge-facing demo you will want `KASAFLOW_CAPTURE_CONTENT=true` (so judges' traces show prompts and tool I/O) and `APP_ENV=challenge`. Do **not** set `ENABLE_FAULT_DEMO=true` on a public URL: record the lab on a local run instead. The built-in per-IP rate limit (`KASAFLOW_RATE_LIMIT_PER_MINUTE`, default 20) protects your model budget. The Docker image has not been build-tested in the authoring environment.

## Known limitations

- Demo rate card for a fictional service; no real pricing, coverage or policies.
- No rider assignment, payment, booking, persistence, live ETA, distance or traffic data.
- Twi is a prototype and needs review by a fluent speaker before any real use.
- Place names are matched exactly; "Madina Market Road" is not "Madina" and is routed to dispatch confirmation by design.
- The in-memory rate limiter is per-process, suitable for a single-instance demo only.
- `reasoning_format=hidden` is sent to Groq as configured; it has not been confirmed against the live API in the authoring environment (set `GROQ_REASONING_FORMAT=` to omit it).

## Security and privacy

Secrets are read from the environment only and never logged or returned. Errors returned to clients are generic, with no stack traces. Manual span attributes are redacted before they are set. Details and limits: [`docs/PRIVACY_AND_SECURITY.md`](docs/PRIVACY_AND_SECURITY.md).

## Project structure

```text
kasaflow/
  main.py          FastAPI app, health, chat endpoint, rate limit, safe errors
  agent.py         bounded model/tool loop and Sentry spans
  tools.py         tool definitions, argument validation, execution
  domain.py        rate card, hours, delivery drafts (no fault code)
  routes.py        route parsing/assessment (never an ETA)
  fault_lab.py     isolated SIMULATED legacy bug
  tracing.py       Sentry init + span helpers
  privacy.py       redaction for span attributes
  pricing.py       token cost from configured rates
  sentry_format.py provider messages -> Sentry {role, parts}
  config.py        validated settings
  static/index.html  UI
evals/prompts_v1.json      24 synthetic evaluation prompts
scripts/evaluate.py        live evaluation runner
evaluation/results/        evaluation output (JSON + Markdown)
tests/                     214 deterministic tests
docs/                      architecture, observability, evaluation, privacy, readiness
submission/                evidence guide and judge testing guide
```

## Submission documents

[`ARTICLE_DRAFT.md`](ARTICLE_DRAFT.md) · [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md) · [`docs/SUBMISSION_READINESS.md`](docs/SUBMISSION_READINESS.md) · [`submission/evidence/README.md`](submission/evidence/README.md) · [`submission/TESTING_GUIDE.md`](submission/TESTING_GUIDE.md)

## References

- [Sentry: Agent Tracing for Python](https://docs.sentry.io/platforms/python/agent-tracing/)
- [Sentry: Manual instrumentation](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/)
- [Sentry: Model costs](https://docs.sentry.io/product/agents/costs/)
- [Sentry: Agent data privacy](https://docs.sentry.io/product/agents/privacy/)
- [Groq: GPT-OSS 20B model page and pricing](https://console.groq.com/docs/model/openai/gpt-oss-20b)
- [Challenge page](https://dev.to/challenges/sentry-2026-12-02)
