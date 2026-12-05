from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm

from app.schemas import (
    PostmortemDraft,
    ReviewVerdict,
    RootCauseOutput,
    TimelineOutput,
)


def build_agents(model: str | BaseLlm) -> dict[str, LlmAgent]:
    """Створює 4 спеціалізованих LLM-агентів для аналізу журналу інциденту."""

    timeline_builder = LlmAgent(
        name="timeline_builder",
        model=model,
        description="Аналітик хронології, що відновлює впорядковану послідовність подій інциденту.",
        instruction=(
            "Ти — інженер SRE, який відновлює точну хронологію інциденту.\n"
            "Проаналізуй журнал інциденту нижче та виділи від 2 до 12 ключових подій.\n"
            "Обов'язково впорядкуй події строго за зростанням часу (timestamp).\n"
            "Не вигадуй подій, яких немає у лозі.\n\n"
            "Журнал інциденту:\n{incident_log}"
        ),
        output_schema=TimelineOutput,
        output_key="timeline_data",
        include_contents="none",
    )

    root_cause_analyst = LlmAgent(
        name="root_cause_analyst",
        model=model,
        description="Аналітик першопричин (5 Whys), який визначає корінь збою та супутні фактори.",
        instruction=(
            "Ти — провідний інженер надійності (Principal SRE), який шукає першопричину інциденту.\n"
            "Проаналізуй журнал інциденту, побудуй ланцюжок «5 чому» (3–5 кроків), "
            "визнач основну технічну першопричину (1–2 речення), 1–5 супутніх факторів "
            "та список зачеплених сервісів.\n\n"
            "Журнал інциденту:\n{incident_log}"
        ),
        output_schema=RootCauseOutput,
        output_key="root_cause_data",
        include_contents="none",
    )

    postmortem_writer = LlmAgent(
        name="postmortem_writer",
        model=model,
        description="Автор технічного постмортем-документа з планом запобіжних заходів.",
        instruction=(
            "Ти — технічний лід, який складає офіційний Postmortem-звіт за результатами розслідування.\n"
            "Використай дані хронології, аналіз першопричини та зауваження рецензента (якщо є).\n"
            "Вимоги:\n"
            "1. ordered_timeline має бути строго впорядкований за часом (від ранніх подій до пізніх).\n"
            "2. Сформуй від 2 до 6 конкретних коригувальних дій (action_items). "
            "Кожна дія ОБОВ'ЯЗКОВО повинна мати конкретного відповідального (owner, наприклад 'Backend Team' або 'SRE Lead') "
            "та реалістичний термін (due_days від 1 до 90).\n"
            "3. Якщо є зауваження від перевірки чи рецензента — обов'язково виправ їх.\n\n"
            "Вихідний журнал:\n{incident_log}\n\n"
            "Хронологія (timeline_data):\n{timeline_data}\n\n"
            "Аналіз першопричини (root_cause_data):\n{root_cause_data}\n\n"
            "Попередні зауваження:\n{review_feedback}"
        ),
        output_schema=PostmortemDraft,
        output_key="postmortem_draft",
        include_contents="none",
    )

    reviewer = LlmAgent(
        name="reviewer",
        model=model,
        description="Незалежний рецензент якості постмортем-документа.",
        instruction=(
            "Ти — незалежний рецензент SRE-комітету, який перевіряє чернетку постмортему.\n"
            "Перевір узгодженість чернетки з журналом інциденту, повноту першопричини, "
            "хронологічний порядок подій та конкретність дій (action_items) і відповідальних.\n"
            "Якщо є суттєві недоліки — встанови approved=false і наведи від 1 до 5 конкретних зауважень у issues.\n"
            "Якщо документ якісний та повний — встанови approved=true, score=4 або 5 та порожній список issues.\n\n"
            "Вихідний журнал:\n{incident_log}\n\n"
            "Чернетка постмортему:\n{postmortem_draft}"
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
