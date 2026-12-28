"""Rule-based insights + next steps from a scored run. No LLM needed."""
from __future__ import annotations

from typing import Any

from .profile import Profile


def _insight(priority: str, kind: str, message: str, evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"priority": priority, "kind": kind, "message": message, "evidence": evidence or {}}


def _add(groups: dict[str, list[str]], key: str, question: str) -> None:
    ids = groups.setdefault(key, [])
    if question not in ids:
        ids.append(question)


def build_insights(profile: Profile, rows: list[dict[str, Any]], history: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    ok_rows = [r for r in rows if r.get("score") is not None]

    # 1. Wrong claims poison answers: highest priority.
    wrong_by_key: dict[str, list[str]] = {}
    for r in rows:
        for w in r.get("wrong", []):
            _add(wrong_by_key, w, r["id"])
    for key, qids in sorted(wrong_by_key.items()):
        out.append(_insight(
            "high", "wrong_claim",
            f"Answers make the wrong claim '{key}' (questions: {', '.join(qids)}). "
            f"Publish or correct a page that disambiguates {profile.name} from this namesake/claim.",
            {"claim": key, "questions": qids},
        ))

    # 2. Facts nobody found, grouped by fact key.
    missing_by_key: dict[str, list[str]] = {}
    for r in ok_rows:
        for k, v in r.get("found", {}).items():
            if not v:
                _add(missing_by_key, k, r["id"])
    for key, qids in sorted(missing_by_key.items(), key=lambda kv: -len(kv[1])):
        out.append(_insight(
            "high" if len(qids) > 1 else "medium", "missing_fact",
            f"Fact '{key}' is missing from {len(qids)} answer(s) ({', '.join(qids)}). "
            f"Make it explicit in one crawlable page (title + first paragraph) and link it from owned profiles.",
            {"fact": key, "questions": qids},
        ))

    # 3. Owned sources never cited.
    cited = sorted({s for r in rows for s in r.get("sources", [])})
    for kind in profile.owned_sources:
        if kind not in cited:
            out.append(_insight(
                "high" if not any(k in cited for k in profile.owned_sources) else "medium",
                "owned_source_uncited",
                f"Owned source '{kind}' was never cited. Add the missing facts there, keep it indexable "
                f"(no JS-only content), and cross-link it from every other owned profile.",
                {"source_kind": kind, "cited": cited},
            ))

    # 4. Generic (no-name) questions failing = not discoverable by strangers.
    generic_fail = list(dict.fromkeys(r["id"] for r in ok_rows if r.get("generic") and r.get("score", 0) < 1.0))
    if generic_fail:
        out.append(_insight(
            "high", "generic_discovery",
            f"Generic searches don't surface {profile.name} ({', '.join(generic_fail)}). "
            f"Get listed on third-party pages that rank for those queries (directories, lab/team pages, "
            f"news, community lists) — your own site alone won't win them.",
            {"questions": generic_fail},
        ))

    # 5. Tools surfaced pages the answer never cited.
    surfaced = sorted({u for r in rows for u in r.get("surfaced_urls", [])})
    cited_urls = sorted({u for r in rows for u in r.get("urls", [])})
    unused = [u for u in surfaced if u not in cited_urls]
    if unused:
        out.append(_insight(
            "medium", "surfaced_not_cited",
            f"{len(unused)} page(s) were found by the search tool but never cited. "
            f"Tighten titles/snippets so the answer-worthy facts are visible without fetching.",
            {"urls": unused[:10]},
        ))

    # 6. Verify claims: true but unconfirmed.
    verify_by_key: dict[str, list[str]] = {}
    for r in rows:
        for v in r.get("verify", []):
            _add(verify_by_key, v, r["id"])
    for key, qids in sorted(verify_by_key.items()):
        out.append(_insight(
            "medium", "verify_claim",
            f"Claim '{key}' appeared in {', '.join(qids)}. Confirm it and move it to facts or wrong in the profile.",
            {"claim": key, "questions": qids},
        ))

    # 7. Empty tool searches = content gap.
    empty_queries = sorted({
        str(t.get("arguments", {}).get("query", ""))
        for r in rows for t in r.get("trace", [])
        if t.get("tool") == "search" and t.get("ok") and not t.get("result")
    })
    if empty_queries:
        out.append(_insight(
            "medium", "empty_search",
            f"{len(empty_queries)} search(es) returned nothing. Create content that answers those queries directly.",
            {"queries": empty_queries[:10]},
        ))

    # 8. Trend vs history.
    if history and ok_rows:
        overall = round(sum(r["score"] for r in ok_rows) / len(ok_rows), 2)
        prev = history[-1].get("overall")
        if isinstance(prev, (int, float)) and overall < prev:
            out.append(_insight(
                "medium", "regression",
                f"Score dropped from {prev:.0%} to {overall:.0%} since {history[-1].get('date', 'last run')}. "
                f"Check whether a cited page moved or was de-indexed.",
                {"previous": prev, "current": overall},
            ))

    failed = [r["id"] for r in rows if r.get("score") is None]
    if failed:
        out.append(_insight(
            "high", "failed_answers",
            f"{len(failed)} answer(s) failed ({', '.join(dict.fromkeys(failed))}) and are not in the score. Fix those and run again before trusting it.",
            {"questions": failed},
        ))

    if not out:
        out.append(_insight(
            "low", "maintain",
            f"All checks pass for {profile.name}. Re-run monthly and add new facts/questions as they appear.",
            {},
        ))
    order = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda i: order.get(i["priority"], 3))
    return out
