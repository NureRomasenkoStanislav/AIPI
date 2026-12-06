from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.schemas import PostmortemDraft, ReviewVerdict

MAX_REVISIONS = 2
TIMESTAMP_PATTERN = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}(?::\d{2})?|\d{2}:\d{2}(?::\d{2})?)\b"
)


def _extract_raw_text(ctx: Any) -> str:
    state_text = ctx.state.get("incident_log")
    if isinstance(state_text, str) and state_text.strip():
        return state_text.strip()

    user_content = getattr(ctx, "user_content", None)
    if user_content and getattr(user_content, "parts", None):
        parts_text = [
            getattr(p, "text", "") for p in user_content.parts if getattr(p, "text", None)
        ]
        joined = "\n".join(parts_text).strip()
        if joined:
            return joined
    return ""


def validate_input_fn(ctx: Any) -> str:
    """Детермінована перевірка вхідного журналу інциденту; задає ctx.route ('valid' / 'invalid')."""
    raw_log = _extract_raw_text(ctx)
    ctx.state["revision_count"] = 0
    ctx.state["review_feedback"] = "Зауважень ще немає (перша ітерація)."
    ctx.state.setdefault("kb_context", "Контекст із бази знань не знайдено.")
    ctx.state.setdefault("kb_sources", [])

    if len(raw_log) < 40:
        ctx.state["input_valid"] = False
        ctx.state["error_message"] = (
            "Помилка валідації: вхідний журнал інциденту занадто короткий (мінімум 40 символів)."
        )
        ctx.route = "invalid"
        return "invalid"

    timestamps = TIMESTAMP_PATTERN.findall(raw_log)
    if len(timestamps) < 2:
        ctx.state["input_valid"] = False
        ctx.state["error_message"] = (
            "Помилка валідації: у журналі інциденту має бути щонайменше 2 часові мітки (наприклад, 10:15)."
        )
        ctx.route = "invalid"
        return "invalid"

    ctx.state["input_valid"] = True
    ctx.state["incident_log"] = raw_log
    ctx.state["error_message"] = ""
    ctx.route = "valid"
    return "valid"


def make_fetch_kb_context_fn(
    kb_retriever: Callable[[str], tuple[str, list[str]]] | None = None,
) -> Callable[[Any], str]:
    """Створює вузол отримання релевантного контексту з бази знань для агентів."""

    def fetch_kb_context_fn(ctx: Any) -> str:
        incident_log = str(ctx.state.get("incident_log", ""))
        if kb_retriever is None:
            ctx.state["kb_context"] = "База знань не підключена у поточній конфігурації."
            ctx.state["kb_sources"] = []
            return "no_kb"

        try:
            context_text, sources = kb_retriever(incident_log)
        except Exception as exc:
            context_text = f"Попередження: не вдалося отримати контекст із БЗ ({exc})."
            sources = []

        ctx.state["kb_context"] = (
            context_text.strip()
            if context_text and context_text.strip()
            else "Релевантних нотаток у базі знань не знайдено."
        )
        ctx.state["kb_sources"] = sources
        return "kb_loaded"

    return fetch_kb_context_fn


def _parse_timestamp_comparable(ts: str) -> tuple[int, str]:
    cleaned = ts.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%H:%M:%S", "%H:%M"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return (0, dt.strftime("%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
    return (1, cleaned)


def verify_postmortem_constraints(
    draft_data: dict[str, Any] | PostmortemDraft,
) -> tuple[bool, list[str]]:
    """Обов'язкова детермінована перевірка для варіанта 12:
    1) Хронологія впорядкована за часом;
    2) Є дії (action_items) із непорожніми відповідальними (owner).
    """
    errors: list[str] = []
    try:
        draft = (
            draft_data
            if isinstance(draft_data, PostmortemDraft)
            else PostmortemDraft.model_validate(draft_data)
        )
    except Exception as exc:
        return False, [f"Некоректна структура PostmortemDraft: {exc}"]

    if len(draft.ordered_timeline) < 2:
        errors.append("Хронологія повинна містити щонайменше 2 події.")

    parsed_times = [_parse_timestamp_comparable(ev.timestamp) for ev in draft.ordered_timeline]
    for idx in range(1, len(parsed_times)):
        if parsed_times[idx] < parsed_times[idx - 1]:
            prev_ts = draft.ordered_timeline[idx - 1].timestamp
            curr_ts = draft.ordered_timeline[idx].timestamp
            errors.append(
                f"Порушено хронологічний порядок подій: '{curr_ts}' стоїть після '{prev_ts}'."
            )
            break

    if not draft.action_items:
        errors.append("Відсутній список коригувальних дій (action_items).")
    else:
        for item in draft.action_items:
            if (
                not item.owner
                or not item.owner.strip()
                or item.owner.strip().lower()
                in {
                    "tbd",
                    "none",
                    "unknown",
                    "n/a",
                    "невідомо",
                }
            ):
                errors.append(f"Дія '{item.id}' не має конкретного відповідального (owner).")

    return len(errors) == 0, errors


