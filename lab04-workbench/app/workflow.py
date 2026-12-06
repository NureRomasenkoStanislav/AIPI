from __future__ import annotations

from collections.abc import Callable

import google.adk.workflow as wf
from google.adk.models.base_llm import BaseLlm

from app.agents import build_agents
from app.nodes import (
    build_final_report_fn,
    decide_revision_fn,
    make_fetch_kb_context_fn,
    validate_input_fn,
    verify_postmortem_fn,
)


def build_workflow(
    model: str | BaseLlm,
    kb_retriever: Callable[[str], tuple[str, list[str]]] | None = None,
) -> wf.Workflow:
    """Будує граф мультиагентної системи з вузлом контексту бази знань (fetch_kb_context)."""
    agents = build_agents(model)

    validate_input_node = wf.FunctionNode(func=validate_input_fn, name="validate_input")
    fetch_kb_context_node = wf.FunctionNode(
        func=make_fetch_kb_context_fn(kb_retriever),
        name="fetch_kb_context",
    )
    join_analysis_node = wf.JoinNode(name="join_analysis")
    verify_postmortem_node = wf.FunctionNode(func=verify_postmortem_fn, name="verify_postmortem")
    decide_revision_node = wf.FunctionNode(func=decide_revision_fn, name="decide_revision")
    build_final_report_node = wf.FunctionNode(func=build_final_report_fn, name="build_final_report")

    timeline_builder = agents["timeline_builder"]
    root_cause_analyst = agents["root_cause_analyst"]
    postmortem_writer = agents["postmortem_writer"]
    reviewer = agents["reviewer"]

    return wf.Workflow(
        name="incident_postmortem_workflow",
        description="Мультиагентний граф аналізу журналу інциденту з контекстом із бази знань (Варіант 12)",
        max_concurrency=2,
        edges=[
            (wf.START, validate_input_node),
            (
                validate_input_node,
                {
                    "valid": fetch_kb_context_node,
                    "invalid": build_final_report_node,
                },
            ),
            (fetch_kb_context_node, (timeline_builder, root_cause_analyst)),
            ((timeline_builder, root_cause_analyst), join_analysis_node),
            (join_analysis_node, postmortem_writer),
            (postmortem_writer, verify_postmortem_node),
            (
                verify_postmortem_node,
                {
                    "ok": reviewer,
                    "invalid_format": postmortem_writer,
                    "force_finish": build_final_report_node,
                },
            ),
            (reviewer, decide_revision_node),
            (
                decide_revision_node,
                {
                    "revise": postmortem_writer,
                    "finish": build_final_report_node,
                },
            ),
        ],
    )
