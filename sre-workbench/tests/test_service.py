from __future__ import annotations

import asyncio
from pathlib import Path

from tests.demo_app import build_demo_workbench_service


def test_service_ask_kb_returns_citations_and_obsidian_uri(tmp_path: Path) -> None:
    svc = build_demo_workbench_service(tmp_path)
    ans = svc.ask_kb("Як захистити Redis від retry storm?")
    assert ans.found is True
    assert len(ans.citations) >= 1
    assert any("Circuit Breaker Pattern" in c["citation"] for c in ans.citations)
    assert ans.citations[0]["obsidian_uri"].startswith("obsidian://open?vault=demo-vault")


def test_service_ask_kb_handles_out_of_domain_query(tmp_path: Path) -> None:
    svc = build_demo_workbench_service(tmp_path)
    ans = svc.ask_kb("Який рецепт приготування класичного українського борщу?")
    assert ans.found is False
    assert ans.citations == []


def test_service_run_incident_team_injects_kb_context_and_runs_reviewer(tmp_path: Path) -> None:
    svc = build_demo_workbench_service(tmp_path)
    log_text = (
        "2026-12-05 14:10:02 WARN [api-gateway] Elevated p99 latency on /api/v2/payments (1850ms)\n"
        "2026-12-05 14:12:45 ERROR [payment-service] Redis Sentinel failover triggered\n"
        "2026-12-05 14:31:00 INFO [monitoring] PaymentSuccessRate recovered to 99.95%"
    )
    res = asyncio.run(svc.run_incident_team(log_text, mode="demo"))
    assert res["input_valid"] is True
    assert "Circuit Breaker" in res["state"]["kb_context"]
    assert "reviewer" in res["trace_nodes"]
    assert len(res["kb_sources"]) >= 1
    assert "Використані джерела БЗ:" in res["final_report"]
    assert len(res["timeline"]) == 4


def test_service_approve_and_save_to_vault_requires_confirmation(tmp_path: Path) -> None:
    svc = build_demo_workbench_service(tmp_path)
    log_text = (
        "2026-12-05 14:10:02 WARN [api-gateway] Elevated p99 latency on /api/v2/payments (1850ms)\n"
        "2026-12-05 14:31:00 INFO [monitoring] PaymentSuccessRate recovered to 99.95%"
    )
    res = asyncio.run(svc.run_incident_team(log_text, mode="demo"))
    saved_file = svc.approve_and_save_to_vault(res["run_id"], confirmed=True)
    assert saved_file.exists()
    assert saved_file.parent.name == "Inbox"
