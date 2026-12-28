# searchability-harness

Plug-and-play agentic searchability tests for a person or a brand.

Give it a **profile** (facts that should be findable, wrong claims, questions) and a **model + tools**
(search, fetch). It asks the questions through an agent that can call tools, scores each answer against
the fact sheet, and prints **insights + next steps** to improve how findable you are to web-searching AIs.

Pure Python stdlib. No packages to install. Works offline with a local corpus, and plugs into any real
model/search via shell commands.

## Run it

```bash
# offline demo (built-in fictional profile + corpus, no network)
python -m searchability demo

# self-test
python -m searchability check

# your own profile, offline corpus
python -m searchability run examples/demo_profile.json --corpus examples/demo_corpus.json --out reports

# real model + real search: each command reads stdin and prints JSON on stdout
python -m searchability run my_profile.json \
  --model-cmd  './my_model.sh' \
  --search-cmd './my_search.sh' \
  --fetch-cmd  './my_fetch.sh' \
  --history reports/history.jsonl
```

Reports are written to `reports/searchability-<date>.md` (override with `--out`).

## Plug points

| Command | stdin | stdout |
|---|---|---|
| `--model-cmd` | `{"messages": [...], "tools": [...]}` | `{"content": "...", "tool_calls": [{"name": "search", "arguments": {"query": "..."}}]}` |
| `--search-cmd` | the query text | `[{"url", "title", "snippet"}, ...]` |
| `--fetch-cmd` | the URL | `{"url", "title", "text"}` |

Any script that speaks this (e.g. a wrapper around `claude -p` with WebSearch/WebFetch, or a search API)
works. Without `--model-cmd` the built-in `HeuristicModel` is used (search the question, fetch top hits,
answer from them) — good for testing the pipeline offline.

## Profile format

See `examples/demo_profile.json`:

- `name`, `kind` (`person` or `brand`)
- `facts`: key -> regex the answer should match
- `wrong`: key -> regex for claims that must not appear (a wrong claim zeroes that answer's score)
- `verify`: key -> regex for claims to check by hand
- `source_kinds`: kind -> regex on URLs (e.g. `site`, `github`, `scholar`, `news`)
- `owned_sources`: kinds you control (never cited = an insight)
- `questions`: `[{"id", "q", "expect": [fact keys], "generic": bool}]` — `generic: true` means a
  no-name search a stranger would type

## Insights it produces

Rule-based, no LLM: wrong claims, missing facts, owned sources never cited, generic searches failing,
pages surfaced by tools but never cited, verify claims, empty searches, and score regressions vs history.

## Tests

```bash
python -m pytest -q
```
