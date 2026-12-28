"""CLI: python -m searchability demo | run <profile.json> | check"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import CommandModel, HeuristicModel
from .harness import append_history, load_history, run_profile, write_report
from .profile import load_profile
from .tools import CommandFetchBackend, CommandSearchBackend, LocalCorpusBackend, default_tools

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def _demo_paths() -> tuple[Path, Path]:
    return ROOT / "examples" / "demo_profile.json", ROOT / "examples" / "demo_corpus.json"


def cmd_demo(args: argparse.Namespace) -> int:
    profile_path, corpus_path = _demo_paths()
    profile = load_profile(profile_path)
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    backend = LocalCorpusBackend(corpus)
    registry = default_tools(backend, backend)
    report = run_profile(profile, HeuristicModel(), registry, max_steps=args.max_steps)
    out_dir = Path(args.out) if args.out else ROOT / "reports"
    path = write_report(report, out_dir)
    print(json.dumps({k: report[k] for k in ("date", "profile", "overall", "sources_cited", "wrong")}, indent=2))
    print(f"report: {path}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    profile = load_profile(args.profile)
    if args.corpus:
        corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8"))
        backend = LocalCorpusBackend(corpus)
        search_backend = fetch_backend = backend
    else:
        if not args.search_cmd:
            print("error: give --corpus or --search-cmd", file=sys.stderr)
            return 2
        search_backend = CommandSearchBackend(args.search_cmd)
        fetch_backend = CommandFetchBackend(args.fetch_cmd) if args.fetch_cmd else search_backend
    registry = default_tools(search_backend, fetch_backend)
    model = CommandModel(args.model_cmd) if args.model_cmd else HeuristicModel()
    report = run_profile(profile, model, registry, max_steps=args.max_steps)
    out_dir = Path(args.out) if args.out else ROOT / "reports"
    path = write_report(report, out_dir)
    if args.history:
        append_history(report, args.history)
    print(json.dumps({k: report[k] for k in ("date", "profile", "overall", "sources_cited", "wrong")}, indent=2))
    print(f"report: {path}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    from .selftest import self_test

    self_test()
    print("self-test ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="searchability", description="Agentic searchability harness")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("demo", help="run the offline demo profile")
    d.add_argument("--out", default=None)
    d.add_argument("--max-steps", type=int, default=6)
    d.set_defaults(fn=cmd_demo)

    r = sub.add_parser("run", help="run a profile")
    r.add_argument("profile")
    r.add_argument("--corpus", default=None, help="JSON list of docs for offline search")
    r.add_argument("--search-cmd", default=None, help="shell command: query on stdin -> JSON results")
    r.add_argument("--fetch-cmd", default=None, help="shell command: url on stdin -> JSON page")
    r.add_argument("--model-cmd", default=None, help="shell command: JSON messages on stdin -> JSON reply")
    r.add_argument("--out", default=None)
    r.add_argument("--history", default=None)
    r.add_argument("--max-steps", type=int, default=6)
    r.set_defaults(fn=cmd_run)

    c = sub.add_parser("check", help="run the built-in self-test")
    c.set_defaults(fn=cmd_check)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
