"""Score an answer against a profile's fact sheet (regex facts, wrong claims, verify claims, sources)."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .profile import Profile

URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


def extract_urls(text: str) -> list[str]:
    seen: list[str] = []
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(".,;:")
        if u not in seen:
            seen.append(u)
    return seen


def classify_sources(urls: list[str], profile: Profile) -> tuple[list[str], list[str]]:
    kinds: set[str] = set()
    other: set[str] = set()
    for u in urls:
        matched = False
        for kind, rx in profile.source_kinds.items():
            if re.search(rx, u, re.I):
                kinds.add(kind)
                matched = True
        if not matched:
            other.add(urlparse(u).netloc or u)
    return sorted(kinds), sorted(other)


def score_answer(answer: str, expected: list[str], profile: Profile) -> dict[str, Any]:
    a = answer or ""
    said = URL_RE.sub(" ", a)  # a link to a page is not a claim
    found = {k: bool(re.search(profile.facts[k], a, re.I)) for k in expected if k in profile.facts}
    wrong = [k for k, rx in profile.wrong.items() if re.search(rx, said, re.I)]
    verify = [k for k, rx in profile.verify.items() if re.search(rx, said, re.I)]
    urls = extract_urls(answer or "")
    kinds, other = classify_sources(urls, profile)
    pts = sum(found.values()) / len(expected) if expected else 0.0
    if wrong:
        pts = 0.0  # a wrong identity poisons the whole answer
    return {
        "found": found,
        "wrong": wrong,
        "verify": verify,
        "sources": kinds,
        "other_sources": other,
        "urls": urls,
        "score": round(pts, 2),
    }
