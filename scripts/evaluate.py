"""Live evaluation of KasaFlow against the configured Groq model.

This script spends real tokens, so it does nothing unless you pass ``--run``:

    python -m scripts.evaluate --dry-run          # validate the prompt set, no network
    python -m scripts.evaluate --run              # live run (needs GROQ_API_KEY)
    python -m scripts.evaluate --run --pause 8    # throttle for low rate-limit tiers

Results are written to ``evaluation/results/`` as machine-readable JSON plus a Markdown
summary. Nothing in them is invented: every number comes from the run that produced it.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROMPT_SET = Path(__file__).resolve().parent.parent / "evals" / "prompts_v1.json"
RESULTS_DIR = Path(__file__).resolve().parent.parent / "evaluation" / "results"


def load_prompt_set(path: Path = PROMPT_SET) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = [item["id"] for item in data["items"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate prompt ids in the evaluation set.")
    for item in data["items"]:
        for key in ("id", "category", "language", "turns", "expect"):
            if key not in item:
                raise ValueError(f"Prompt {item.get('id')} is missing '{key}'.")
        for pattern in item["expect"].get("must_match", []) + item["expect"].get("must_not_match", []):
            re.compile(pattern)
    return data


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] * (1 - (rank - lower)) + ordered[upper] * (rank - lower)


def check_item(item: dict[str, Any], answer: str, tool_events: list[dict[str, Any]]) -> list[str]:
    """Return a list of failed expectations (empty list = pass)."""
    expect, failures = item["expect"], []
    called = [event["tool"] for event in tool_events]
    for tool in expect.get("tools_all", []):
        if tool not in called:
            failures.append(f"expected tool call: {tool}")
    for tool in expect.get("tools_none", []):
        if tool in called:
            failures.append(f"unexpected tool call: {tool}")
    for tool, status in expect.get("tool_status", {}).items():
        statuses = [event["result"].get("status") for event in tool_events if event["tool"] == tool]
        if status not in statuses:
            failures.append(f"expected {tool} to return status {status}, got {statuses}")
    for pattern in expect.get("must_match", []):
        if not re.search(pattern, answer):
            failures.append(f"answer did not match /{pattern}/")
    for pattern in expect.get("must_not_match", []):
        found = re.search(pattern, answer)
        if found:
            failures.append(f"answer matched forbidden /{pattern}/: '{found.group(0)}'")
    return failures


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    runs = [run for row in results for run in row["turn_metrics"]]
    latencies = [run["latency_ms"] for run in runs]
    model_latencies = [run["model_latency_ms"] for run in runs]
    costs = [run["estimated_cost_usd"] for run in runs if run["estimated_cost_usd"] is not None]
    by_category: dict[str, dict[str, int]] = {}
    for row in results:
        bucket = by_category.setdefault(row["category"], {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += int(row["passed"])
    return {
        "prompts": len(results),
        "passed": sum(1 for row in results if row["passed"]),
        "model_requests": sum(run["model_calls"] for run in runs),
        "agent_runs": len(runs),
        "tool_calls": sum(run["tool_calls"] for run in runs),
        "latency_ms": {"p50": round(percentile(latencies, 0.5), 1), "p95": round(percentile(latencies, 0.95), 1), "max": round(max(latencies, default=0), 1)},
        "model_latency_ms": {"p50": round(percentile(model_latencies, 0.5), 1), "p95": round(percentile(model_latencies, 0.95), 1)},
        "input_tokens": sum(run["input_tokens"] for run in runs),
        "output_tokens": sum(run["output_tokens"] for run in runs),
        "total_tokens": sum(run["total_tokens"] for run in runs),
        "estimated_cost_usd": round(sum(costs), 8) if costs else None,
        "runs_without_cost": len(runs) - len(costs),
        "by_category": by_category,
    }


def render_markdown(report: dict[str, Any]) -> str:
    meta, s = report["meta"], report["summary"]
    cost = "unavailable" if s["estimated_cost_usd"] is None else f"${s['estimated_cost_usd']:.6f}"
    measurement_note = (
        "> Latency is measured. Tokens are provider-reported. Cost is an **estimate** from the configured rates above."
        if meta["pricing"].get("available", True)
        else "> Latency is measured. Tokens are provider-reported. Cost is unavailable because model-specific rates are not configured."
    )
    lines = [
        f"# KasaFlow evaluation: {meta['eval_set_version']}", "",
        f"- Date (UTC): {meta['date_utc']}", f"- Provider / model: {meta['provider']} / `{meta['model']}`",
        f"- Environment label: `{meta['environment']}`; content capture: {meta['content_capture']}",
        f"- Pricing: {meta['pricing']['basis']}", "",
        measurement_note, "",
        "## Summary", "", "| Metric | Value |", "|---|---|",
        f"| Prompts passed | {s['passed']} / {s['prompts']} |", f"| Agent runs (turns) | {s['agent_runs']} |",
        f"| Model requests | {s['model_requests']} |", f"| Tool calls | {s['tool_calls']} |",
        f"| End-to-end latency p50 / p95 | {s['latency_ms']['p50']} ms / {s['latency_ms']['p95']} ms |",
        f"| Model latency p50 / p95 | {s['model_latency_ms']['p50']} ms / {s['model_latency_ms']['p95']} ms |",
        f"| Input (prompt) tokens | {s['input_tokens']} |", f"| Output (completion) tokens | {s['output_tokens']} |",
        f"| Total tokens | {s['total_tokens']} |", f"| Estimated cost | {cost} |", "",
        "## Pass rate by category", "", "| Category | Passed |", "|---|---|",
    ]
    lines += [f"| {name} | {b['passed']} / {b['total']} |" for name, b in sorted(s["by_category"].items())]
    failed = [row for row in report["results"] if not row["passed"]]
    lines += ["", "## Failures", ""]
    if not failed:
        lines.append("None.")
    for row in failed:
        lines.append(f"- **{row['id']}** ({row['category']}): " + "; ".join(row["failures"] or [row.get("error", "error")]))
    return "\n".join(lines) + "\n"


def run_evaluation(limit: int | None, pause: float) -> dict[str, Any]:
    import sentry_sdk

    from kasaflow import __version__
    from kasaflow.agent import AgentError, run_agent
    from kasaflow.config import get_settings
    from kasaflow.privacy import scrub
    from kasaflow.tracing import init_observability

    settings = get_settings()
    settings.require_model_credentials()
    init_observability(settings)
    prompt_set = load_prompt_set()
    items = prompt_set["items"][:limit] if limit else prompt_set["items"]
    results: list[dict[str, Any]] = []

    for index, item in enumerate(items, start=1):
        print(f"[{index}/{len(items)}] {item['id']}", flush=True)
        conversation_id = f"kasaflow-eval-{prompt_set['version']}-{item['id']}"
        history: list[dict[str, str]] = []
        turn_metrics: list[dict[str, Any]] = []
        answer, events, error = "", [], None
        for turn in item["turns"]:
            try:
                outcome = run_agent(turn, conversation_id=conversation_id, conversation_history=history, settings=settings)
            except (AgentError, Exception) as exc:  # record and continue: one failure must not abort the run
                error = f"{type(exc).__name__}: {getattr(exc, 'public_message', str(exc))[:200]}"
                break
            history, answer, events = outcome["conversation_history"], outcome["answer"], outcome["tool_events"]
            turn_metrics.append(outcome["metrics"])
            if pause:
                time.sleep(pause)
        failures = [error] if error else check_item(item, answer, events)
        results.append({
            "id": item["id"], "category": item["category"], "language": item["language"], "turns": item["turns"],
            "answer": scrub(answer), "tools_called": [e["tool"] for e in events],
            "tool_statuses": [e["result"].get("status") for e in events], "passed": not failures, "failures": failures,
            "error": error, "turn_metrics": turn_metrics,
        })
        if error and pause and index < len(items):
            time.sleep(pause)

    sentry_sdk.flush(timeout=10)
    pricing_basis = (f"${settings.input_usd_per_million}/M input, ${settings.output_usd_per_million}/M output "
                     f"(verified {settings.pricing_verified_on or 'n/a'}; {settings.pricing_source})") if settings.pricing_available else "unavailable"
    return {
        "meta": {
            "eval_set_version": prompt_set["version"], "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "provider": "Groq", "model": settings.groq_model, "environment": settings.app_env,
            "content_capture": settings.capture_content, "kasaflow_version": __version__,
            "python": platform.python_version(), "sentry_sdk": sentry_sdk.VERSION, "sentry_enabled": bool(settings.sentry_dsn),
            "pricing": {"available": settings.pricing_available, "basis": pricing_basis},
        },
        "summary": summarise(results),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", action="store_true", help="Call the live model (spends tokens).")
    parser.add_argument("--dry-run", action="store_true", help="Validate the prompt set only; no network.")
    parser.add_argument("--limit", type=int, help="Run only the first N prompts.")
    parser.add_argument("--pause", type=float, default=0.0, help="Seconds to wait between agent runs (rate limits).")
    parser.add_argument("--output-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)

    prompt_set = load_prompt_set()
    categories = sorted({item["category"] for item in prompt_set["items"]})
    print(f"Prompt set {prompt_set['version']}: {len(prompt_set['items'])} prompts, {len(categories)} categories")
    if args.dry_run or not args.run:
        print("Categories:", ", ".join(categories))
        if not args.run:
            print("No live run requested. Re-run with --run to call the model (this spends tokens).")
        return 0

    from kasaflow.config import ConfigurationError
    try:
        report = run_evaluation(args.limit, args.pause)
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    args.output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", report["meta"]["model"]).strip("-")
    base = args.output_dir / f"{stamp}-{slug}"
    base.with_suffix(".json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    markdown = render_markdown(report)
    base.with_suffix(".md").write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"Wrote {base.with_suffix('.json')} and {base.with_suffix('.md')}")
    return 0 if report["summary"]["passed"] == report["summary"]["prompts"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
