# Privacy and security

## Secrets

- `GROQ_API_KEY` and `SENTRY_DSN` are read from environment variables (via `.env` locally). `.env` and `.env.*` are git-ignored (only `.env.example`, which holds placeholders, is tracked) and excluded from the Docker build context.
- The Docker image copies only the `kasaflow/` package; secrets are supplied at runtime.
- Secrets are never logged, returned by `/api/health` (it only reports booleans), or placed in the UI. CI fails if a Groq-key-shaped string or a Sentry DSN appears in tracked files.
- Missing credentials produce a clear operator message (`GROQ_API_KEY is missing…`) and HTTP 503. A bad DSN is logged without its value and the app continues untraced.

## What reaches Sentry

Always (metadata): model, provider, token counts, cost estimate, tool names, timings, span status, conversation ID.

When `KASAFLOW_CAPTURE_CONTENT=true` (default outside production): redacted prompts and replies (`gen_ai.input/output.messages`), tool arguments and results. When `false` (default in production): none of these are set; the system prompt and tool definitions (application text, not user data) still are. Trade-off: with content off, traces show *that* a tool ran and what it was called, but not the input/output comparison the debugging lab depends on. For a judge-facing demo, turn it on and use synthetic data only.

## Redaction (`kasaflow/privacy.py`)

Applied to every manual attribute via `safe_json`, tested in `tests/test_privacy.py`:

| Removed | Examples |
|---|---|
| Emails, phone numbers (Ghana local/international, generic international) | `0241234567`, `+233 24 123 4567` |
| API keys and tokens | `gsk_…`, `sk-…`, `ghp_…`, `AKIA…`, `Bearer …`, `api_key=…`, `password=…` |
| Authorization/cookie headers; Sentry DSNs | `Authorization: …` |
| Ghana Card numbers, Ghana Post digital addresses | `GHA-123456789-0`, `GA-123-4567` |
| Card-like digit runs, GPS coordinates | 12-19 digit runs, `5.60372, -0.18700` |
| House/plot/flat numbers | `House No. 12B`, `plot 45` |
| Dict keys named phone, email, password, token, customer_id, account_number… | value replaced |

Area names (Madina, Oyarifa) are deliberately kept so traces stay debuggable. **Limits:** this is pattern-based redaction, not a guarantee. Names, free-text descriptions and unusual formats can slip through. It is applied to what KasaFlow sets by hand; it does not govern anything else your Sentry project collects. Sentry's own server-side scrubbing is a second layer if enabled in your project. The data sent to **Groq** is *not* redacted (the model needs it); treat the model provider as a processor of whatever users type.

## Demo-data policy

Public instructions, tests and the evaluation set use synthetic prompts only. Do not enter real names, numbers or addresses into a public demo.

## Hardening that is in place

- Safe production defaults: `APP_ENV=production` → fault lab forced off, content capture off, 10% trace sampling.
- The simulated bug cannot run in production: forced off in config, refused at the API (403) and refused again inside `run_agent`.
- Errors returned to clients are generic; stack traces and exception text never leave the server (tested with a leaking exception).
- Client-supplied history is reduced to plain user/assistant text; client-supplied tool or system messages are dropped.
- Inputs are length-limited; tool arguments are validated against schemas and size-capped.
- Per-IP rate limit and bounded model/tool loops protect the model budget.
- The container runs as a non-root user.

## Not in place (be honest about it)

No authentication, no persistent audit log, no CSRF/CORS policy beyond same-origin defaults, an in-memory single-process rate limiter (spoofable behind proxies that don't forward the real client IP), no abuse detection, and no assurance about the language model's behaviour beyond the checks in `docs/EVALUATION.md`. Do not present this as production-ready.

## Logging policy

Standard library logging; the app logs startup, Sentry-init failures (exception class only) and unhandled errors. It never logs request bodies, prompts, keys or DSNs.
