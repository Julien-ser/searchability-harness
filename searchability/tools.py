"""Tools the agent may call: search + fetch, backed by a local corpus or a shell command."""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]

    def spec(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return list(self._tools)

    def specs(self) -> list[dict[str, Any]]:
        return [t.spec() for t in self._tools.values()]

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        if name not in self._tools:
            raise KeyError(f"unknown tool: {name}")
        return self._tools[name].fn(**(arguments or {}))


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1]


class LocalCorpusBackend:
    """Offline search over a list of {"url", "title", "text"} docs."""

    def __init__(self, docs: list[dict[str, str]]) -> None:
        self.docs = list(docs)

    def search(self, query: str, k: int = 5) -> list[dict[str, str]]:
        want = set(_tokens(query))
        if not want:
            return []
        scored = []
        for d in self.docs:
            hay = _tokens(d.get("title", "") + " " + d.get("text", ""))
            if not hay:
                continue
            hits = sum(1 for t in hay if any(t.startswith(w) or w.startswith(t) for w in want if len(w) > 3) or t in want)
            if hits:
                scored.append((hits, d))
        scored.sort(key=lambda x: -x[0])
        return [
            {"url": d["url"], "title": d.get("title", ""), "snippet": d.get("text", "")[:240]}
            for _, d in scored[: max(1, int(k))]
        ]

    def fetch(self, url: str) -> dict[str, str]:
        for d in self.docs:
            if d["url"] == url:
                return {"url": url, "title": d.get("title", ""), "text": d.get("text", "")}
        return {"url": url, "title": "", "text": "", "error": "not found"}


class CommandSearchBackend:
    """Shell out for search: query on stdin, JSON list of results on stdout."""

    def __init__(self, cmd: str, timeout: int = 120) -> None:
        self.cmd = cmd
        self.timeout = timeout

    def search(self, query: str, k: int = 5) -> list[dict[str, str]]:
        r = subprocess.run(
            self.cmd, shell=True, input=query, capture_output=True, text=True, timeout=self.timeout
        )
        if r.returncode != 0:
            raise RuntimeError(f"search command failed: {r.stderr.strip()[:200]}")
        data = json.loads(r.stdout or "[]")
        if isinstance(data, dict):
            data = data.get("results", [])
        return list(data)[: max(1, int(k))]


class CommandFetchBackend:
    """Shell out for fetch: URL on stdin, JSON {"url","title","text"} on stdout."""

    def __init__(self, cmd: str, timeout: int = 120) -> None:
        self.cmd = cmd
        self.timeout = timeout

    def fetch(self, url: str) -> dict[str, str]:
        r = subprocess.run(
            self.cmd, shell=True, input=url, capture_output=True, text=True, timeout=self.timeout
        )
        if r.returncode != 0:
            raise RuntimeError(f"fetch command failed: {r.stderr.strip()[:200]}")
        return json.loads(r.stdout or "{}")


def default_tools(search_backend: Any, fetch_backend: Any) -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        Tool(
            name="search",
            description="Search the web for pages about a query. Returns url, title, snippet.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to search for"},
                    "k": {"type": "integer", "description": "How many results", "default": 5},
                },
                "required": ["query"],
            },
            fn=search_backend.search,
        )
    )
    reg.register(
        Tool(
            name="fetch",
            description="Fetch the full text of a page by URL.",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Page URL"}},
                "required": ["url"],
            },
            fn=fetch_backend.fetch,
        )
    )
    return reg