def verify_postmortem_fn(ctx: Any) -> str:
    """Вузол детермінованої перевірки виходу postmortem_writer; задає ctx.route."""
    raw_draft = ctx.state.get("postmortem_draft")
    if isinstance(raw_draft, str):
        try:
            raw_draft = json.loads(raw_draft)
        except json.JSONDecodeError as exc:
            raw_draft = {"_invalid_json": str(exc)}

    is_valid, errors = verify_postmortem_constraints(raw_draft or {})
    rev_count = int(ctx.state.get("revision_count", 0))

    if is_valid:
        ctx.state["format_valid"] = True
        ctx.route = "ok"
        return "ok"

    ctx.state["format_valid"] = False
    feedback_text = "Детермінована перевірка виявила помилки формату:\n- " + "\n- ".join(errors)
    ctx.state["review_feedback"] = feedback_text

    if rev_count >= MAX_REVISIONS:
        ctx.state["forced_stop_reason"] = (
            f"Досягнуто ліміт ітерацій ({MAX_REVISIONS}) при виправленні формату."
        )
        ctx.route = "force_finish"
        return "force_finish"

    ctx.state["revision_count"] = rev_count + 1
    ctx.route = "invalid_format"
    return "invalid_format"


def decide_revision_fn(ctx: Any) -> str:
    """Вузол рішення після рецензента з жорстким обмеженням кількості ітерацій."""
    raw_verdict = ctx.state.get("review_verdict")
    if isinstance(raw_verdict, str):
        raw_verdict = json.loads(raw_verdict)

    verdict = (
        raw_verdict
        if isinstance(raw_verdict, ReviewVerdict)
        else ReviewVerdict.model_validate(raw_verdict)
    )
    rev_count = int(ctx.state.get("revision_count", 0))

    if verdict.approved:
        ctx.state["decision"] = "finish"
        ctx.route = "finish"
        return "finish"

    if rev_count >= MAX_REVISIONS:
        ctx.state["decision"] = "finish"
        ctx.state["forced_stop_reason"] = (
            f"Зупинка за лімітом циклу: виконано максимум ітерацій доопрацювання ({MAX_REVISIONS})."
        )
        ctx.route = "finish"
        return "finish"

    ctx.state["revision_count"] = rev_count + 1
    issues_str = "\n- ".join(verdict.issues) if verdict.issues else verdict.summary_comment
    ctx.state["review_feedback"] = (
        f"Зауваження рецензента (ітерація {rev_count + 1}):\n- {issues_str}"
    )
    ctx.state["decision"] = "revise"
    ctx.route = "revise"
    return "revise"


def build_final_report_fn(ctx: Any) -> str:
    """Детермінований вузол формування підсумкового постмортем-звіту зі стану сесії."""
    if not ctx.state.get("input_valid"):
        err = ctx.state.get("error_message", "Некоректні вхідні дані.")
        ctx.state["final_report"] = err
        return err

    raw_draft = ctx.state.get("postmortem_draft")
    if isinstance(raw_draft, str):
        raw_draft = json.loads(raw_draft)
    draft = (
        raw_draft
        if isinstance(raw_draft, PostmortemDraft)
        else PostmortemDraft.model_validate(raw_draft)
    )

    raw_verdict = ctx.state.get("review_verdict")
    verdict_note = "Не перевірено рецензентом (зупинка за лімітом формату)."
    if raw_verdict:
        if isinstance(raw_verdict, str):
            raw_verdict = json.loads(raw_verdict)
        verdict = (
            raw_verdict
            if isinstance(raw_verdict, ReviewVerdict)
            else ReviewVerdict.model_validate(raw_verdict)
        )
        status_label = "СХВАЛЕНО" if verdict.approved else "ПОТРЕБУЄ ДОДАТКОВОЇ УВАГИ"
        verdict_note = f"{status_label} (оцінка {verdict.score}/5): {verdict.summary_comment}"

    forced_stop = ctx.state.get("forced_stop_reason")
    rev_count = int(ctx.state.get("revision_count", 0))
    kb_sources = ctx.state.get("kb_sources") or []

    lines = [
        f"# POSTMORTEM: {draft.incident_title}",
        f"**Рівень критичності:** {draft.severity} | **Ітерацій доопрацювання:** {rev_count}",
        f"**Статус рецензування:** {verdict_note}",
    ]
    if kb_sources:
        lines.append(f"**Використані джерела БЗ:** {', '.join(kb_sources)}")
    if forced_stop:
        lines.append(f"**Примітка оркестратора:** {forced_stop}")

    lines.extend(
        [
            "",
            "## 1. Короткий підсумок (Executive Summary)",
            draft.executive_summary,
            "",
            "## 2. Першопричина (Root Cause)",
            draft.root_cause_summary,
            "",
            "## 3. Хронологія інциденту (Timeline)",
        ]
    )
    for ev in draft.ordered_timeline:
        lines.append(f"- **{ev.timestamp}** [{ev.severity}] `{ev.service}` — {ev.description}")

    lines.extend(
        [
            "",
            "## 4. План дій (Action Items)",
        ]
    )
    for item in draft.action_items:
        lines.append(
            f"- **{item.id}** ({item.priority}, термін: {item.due_days} дн.) — {item.title} "
            f"**[Відповідальний: {item.owner}]**"
        )

    report_md = "\n".join(lines)
    ctx.state["final_report"] = report_md
    return report_md
