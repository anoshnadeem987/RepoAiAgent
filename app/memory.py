from __future__ import annotations

from typing import Any, Dict, List


# Simple in-process memory structures. No global risk score or shared analysis state.

SESSION_MEMORY: Dict[str, List[Dict[str, str]]] = {}
REPORT_MEMORY: Dict[str, Dict[str, Any]] = {}
ANALYSIS_MEMORY: Dict[str, Dict[str, Any]] = {}
INGESTED_REPOS: set[str] = set()


def add_message(session_id: str, role: str, content: str) -> None:
    messages = SESSION_MEMORY.setdefault(session_id, [])
    messages.append({"role": role, "content": content})


def get_session_history(session_id: str) -> List[Dict[str, str]]:
    return SESSION_MEMORY.get(session_id, [])


def store_report(repo: str, report: Dict[str, Any]) -> None:
    REPORT_MEMORY[repo] = report


def get_report(repo: str) -> Dict[str, Any] | None:
    return REPORT_MEMORY.get(repo)


def store_analysis(key: str, analysis_result: Dict[str, Any]) -> None:
    """Store unified analysis result. key = repo name or 'snippet:{session_id}'."""
    ANALYSIS_MEMORY[key] = analysis_result


def get_analysis(key: str) -> Dict[str, Any] | None:
    return ANALYSIS_MEMORY.get(key)


def clear_repo_analysis(repo: str) -> None:
    """Clear stored report and analysis for a repo (e.g. when re-ingesting)."""
    REPORT_MEMORY.pop(repo, None)
    ANALYSIS_MEMORY.pop(repo, None)


def register_repo(repo: str) -> None:
    INGESTED_REPOS.add(repo)


def list_repos() -> list[str]:
    return sorted(INGESTED_REPOS)

