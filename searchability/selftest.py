"""Built-in self-test (python -m searchability check)."""
from __future__ import annotations

from .profile import Profile
from .scoring import score_answer


def self_test() -> None:
    profile = Profile(
        name="Test Person",
        facts={"school": r"example university", "papers": r"sigir|cikm", "github": r"github\.com/test-person(?![\w-])"},
        wrong={"film": r"imdb|sound department"},
        verify={"patent": r"patent"},
        source_kinds={"portfolio": r"test-person\.github\.io", "github": r"github\.com", "acm": r"acm\.org"},
        owned_sources=["portfolio", "github"],
    )
    good = (
        "Test Person studies at the Example University; papers at SIGIR.\nSources:\n"
        "https://test-person.github.io/\nhttps://dl.acm.org/doi/10.1145/x"
    )
    s = score_answer(good, ["school", "papers"], profile)
    assert s["score"] == 1.0 and s["sources"] == ["acm", "portfolio"] and not s["wrong"], s

    bad = "A namesake worked in the sound department (IMDb). https://www.imdb.com/name/nm1"
    s = score_answer(bad, ["school"], profile)
    assert s["score"] == 0.0 and s["wrong"] == ["film"], s

    s = score_answer("Test Person filed a patent.", ["school"], profile)
    assert s["verify"] == ["patent"] and s["score"] == 0.0, s

    assert score_answer("see github.com/test-person", ["github"], profile)["score"] == 1.0
    assert score_answer("see github.com/test-person-2", ["github"], profile)["score"] == 0.0
