"""Диспетчер детермінованих дій середовища."""

from __future__ import annotations

from environment import get_inverse_refactoring, lookup_refactoring
from schemas import AgentDecision


def dispatch_action(decision: AgentDecision) -> str:
    """Виконує валідовану дію та повертає нове спостереження із середовища."""
    action = decision.action.strip()
    if action == "lookup_refactoring":
        return lookup_refactoring(technique=decision.arguments["technique"])
    if action == "get_inverse_refactoring":
        return get_inverse_refactoring(technique=decision.arguments["technique"])
    if action == "finish":
        return decision.arguments["answer"]
    raise ValueError(f"Непідтримувана дія у диспетчері: {action}")