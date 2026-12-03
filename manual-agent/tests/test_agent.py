"""Модульні та сценарні тести для детермінованої частини та циклу агента без API."""

from agent import run_agent
from environment import get_inverse_refactoring, lookup_refactoring
from schemas import AgentDecision
from validator import validate_decision


def test_lookup_existing_refactoring():
    res = lookup_refactoring("Extract Method")
    assert "ID: extract_method" in res
    assert "Composing Methods" in res


def test_lookup_missing_refactoring():
    res = lookup_refactoring("non_existent_pattern")
    assert res.startswith("NOT_FOUND")


def test_get_inverse_refactoring():
    res = get_inverse_refactoring("extract_method")
    assert "inline_method" in res


def test_validator_rejects_unknown_action():
    bad_decision = AgentDecision(
        action="delete_database",
        arguments={"technique": "extract_method"},
        decision_summary="Спроба недозволеної дії",
    )
    ok, err = validate_decision(bad_decision)
    assert ok is False
    assert err is not None and "Невідома або заборонена дія" in err


def test_agent_loop_normal_finish_without_api():
    scripted = [
        AgentDecision(
            action="lookup_refactoring",
            arguments={"technique": "move_method"},
            decision_summary="Отримати факти про move_method",
        ),
        AgentDecision(
            action="finish",
            arguments={"answer": "Move Method переносить метод у клас, до даних якого він звертається найчастіше."},
            decision_summary="Надати відповідь",
        ),
    ]
    calls = {"idx": 0}

    def fake_decision(_obs: str) -> AgentDecision:
        d = scripted[calls["idx"]]
        calls["idx"] += 1
        return d

    state = run_agent("Що таке Move Method?", decision_fn=fake_decision, save_to_disk=False)
    assert state.done is True
    assert state.stop_reason == "finish"
    assert state.step == 2
    assert "lookup_refactoring:move_method" in state.facts_gathered


def test_agent_loop_stops_on_max_steps():
    def looping_decision(_obs: str) -> AgentDecision:
        return AgentDecision(
            action="lookup_refactoring",
            arguments={"technique": "extract_method"},
            decision_summary="Повторний пошук без фінішу",
        )

    state = run_agent("Нескінченний пошук", decision_fn=looping_decision, max_steps=4, save_to_disk=False)
    assert state.done is True
    assert state.step == 4
    assert state.stop_reason is not None and "MAX_STEPS" in state.stop_reason


def test_agent_loop_converts_unknown_action_to_observation():
    scripted = [
        AgentDecision(
            action="hack_system",
            arguments={"x": "1"},
            decision_summary="Хибна дія",
        ),
        AgentDecision(
            action="finish",
            arguments={"answer": "Виправлено після зауваження валідатора."},
            decision_summary="Коректне завершення",
        ),
    ]
    calls = {"idx": 0}

    def fake_decision(_obs: str) -> AgentDecision:
        d = scripted[calls["idx"]]
        calls["idx"] += 1
        return d

    state = run_agent("Перевірка відновлення", decision_fn=fake_decision, save_to_disk=False)
    assert state.done is True
    assert state.stop_reason == "finish"
    assert state.step == 2
    assert state.trace[0].validation_ok is False
    assert any("Валідатор відхилив дію" in h for h in state.history)