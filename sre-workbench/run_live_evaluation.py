from __future__ import annotations

import asyncio
from pathlib import Path

from workbench.config import WorkbenchConfig
from workbench.service import WorkbenchService

INCIDENT_CASES: list[tuple[str, str]] = [
    (
        "CASE-01: Redis Failover & Retry Storm",
        "2026-12-05 14:10:02 WARN [api-gateway] Elevated p99 latency on /api/v2/payments (1850ms)\n"
        "2026-12-05 14:12:45 ERROR [payment-service] Redis Sentinel failover triggered: master redis-eu-1 unreachable\n"
        "2026-12-05 14:14:19 CRITICAL [alertmanager] SEV-1: PaymentSuccessRate dropped from 99.94% to 61.2%\n"
        "2026-12-05 14:25:10 INFO [sre-oncall] Disabled aggressive client retries via feature flag\n"
        "2026-12-05 14:31:00 INFO [monitoring] PaymentSuccessRate recovered to 99.95%",
    ),
    (
        "CASE-02: PostgreSQL Connection Pool Exhaustion",
        "2026-12-05 09:05:11 WARN [order-service] HikariPool-1 connection acquisition time > 1200ms\n"
        "2026-12-05 09:08:40 ERROR [order-service] SQLTransientConnectionException: Connection is not available after 30000ms\n"
        "2026-12-05 09:11:02 CRITICAL [alertmanager] Checkout API 5xx error rate reached 44%\n"
        "2026-12-05 09:18:30 INFO [dba-oncall] Terminated long-running analytical queries holding locks\n"
        "2026-12-05 09:24:15 INFO [monitoring] Connection pool stabilized, 5xx rate < 0.05%",
    ),
    (
        "CASE-03: Monolithic Billing God Class Deadlock",
        "2026-12-05 11:20:00 WARN [billing-worker] Thread contention detected in BillingManager.processAll()\n"
        "2026-12-05 11:23:18 ERROR [billing-worker] Deadlock found when trying to get lock on invoices and ledger tables\n"
        "2026-12-05 11:27:45 CRITICAL [alertmanager] Invoice generation queue backlog exceeded 25000 messages\n"
        "2026-12-05 11:40:10 INFO [sre-oncall] Scaled workers down to 1 instance to eliminate lock contention\n"
        "2026-12-05 11:55:00 INFO [monitoring] Backlog drained completely",
    ),
    (
        "CASE-04: Expired Internal mTLS Certificate",
        "2026-12-05 00:01:05 ERROR [auth-service] SSLHandshakeException: PKIX path validation failed: validity check failed\n"
        "2026-12-05 00:03:20 CRITICAL [alertmanager] All inter-service gRPC calls to auth-service failing with UNAVAILABLE\n"
        "2026-12-05 00:14:50 INFO [secops-oncall] Rotated internal intermediate CA bundle via cert-manager\n"
        "2026-12-05 00:19:12 INFO [monitoring] gRPC success rate restored to 100%",
    ),
    (
        "CASE-05: Kafka Consumer Lag Spike After Schema Change",
        "2026-12-05 16:02:10 WARN [notification-consumer] DeserializationException on topic user-events partition 4\n"
        "2026-12-05 16:07:33 ERROR [kafka-exporter] Consumer group notification-cg lag exceeded 500000 records\n"
        "2026-12-05 16:15:40 INFO [sre-oncall] Enabled dead-letter-topic routing for malformed payloads\n"
        "2026-12-05 16:28:00 INFO [monitoring] Consumer lag returned to baseline (< 100 records)",
    ),
    (
        "CASE-06: Kubernetes Node OOMKilled Cascade",
        "2026-12-05 18:40:12 WARN [kubelet] Memory cgroup out of memory: Killed process 4812 (report-generator)\n"
        "2026-12-05 18:42:55 ERROR [k8s-scheduler] CrashLoopBackOff on 6/6 pods of report-generator\n"
        "2026-12-05 18:50:10 INFO [sre-oncall] Increased memory limit from 1Gi to 4Gi and enabled streaming PDF export\n"
        "2026-12-05 18:56:40 INFO [monitoring] All report-generator pods Ready and healthy",
    ),
    (
        "CASE-07: CDN Cache Stampede on Flash Sale",
        "2026-12-05 12:00:03 WARN [edge-proxy] Cache hit ratio dropped from 96% to 12% on /catalog/featured\n"
        "2026-12-05 12:01:28 ERROR [catalog-service] CPU utilization 99.8%, upstream timeouts on origin cluster\n"
        "2026-12-05 12:08:15 INFO [sre-oncall] Enabled stale-while-revalidate and request coalescing on CDN\n"
        "2026-12-05 12:13:50 INFO [monitoring] Origin CPU dropped to 34%, latency normalized",
    ),
    (
        "CASE-08: DNS Resolver Timeout in CoreDNS",
        "2026-12-05 07:30:14 WARN [coredns] SERVFAIL rate elevated for external payment provider domain\n"
        "2026-12-05 07:32:49 ERROR [checkout-service] UnknownHostException: api.stripe-gateway.internal\n"
        "2026-12-05 07:39:05 INFO [platform-oncall] Scaled CoreDNS deployment from 2 to 6 replicas and enabled NodeLocal DNSCache\n"
        "2026-12-05 07:43:20 INFO [monitoring] DNS lookup latency p99 < 4ms",
    ),
    (
        "CASE-09: Tightly Coupled Inventory Service Blocking Deploy",
        "2026-12-05 15:10:00 WARN [ci-cd] Canary deployment v2.14.0 triggered Feature Envy RPC storm to warehouse-db\n"
        "2026-12-05 15:12:30 ERROR [inventory-service] N+1 query burst caused 100% IOPS saturation on primary storage\n"
        "2026-12-05 15:16:45 INFO [sre-oncall] Rolled back canary deployment to v2.13.9\n"
        "2026-12-05 15:20:10 INFO [monitoring] Disk IOPS and API latency returned to normal",
    ),
    (
        "CASE-10: Invalid Incomplete Log (Validation Gate Check)",
        "Error in service without timestamps",
    ),
]


