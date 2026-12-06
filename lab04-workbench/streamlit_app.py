from __future__ import annotations

import asyncio
import os
from typing import Any

import pandas as pd
import streamlit as st

from workbench.config import WorkbenchConfig
from workbench.service import WorkbenchService

SAMPLE_INCIDENT_LOG = """2026-12-05 14:10:02 WARN [api-gateway] Elevated p99 latency on /api/v2/payments (1850ms, threshold 500ms)
2026-12-05 14:12:45 ERROR [payment-service] Redis Sentinel failover triggered: master redis-eu-1 unreachable
2026-12-05 14:14:19 CRITICAL [alertmanager] PagerDuty SEV-1: PaymentSuccessRate dropped from 99.94% to 61.2%
2026-12-05 14:19:30 INFO [sre-oncall] Identified retry storm in payment-service due to missing circuit breaker on Redis timeouts
2026-12-05 14:25:10 INFO [sre-oncall] Disabled aggressive client retries via feature flag and promoted redis-eu-2
2026-12-05 14:31:00 INFO [monitoring] PaymentSuccessRate recovered to 99.95%, incident mitigated"""


@st.cache_resource
def get_live_service() -> WorkbenchService:
    config = WorkbenchConfig.from_env()
    return WorkbenchService(config)


def _run_async(coro: Any) -> Any:
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            new_loop = asyncio.new_event_loop()
            try:
                return new_loop.run_until_complete(coro)
            finally:
                new_loop.close()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


def render_timeline_block(timeline: list[dict[str, Any]]) -> None:
    if not timeline:
        return
    st.subheader("Часова шкала подій інциденту (Timeline)")
    df_tl = pd.DataFrame(timeline)
    cols = [c for c in ["timestamp", "severity", "service", "description"] if c in df_tl.columns]
    if cols:
        st.dataframe(df_tl[cols], use_container_width=True, hide_index=True)

    for ev in timeline:
        sev = str(ev.get("severity", "INFO")).upper()
        badge = "🔴" if sev in {"CRITICAL", "ERROR"} else ("🟠" if sev == "WARN" else "🟢")
        st.markdown(
            f"{badge} **`{ev.get('timestamp', '')}`** | **{sev}** | `{ev.get('service', 'unknown')}` — "
            f"{ev.get('description', '')}"
        )


