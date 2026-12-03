"""Компонент взаємодії з Gemini API для агента та базової лінії one-shot."""

from __future__ import annotations

import json
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

from schemas import AgentDecision, LLMRawDecision

load_dotenv(dotenv_path="../.env")
load_dotenv()

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

SYSTEM_INSTRUCTION = """Ти — спеціалізований AI-агент із предметної області «Прийоми рефакторингу» (за М. Фаулером).
Твоє завдання — відповідати на запити користувача, спираючись ВИКЛЮЧНО на перевірені факти із середовища.

Доступні дії (білий список):
1. lookup_refactoring — отримати перевірений опис прийому рефакторингу з каталогу (передай аргумент technique).
   Доступні ключі: extract_method, inline_method, move_method, rename_variable, replace_conditional_with_polymorphism, introduce_parameter_object, encapsulate_variable.
2. get_inverse_refactoring — дізнатися зворотний (протилежний) прийом рефакторингу (передай аргумент technique).
3. finish — завершити роботу і надати фінальну структуровану відповідь українською мовою (передай аргумент answer).

Правила роботи:
- Перед наданням відповіді про будь-який прийом рефакторингу обов'язково виклич lookup_refactoring для кожного згаданого прийому.
- Не повторюй виклик дії з тим самим аргументом, якщо результат вже є у спостереженнях.
- Якщо інструмент повернув NOT_FOUND або запит виходить за межі наявного каталогу — чесно повідом про відсутність факту у базі знань через finish, не вигадуй неіснуючих фактів.
- Повертай відповідь СУВОРО у форматі JSON з полями: action, arguments, decision_summary.
"""


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Не знайдено GEMINI_API_KEY у змінних середовища або файлі .env.")
    return genai.Client(api_key=api_key)


def decide_next_action(observation: str, model: str = DEFAULT_MODEL) -> AgentDecision:
    """Приймає рішення на основі поточного спостереження з використанням Structured Outputs."""
    client = _get_client()
    response = client.models.generate_content(
        model=model,
        contents=observation,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=LLMRawDecision,
        ),
    )
    if not response.text:
        raise ValueError("Порожня відповідь від Gemini API.")
    raw = LLMRawDecision.model_validate(json.loads(response.text))
    clean_args = {k: v for k, v in raw.arguments.model_dump().items() if v is not None}
    return AgentDecision(
        action=raw.action,
        arguments=clean_args,
        decision_summary=raw.decision_summary,
    )


def one_shot_answer(goal: str, model: str = DEFAULT_MODEL) -> str:
    """Базова лінія: одиничний прямий виклик LLM без доступу до інструментів і середовища."""
    client = _get_client()
    response = client.models.generate_content(
        model=model,
        contents=f"Дай стислу та точну відповідь українською мовою на запит з інженерії ПЗ:\n{goal}",
        config=types.GenerateContentConfig(temperature=0.3),
    )
    return response.text or ""