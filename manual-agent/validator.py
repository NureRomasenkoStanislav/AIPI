"""Валідатор рішень агента з білим списком дій та перевіркою аргументів."""

from __future__ import annotations

from schemas import AgentDecision

ALLOWED_ACTIONS: dict[str, set[str]] = {
    "lookup_refactoring": {"technique"},
    "get_inverse_refactoring": {"technique"},
    "finish": {"answer"},
}


def validate_decision(decision: AgentDecision) -> tuple[bool, str | None]:
    """Перевіряє, чи входить дія у білий список і чи коректні її аргументи."""
    action = decision.action.strip()
    if action not in ALLOWED_ACTIONS:
        allowed_str = ", ".join(sorted(ALLOWED_ACTIONS.keys()))
        return False, f"Невідома або заборонена дія '{action}'. Дозволені дії: {allowed_str}."

    required_keys = ALLOWED_ACTIONS[action]
    actual_keys = set(decision.arguments.keys())
    if actual_keys != required_keys:
        return (
            False,
            f"Некоректний набір аргументів для дії '{action}'. "
            f"Очікується {sorted(required_keys)}, отримано {sorted(actual_keys)}.",
        )

    for key in required_keys:
        val = decision.arguments.get(key)
        if not isinstance(val, str) or not val.strip():
            return False, f"Аргумент '{key}' для дії '{action}' має бути непорожнім рядком."

    return True, None