def render_workbench(service: WorkbenchService, *, is_demo: bool = False) -> None:
    st.set_page_config(
        page_title="Робоче місце SRE-інженера | ЛР № 4",
        page_icon="🛠️",
        layout="wide",
    )

    st.session_state.setdefault("kb_chat", [])
    st.session_state.setdefault("session_runs", 0)
    st.session_state.setdefault("last_run_result", None)
    st.session_state.setdefault("selected_note_preview", None)

    st.title("🛠️ Робоче місце SRE-інженера (Етап ЖЦ ПЗ: Супровід)")
    st.caption(
        "Інтеграція бази знань Obsidian/ChromaDB (ЛР 2) та графової мультиагентної системи "
        "Google ADK (ЛР 3) для аналізу інцидентів та підготовки Postmortem-звітів (Варіант 12)."
    )

    # Перевірка конфігурації у бойовому режимі
    if not is_demo:
        is_ready, cfg_errors = service.config.validate_live_ready()
        if not is_ready:
            for err in cfg_errors:
                st.error(f"Помилка конфігурації: {err}")
            st.info(
                "Для перевірки без API-ключа запустіть демонстраційний режим: "
                "`PYTHONPATH=. uv run streamlit run tests/demo_app.py`"
            )

    with st.sidebar:
        st.header("Параметри сесії")
        mode_label = "Демонстраційний (підмінні моделі)" if is_demo else f"Бойовий ({service.config.gemini_model})"
        st.info(f"**Режим:** {mode_label}")
        st.metric(
            label="Запусків у поточній сесії",
            value=f"{st.session_state.session_runs} / {service.config.max_runs_per_session}",
        )
        st.markdown(
            f"**Сховище БЗ:** `{service.config.obsidian_vault_name}`\n\n"
            f"**Артефакт етапу:** `Postmortem .md`"
        )

    tab_kb, tab_team, tab_history = st.tabs(
        ["1. База знань", "2. Команда агентів", "3. Історія та метрики"]
    )

    # ==================== ВКЛАДКА 1: БАЗА ЗНАНЬ ====================
    with tab_kb:
        st.subheader("Пошук та консультація за базою знань SRE / Refactoring")
        for msg in st.session_state.kb_chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg.get("citations"):
                    st.markdown("**Джерела в Obsidian:**")
                    for idx_c, cit in enumerate(msg["citations"]):
                        c1, c2 = st.columns([3, 1])
                        c1.markdown(
                            f"- `{cit['citation']}` (dist={cit['distance']}) — "
                            f"[Відкрити в Obsidian]({cit['obsidian_uri']})"
                        )
                        if cit.get("rel_path") and c2.button(
                            "Переглянути", key=f"prev_{msg['id']}_{idx_c}"
                        ):
                            try:
                                body = service.read_vault_note(cit["rel_path"])
                                st.session_state.selected_note_preview = (cit["rel_path"], body)
                            except Exception as exc:
                                st.warning(f"Не вдалося прочитати нотатку: {exc}")

        with st.form("kb_question_form", clear_on_submit=True):
            q_input = st.text_input(
                "Запитання до бази знань",
                placeholder="Наприклад: Як усунути запах коду God Class або Feature Envy?",
            )
            submitted_kb = st.form_submit_button("Запитати базу знань")

        if submitted_kb and q_input.strip():
            st.session_state.kb_chat.append(
                {"id": len(st.session_state.kb_chat), "role": "user", "content": q_input.strip()}
            )
            ans = service.ask_kb(q_input.strip())
            st.session_state.kb_chat.append(
                {
                    "id": len(st.session_state.kb_chat),
                    "role": "assistant",
                    "content": ans.answer,
                    "citations": ans.citations,
                }
            )
            st.rerun()

        if st.session_state.selected_note_preview:
            rel_p, note_body = st.session_state.selected_note_preview
            with st.expander(f"Вміст нотатки: {rel_p}", expanded=True):
                st.markdown(note_body)

    # ==================== ВКЛАДКА 2: КОМАНДА АГЕНТІВ ====================
    with tab_team:
        st.subheader("Аналіз журналу інциденту та генерація Postmortem-звіту")

        col_up, col_sample = st.columns([2, 1])
        uploaded_file = col_up.file_uploader(
            "Завантажити файл журналу інциденту (.log або .txt)",
            type=["log", "txt"],
            key="incident_file_uploader",
        )
        use_sample = col_sample.checkbox("Використати приклад каскадного збою Redis", value=True)

        default_log = ""
        if uploaded_file is not None:
            default_log = uploaded_file.getvalue().decode("utf-8", errors="replace")
        elif use_sample:
            default_log = SAMPLE_INCIDENT_LOG

        incident_log_text = st.text_area(
            "Текст журналу інциденту (мінімум 40 символів та 2 часові мітки)",
            value=default_log,
            height=190,
            key="incident_log_textarea",
        )

        limit_reached = st.session_state.session_runs >= service.config.max_runs_per_session
        if limit_reached:
            st.warning(
                f"Досягнуто ліміт запусків на сесію ({service.config.max_runs_per_session}). "
                "Оновіть сторінку або збільште MAX_RUNS_PER_SESSION."
            )

        run_clicked = st.button(
            "🚀 Запустити команду агентів",
            type="primary",
            disabled=limit_reached or not incident_log_text.strip(),
        )

        if run_clicked:
            st.session_state.session_runs += 1
            mode_tag = "demo" if is_demo else "live"
            with st.status("Виконання мультиагентного графа...", expanded=True) as status_box:
                status_box.write("Ініціалізація графа: валідація вхідного журналу та пошук контексту БЗ...")

                def _on_node_event(author: str, msg: str) -> None:
                    status_box.write(f"• **{author}**: {msg}")

                res = _run_async(
                    service.run_incident_team(
                        incident_log_text,
                        mode=mode_tag,
                        on_event=_on_node_event,
                    )
                )
                st.session_state.last_run_result = res
                if res["input_valid"]:
                    status_box.update(
                        label=f"Готово! Час: {res['elapsed_sec']} с | LLM викликів: {res['llm_calls']}",
                        state="complete",
                    )
                else:
                    status_box.update(
                        label="Відхилено на етапі вхідної валідації (без викликів LLM)",
                        state="error",
                    )

        last_res = st.session_state.last_run_result
        if last_res is not None:
            st.divider()
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("ID запуску", f"#{last_res['run_id']}")
            m2.metric("Час виконання", f"{last_res['elapsed_sec']} с")
            m3.metric("Викликів LLM", str(last_res["llm_calls"]))
            m4.metric("Ітерацій ревізії", str(last_res["revision_count"]))

            if last_res["kb_sources"]:
                st.success(f"Контекст із бази знань враховано: {', '.join(last_res['kb_sources'])}")

            st.caption(f"Траса виконання вузлів: {' → '.join(last_res['trace_nodes'])}")

            if last_res["input_valid"]:
                render_timeline_block(last_res["timeline"])

                st.subheader("Сформований звіт (Postmortem)")
                st.markdown(last_res["final_report"])

                st.divider()
                st.subheader("Експорт артефакту та збереження в базу знань (Human-in-the-Loop)")
                exp_filename, exp_content = service.export_postmortem_md(last_res["run_id"])
                st.download_button(
                    label=f"⬇️ Завантажити артефакт ({exp_filename})",
                    data=exp_content,
                    file_name=exp_filename,
                    mime="text/markdown",
                )

                confirm_save = st.checkbox(
                    "Підтверджую, що я перевірив Postmortem-звіт і погоджую його збереження в папку Inbox/ сховища",
                    key=f"confirm_hitl_{last_res['run_id']}",
                )
                if st.button(
                    "💾 Зберегти погоджений звіт у базу знань (Inbox/)",
                    disabled=not confirm_save,
                    key=f"save_hitl_btn_{last_res['run_id']}",
                ):
                    try:
                        saved_path = service.approve_and_save_to_vault(
                            last_res["run_id"], confirmed=confirm_save
                        )
                        st.success(f"Збережено до сховища без перезапису: `{saved_path}`")
                    except Exception as exc:
                        st.error(f"Помилка збереження: {exc}")
            else:
                st.error(last_res["final_report"])

    # ==================== ВКЛАДКА 3: ІСТОРІЯ ТА МЕТРИКИ ====================
    with tab_history:
        st.subheader("Журнал запусків, операційні метрики та оцінка якості")
        runs = service.get_history(limit=100)
        if not runs:
            st.info("Журнал запусків поки що порожній. Виконайте перший аналіз у вкладці «Команда агентів».")
        else:
            rated_runs = [r for r in runs if r["user_rating"] is not None]
            positive_pct = (
                round(100.0 * sum(1 for r in rated_runs if r["user_rating"] == 1) / len(rated_runs), 1)
                if rated_runs
                else 0.0
            )
            avg_time = round(sum(r["elapsed_sec"] for r in runs) / len(runs), 2)
            avg_llm = round(sum(r["llm_calls"] for r in runs) / len(runs), 2)

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Усього запусків", len(runs))
            k2.metric("Середній час", f"{avg_time} с")
            k3.metric("Середні виклики LLM", str(avg_llm))
            k4.metric("Позитивні оцінки", f"{positive_pct}% ({len(rated_runs)} оц.)")

            table_rows = [
                {
                    "ID": r["id"],
                    "Час (UTC)": r["created_at"],
                    "Режим": r["mode"],
                    "Валідний вхід": r["input_valid"],
                    "Час (с)": r["elapsed_sec"],
                    "LLM виклики": r["llm_calls"],
                    "Ревізії": r["revision_count"],
                    "Джерел БЗ": len(r["kb_sources"]),
                    "У базі знань": r["approved_to_kb"],
                    "Оцінка": "👍" if r["user_rating"] == 1 else ("👎" if r["user_rating"] == -1 else "—"),
                    "Коментар": r["user_comment"],
                }
                for r in runs
            ]
            st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

            csv_data = service.export_history_csv()
            st.download_button(
                label="📊 Експортувати журнал метрик у CSV",
                data=csv_data,
                file_name="workbench_metrics.csv",
                mime="text/csv",
            )

            st.divider()
            st.markdown("**Оцінити результат запуску:**")
            run_ids = [r["id"] for r in runs]
            selected_id = st.selectbox("Оберіть ID запуску", run_ids, key="rate_run_select")
            rating_choice = st.radio(
                "Оцінка корисності звіту",
                options=[1, -1],
                format_func=lambda x: "👍 Корисно та точно (1)" if x == 1 else "👎 Потребує доопрацювання (-1)",
                horizontal=True,
            )
            comment_txt = st.text_input("Коментар SRE-інженера", key="rate_comment_input")
            if st.button("Зберегти оцінку", key="save_rating_btn"):
                service.rate_run(int(selected_id), int(rating_choice), comment_txt)
                st.success(f"Оцінку для запуску #{selected_id} збережено у SQLite.")
                st.rerun()


def main() -> None:
    if os.getenv("WORKBENCH_DEMO_MODE", "").strip() == "1":
        from tests.demo_app import get_demo_service

        render_workbench(get_demo_service(), is_demo=True)
    else:
        render_workbench(get_live_service(), is_demo=False)


if __name__ == "__main__":
    main()
