from __future__ import annotations

import json
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path

import chromadb
import streamlit as st
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from kb.embedder import EmbedderProtocol
from kb.store import ChromaStore
from streamlit_app import render_workbench
from workbench.config import WorkbenchConfig
from workbench.service import WorkbenchService
from workbench.storage import RunStorage


class DeterministicDemoEmbedder(EmbedderProtocol):
    model_name = "demo-embedder-v1"
    dim = 8

    def _vec(self, text: str) -> list[float]:
        t = text.lower()
        if any(k in t for k in ("god class", "extract class", "solid", "srp")):
            return [0.95, 0.1, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0]
        if any(k in t for k in ("redis", "payment", "retry", "circuit", "latency", "failover")):
            return [0.1, 0.95, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0]
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class DeterministicDemoLlm(BaseLlm):
    model: str = "demo-gemini-2.5-flash"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        sys_inst = ""
        if llm_request.config and llm_request.config.system_instruction:
            sys_inst = str(llm_request.config.system_instruction)

        if "аналізу хронології інцидентів" in sys_inst:
            payload = {
                "events": [
                    {
                        "timestamp": "2026-12-05 14:10:02",
                        "service": "api-gateway",
                        "description": "Elevated p99 latency on /api/v2/payments (1850ms)",
                        "severity": "WARN",
                    },
                    {
                        "timestamp": "2026-12-05 14:12:45",
                        "service": "payment-service",
                        "description": "Redis Sentinel failover triggered: master redis-eu-1 unreachable",
                        "severity": "ERROR",
                    },
                    {
                        "timestamp": "2026-12-05 14:14:19",
                        "service": "alertmanager",
                        "description": "PaymentSuccessRate dropped from 99.94% to 61.2%",
                        "severity": "CRITICAL",
                    },
                    {
                        "timestamp": "2026-12-05 14:31:00",
                        "service": "monitoring",
                        "description": "PaymentSuccessRate recovered to 99.95%, incident mitigated",
                        "severity": "INFO",
                    },
                ],
                "detection_delay_minutes": 4,
                "mitigation_duration_minutes": 17,
            }
        elif "пошуку першопричин (RCA)" in sys_inst:
            payload = {
                "primary_root_cause": "Відсутність Circuit Breaker та обмежувача повторних запитів (retry storm) при відмові Redis",
                "five_whys": [
                    "1. Чому впала успішність платежів? Сервіс payment-service перевищив таймаути очікування Redis.",
                    "2. Чому виникло перевантаження пулу потоків? Клієнт виконував агресивні синхронні повтори запитів.",
                    "3. Чому повтори не були заблоковані автоматично? Відсутній патерн Circuit Breaker і декомпозиція клієнта.",
                ],
                "contributing_factors": ["Агресивна політика retry без exponential backoff"],
                "affected_services": ["api-gateway", "payment-service", "redis-eu-1"],
            }
        elif "оформлює офіційний Postmortem-звіт" in sys_inst:
            payload = {
                "incident_title": "Payment Service Outage Due to Redis Failover and Retry Storm",
                "severity": "SEV-1",
                "executive_summary": (
                    "Відмова головного вузла Redis спричинила шторм повторних запитів у payment-service. "
                    "Інцидент локалізовано за 21 хвилину шляхом вимкнення агресивних повторів та перемикання на резервний вузол."
                ),
                "ordered_timeline": [
                    {
                        "timestamp": "2026-12-05 14:10:02",
                        "service": "api-gateway",
                        "description": "Elevated p99 latency on /api/v2/payments (1850ms)",
                        "severity": "WARN",
                    },
                    {
                        "timestamp": "2026-12-05 14:12:45",
                        "service": "payment-service",
                        "description": "Redis Sentinel failover triggered: master redis-eu-1 unreachable",
                        "severity": "ERROR",
                    },
                    {
                        "timestamp": "2026-12-05 14:14:19",
                        "service": "alertmanager",
                        "description": "PaymentSuccessRate dropped from 99.94% to 61.2%",
                        "severity": "CRITICAL",
                    },
                    {
                        "timestamp": "2026-12-05 14:31:00",
                        "service": "monitoring",
                        "description": "PaymentSuccessRate recovered to 99.95%, incident mitigated",
                        "severity": "INFO",
                    },
                ],
                "root_cause_summary": "Відсутність Circuit Breaker при відмові Redis та агресивні повтори запитів.",
                "action_items": [
                    {
                        "id": "AI-1",
                        "title": "Впровадити Circuit Breaker для всіх викликів Redis у payment-service",
                        "owner": "Backend Team",
                        "priority": "P1",
                        "due_days": 7,
                    },
                    {
                        "id": "AI-2",
                        "title": "Декомпозувати клієнтський модуль платіжного шлюзу за принципом SRP ([[Single Responsibility Principle]])",
                        "owner": "SRE Lead",
                        "priority": "P2",
                        "due_days": 14,
                    },
                ],
            }
        else:
            payload = {
                "approved": True,
                "score": 5,
                "issues": [],
                "summary_comment": "Хронологія впорядкована, першопричина розкрита, відповідальні призначені.",
            }

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=json.dumps(payload, ensure_ascii=False))],
            ),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=100, candidates_token_count=80, total_token_count=180
            ),
        )


