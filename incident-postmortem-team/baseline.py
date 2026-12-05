from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import time

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.nodes import verify_postmortem_constraints
from app.schemas import PostmortemDraft
from run_cli import run_postmortem_pipeline

load_dotenv()

EVAL_CASES: list[dict[str, str]] = [
    {
        "id": "CASE-1 (DB Connection Pool)",
        "type": "Типовий інцидент",
        "log": (
            "2026-12-05 10:02:11 ERROR [checkout-api] Connection pool exhausted while connecting to orders-db\n"
            "2026-12-05 10:04:30 CRITICAL [alertmanager] CheckoutErrorRate > 25%\n"
            "2026-12-05 10:11:05 INFO [deploy-bot] Unindexed SQL query detected in release v2.14.0\n"
            "2026-12-05 10:18:40 INFO [sre-oncall] Rolled back checkout-api to v2.13.9; error rate < 0.5%"
        ),
    },
    {
        "id": "CASE-2 (TLS Certificate Expiry)",
        "type": "Типовий інцидент",
        "log": (
            "2026-12-05 03:00:01 ERROR [ingress-nginx] TLS handshake failure for api.example.com: x509 certificate expired\n"
            "2026-12-05 03:07:15 CRITICAL [blackbox-exporter] External HTTPS probe failed for 5 consecutive checks\n"
            "2026-12-05 03:19:40 INFO [secops-oncall] Renewed Let's Encrypt certificate via cert-manager manual trigger\n"
            "2026-12-05 03:22:10 INFO [ingress-nginx] Reloaded TLS secrets; external HTTPS traffic restored"
        ),
    },
    {
        "id": "CASE-3 (Kafka Consumer Lag)",
        "type": "Типовий інцидент",
        "log": (
            "2026-12-05 16:40:00 WARN [notification-worker] Kafka consumer lag on topic 'order-events' reached 250,000 msgs\n"
            "2026-12-05 16:46:12 ERROR [smtp-gateway] Upstream mail provider rate-limit 429 causing worker thread blocking\n"
            "2026-12-05 16:55:00 INFO [platform-sre] Scaled notification-worker from 4 to 12 pods and enabled exponential backoff\n"
            "2026-12-05 17:08:30 INFO [monitoring] Consumer lag drained below 500 messages"
        ),
    },
    {
        "id": "CASE-4 (Cascading Redis + Retry Storm)",
        "type": "Складний каскадний збій",
        "log": (
            "2026-12-05 14:10:02 WARN [api-gateway] Elevated p99 latency on /api/v2/payments (1850ms)\n"
            "2026-12-05 14:12:45 ERROR [payment-service] Redis Sentinel failover triggered: master redis-eu-1 unreachable\n"
            "2026-12-05 14:14:19 CRITICAL [alertmanager] PaymentSuccessRate dropped from 99.94% to 61.2%\n"
            "2026-12-05 14:16:05 ERROR [auth-service] Thread pool saturation caused by cascading retries from payment-service\n"
            "2026-12-05 14:25:10 INFO [sre-oncall] Enabled circuit breaker and disabled retry storm via feature flag\n"
            "2026-12-05 14:31:00 INFO [monitoring] PaymentSuccessRate recovered to 99.95%"
        ),
    },
    {
        "id": "CASE-5 (Invalid / Incomplete Input)",
        "type": "Некоректний вхід без таймстемпів",
        "log": "Сервер впав вчора ввечері, нічого не працює, терміново зробіть звіт!",
    },
]


async def run_single_agent_baseline(incident_log: str) -> dict[str, object]:
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    model = Gemini(
        model=model_name,
        retry_options=types.HttpRetryOptions(attempts=6, initial_delay=5.0, max_delay=30.0),
    )
    single_agent = LlmAgent(
        name="single_postmortem_agent",
        model=model,
        instruction=(
            "Ти — інженер SRE. Проаналізуй журнал інциденту, віднови хронологію подій у строгому "
            "хронологічному порядку, визнач першопричину та сформуй список дій (action_items) "
            "із призначеними відповідальними (owner) і термінами.\n\n"
            f"Журнал:\n{incident_log}"
        ),
        output_schema=PostmortemDraft,
        output_key="single_draft",
        include_contents="none",
    )

    session_service = InMemorySessionService()
    session = await session_service.create_session(app_name="baseline_app", user_id="u1")
    runner = Runner(app_name="baseline_app", agent=single_agent, session_service=session_service)

    t0 = time.perf_counter()
    llm_calls = 0
    async for event in runner.run_async(
        user_id="u1",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part.from_text(text=incident_log)]),
    ):
        if getattr(event, "usage_metadata", None):
            llm_calls += 1

    elapsed = round(time.perf_counter() - t0, 2)
    final_session = await session_service.get_session(
        app_name="baseline_app", user_id="u1", session_id=session.id
    )
    raw_draft = final_session.state.get("single_draft")
    if isinstance(raw_draft, str):
        try:
            raw_draft = json.loads(raw_draft)
        except json.JSONDecodeError:
            raw_draft = {}

    is_valid, errors = verify_postmortem_constraints(raw_draft or {})
    return {
        "elapsed_sec": elapsed,
        "llm_calls": llm_calls,
        "constraints_ok": is_valid,
        "constraint_errors": errors,
        "draft": raw_draft,
    }


async def main() -> None:
    results: list[dict[str, object]] = []
    print("Запуск порівняння: Single Agent vs Multi-Agent Workflow (5 кейсів)...\n")

    for idx, case in enumerate(EVAL_CASES):
        print(f"--- {case['id']} [{case['type']}] ---")
        single_res = await run_single_agent_baseline(case["log"])
        await asyncio.sleep(8)
        mas_res = await run_postmortem_pipeline(case["log"])

        mas_state = mas_res["state"]  # type: ignore[assignment]
        mas_valid = bool(mas_state.get("input_valid")) and bool(mas_state.get("format_valid"))  # type: ignore[union-attr]

        row = {
            "case_id": case["id"],
            "case_type": case["type"],
            "single_time_sec": single_res["elapsed_sec"],
            "single_llm_calls": single_res["llm_calls"],
            "single_valid_structure": single_res["constraints_ok"],
            "mas_time_sec": mas_res["elapsed_sec"],
            "mas_llm_calls": mas_res["llm_calls"],
            "mas_revisions": mas_res["revision_count"],
            "mas_input_accepted": mas_res["input_valid"],
            "mas_valid_structure": mas_valid,
            "mas_trace": mas_res["trace_nodes"],
        }
        results.append(row)
        print(
            f"Single: {row['single_time_sec']}s, LLM={row['single_llm_calls']}, valid={row['single_valid_structure']} | "
            f"MAS: {row['mas_time_sec']}s, LLM={row['mas_llm_calls']}, rev={row['mas_revisions']}, "
            f"accepted={row['mas_input_accepted']}, valid={row['mas_valid_structure']}"
        )
        if idx < len(EVAL_CASES) - 1:
            await asyncio.sleep(15)

    out_dir = Path("artifacts")
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "benchmark_results.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nРезультати збережено у {out_path}")


if __name__ == "__main__":
    asyncio.run(main())