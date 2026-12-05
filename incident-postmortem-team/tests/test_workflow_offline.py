from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import PrivateAttr

from app.nodes import MAX_REVISIONS, verify_postmortem_constraints
from app.schemas import (
    ActionItem,
    PostmortemDraft,
    ReviewVerdict,
    RootCauseOutput,
    TimelineEvent,
    TimelineOutput,
)
from app.workflow import build_workflow

SAMPLE_LOG = """
2026-12-05 10:02:11 ERROR [checkout-api] Connection pool exhausted while connecting to orders-db (timeout=5000ms)
2026-12-05 10:04:30 CRITICAL [alertmanager] PagerDuty alert triggered: CheckoutErrorRate > 25%
2026-12-05 10:11:05 INFO [deploy-bot] Detected unindexed query introduced in release v2.14.0
2026-12-05 10:18:40 INFO [sre-oncall] Rolled back checkout-api to v2.13.9; error rate returned below 0.5%
"""


class ScriptedGraphLLM(BaseLlm):
    """Підмінна модель для детермінованого тестування графа без звернень до API."""

    model: str = "fake-gemini-offline"
    _responses_by_agent: dict[str, list[str]] = PrivateAttr(default_factory=dict)
    _call_log: list[str] = PrivateAttr(default_factory=list)

    def __init__(self, responses_by_agent: dict[str, list[str]], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._responses_by_agent = {k: list(v) for k, v in responses_by_agent.items()}
        self._call_log = []

    @property
    def call_log(self) -> list[str]:
        return self._call_log

    def _detect_agent_role(self, llm_request: LlmRequest) -> str:
        sys_text = ""
        if llm_request.config and llm_request.config.system_instruction:
            si = llm_request.config.system_instruction
            if isinstance(si, str):
                sys_text = si
            elif getattr(si, "parts", None):
                sys_text = " ".join(getattr(p, "text", "") or "" for p in si.parts)

        if "відновлює точну хронологію" in sys_text:
            return "timeline_builder"
        if "шукає першопричину інциденту" in sys_text:
            return "root_cause_analyst"
        if "складає офіційний Postmortem-звіт" in sys_text:
            return "postmortem_writer"
        if "незалежний рецензент SRE-комітету" in sys_text:
            return "reviewer"
        return "unknown"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        role = self._detect_agent_role(llm_request)
        self._call_log.append(role)
        queue = self._responses_by_agent.get(role, [])
        if not queue:
            raise AssertionError(f"Немає підготовленої відповіді для ролі '{role}'")
        payload = queue.pop(0) if len(queue) > 1 else queue[0]

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=payload)],
            ),
            turn_complete=True,
        )


def _valid_timeline_json() -> str:
    data = TimelineOutput(
        events=[
            TimelineEvent(
                timestamp="10:02",
                service="checkout-api",
                description="Вичерпання пулу з'єднань до orders-db",
                severity="ERROR",
            ),
            TimelineEvent(
                timestamp="10:04",
                service="alertmanager",
                description="Спрацював алерт PagerDuty через помилки > 25%",
                severity="CRITICAL",
            ),
            TimelineEvent(
                timestamp="10:18",
                service="sre-oncall",
                description="Виконано відкат до v2.13.9, сервіс відновлено",
                severity="INFO",
            ),
        ],
        detection_delay_minutes=2,
        mitigation_duration_minutes=14,
    )
    return data.model_dump_json()


def _valid_rca_json() -> str:
    data = RootCauseOutput(
        primary_root_cause="Реліз v2.14.0 додав SQL-запит без індексу, що заблокував пул з'єднань БД.",
        contributing_factors=["Відсутність навантажувального тесту перед релізом"],
        five_whys=[
            "Чому впав checkout-api? Вичерпано пул з'єднань до orders-db.",
            "Чому вичерпано пул? Запити виконувались довше 5 секунд.",
            "Чому запити виконувались довго? У релізі v2.14.0 з'явився full-scan запит без індексу.",
        ],
        affected_services=["checkout-api", "orders-db"],
    )
    return data.model_dump_json()


