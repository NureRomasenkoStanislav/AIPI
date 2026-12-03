"""Головний цикл ручного AI-агента: Observe -> Reason -> Act -> Evaluate."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from dispatcher import dispatch_action
from llm_client import decide_next_action, one_shot_answer
from schemas import AgentDecision, AgentState, TraceStep
from validator import validate_decision

DEFAULT_MAX_STEPS = int(os.getenv("MAX_STEPS", "6"))
DEFAULT_MAX_LLM_CALLS = int(os.getenv("MAX_LLM_CALLS", "8"))


def build_observation(state: AgentState, max_steps: int, max_llm_calls: int) -> str:
    """Формує структуроване спостереження зі стану агента для наступного кроку."""
    if state.facts_gathered:
        facts_block = "\n\n".join(
            f"[{key}]\n{value}" for key, value in state.facts_gathered.items()
        )
    else:
        facts_block = "Поки що немає зібраних фактів."

    if state.history:
        history_block = "\n".join(f"- {item}" for item in state.history)
    else:
        history_block = "- Кроків ще не було."

    return (
        f"ЦІЛЬ КОРИСТУВАЧА: {state.goal}\n"
        f"ПОТОЧНИЙ КРОК: {state.step + 1} із {max_steps} "
        f"(викликів LLM: {state.llm_calls}/{max_llm_calls})\n\n"
        f"ЗІБРАНІ ФАКТИ ІЗ СЕРЕДОВИЩА:\n{facts_block}\n\n"
        f"ІСТОРІЯ КРОКІВ ТА ПОМИЛОК:\n{history_block}\n\n"
        f"Обери наступну дію у JSON."
    )


def save_trace(state: AgentState, trace_dir: str | Path = "traces") -> Path:
    """Зберігає повне трасування виконання у JSON-файл."""
    out_dir = Path(trace_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"trace_{ts}.json"
    path.write_text(
        json.dumps(state.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def run_agent(
    goal: str,
    max_steps: int = DEFAULT_MAX_STEPS,
    max_llm_calls: int = DEFAULT_MAX_LLM_CALLS,
    decision_fn: Callable[[str], AgentDecision] = decide_next_action,
    save_to_disk: bool = True,
    trace_dir: str | Path = "traces",
) -> AgentState:
    """Виконує обмежений цикл Observe-Reason-Act-Evaluate до досягнення цілі або лімітів."""
    state = AgentState(goal=goal)

    while not state.done:
        if state.step >= max_steps:
            state.done = True
            state.stop_reason = "MAX_STEPS_REACHED"
            state.final_answer = (
                "Досягнуто ліміт кроків агента. Наявні факти:\n"
                + ("\n".join(state.facts_gathered.values()) or "Фактів не зібрано.")
            )
            break

        if state.llm_calls >= max_llm_calls:
            state.done = True
            state.stop_reason = "MAX_LLM_CALLS_REACHED"
            state.final_answer = (
                "Досягнуто ліміт викликів LLM. Наявні факти:\n"
                + ("\n".join(state.facts_gathered.values()) or "Фактів не зібрано.")
            )
            break

        # 1. OBSERVE
        observation = build_observation(state, max_steps=max_steps, max_llm_calls=max_llm_calls)
        state.step += 1

        # 2. REASON
        try:
            state.llm_calls += 1
            decision = decision_fn(observation)
        except Exception as exc:
            err = f"Помилка виклику/парсингу LLM: {exc}"
            state.history.append(f"Крок {state.step}: {err}")
            state.trace.append(
                TraceStep(
                    step=state.step,
                    llm_calls_used=state.llm_calls,
                    observation_in=observation,
                    decision=None,
                    validation_ok=False,
                    validation_error=err,
                    action_result=None,
                )
            )
            continue

        # 3. VALIDATE
        is_valid, validation_error = validate_decision(decision)
        if not is_valid:
            state.history.append(
                f"Крок {state.step}: Валідатор відхилив дію ({validation_error})."
            )
            state.trace.append(
                TraceStep(
                    step=state.step,
                    llm_calls_used=state.llm_calls,
                    observation_in=observation,
                    decision=decision.model_dump(),
                    validation_ok=False,
                    validation_error=validation_error,
                    action_result=None,
                )
            )
            continue

        # 4. ACT + EVALUATE
        if decision.action == "finish":
            answer = dispatch_action(decision)
            state.history.append(f"Крок {state.step}: Агент завершив роботу дією finish.")
            state.trace.append(
                TraceStep(
                    step=state.step,
                    llm_calls_used=state.llm_calls,
                    observation_in=observation,
                    decision=decision.model_dump(),
                    validation_ok=True,
                    validation_error=None,
                    action_result="FINISHED",
                )
            )
            state.done = True
            state.stop_reason = "finish"
            state.final_answer = answer
            break

        action_result = dispatch_action(decision)
        state.actions_executed += 1

        fact_key = f"{decision.action}:{decision.arguments.get('technique', '')}"
        state.facts_gathered[fact_key] = action_result
        state.history.append(
            f"Крок {state.step}: Виконано {decision.action}({decision.arguments}) "
            f"-> отримано результат ({len(action_result)} символів)."
        )
        state.trace.append(
            TraceStep(
                step=state.step,
                llm_calls_used=state.llm_calls,
                observation_in=observation,
                decision=decision.model_dump(),
                validation_ok=True,
                validation_error=None,
                action_result=action_result,
            )
        )

    if save_to_disk:
        save_trace(state, trace_dir=trace_dir)

    return state


def run_oneshot(goal: str) -> str:
    """Запускає базову лінію one-shot без циклу агента."""
    return one_shot_answer(goal)