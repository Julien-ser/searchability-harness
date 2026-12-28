"""Profile: the fact sheet + questions that define what "searchable" means for a person or brand."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Question:
    id: str
    q: str
    expect: list[str] = field(default_factory=list)
    generic: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any] | "Question") -> "Question":
        if isinstance(d, Question):
            return d
        return cls(
            id=str(d["id"]),
            q=str(d["q"]),
            expect=list(d.get("expect", [])),
            generic=bool(d.get("generic", False)),
        )


@dataclass
class Profile:
    name: str
    kind: str = "person"  # "person" or "brand"
    facts: dict[str, str] = field(default_factory=dict)  # key -> regex
    wrong: dict[str, str] = field(default_factory=dict)  # key -> regex
    verify: dict[str, str] = field(default_factory=dict)  # key -> regex
    questions: list[Question] = field(default_factory=list)
    source_kinds: dict[str, str] = field(default_factory=dict)  # kind -> regex on URL
    owned_sources: list[str] = field(default_factory=list)  # kinds you control

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Profile":
        return cls(
            name=str(d["name"]),
            kind=str(d.get("kind", "person")),
            facts=dict(d.get("facts", {})),
            wrong=dict(d.get("wrong", {})),
            verify=dict(d.get("verify", {})),
            questions=[Question.from_dict(q) for q in d.get("questions", [])],
            source_kinds=dict(d.get("source_kinds", {})),
            owned_sources=list(d.get("owned_sources", [])),
        )

    def validate(self) -> list[str]:
        """Return a list of problems; empty means the profile is usable."""
        problems: list[str] = []
        if not self.name.strip():
            problems.append("profile has no name")
        if not self.questions:
            problems.append("profile has no questions")
        seen: set[str] = set()
        for q in self.questions:
            if q.id in seen:
                problems.append(f"duplicate question id: {q.id}")
            seen.add(q.id)
            for key in q.expect:
                if key not in self.facts:
                    problems.append(f"question {q.id} expects unknown fact: {key}")
        for key, rx in {**self.facts, **self.wrong, **self.verify}.items():
            try:
                re.compile(rx, re.I)
            except re.error as e:
                problems.append(f"bad regex for {key}: {e}")
        return problems


def load_profile(path: str | Path) -> Profile:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    profile = Profile.from_dict(data)
    problems = profile.validate()
    if problems:
        raise ValueError("invalid profile: " + "; ".join(problems))
    return profile
