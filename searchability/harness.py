"""Run a profile end to end: ask questions through the agent, score, build insights, write a report."""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any

from .agent import run_agent
from .insights import build_insights
from .profile import Profile
from .scoring import score_answer
from .tools import ToolRegistry


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def run_profile(
    profile: Profile,
    model: Any,
    registry: ToolRegistry | None,
    max_steps: int = 6,
    today: str | None = None,
    runs: int = 1,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    today = today or datetime.date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for q, run in [(q, n) for q in profile.questions for n in range(1, max(1, runs) + 1)]:
        res = run_agent(q.q, model, registry, max_steps=max_steps)
        if res.error and not res.answer:
            rows.append({
                "id": q.id, "run": run, "q": q.q, "generic": q.generic, "answer": "", "error": res.error,
                "score": None, "found": {}, "wrong": [], "verify": [], "sources": [],
                "other_sources": [], "urls": [], "surfaced_urls": res.surfaced_urls(),
                "trace": res.trace, "steps": res.steps,
            })
            continue
        s = score_answer(res.answer, q.expect, profile)
        rows.append({
            "id": q.id, "run": run, "q": q.q, "generic": q.generic, "answer": res.answer,
            "error": res.error, **s,
            "surfaced_urls": res.surfaced_urls(), "trace": res.trace, "steps": res.steps,
        })

    per_question, spread = {}, {}
    for q in profile.questions:
        s = [r["score"] for r in rows if r["id"] == q.id and r["score"] is not None]
        per_question[q.id] = _mean(s)
        spread[q.id] = [min(s), max(s)] if s else None
    overall = _mean([v for v in per_question.values() if v is not None])
    kinds = {g: _mean([per_question[q.id] for q in profile.questions if q.generic is g and per_question[q.id] is not None]) for g in (False, True)}
    cited = sorted({k for r in rows for k in r["sources"]})
    surfaced = sorted({u for r in rows for u in r["surfaced_urls"]})
    tool_calls = sum(len(r["trace"]) for r in rows)
    tool_errors = sum(1 for r in rows for t in r["trace"] if not t.get("ok"))

    report: dict[str, Any] = {
        "date": today,
        "profile": profile.name,
        "kind": profile.kind,
        "overall": overall,
        "named_score": kinds[False],
        "generic_score": kinds[True],
        "runs": max(1, runs),
        "errors": sum(1 for r in rows if r["score"] is None),
        "per_question": per_question,
        "spread": spread,
        "sources_cited": cited,
        "sources_surfaced": surfaced,
        "wrong": sorted({w for r in rows for w in r["wrong"]}),
        "verify": sorted({v for r in rows for v in r["verify"]}),
        "tool_stats": {"calls": tool_calls, "errors": tool_errors},
        "rows": rows,
    }
    report["insights"] = build_insights(profile, rows, history)
    return report


def append_history(report: dict[str, Any], history_path: str | Path) -> None:
    path = Path(history_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        "date": report["date"],
        "profile": report["profile"],
        "overall": report["overall"],
        "generic_score": report["generic_score"],
        "sources_cited": report["sources_cited"],
        "wrong": report["wrong"],
        "per_question": report["per_question"],
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(summary) + "\n")


def load_history(history_path: str | Path) -> list[dict[str, Any]]:
    path = Path(history_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.0%}"


def write_report(report: dict[str, Any], out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", report["profile"].lower()).strip("-") or "profile"
    path = out / f"searchability-{slug}-{report['date']}.md"
    overall = report["overall"]
    lines = [
        f"# Searchability report: {report['profile']} ({report['date']})",
        "",
        f"**Score {overall:.0%}**" if overall is not None else "**Score n/a**",
        f"Asked by name: {_pct(report['named_score'])} · asked without the name: {_pct(report['generic_score'])}",
        f"Runs per question: {report['runs']} · failed answers left out of the score: {report['errors']}",
        "",
        f"Sources cited: {', '.join(report['sources_cited']) or 'none'}",
        f"Wrong claims: {', '.join(report['wrong']) or 'none'}",
        f"To verify: {', '.join(report['verify']) or 'none'}",
        f"Tool calls: {report['tool_stats']['calls']} ({report['tool_stats']['errors']} errors)",
        "",
        "## Insights and next steps",
        "",
        "Suggestions from simple rules, not proven fixes.",
        "",
    ]
    for i in report["insights"]:
        lines.append(f"- **[{i['priority']}] {i['kind']}**: {i['message']}")
    lines += ["", "## Per question", ""]
    if report["runs"] > 1:
        lines += ["| Question | Lowest | Average | Highest |", "|---|---|---|---|"]
        lines += [f"| {k} | {_pct((report['spread'][k] or [None])[0])} | {_pct(v)} | {_pct((report['spread'][k] or [None])[-1])} |" for k, v in report["per_question"].items()] + [""]
    for r in report["rows"]:
        missing = [k for k, v in r.get("found", {}).items() if not v]
        score = r["score"] if r["score"] is not None else "error"
        lines += [
            f"### {r['id']}{' (run ' + str(r['run']) + ')' if report['runs'] > 1 else ''}: {r['q']}",
            "",
            f"Score {score} · missing: {', '.join(missing) or 'none'} · "
            f"sources: {', '.join(r['sources'] + r['other_sources']) or 'none'}",
            "",
        ]
        body = r["answer"] or r.get("error") or ""
        lines += ["> " + line for line in body.splitlines()] or ["> (empty)"]
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
