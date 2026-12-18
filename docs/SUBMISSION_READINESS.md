# Sentry Agent Tracing Challenge Submission Readiness

Status values:

- **COMPLETE** - implemented and verified by repository evidence.
- **PENDING** - a run or artifact is still needed.
- **REQUIRES MANUAL ACTION** - external account, credential or browser/recording access is required.

## Competition requirements

The DEV challenge requires a post that traces model calls, tool calls and token usage with Sentry, explains performance and debugging, includes real Sentry screenshots, and includes a demo video or working link. Submissions must use the `#sentrychallenge` tag.

Source: [DEV Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)

## Requirements matrix

| Requirement | Status | Existing evidence | Remaining work |
|---|---|---|---|
| Agent, model and tool tracing | COMPLETE | Manual Sentry spans, real-SDK tests and live waterfall capture | None |
| Token usage | COMPLETE | Provider-reported usage in live model-span and app captures | None |
| Estimated cost | COMPLETE | Provider-specific configured pricing and custom cost attributes | Re-check price periodically |
| Debugging story | COMPLETE | Isolated simulated fault plus matched live before/after Sentry traces | None |
| Working demo | COMPLETE | Local FastAPI UI exercised with live fee and route prompts; public demo video link verified | No public app deployment; the video is the judge-facing demo |
| Evaluation | PENDING | Best configured-model run passed 14/24; a post-fix 120b run passed 18/24 and all route prompts | Latest 20b and 120b runs were provider-busy on all 24; no clean full run yet |
| Sentry screenshots | COMPLETE | Eight authentic checklist captures plus supplemental fault-attributes and route-clarification images in `submission/evidence/` | Images are embedded in the published article |
| Demo video | COMPLETE | Short WebM included at `submission/kasaflow-debugging-demo.webm`; public raw link returned HTTP 200 | None |
| DEV article | COMPLETE | Published with the required challenge tags, AI-assisted disclosure, public demo, authentic screenshots and evaluation reports | [Open the published article](https://dev.to/faal/i-used-sentry-traces-to-debug-a-ghanaian-dispatch-agent-34om) |

## Implementation status

- **COMPLETE:** FastAPI application, custom bounded agent loop, deterministic tools, privacy controls, simulated debugging lab, 24-prompt evaluation set, Docker and GitHub Actions.
- **COMPLETE:** Official GPT-OSS-20B pricing defaults were corrected to $0.17 input, $0.09 cached input and $0.36 output per million tokens, checked 2026-12-14.
- **PENDING:** A clean all-prompts live Groq evaluation. The configured 20b model remained busy; a supplemental 120b run passed 18/24 after the route interpretation fix. Outside-Greater-Accra fee behavior was verified in the live app.

## Testing status

Run:

```powershell
python -m compileall -q kasaflow tests scripts
python -m pytest
python -m scripts.evaluate --dry-run
python -m pip check
```

Latest offline verification: compileall, 214 pytest tests, the 24-prompt evaluation dry-run and `pip check` all pass using the project `.venv` environment.

## Live Sentry verification

**COMPLETE**

Real traces were captured from the authenticated Sentry project using synthetic app prompts. The simulated and corrected Adenta tool spans share the same lab conversation ID; screenshots preserve their real outputs. No fake trace or screenshot was used.

## Evaluation status

**PENDING**

The offline prompt-set validation passes. The best post-fix partial run is `evaluation/results/20261218T173808Z-openai-gpt-oss-20b.md`:

- 14 of 24 prompts completed and passed; the remaining 10 were blocked by Groq provider-busy/429 errors.
- The fee category passed 5/5, and the multi-route category passed 3/3.
- Totals and latency percentiles describe only the 14 completed agent runs, not all 24 prompts.
- An earlier 2026-12-18 run had one outside-Greater-Accra instruction failure; the prompt was corrected and the live UI verified the GHS 60 starting rate and dispatch-confirmation caveat.
- Slower retries, `evaluation/results/20261218T174231Z-openai-gpt-oss-20b.md` and `evaluation/results/20261218T180042Z-openai-gpt-oss-20b.md`, were blocked on all 24 prompts with provider-busy errors. A one-prompt canary at 18:02 UTC was also provider-busy.
- A supplemental `openai/gpt-oss-120b` run at 18:14 passed 22/24 but exposed a model-selected route interpretation. The application now derives route interpretation from explicit user wording; the 18:29 post-fix run passed 18/24, including all 3 multi-route prompts, with 6 provider-busy errors.
- The slower 18:39 `openai/gpt-oss-120b` retry, `evaluation/results/20261218T183937Z-openai-gpt-oss-120b.md`, was provider-busy on all 24 prompts. Model-specific pricing was not configured, so its reports show cost as unavailable rather than reuse the 20b rates.
- A 2026-12-14 21/24 run and the later provider-blocked runs are preserved as historical reports. Do not treat any partial run as a clean 24/24 result.

## Screenshot evidence status

**COMPLETE**

All eight checklist images in `submission/evidence/README.md` were captured from the actual app, Sentry project and genuine evaluation report. `09-fault-span-attributes.png` supplements the simulated-fault output with its Sentry error attributes; `10-multi-route-clarification.png` shows the live route response.

## Video status

**COMPLETE**

A short WebM is included at `submission/kasaflow-debugging-demo.webm`. Its public raw GitHub link and the supplemental route screenshot both returned HTTP 200 after the push.

## DEV article status

**COMPLETE**

The article was previewed and published with the user's authorization. DEV displays the `devchallenge` and `sentrychallenge` tags and an AI-assisted disclosure: [published post](https://dev.to/faal/i-used-sentry-traces-to-debug-a-ghanaian-dispatch-agent-34om).

## Deployment status

**NOT REQUIRED**

No public deployment is configured. It is optional because the submission includes a public demo video.

## Final submission checklist

- [x] Live Groq evaluation attempted and genuine JSON/Markdown saved; provider-busy failures disclosed
- [x] Real Sentry traces captured
- [x] Required real screenshot evidence captured
- [x] Article evidence claims resolved and linked to captures
- [x] Demo video's public link verified after push
- [x] DEV article updated, previewed and published
- [x] Repository link included
- [x] `sentrychallenge` tag included in DEV front matter
- [x] Article explicitly authorized for publication
- [x] Final credentials excluded from repository and screenshots

## Remaining work

1. Retry the 24-prompt live evaluation if/when Groq serves either model consistently; current attempts include provider-busy failures and no clean 24/24 result.
