from __future__ import annotations

from typing import Any

ALLOWED_ACTIONS = {"search_knowledge", "read_note", "finish"}


def validate_decision(decision: dict[str, Any]) -> tuple[bool, str | None]:
    action = decision.get("action")
    arguments = decision.get("arguments")

    if action not in ALLOWED_ACTIONS:
        return False, f"Невідома дія '{action}'. Дозволені дії: {sorted(ALLOWED_ACTIONS)}."

    if not isinstance(arguments, dict):
        return False, "Поле 'arguments' має бути словником (JSON-об'єктом)."

    if action == "search_knowledge":
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return False, "Дія 'search_knowledge' вимагає непорожній рядковий аргумент 'query'."
        tag = arguments.get("tag")
        if tag is not None and not isinstance(tag, str):
            return False, "Необов'язковий аргумент 'tag' має бути рядком або null."
        return True, None

    if action == "read_note":
        note_path = arguments.get("note_path")
        if not isinstance(note_path, str) or not note_path.strip():
            return False, "Дія 'read_note' вимагає непорожній рядковий аргумент 'note_path'."
        return True, None

    if action == "finish":
        answer = arguments.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            return False, "Дія 'finish' вимагає непорожній рядковий аргумент 'answer'."
        return True, None

    return False, f"Непідтримувана дія: {action}"