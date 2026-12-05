from __future__ import annotations

import asyncio
import os
import sys
import time

from dotenv import load_dotenv
from google.adk.models import Gemini
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.workflow import build_workflow

load_dotenv()

DEFAULT_INCIDENT_LOG = """
2026-12-05 14:10:02 WARN [api-gateway] Elevated p99 latency on /api/v2/payments (1850ms, threshold 500ms)
2026-12-05 14:12:45 ERROR [payment-service] Redis Sentinel failover triggered: master redis-eu-1 unreachable
2026-12-05 14:14:19 CRITICAL [alertmanager] PagerDuty SEV-1: PaymentSuccessRate dropped from 99.94% to 61.2%
2026-12-05 14:19:30 INFO [sre-oncall] Identified retry storm in payment-service due to missing circuit breaker on Redis timeouts
2026-12-05 14:25:10 INFO [sre-oncall] Disabled aggressive client retries via feature flag and promoted redis-eu-2
2026-12-05 14:31:00 INFO [monitoring] PaymentSuccessRate recovered to 99.95%, incident mitigated
"""


async def run_postmortem_pipeline(incident_log: str) -> dict[str, object]:
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    model = Gemini(
        model=model_name,
        retry_options=types.HttpRetryOptions(attempts=6, initial_delay=5.0, max_delay=30.0),
    )
    workflow = build_workflow(model)
    session_service = InMemorySessionService()
    session = await session_service.create_session(app_name="cli_postmortem", user_id="sre_user")
    runner = Runner(app_name="cli_postmortem", node=workflow, session_service=session_service)

    t0 = time.perf_counter()
    trace_nodes: list[str] = []
    llm_calls = 0

    async for event in runner.run_async(
        user_id="sre_user",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part.from_text(text=incident_log)]),
    ):
        author = getattr(event, "author", None)
        if author and (not trace_nodes or trace_nodes[-1] != author):
            trace_nodes.append(author)
        if getattr(event, "usage_metadata", None):
            llm_calls += 1

    elapsed = round(time.perf_counter() - t0, 2)
    final_session = await session_service.get_session(
        app_name="cli_postmortem", user_id="sre_user", session_id=session.id
    )
    state = dict(final_session.state)

    return {
        "model": model_name,
        "elapsed_sec": elapsed,
        "trace_nodes": trace_nodes,
        "llm_calls": llm_calls,
        "revision_count": state.get("revision_count", 0),
        "input_valid": state.get("input_valid", False),
        "final_report": state.get("final_report", ""),
        "state": state,
    }


def main() -> None:
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if os.path.isfile(arg):
            with open(arg, encoding="utf-8") as f:
                log_text = f.read()
        else:
            log_text = " ".join(sys.argv[1:])
    else:
        log_text = DEFAULT_INCIDENT_LOG

    result = asyncio.run(run_postmortem_pipeline(log_text))
    print("=" * 72)
    print(f"Модель: {result['model']} | Час виконання: {result['elapsed_sec']} с")
    print(f"Викликів LLM: {result['llm_calls']} | Ітерацій доопрацювання: {result['revision_count']}")
    print(f"Траса вузлів: {' -> '.join(result['trace_nodes'])}")  # type: ignore[arg-type]
    print("=" * 72)
    print(result["final_report"])


if __name__ == "__main__":
    main()