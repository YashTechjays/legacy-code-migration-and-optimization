"""Workflow state: everything here is checkpointed (JSON-serialisable values only)."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class QAState(TypedDict, total=False):
    # input
    question: str
    project: str
    require_approval: bool
    reject_first: bool
    # planner
    plan: dict[str, Any]
    approved: bool
    memory: list[dict[str, Any]]  # entries recalled from the project's question memory
    # cartographer / contract
    briefing: Annotated[list[dict[str, Any]], operator.add]
    # answerer
    answer: str
    attempts: int
    accepted: bool
    problems: str
    citations: dict[str, Any]
    # accumulated across nodes (reducers append)
    evidence: Annotated[list[dict[str, Any]], operator.add]
    tool_calls: Annotated[list[dict[str, Any]], operator.add]
    worker_runs: Annotated[list[dict[str, Any]], operator.add]
    path: Annotated[list[str], operator.add]
