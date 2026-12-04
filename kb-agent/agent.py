from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from dispatcher import dispatch_action
from environment import KnowledgeEnvironment
from llm_client import GeminiAgentClient
from validator import validate_decision


@dataclass
class TraceStep:
    step: int
    llm_calls_used: int
    observation_in: str
    decision: dict[str, Any]
    validation_ok: bool
    validation_error: str | None
    action_result: str | None


@dataclass
class AgentRunResult:
    goal: str
    final_answer: str
    stop_reason: str
    steps: int
    llm_calls: int
    actions_executed: int
    elapsed_sec: float
    facts_gathered: list[str] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)


def build_observation(
    goal: str,
    step: int,
    max_steps: int,
    facts: list[str],
    history: list[str],
) -> str:
    facts_block = "\n\n".join(facts) if facts else "Поки що немає зібраних фактів."
    hist_block = "\n".join(history) if history else "Кроків ще не було."
    return (
        f"ЦІЛЬ КОРИСТУВАЧА: {goal}\n"
        f"ПОТОЧНИЙ КРОК: {step} із {max_steps}\n\n"
        f"ЗІБРАНІ ФРАГМЕНТИ ТА НОТАТКИ:\n{facts_block}\n\n"
        f"ІСТОРІЯ КРОКІВ ТА ПОМИЛОК:\n{hist_block}\n\n"
        "Обери наступну дію у форматі JSON."
    )


def run_agent(
    goal: str,
    env: KnowledgeEnvironment,
    llm: GeminiAgentClient,
    max_steps: int = 6,
    max_llm_calls: int = 8,
    traces_dir: str | Path | None = "traces",
) -> AgentRunResult:
    start_ts = time.perf_counter()
    facts: list[str] = []
    history: list[str] = []
    trace: list[TraceStep] = []
    llm_calls = 0
    actions_executed = 0
    final_answer = ""
    stop_reason = "MAX_STEPS_REACHED"

    for step in range(1, max_steps + 1):
        if llm_calls >= max_llm_calls:
            stop_reason = "MAX_LLM_CALLS_REACHED"
            break

        obs = build_observation(goal, step, max_steps, facts, history)
        decision = llm.decide_next_action(obs)
        llm_calls += 1

        ok, err = validate_decision(decision)
        if not ok:
            history.append(f"Крок {step}: Помилка валідації -> {err}")
            trace.append(
                TraceStep(
                    step=step,
                    llm_calls_used=llm_calls,
                    observation_in=obs,
                    decision=decision,
                    validation_ok=False,
                    validation_error=err,
                    action_result=None,
                )
            )
            continue

        action = decision["action"]
        args = decision["arguments"]

        if action == "finish":
            final_answer = args["answer"].strip()
            stop_reason = "finish"
            history.append(f"Крок {step}: Агент завершив роботу дією finish.")
            trace.append(
                TraceStep(
                    step=step,
                    llm_calls_used=llm_calls,
                    observation_in=obs,
                    decision=decision,
                    validation_ok=True,
                    validation_error=None,
                    action_result=final_answer,
                )
            )
            break

        result = dispatch_action(env, action, args)
        actions_executed += 1
        facts.append(f"[Крок {step} | {action}({args})]\n{result}")
        history.append(f"Крок {step}: Виконано {action}({args}) -> отримано {len(result)} символів.")
        trace.append(
            TraceStep(
                step=step,
                llm_calls_used=llm_calls,
                observation_in=obs,
                decision=decision,
                validation_ok=True,
                validation_error=None,
                action_result=result,
            )
        )

    if not final_answer:
        final_answer = "Не вдалося сформувати остаточну відповідь у межах ліміту кроків."

    elapsed = round(time.perf_counter() - start_ts, 2)
    run_res = AgentRunResult(
        goal=goal,
        final_answer=final_answer,
        stop_reason=stop_reason,
        steps=len(trace),
        llm_calls=llm_calls,
        actions_executed=actions_executed,
        elapsed_sec=elapsed,
        facts_gathered=facts,
        trace=trace,
    )

    if traces_dir is not None:
        tdir = Path(traces_dir)
        tdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        out_file = tdir / f"trace_{stamp}.json"
        out_file.write_text(
            json.dumps(asdict(run_res), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return run_res