def _valid_postmortem_json(title: str = "Деградація checkout-api після релізу v2.14.0") -> str:
    draft = PostmortemDraft(
        incident_title=title,
        severity="SEV-1",
        executive_summary="Через неоптимізований SQL-запит у релізі v2.14.0 сервіс checkout-api був недоступний 16 хвилин.",
        ordered_timeline=[
            TimelineEvent(
                timestamp="10:02",
                service="checkout-api",
                description="Вичерпано пул з'єднань до orders-db",
                severity="ERROR",
            ),
            TimelineEvent(
                timestamp="10:18",
                service="sre-oncall",
                description="Відкат до версії v2.13.9 відновив роботу",
                severity="INFO",
            ),
        ],
        root_cause_summary="Відсутність індексу для нового запиту в релізі v2.14.0.",
        action_items=[
            ActionItem(
                id="AI-1",
                title="Додати композитний індекс для таблиці orders",
                owner="Backend Lead",
                priority="P1",
                due_days=3,
            ),
            ActionItem(
                id="AI-2",
                title="Додати перевірку EXPLAIN ANALYZE у CI/CD пайплайн",
                owner="SRE Team",
                priority="P2",
                due_days=14,
            ),
        ],
    )
    return draft.model_dump_json()


def _unordered_postmortem_json() -> str:
    """Невалідна чернетка: 10:18 стоїть перед 10:02 (порушення хронології)."""
    draft = PostmortemDraft(
        incident_title="Некоректна хронологія",
        severity="SEV-2",
        executive_summary="Тестова чернетка з переплутаним часом подій.",
        ordered_timeline=[
            TimelineEvent(
                timestamp="10:18",
                service="sre-oncall",
                description="Відкат релізу",
                severity="INFO",
            ),
            TimelineEvent(
                timestamp="10:02",
                service="checkout-api",
                description="Початок збою",
                severity="ERROR",
            ),
        ],
        root_cause_summary="Тестова першопричина.",
        action_items=[
            ActionItem(id="AI-1", title="Виправити запит", owner="DBA", priority="P1", due_days=5),
            ActionItem(id="AI-2", title="Додати алерт", owner="SRE", priority="P2", due_days=10),
        ],
    )
    return draft.model_dump_json()


def _verdict_json(approved: bool, score: int = 5, issues: list[str] | None = None) -> str:
    v = ReviewVerdict(
        approved=approved,
        score=score,
        issues=issues or ([] if approved else ["Потрібно уточнити кроки запобігання повторенню"]),
        summary_comment="Готово до публікації" if approved else "Потрібне доопрацювання",
    )
    return v.model_dump_json()


async def _run_graph(llm: ScriptedGraphLLM, prompt_text: str) -> dict[str, Any]:
    wf = build_workflow(llm)
    session_service = InMemorySessionService()
    session = await session_service.create_session(app_name="test_app", user_id="u1")
    runner = Runner(app_name="test_app", node=wf, session_service=session_service)

    async for _ in runner.run_async(
        user_id="u1",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)]),
    ):
        pass

    updated_session = await session_service.get_session(
        app_name="test_app", user_id="u1", session_id=session.id
    )
    return dict(updated_session.state)


def test_deterministic_constraints_valid_and_invalid() -> None:
    valid_obj = json.loads(_valid_postmortem_json())
    ok, errors = verify_postmortem_constraints(valid_obj)
    assert ok is True
    assert errors == []

    bad_time_obj = json.loads(_unordered_postmortem_json())
    ok_t, errors_t = verify_postmortem_constraints(bad_time_obj)
    assert ok_t is False
    assert any("хронологічний порядок" in e for e in errors_t)

    bad_owner_obj = json.loads(_valid_postmortem_json())
    bad_owner_obj["action_items"][0]["owner"] = "TBD"
    ok_o, errors_o = verify_postmortem_constraints(bad_owner_obj)
    assert ok_o is False
    assert any("відповідального" in e for e in errors_o)


