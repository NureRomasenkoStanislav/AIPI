"""Точка входу CLI для запуску власного агента або базової лінії one-shot."""

from __future__ import annotations

import argparse
import time

from agent import run_agent
from llm_client import one_shot_answer


def main() -> None:
    parser = argparse.ArgumentParser(description="Лабораторна робота №1: власний AI-агент (варіант 12)")
    parser.add_argument("query", type=str, help="Запит користувача")
    parser.add_argument(
        "--mode",
        choices=["agent", "oneshot"],
        default="agent",
        help="Режим роботи: agent (цикл OR-A-E) або oneshot (одиничний виклик LLM)",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    if args.mode == "oneshot":
        answer = one_shot_answer(args.query)
        elapsed = time.perf_counter() - t0
        print(f"ONE-SHOT ВІДПОВІДЬ (час: {elapsed:.2f} с, викликів LLM: 1)")
        print(answer)
        return

    state = run_agent(args.query)
    elapsed = time.perf_counter() - t0
    print(f"АГЕНТ ЗАВЕРШИВ РОБОТУ (кроків: {state.step}, викликів LLM: {state.llm_calls}, час: {elapsed:.2f} с)")
    print(f"Причина зупинки: {state.stop_reason}")
    print("\nФІНАЛЬНА ВІДПОВІДЬ")
    print(state.final_answer)


if __name__ == "__main__":
    main()