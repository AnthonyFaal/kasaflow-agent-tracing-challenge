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
| Evaluation | PENDING | 24-prompt set and genuine runs in `evaluation/results/`; best post-fix run passed 14/24 completed prompts | Latest full attempt (18:00 UTC) was provider-busy on all 24; retry if Groq recovers |
| Sentry screenshots | COMPLETE | Eight authentic checklist captures plus supplemental fault-attributes and route-clarification images in `submission/evidence/` | Images are embedded in the article draft |
| Demo video | COMPLETE | Short WebM included at `submission/kasaflow-debugging-demo.webm`; public raw link returned HTTP 200 | None |
| DEV article | PENDING | Draft links the public repository, demo video, real Sentry screenshots and current evaluation report | Preview and publish only with explicit authorization |

## Implementation status

- **COMPLETE:** FastAPI application, custom bounded agent loop, deterministic tools, privacy controls, simulated debugging lab, 24-prompt evaluation set, Docker and GitHub Actions.
- **COMPLETE:** Official GPT-OSS-20B pricing defaults were corrected to $0.17 input, $0.09 cached input and $0.36 output per million tokens, checked 2026-12-14.
- **PENDING:** A clean all-prompts live Groq evaluation. The agent's route clarification and outside-Greater-Accra starting-fee behavior were verified in the live app.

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
- A 2026-12-14 21/24 run and the later provider-blocked runs are preserved as historical reports. Do not treat any partial run as a clean 24/24 result.

## Screenshot evidence status

**COMPLETE**

All eight checklist images in `submission/evidence/README.md` were captured from the actual app, Sentry project and genuine evaluation report. `09-fault-span-attributes.png` supplements the simulated-fault output with its Sentry error attributes; `10-multi-route-clarification.png` shows the live route response.

## Video status

**COMPLETE**

A short WebM is included at `submission/kasaflow-debugging-demo.webm`. Its public raw GitHub link and the supplemental route screenshot both returned HTTP 200 after the push.

## DEV article status

**PENDING**

The evidence markers and links in `ARTICLE_DRAFT.md` are resolved. Preview the final text on DEV before publishing.

## Deployment status

**NOT REQUIRED**

No public deployment is configured. It is optional because the submission includes a public demo video.

## Final submission checklist

- [x] Live Groq evaluation attempted and genuine JSON/Markdown saved; provider-busy failures disclosed
- [x] Real Sentry traces captured
- [x] Required real screenshot evidence captured
- [x] Article evidence claims resolved and linked to captures
- [x] Demo video's public link verified after push
- [ ] DEV article updated and previewed
- [x] Repository link included
- [x] `sentrychallenge` tag included in DEV front matter
- [ ] Article explicitly authorized for publication
- [x] Final credentials excluded from repository and screenshots

## Remaining work

1. Retry the 24-prompt live evaluation if/when Groq serves the configured model; the latest full run and a later canary were provider-busy.
2. Preview the final post on DEV and publish it with the user's authorization.
