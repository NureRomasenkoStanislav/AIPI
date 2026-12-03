"""Схеми стану агента та контракту рішення LLM."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ActionArguments(BaseModel):
    """Типізовані аргументи дій (сумісно з Gemini Developer API response_schema)."""

    technique: str | None = Field(
        default=None,
        description="Ідентифікатор прийому рефакторингу (для lookup_refactoring та get_inverse_refactoring)",
    )
    answer: str | None = Field(
        default=None,
        description="Фінальна відповідь користувачу (лише для дії finish)",
    )


class AgentDecision(BaseModel):
    """Структуроване рішення, яке повертає модель на кожному кроці циклу."""

    action: str = Field(..., description="Назва дії з білого списку: lookup_refactoring, get_inverse_refactoring або finish")
    arguments: dict[str, Any] = Field(default_factory=dict, description="Аргументи вибраної дії")
    decision_summary: str = Field(..., description="Коротке обґрунтування вибору дії на поточному кроці")


class LLMRawDecision(BaseModel):
    """Схема для Structured Outputs Gemini API (без вільних dict/additionalProperties)."""

    action: str = Field(..., description="Назва дії: lookup_refactoring, get_inverse_refactoring або finish")
    arguments: ActionArguments = Field(..., description="Об'єкт аргументів вибраної дії")
    decision_summary: str = Field(..., description="Коротке обґрунтування вибору дії на поточному кроці")


class TraceStep(BaseModel):
    """Запис одного кроку виконання у трасуванні."""

    step: int
    llm_calls_used: int
    observation_in: str
    decision: dict[str, Any] | None = None
    validation_ok: bool
    validation_error: str | None = None
    action_result: str | None = None


class AgentState(BaseModel):
    """Повний поточний стан агента у циклі Observe-Reason-Act-Evaluate."""

    goal: str
    step: int = 0
    llm_calls: int = 0
    actions_executed: int = 0
    facts_gathered: dict[str, str] = Field(default_factory=dict)
    history: list[str] = Field(default_factory=list)
    trace: list[TraceStep] = Field(default_factory=list)
    done: bool = False
    final_answer: str | None = None
    stop_reason: str | None = None