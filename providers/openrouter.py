#!/usr/bin/env python3
"""Asks any model on OpenRouter, with OpenRouter's own web search. Question on stdin, answer on stdout.

OPENROUTER_API_KEY=... python providers/openrouter.py --model deepseek/deepseek-v4.1-flash-1214 < question.txt
Costs money: tokens plus a fee per search. The web search tool is in beta, so check it if this stops working:
https://openrouter.ai/docs/guides/features/server-tools/web-search
"""
import argparse, json, os, sys, urllib.error, urllib.request

SEARCH_TOOL = {"type": "openrouter:web_search"}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default="deepseek/deepseek-v4.1-flash-1214")
    p.add_argument("--max-tokens", type=int, default=3000)
    a = p.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        print("set OPENROUTER_API_KEY first", file=sys.stderr)
        return 2
    body = {"model": a.model, "max_output_tokens": a.max_tokens, "tools": [SEARCH_TOOL], "input": sys.stdin.read()}
    req = urllib.request.Request("https://openrouter.ai/api/v1/responses", json.dumps(body).encode(), {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        print(f"OpenRouter said {e.code}: {e.read()[:300].decode(errors='replace')}", file=sys.stderr)
        return 1
    parts = [c for o in d.get("output", []) if o.get("type") == "message" for c in o.get("content", []) if c.get("type") == "output_text"]
    text = "\n".join(c.get("text", "") for c in parts).strip()
    links = dict.fromkeys(n["url"] for c in parts for n in c.get("annotations", []) if n.get("url"))
    if not text:
        print("the model gave no answer", file=sys.stderr)
        return 1
    print(text)
    if links and "http" not in text:  # the model named no pages, so list the ones the search returned
        print("\nSources:\n" + "\n".join(links))
    print(f"cost: ${(d.get('usage') or {}).get('cost') or 0:.4f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
