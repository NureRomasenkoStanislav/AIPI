from __future__ import annotations

import sys

from agent import run_agent
from environment import KnowledgeEnvironment
from llm_client import GeminiAgentClient


def main() -> None:
    goal = (
        " ".join(sys.argv[1:]).strip()
        if len(sys.argv) > 1
        else "Який рефакторинг усуває Feature Envy і який принцип SOLID він відновлює?"
    )
    env = KnowledgeEnvironment()
    llm = GeminiAgentClient()
    res = run_agent(goal=goal, env=env, llm=llm)
    print(f"АГЕНТ ЗАВЕРШИВ РОБОТУ (кроків: {res.steps}, викликів LLM: {res.llm_calls}, час: {res.elapsed_sec} с)")
    print(f"Причина зупинки: {res.stop_reason}\n")
    print("ФІНАЛЬНА ВІДПОВІДЬ:")
    print(res.final_answer)


if __name__ == "__main__":
    main()