def build_demo_workbench_service(base_dir: Path | None = None) -> WorkbenchService:
    root = base_dir or Path(tempfile.mkdtemp(prefix="lab04_demo_"))
    vault_dir = root / "demo-vault"
    (vault_dir / "01-SOLID").mkdir(parents=True, exist_ok=True)
    (vault_dir / "02-Reliability").mkdir(parents=True, exist_ok=True)

    note1 = vault_dir / "01-SOLID" / "Single Responsibility Principle.md"
    note1.write_text(
        "---\ntags: [solid, srp]\nsource: Robert C. Martin\n---\n\n"
        "## Проблема та контекст\nКлас не повинен мати більше однієї причини для зміни.\n",
        encoding="utf-8",
    )
    note2 = vault_dir / "02-Reliability" / "Circuit Breaker Pattern.md"
    note2.write_text(
        "---\ntags: [sre, resilience]\nsource: Release It!\n---\n\n"
        "## Рішення та рекомендації\nВикористовуйте Circuit Breaker та exponential backoff для захисту від retry storm у Redis та платіжних сервісах.\n",
        encoding="utf-8",
    )

    embedder = DeterministicDemoEmbedder()
    store = ChromaStore(
        persist_dir=root / "demo_chroma",
        collection_name="demo_kb",
        embed_model=embedder.model_name,
        embed_dim=embedder.dim,
    )
    # Використовуємо клієнт у пам'яті, щоб не було конфліктів блокування файлів між тестами
    store.client = chromadb.EphemeralClient()
    store.collection = store.client.get_or_create_collection(
        name="demo_kb",
        metadata={"hnsw:space": "cosine", "embed_model": embedder.model_name, "embed_dim": embedder.dim},
    )

    docs = [
        "Принцип єдиної відповідальності (SRP): декомпозиція перевантажених сервісів та God Class.",
        "Патерн Circuit Breaker та exponential backoff запобігають каскадним відмовам і retry storm при збоях Redis.",
    ]
    metas = [
        {
            "rel_path": "01-SOLID/Single Responsibility Principle.md",
            "section": "Проблема та контекст",
            "citation": "[[Single Responsibility Principle#Проблема та контекст]]",
        },
        {
            "rel_path": "02-Reliability/Circuit Breaker Pattern.md",
            "section": "Рішення та рекомендації",
            "citation": "[[Circuit Breaker Pattern#Рішення та рекомендації]]",
        },
    ]
    store.collection.add(
        ids=["doc_1", "doc_2"],
        documents=docs,
        metadatas=metas,
        embeddings=embedder.embed_documents(docs),
    )

    cfg = WorkbenchConfig(
        gemini_api_key="demo-key",
        gemini_model="demo-gemini-2.5-flash",
        embed_model=embedder.model_name,
        embed_dim=embedder.dim,
        vault_path=vault_dir,
        obsidian_vault_name="demo-vault",
        chroma_path=root / "demo_chroma",
        collection_name="demo_kb",
        kb_max_distance=0.65,
        kb_top_k=3,
        db_path=root / "demo_workbench.db",
        max_runs_per_session=10,
    )

    def _demo_qa(question: str, context: str) -> str:
        return (
            f"За даними бази знань для запиту «{question}» рекомендовано застосовувати "
            "патерни ізоляції відповідальності та відмовостійкості [[Circuit Breaker Pattern#Рішення та рекомендації]] "
            "і [[Single Responsibility Principle#Проблема та контекст]]."
        )

    return WorkbenchService(
        cfg,
        storage=RunStorage(cfg.db_path),
        store=store,
        embedder=embedder,
        llm_model=DeterministicDemoLlm(),
        qa_generator=_demo_qa,
    )


@st.cache_resource
def get_demo_service() -> WorkbenchService:
    return build_demo_workbench_service()


if __name__ == "__main__":
    render_workbench(get_demo_service(), is_demo=True)
