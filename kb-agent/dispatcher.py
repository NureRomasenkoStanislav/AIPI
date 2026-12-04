from __future__ import annotations

from typing import Any

from environment import KnowledgeEnvironment


def dispatch_action(
    env: KnowledgeEnvironment,
    action: str,
    arguments: dict[str, Any],
) -> str:
    if action == "search_knowledge":
        return env.search_knowledge(
            query=arguments["query"],
            tag=arguments.get("tag"),
        )
    if action == "read_note":
        return env.read_note(note_path=arguments["note_path"])
    raise ValueError(f"Неможливо виконати невідому дію: {action}")