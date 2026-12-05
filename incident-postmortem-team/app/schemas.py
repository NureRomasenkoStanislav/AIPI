from __future__ import annotations

from pydantic import BaseModel, Field


class TimelineEvent(BaseModel):
    timestamp: str = Field(
        description="Час події у форматі HH:MM або YYYY-MM-DDTHH:MM:SS (строго за зростанням)"
    )
    service: str = Field(description="Назва сервісу або компонента системи")
    description: str = Field(description="Стислий опис події інциденту (до 180 символів)")
    severity: str = Field(description="Рівень критичності: INFO, WARN, ERROR або CRITICAL")


class TimelineOutput(BaseModel):
    events: list[TimelineEvent] = Field(
        min_length=2,
        max_length=12,
        description="Впорядкований за часом список від 2 до 12 ключових подій інциденту",
    )
    detection_delay_minutes: int = Field(
        ge=0,
        description="Оцінка часу від початку збою до його виявлення у хвилинах",
    )
    mitigation_duration_minutes: int = Field(
        ge=0,
        description="Оцінка часу від виявлення до відновлення працездатності у хвилинах",
    )


class RootCauseOutput(BaseModel):
    primary_root_cause: str = Field(
        description="Основна технічна першопричина інциденту (1-2 речення)"
    )
    contributing_factors: list[str] = Field(
        min_length=1,
        max_length=5,
        description="Від 1 до 5 супутніх факторів, що посилили вплив збою",
    )
    five_whys: list[str] = Field(
        min_length=3,
        max_length=5,
        description="Ланцюжок аналізу «5 чому» (від 3 до 5 кроків)",
    )
    affected_services: list[str] = Field(
        min_length=1,
        max_length=8,
        description="Перелік зачеплених сервісів або підсистем",
    )


class ActionItem(BaseModel):
    id: str = Field(description="Ідентифікатор дії, наприклад AI-1")
    title: str = Field(description="Конкретний захід із запобігання повторенню інциденту")
    owner: str = Field(description="Відповідальна роль або команда (наприклад, SRE Team, Backend Lead)")
    priority: str = Field(description="Пріоритет виконання: P1, P2 або P3")
    due_days: int = Field(ge=1, le=90, description="Термін виконання у днях (від 1 до 90)")


class PostmortemDraft(BaseModel):
    incident_title: str = Field(description="Коротка назва інциденту")
    severity: str = Field(description="Підсумковий рівень інциденту: SEV-1, SEV-2 або SEV-3")
    executive_summary: str = Field(
        description="Стислий підсумок інциденту для керівництва та команди (2-4 речення)"
    )
    ordered_timeline: list[TimelineEvent] = Field(
        min_length=2,
        max_length=12,
        description="Фінальна хронологія інциденту у хронологічному порядку",
    )
    root_cause_summary: str = Field(description="Підсумковий опис першопричини")
    action_items: list[ActionItem] = Field(
        min_length=2,
        max_length=6,
        description="Від 2 до 6 конкретних коригувальних дій із призначеними відповідальними",
    )


class ReviewVerdict(BaseModel):
    approved: bool = Field(
        description="True, якщо постмортем повний, узгоджений і готовий до публікації; інакше False"
    )
    score: int = Field(ge=1, le=5, description="Оцінка якості документа від 1 до 5")
    issues: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="Список конкретних зауважень для доопрацювання (порожній, якщо approved=True)",
    )
    summary_comment: str = Field(description="Короткий висновок рецензента")