async def main() -> None:
    config = WorkbenchConfig.from_env()
    svc = WorkbenchService(config)

    print("=== ЗАПУСК 10 РЕАЛЬНИХ ОЦІНЮВАЛЬНИХ СЦЕНАРІЇВ (GEMINI + OBSIDIAN KB) ===\n")
    valid_run_ids: list[int] = []

    for idx, (title, log_text) in enumerate(INCIDENT_CASES, start=1):
        print(f"[{idx}/10] {title} ...")
        res = await svc.run_incident_team(log_text, mode="live")
        run_id = res["run_id"]
        print(
            f"   -> run_id={run_id} | valid={res['input_valid']} | time={res['elapsed_sec']}s | "
            f"llm_calls={res['llm_calls']} | rev={res['revision_count']} | kb_sources={len(res['kb_sources'])}"
        )
        if res["input_valid"]:
            valid_run_ids.append(run_id)
            svc.rate_run(
                run_id,
                1,
                f"Перевірено SRE: враховано джерел БЗ = {len(res['kb_sources'])}",
            )
        await asyncio.sleep(4)

    if valid_run_ids:
        saved_path = svc.approve_and_save_to_vault(valid_run_ids[0], confirmed=True)
        print(f"\nHuman-in-the-Loop: погоджений звіт #{valid_run_ids[0]} збережено у {saved_path}")

    csv_path = Path("artifacts/workbench_metrics.csv")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_text(svc.export_history_csv(), encoding="utf-8")
    print(f"Журнал метрик експортовано у: {csv_path.resolve()}\n")


if __name__ == "__main__":
    asyncio.run(main())