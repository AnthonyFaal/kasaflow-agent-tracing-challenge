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
| Working demo | PENDING | Local FastAPI UI exercised with live fee and route prompts; demo video is in `submission/` | Verify its public raw link after pushing |
| Evaluation | PENDING | 24-prompt set and genuine runs in `evaluation/results/` | Retry after Groq rate limits reset; latest run was provider-blocked |
| Sentry screenshots | COMPLETE | Eight authentic checklist captures plus supplemental fault-attributes and route-clarification images in `submission/evidence/` | Images are embedded in the article draft |
| Demo video | PENDING | Short WebM included at `submission/kasaflow-debugging-demo.webm` | Verify its public raw link after pushing |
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

The offline prompt-set validation passes. The post-fix partial run is `evaluation/results/20261218T173808Z-openai-gpt-oss-20b.md`:

- 14 of 24 prompts completed and passed; the remaining 10 were blocked by Groq provider-busy/429 errors.
- The fee category passed 5/5, and the multi-route category passed 3/3.
- Totals and latency percentiles describe only the 14 completed agent runs, not all 24 prompts.
- An earlier 2026-12-18 run had one outside-Greater-Accra instruction failure; the prompt was corrected and the live UI verified the GHS 60 starting rate and dispatch-confirmation caveat.
- A slower retry, `evaluation/results/20261218T174231Z-openai-gpt-oss-20b.md`, was blocked on all 24 prompts with provider-busy errors.
- A 2026-12-14 21/24 run and the later provider-blocked runs are preserved as historical reports. Do not treat any partial run as a clean 24/24 result.

## Screenshot evidence status

**COMPLETE**

All eight checklist images in `submission/evidence/README.md` were captured from the actual app, Sentry project and genuine evaluation report. `09-fault-span-attributes.png` supplements the simulated-fault output with its Sentry error attributes; `10-multi-route-clarification.png` shows the live route response.

## Video status

**PENDING — public link verification required**

A short WebM is included at `submission/kasaflow-debugging-demo.webm`. Its public raw GitHub link should be tested after the branch is pushed.

## DEV article status

**PENDING**

The evidence markers and links in `ARTICLE_DRAFT.md` are resolved, but the article has not been previewed on DEV. Keep `published: false` until previewed and explicitly authorized for publication.

## Deployment status

**PENDING**

No public deployment has been verified. A public deployment is optional if the challenge submission includes a demo video.

## Final submission checklist

- [ ] Live Groq evaluation completed and genuine JSON/Markdown saved
- [x] Real Sentry traces captured
- [x] Required real screenshot evidence captured
- [x] Article evidence claims resolved and linked to captures
- [ ] Demo video's public link verified after push
- [ ] DEV article updated and previewed
- [x] Repository link included
- [x] `sentrychallenge` tag included in DEV front matter
- [ ] Article explicitly authorized for publication
- [x] Final credentials excluded from repository and screenshots

## Remaining manual actions

1. Retry the 24-prompt live evaluation after provider rate limits clear; preserve the outcome, including any provider failures.
2. Verify the public demo video URL after pushing the repository.
3. Preview the DEV draft and publish it only after explicit authorization.
