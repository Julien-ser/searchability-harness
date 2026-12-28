"""searchability-harness: plug-and-play agentic searchability tests for a person or brand."""
from .agent import AgentResult, CommandModel, HeuristicModel, ScriptedModel, run_agent
from .harness import append_history, load_history, run_profile, write_report
from .insights import build_insights
from .profile import Profile, Question, load_profile
from .scoring import extract_urls, score_answer
from .tools import (
    CommandFetchBackend,
    CommandSearchBackend,
    LocalCorpusBackend,
    Tool,
    ToolRegistry,
    default_tools,
)

__all__ = [
    "AgentResult", "CommandModel", "HeuristicModel", "ScriptedModel", "run_agent",
    "append_history", "load_history", "run_profile", "write_report",
    "build_insights", "Profile", "Question", "load_profile",
    "extract_urls", "score_answer",
    "CommandFetchBackend", "CommandSearchBackend", "LocalCorpusBackend",
    "Tool", "ToolRegistry", "default_tools",
]
