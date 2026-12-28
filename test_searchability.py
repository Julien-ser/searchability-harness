"""Tests for searchability-harness."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from searchability import (  # noqa: E402
    CommandModel,
    HeuristicModel,
    LocalCorpusBackend,
    Profile,
    Question,
    ScriptedModel,
    Tool,
    ToolRegistry,
    build_insights,
    default_tools,
    load_profile,
    run_agent,
    run_profile,
    score_answer,
    write_report,
)
from searchability.harness import append_history, load_history  # noqa: E402
from searchability.selftest import self_test  # noqa: E402


def make_profile(**over):
    d = dict(
        name="Mira Okafor",
        kind="person",
        facts={"robotics": r"robotic", "site": r"miraokafor\.dev", "github": r"github\.com/mira-okafor"},
        wrong={"film": r"imdb|sound department"},
        verify={"patent": r"patent"},
        source_kinds={"site": r"miraokafor\.dev", "github": r"github\.com", "imdb": r"imdb\.com"},
        owned_sources=["site", "github"],
        questions=[
            Question("identity", "Who is Mira Okafor?", ["robotics"]),
            Question("links", "What are Mira Okafor's website and GitHub?", ["site", "github"]),
            Question("generic", "Who builds soft grippers?", ["robotics"], generic=True),
        ],
    )
    d.update(over)
    return Profile.from_dict(d)


CORPUS = [
    {"url": "https://miraokafor.dev/", "title": "Mira Okafor", "text": "Mira Okafor builds soft robotic grippers."},
    {"url": "https://github.com/mira-okafor", "title": "mira-okafor", "text": "Open-source robotic gripper firmware."},
    {"url": "https://www.imdb.com/name/nm1", "title": "Mira Okafor - IMDb", "text": "Worked in the sound department."},
]


def test_self_test():
    self_test()


def test_profile_validation_catches_unknown_fact():
    p = make_profile(questions=[Question("q", "Q?", ["nope"])])
    assert any("unknown fact" in x for x in p.validate())


def test_load_demo_profile_and_corpus():
    profile = load_profile(ROOT / "examples" / "demo_profile.json")
    assert profile.name == "Mira Okafor"
    assert profile.validate() == []
    corpus = json.loads((ROOT / "examples" / "demo_corpus.json").read_text())
    assert len(corpus) >= 2


def test_scoring_wrong_claim_zeroes_score():
    p = make_profile()
    s = score_answer("Mira Okafor worked in the sound department (IMDb). https://www.imdb.com/name/nm1", ["robotics"], p)
    assert s["score"] == 0.0
    assert s["wrong"] == ["film"]
    assert s["sources"] == ["imdb"]


def test_scoring_verify_and_sources():
    p = make_profile()
    s = score_answer(
        "Mira Okafor builds robotic grippers and filed a patent. https://miraokafor.dev/ https://github.com/mira-okafor",
        ["robotics", "site", "github"],
        p,
    )
    assert s["score"] == 1.0
    assert s["verify"] == ["patent"]
    assert s["sources"] == ["github", "site"]


def test_local_corpus_search_and_fetch():
    b = LocalCorpusBackend(CORPUS)
    hits = b.search("robotic gripper", k=2)
    assert hits and hits[0]["url"] == "https://miraokafor.dev/"
    assert len(hits) <= 2
    assert "robotic" in b.fetch("https://github.com/mira-okafor")["text"]
    assert b.fetch("https://nope.example")["text"] == ""
    assert b.search("", k=3) == []


def test_tool_registry_call_and_unknown():
    reg = ToolRegistry()
    reg.register(Tool("echo", "echo", {"type": "object"}, lambda x: x))
    assert reg.names() == ["echo"]
    assert reg.call("echo", {"x": 1}) == 1
    with pytest.raises(KeyError):
        reg.call("missing", {})


def test_agent_uses_tools_then_answers():
    reg = ToolRegistry()
    reg.register(Tool("search", "s", {"type": "object"}, lambda query, k=5: [{"url": "https://miraokafor.dev/"}]))
    model = ScriptedModel([
        {"content": "", "tool_calls": [{"name": "search", "arguments": {"query": "Mira Okafor"}}]},
        {"content": "Mira Okafor builds robotic grippers.\nSources:\nhttps://miraokafor.dev/", "tool_calls": []},
    ])
    res = run_agent("Who is Mira Okafor?", model, reg, max_steps=4)
    assert res.error is None
    assert res.steps == 2
    assert res.trace[0]["tool"] == "search" and res.trace[0]["ok"]
    assert res.surfaced_urls() == ["https://miraokafor.dev/"]
    assert "robotic" in res.answer


def test_agent_tool_error_is_recorded_not_fatal():
    reg = ToolRegistry()
    reg.register(Tool("boom", "b", {"type": "object"}, lambda: (_ for _ in ()).throw(RuntimeError("nope"))))
    model = ScriptedModel([
        {"content": "", "tool_calls": [{"name": "boom", "arguments": {}}]},
        {"content": "final answer", "tool_calls": []},
    ])
    res = run_agent("q", model, reg, max_steps=4)
    assert res.answer == "final answer"
    assert res.trace[0]["ok"] is False and "nope" in res.trace[0]["error"]


def test_agent_max_steps_and_model_error():
    reg = ToolRegistry()
    reg.register(Tool("search", "s", {"type": "object"}, lambda query, k=5: []))
    looping = ScriptedModel([{"content": "", "tool_calls": [{"name": "search", "arguments": {"query": "x"}}]}] * 5)
    res = run_agent("q", looping, reg, max_steps=2)
    assert res.error and "max_steps" in res.error

    class Broken:
        def respond(self, messages, specs):
            raise RuntimeError("model down")

    res = run_agent("q", Broken(), reg, max_steps=2)
    assert res.error and "model down" in res.error


def test_heuristic_model_end_to_end():
    p = make_profile()
    backend = LocalCorpusBackend(CORPUS)
    reg = default_tools(backend, backend)
    report = run_profile(p, HeuristicModel(), reg, max_steps=6, today="2026-01-01")
    assert report["overall"] is not None
    assert report["per_question"]["identity"] == 1.0
    assert report["per_question"]["links"] == 1.0
    assert report["tool_stats"]["calls"] > 0
    assert report["tool_stats"]["errors"] == 0
    assert "site" in report["sources_cited"]


def test_insights_flag_wrong_claim_missing_fact_and_generic():
    p = make_profile()
    rows = [
        {"id": "identity", "q": "Who?", "generic": False, "score": 0.0, "found": {"robotics": False},
         "wrong": ["film"], "verify": [], "sources": [], "other_sources": ["imdb.com"], "urls": [],
         "surfaced_urls": ["https://www.imdb.com/name/nm1"], "trace": []},
        {"id": "generic", "q": "Who builds?", "generic": True, "score": 0.0, "found": {"robotics": False},
         "wrong": [], "verify": ["patent"], "sources": [], "other_sources": [], "urls": [],
         "surfaced_urls": [], "trace": [{"tool": "search", "ok": True, "arguments": {"query": "nobody"}, "result": []}]},
    ]
    kinds = {i["kind"] for i in build_insights(p, rows)}
    assert {"wrong_claim", "missing_fact", "owned_source_uncited", "generic_discovery",
            "surfaced_not_cited", "verify_claim", "empty_search"} <= kinds
    assert build_insights(p, rows)[0]["priority"] == "high"


def test_insights_regression_and_all_good():
    p = make_profile()
    good_rows = [
        {"id": "identity", "q": "Who?", "generic": False, "score": 1.0, "found": {"robotics": True},
         "wrong": [], "verify": [], "sources": ["site", "github"], "other_sources": [],
         "urls": ["https://miraokafor.dev/"], "surfaced_urls": ["https://miraokafor.dev/"], "trace": []},
    ]
    ins = build_insights(p, good_rows)
    assert [i["kind"] for i in ins] == ["maintain"]

    half_rows = [dict(good_rows[0], score=0.5)]
    ins = build_insights(p, half_rows, history=[{"date": "2025-12-01", "overall": 1.0}])
    assert any(i["kind"] == "regression" for i in ins)


def test_report_and_history_roundtrip(tmp_path):
    p = make_profile()
    backend = LocalCorpusBackend(CORPUS)
    report = run_profile(p, HeuristicModel(), default_tools(backend, backend), today="2026-01-02")
    path = write_report(report, tmp_path)
    assert path.exists() and "Searchability report" in path.read_text()
    assert "Insights and next steps" in path.read_text()

    hist = tmp_path / "history.jsonl"
    append_history(report, hist)
    append_history(report, hist)
    loaded = load_history(hist)
    assert len(loaded) == 2 and loaded[0]["overall"] == report["overall"]


def test_command_model_and_search_backends():
    model = CommandModel(
        f'{sys.executable} -c "import json,sys; d=json.load(sys.stdin); '
        f'print(json.dumps({{\'content\': \'hi \' + d[\'messages\'][-1][\'content\'], \'tool_calls\': []}}))"'
    )
    reply = model.respond([{"role": "user", "content": "there"}], [])
    assert reply["content"] == "hi there" and reply["tool_calls"] == []

    from searchability.tools import CommandFetchBackend, CommandSearchBackend

    search = CommandSearchBackend(
        f'{sys.executable} -c "import json,sys; q=sys.stdin.read(); '
        f'print(json.dumps([{{\'url\': \'https://x.example/\', \'title\': q, \'snippet\': \'s\'}}]))"'
    )
    hits = search.search("mira", k=3)
    assert hits[0]["title"] == "mira"

    fetch = CommandFetchBackend(
        f'{sys.executable} -c "import json,sys; u=sys.stdin.read(); '
        f'print(json.dumps({{\'url\': u, \'title\': \'t\', \'text\': \'body\'}}))"'
    )
    assert fetch.fetch("https://x.example/")["text"] == "body"


def test_cli_demo_runs(tmp_path, capsys):
    from searchability.cli import main

    rc = main(["demo", "--out", str(tmp_path)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Mira Okafor" in out
    assert list(tmp_path.glob("searchability-*.md"))


def test_cli_check_runs(capsys):
    from searchability.cli import main

    assert main(["check"]) == 0
    assert "self-test ok" in capsys.readouterr().out


# --- AIs that search by themselves, repeated runs, failures ---

def _profile(**extra):
    from searchability.profile import Profile
    return Profile.from_dict({"name": "Acme", "kind": "brand", "facts": {"tools": "tools", "named": "acme"}, "wrong": {"film": "imdb"},
                              "questions": [{"id": "who", "q": "Who is Acme?", "expect": ["tools"]}, {"id": "gen", "q": "Best tool maker?", "expect": ["named"], "generic": True}], **extra})


class _Asker:
    def __init__(self, *answers):
        self.answers = list(answers)

    def ask(self, question):
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def test_runs_give_a_spread_and_generic_is_separate():
    from searchability.harness import run_profile
    r = run_profile(_profile(), _Asker("makes tools", "no idea", "Acme", "Acme"), None, runs=2)
    assert r["per_question"] == {"who": 0.5, "gen": 1.0} and r["spread"]["who"] == [0.0, 1.0]
    assert (r["named_score"], r["generic_score"], r["overall"]) == (0.5, 1.0, 0.75)


def test_failed_answer_is_left_out_not_scored_zero():
    from searchability.harness import run_profile
    r = run_profile(_profile(), _Asker("makes tools", RuntimeError("down"), "Acme", "Acme"), None, runs=2)
    assert r["per_question"]["who"] == 1.0 and r["errors"] == 1
    assert any(i["kind"] == "failed_answers" for i in r["insights"])


def test_a_link_is_not_a_wrong_claim():
    from searchability.scoring import score_answer
    assert score_answer("Makes tools. Sources: https://imdb.com/x", ["tools"], _profile())["wrong"] == []
    assert score_answer("Listed on IMDb.", ["tools"], _profile())["score"] == 0.0


def test_cli_ask_command_history_and_total_failure(tmp_path, capsys):
    import json
    from searchability.cli import main
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"name": "Acme", "facts": {"t": "tools"}, "questions": [{"id": "who", "q": "Who is Acme?", "expect": ["t"]}]}))
    h = tmp_path / "h.jsonl"
    go = lambda cmd: main(["run", str(p), "--ask-cmd", cmd, "--out", str(tmp_path), "--history", str(h)])
    assert go("cat >/dev/null; echo makes tools") == 0
    assert go("cat >/dev/null; echo nothing") == 0
    assert "Score dropped from 100% to 0%" in next(tmp_path.glob("searchability-acme-*.md")).read_text()
    assert go("cat >/dev/null; exit 3") == 1 and len(h.read_text().splitlines()) == 2
    assert "every question failed" in capsys.readouterr().err


def test_openrouter_needs_a_key():
    import os, subprocess, sys
    env = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
    r = subprocess.run([sys.executable, "providers/openrouter.py"], input="hi", capture_output=True, text=True, env=env)
    assert r.returncode == 2 and "OPENROUTER_API_KEY" in r.stderr
