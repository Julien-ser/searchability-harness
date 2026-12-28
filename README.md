# searchability-harness

What does an AI say when someone asks it about you, or your brand?

People now ask an assistant instead of clicking through links. This tool asks a web-searching AI a fixed list of questions, checks each answer against facts **you** wrote down, and tells you what's missing and which pages the AI relied on. It's free, runs on your computer, and needs only Python 3.10+.

```bash
python -m searchability demo     # made-up person, no internet, no key
```

## Test yourself with a real AI

1. Copy `examples/brand_zotero.json` and fill in your name, facts and questions.
2. Pick an AI that can search the web:

```bash
# Claude Code, using your own login
python -m searchability run me.json --ask-cmd providers/claude.sh --runs 3 --history history.jsonl

# any model on OpenRouter (costs money: tokens plus a fee per search)
export OPENROUTER_API_KEY=...
python -m searchability run me.json --ask-cmd "python providers/openrouter.py --model MODEL" --runs 3
```

Any other AI works too: `--ask-cmd` is a command that reads a question on stdin and prints the answer. You can also bring a model and search tool separately with `--model-cmd`, `--search-cmd` and `--fetch-cmd`.

The report lands in `reports/`: a score per question, missing facts, wrong claims, pages cited and next steps.

## The profile

| Field | What it is |
|---|---|
| `facts` | Things a good answer should contain, as regular expressions |
| `wrong` | Claims that must not appear, like facts about someone with your name. One of these makes the answer 0 |
| `verify` | Claims you want to check by hand |
| `questions` | What to ask, and which facts you expect. `generic: true` means your name isn't in the question |
| `source_kinds`, `owned_sources` | How to recognize sites, and which ones are yours |

Include some `generic` questions, like "best X in Y". They're the hardest and the most useful, because strangers don't know your name yet. They get their own score.

## Read the score carefully

- **Answers change between runs.** The same questions can score very differently a day later. Use `--runs 3` or more and look at the lowest and highest, not one number.
- **It checks words, not meaning.** A fact worded in a way your pattern doesn't expect counts as missing.
- **Which pages get cited** often tells you more than the score.
- **Next steps come from simple rules.** They're suggestions, not proven fixes.
- Failed answers are left out of the score, never counted as 0.
- The commands you pass run in your shell, so only use ones you trust.

## How it was made

An AI coding agent wrote the first version in a locked container with no internet, based on a test I'd been running on myself. A second AI reviewed it, then it was fixed and tested against a real AI and live search.

## Tests

```bash
pip install pytest && python -m pytest -q
```

MIT license.
