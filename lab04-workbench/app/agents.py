from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm

from app.schemas import (
    PostmortemDraft,
    ReviewVerdict,
    RootCauseOutput,
    TimelineOutput,
)


def build_agents(model: BaseLlm | str) -> dict[str, LlmAgent]:
    """Створює 4 спеціалізованих LLM-агенти зі строгими Pydantic-схемами виходу."""

    timeline_builder = LlmAgent(
        name="timeline_builder",
        model=model,
        description="Відновлює строго впорядковану хронологію подій інциденту за логами.",
        instruction=(
            "Ти — інженер SRE з аналізу хронології інцидентів.\n"
            "Проаналізуй вхідний журнал інциденту нижче та виділи від 2 до 12 ключових подій.\n"
            "Правила:\n"
            "1) Події у списку events ОБОВ'ЯЗКОВО мають бути відсортовані за зростанням timestamp.\n"
            "2) Не вигадуй події чи час, яких немає у журналі.\n"
            "3) Оціни затримку виявлення (detection_delay_minutes) та тривалість усунення (mitigation_duration_minutes).\n\n"
            "Журнал інциденту:\n{incident_log}"
        ),
        output_schema=TimelineOutput,
        output_key="timeline_data",
        include_contents="none",
    )

    root_cause_analyst = LlmAgent(
        name="root_cause_analyst",
        model=model,
        description="Визначає першопричину інциденту методом 5 чому та супутні фактори.",
        instruction=(
            "Ти — головний інженер із надійності (Principal SRE) з пошуку першопричин (RCA).\n"
            "На основі журналу інциденту визнач:\n"
            "1) Головну технічну першопричину (primary_root_cause);\n"
            "2) Ланцюжок аналізу «5 чому» (five_whys: від 3 до 5 послідовних кроків причинно-наслідкового зв'язку);\n"
            "3) Супутні фактори (contributing_factors) та перелік зачеплених сервісів (affected_services).\n\n"
            "Журнал інциденту:\n{incident_log}"
        ),
        output_schema=RootCauseOutput,
        output_key="root_cause_data",
        include_contents="none",
    )

    postmortem_writer = LlmAgent(
        name="postmortem_writer",
        model=model,
        description="Складає структурований постмортем-звіт з урахуванням контексту бази знань.",
        instruction=(
            "Ти — технічний лід SRE, який оформлює офіційний Postmortem-звіт після інциденту.\n"
            "Використай результати аналізу хронології, першопричини, рекомендації з бази знань "
            "та зауваження попередньої перевірки (якщо це повторна ітерація).\n\n"
            "КРИТИЧНІ ВИМОГИ:\n"
            "1) ordered_timeline має бути впорядкована строго за зростанням timestamp.\n"
            "2) У action_items має бути від 2 до 6 конкретних запобіжних заходів.\n"
            "3) Кожен елемент action_items ОБОВ'ЯЗКОВО повинен мати реального відповідального у полі owner "
            "(наприклад, 'SRE Lead', 'Backend Team', 'DB Admin', 'Platform Team') — заборонено писати 'TBD' чи залишати порожнім.\n"
            "4) Якщо у контексті бази знань є релевантні інженерні принципи чи прийоми рефакторингу, "
            "врахуй їх у коригувальних заходах та посилайся на них у тексті.\n\n"
            "Вхідний журнал:\n{incident_log}\n\n"
            "Дані хронології:\n{timeline_data}\n\n"
            "Аналіз першопричини:\n{root_cause_data}\n\n"
            "Рекомендації з бази знань:\n{kb_context}\n\n"
            "Зауваження з попередньої ітерації (врахуй їх обов'язково):\n{review_feedback}"
        ),
        output_schema=PostmortemDraft,
        output_key="postmortem_draft",
        include_contents="none",
    )

    reviewer = LlmAgent(
        name="reviewer",
        model=model,
        description="Незалежний рецензент, що перевіряє якість і достовірність постмортем-звіту.",
        instruction=(
            "Ти — суворий рецензент інженерної документації (SRE Committee).\n"
            "Перевір чернетку постмортем-звіту на відповідність вхідному журналу інциденту:\n"
            "1) Чи всі події в ordered_timeline відповідають фактам із журналу і йдуть у хронологічному порядку?\n"
            "2) Чи розкрита справжня першопричина, а не лише симптоми?\n"
            "3) Чи є в action_items конкретні кроки, пріоритети та відповідальні (owner)?\n"
            "Якщо є суттєві недоліки — встанови approved=false і перелічи їх у issues. "
            "Якщо звіт якісний і повний — встанови approved=true та score=4 або 5.\n\n"
            "Вхідний журнал:\n{incident_log}\n\n"
            "Чернетка постмортем-звіту:\n{postmortem_draft}"
        ),
        output_schema=ReviewVerdict,
        output_key="review_verdict",
        include_contents="none",
    )

    return {
        "timeline_builder": timeline_builder,
        "root_cause_analyst": root_cause_analyst,
        "postmortem_writer": postmortem_writer,
        "reviewer": reviewer,
    }
