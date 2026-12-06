from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

TESTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TESTS_DIR.parent
DEMO_APP = str(TESTS_DIR / "demo_app.py")
MAIN_APP = str(ROOT_DIR / "streamlit_app.py")


def test_apptest_renders_three_tabs_and_demo_mode() -> None:
    at = AppTest.from_file(DEMO_APP, default_timeout=15)
    at.run()
    assert not at.exception
    tab_labels = [t.label for t in at.tabs]
    assert tab_labels == ["1. База знань", "2. Команда агентів", "3. Історія та метрики"]


def test_apptest_kb_chat_preserves_history_and_shows_citations() -> None:
    at = AppTest.from_file(DEMO_APP, default_timeout=15)
    at.run()
    at.tabs[0].text_input[0].input("Як запобігти retry storm у Redis?")
    at.tabs[0].form_submit_button[0].click().run()
    assert not at.exception
    assert len(at.session_state["kb_chat"]) == 2
    assert "Circuit Breaker Pattern" in at.session_state["kb_chat"][1]["content"]


def test_apptest_agent_team_run_and_human_in_the_loop_gate() -> None:
    at = AppTest.from_file(DEMO_APP, default_timeout=20)
    at.run()
    run_btn = next(b for b in at.button if "Запустити команду агентів" in b.label)
    run_btn.click().run()
    assert not at.exception
    assert at.session_state["last_run_result"] is not None
    assert at.session_state["last_run_result"]["input_valid"] is True

    save_btn = next(b for b in at.button if "Зберегти погоджений звіт" in b.label)
    assert save_btn.disabled is True

    confirm_cb = next(c for c in at.checkbox if "Підтверджую" in c.label)
    confirm_cb.check().run()
    save_btn = next(b for b in at.button if "Зберегти погоджений звіт" in b.label)
    assert save_btn.disabled is False
    save_btn.click().run()
    assert any("Збережено до сховища без перезапису" in s.value for s in at.success)


def test_apptest_shows_error_when_live_config_missing(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("VAULT_PATH", "/nonexistent/path/to/vault")
    monkeypatch.delenv("WORKBENCH_DEMO_MODE", raising=False)
    at = AppTest.from_file(MAIN_APP, default_timeout=15)
    at.run()
    assert not at.exception
    assert any("Помилка конфігурації" in e.value for e in at.error)