def test_reject_invalid_input_without_llm_calls() -> None:
    fake_llm = ScriptedGraphLLM({})
    state = asyncio.run(_run_graph(fake_llm, "Короткий текст без часу"))

    assert state["input_valid"] is False
    assert "Помилка валідації" in state["final_report"]
    assert fake_llm.call_log == []


def test_happy_path_parallel_and_single_approval() -> None:
    fake_llm = ScriptedGraphLLM(
        {
            "timeline_builder": [_valid_timeline_json()],
            "root_cause_analyst": [_valid_rca_json()],
            "postmortem_writer": [_valid_postmortem_json()],
            "reviewer": [_verdict_json(approved=True, score=5)],
        }
    )
    state = asyncio.run(_run_graph(fake_llm, SAMPLE_LOG))

    assert state["input_valid"] is True
    assert state["revision_count"] == 0
    assert set(fake_llm.call_log[:2]) == {"timeline_builder", "root_cause_analyst"}
    assert fake_llm.call_log[2:] == ["postmortem_writer", "reviewer"]
    assert "# POSTMORTEM:" in state["final_report"]
    assert "Backend Lead" in state["final_report"]


def test_revision_loop_when_reviewer_requests_changes() -> None:
    fake_llm = ScriptedGraphLLM(
        {
            "timeline_builder": [_valid_timeline_json()],
            "root_cause_analyst": [_valid_rca_json()],
            "postmortem_writer": [
                _valid_postmortem_json(title="Чернетка v1"),
                _valid_postmortem_json(title="Доопрацьований звіт v2"),
            ],
            "reviewer": [
                _verdict_json(approved=False, score=3, issues=["Додайте деталі про відкат"]),
                _verdict_json(approved=True, score=5),
            ],
        }
    )
    state = asyncio.run(_run_graph(fake_llm, SAMPLE_LOG))

    assert state["revision_count"] == 1
    assert "Доопрацьований звіт v2" in state["final_report"]
    assert fake_llm.call_log.count("postmortem_writer") == 2
    assert fake_llm.call_log.count("reviewer") == 2


def test_loop_stops_at_max_revisions_limit() -> None:
    fake_llm = ScriptedGraphLLM(
        {
            "timeline_builder": [_valid_timeline_json()],
            "root_cause_analyst": [_valid_rca_json()],
            "postmortem_writer": [_valid_postmortem_json()],
            "reviewer": [_verdict_json(approved=False, score=2)],
        }
    )
    state = asyncio.run(_run_graph(fake_llm, SAMPLE_LOG))

    assert state["revision_count"] == MAX_REVISIONS
    assert "Зупинка за лімітом циклу" in state["final_report"]
    assert fake_llm.call_log.count("postmortem_writer") == MAX_REVISIONS + 1
    assert fake_llm.call_log.count("reviewer") == MAX_REVISIONS + 1


def test_invalid_draft_returned_to_writer_by_deterministic_node() -> None:
    fake_llm = ScriptedGraphLLM(
        {
            "timeline_builder": [_valid_timeline_json()],
            "root_cause_analyst": [_valid_rca_json()],
            "postmortem_writer": [
                _unordered_postmortem_json(),
                _valid_postmortem_json(title="Виправлена хронологія v2"),
            ],
            "reviewer": [_verdict_json(approved=True, score=5)],
        }
    )
    state = asyncio.run(_run_graph(fake_llm, SAMPLE_LOG))

    assert state["revision_count"] == 1
    assert "Виправлена хронологія v2" in state["final_report"]
    assert fake_llm.call_log.count("postmortem_writer") == 2
    assert fake_llm.call_log.count("reviewer") == 1
