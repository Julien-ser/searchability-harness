# searchability-harness — plan

Generalize "how searchable am I?" tests into a plug-and-play agentic harness:
give it a profile (person or brand) + a model + search/fetch tools; it asks fixed
questions, lets the agent call tools, scores answers against a fact sheet, and
emits insights + next steps to improve agentic searchability.

Pure Python stdlib. No network needed: offline demo uses a local corpus + a
deterministic heuristic model. Real use plugs in a CLI model/search command.

## Files and exact names

- `searchability/profile.py`
  - `Question(id, q, expect, generic=False)`
  - `Profile(name, kind, facts, wrong, verify, questions, source_kinds, owned_sources)`
  - `Profile.from_dict(d)`, `load_profile(path)`
- `searchability/tools.py`
  - `Tool(name, description, parameters, fn)`
  - `ToolRegistry`: `.register(tool)`, `.specs()`, `.call(name, arguments)`, `.names()`
  - `LocalCorpusBackend(docs)` — `.search(query, k=5)`, `.fetch(url)`; docs = `[{"url","title","text"}]`
  - `CommandSearchBackend(cmd)`, `CommandFetchBackend(cmd)` — shell out, expect JSON
  - `default_tools(search_backend, fetch_backend)` -> `ToolRegistry` with tools `"search"` and `"fetch"`
- `searchability/agent.py`
  - `AgentResult(answer, trace, steps, error)`
  - `run_agent(question, model, registry, max_steps=6) -> AgentResult`
  - Models: `ScriptedModel(responses)`, `HeuristicModel()`, `CommandModel(cmd)`
    each has `.respond(messages, tool_specs) -> {"content": str, "tool_calls": [{"name","arguments"}]}`
- `searchability/scoring.py`
  - `extract_urls(text)`, `score_answer(answer, expected, profile) -> dict`
    keys: `found, wrong, verify, sources, other_sources, score`
- `searchability/insights.py`
  - `build_insights(profile, rows, history=None) -> list[dict]`
    each insight: `{"priority": "high|medium|low", "kind": str, "message": str, "evidence": dict}`
- `searchability/harness.py`
  - `run_profile(profile, model, registry, max_steps=6, today=None) -> report dict`
  - `write_report(report, out_dir) -> Path` (markdown `searchability-<date>.md`)
  - `append_history(report, history_path)`
  - report keys: `date, profile, overall, per_question, sources_cited, sources_surfaced, wrong, verify, insights, tool_stats, rows`
- `searchability/cli.py` + `searchability/__main__.py`
  - `python -m searchability demo` (offline, built-in demo profile + corpus)
  - `python -m searchability run <profile.json> [--corpus c.json] [--out DIR] [--model-cmd CMD] [--search-cmd CMD] [--fetch-cmd CMD] [--max-steps N]`
  - `python -m searchability check` (self-test)
- `examples/demo_profile.json`, `examples/demo_corpus.json` — fictional brand/person
- `test_searchability.py` — pytest
- `README.md`

## Key decisions

- Scoring mirrors the vault's findability idea: regex facts, wrong claims zero the
  score, verify claims flagged, cited URLs bucketed by `source_kinds`.
- Insights are rule-based (no LLM): wrong claims, missing facts, owned sources
  never cited, generic questions failing, empty tool searches, verify claims,
  score regression vs history.
- Tool trace records every call; `sources_surfaced` = URLs returned by tools,
  `sources_cited` = URLs in the final answer. Gap between them is an insight.
- `CommandModel`/`CommandSearchBackend`/`CommandFetchBackend` take a shell command;
  prompt/query goes on stdin, JSON expected on stdout. That is the plug point for
  `claude -p` or any search API script.
