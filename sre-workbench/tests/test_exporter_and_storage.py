from __future__ import annotations

from pathlib import Path

import pytest

from workbench.exporter import format_postmortem_artifact, save_approved_to_vault_inbox
from workbench.storage import RunStorage


def test_format_postmortem_artifact_contains_frontmatter_and_sources() -> None:
    filename, content = format_postmortem_artifact(
        run_id=7,
        report_markdown="# POSTMORTEM: Redis Outage\n\n## 1. Summary\nTest",
        kb_sources=["[[Circuit Breaker Pattern#Рішення та рекомендації]]"],
        created_at="2026-12-06",
    )
    assert filename.startswith("postmortem_007_")
    assert filename.endswith(".md")
    assert "postmortem_id: PM-007" in content
    assert "Circuit Breaker Pattern" in content


def test_save_approved_to_vault_inbox_blocks_without_confirmation(tmp_path: Path) -> None:
    with pytest.raises(PermissionError):
        save_approved_to_vault_inbox(
            vault_root=tmp_path,
            filename="postmortem_001.md",
            content="# Test",
            confirmed=False,
        )
    assert not (tmp_path / "Inbox" / "postmortem_001.md").exists()


def test_save_approved_to_vault_inbox_creates_unique_filenames_without_overwrite(
    tmp_path: Path,
) -> None:
    p1 = save_approved_to_vault_inbox(
        vault_root=tmp_path,
        filename="postmortem_001.md",
        content="Version 1",
        confirmed=True,
    )
    p2 = save_approved_to_vault_inbox(
        vault_root=tmp_path,
        filename="postmortem_001.md",
        content="Version 2",
        confirmed=True,
    )
    assert p1.name == "postmortem_001.md"
    assert p2.name == "postmortem_001_1.md"
    assert p1.read_text(encoding="utf-8") == "Version 1"
    assert p2.read_text(encoding="utf-8") == "Version 2"


def test_sqlite_storage_records_rates_and_exports_csv(tmp_path: Path) -> None:
    storage = RunStorage(tmp_path / "test.db")
    run_id = storage.record_run(
        mode="demo",
        input_preview="2026-12-05 10:00 ERROR test log",
        input_valid=True,
        elapsed_sec=1.25,
        llm_calls=4,
        revision_count=0,
        kb_sources=["[[Circuit Breaker Pattern]]"],
        trace_nodes=["validate_input", "fetch_kb_context", "reviewer"],
        timeline=[],
        final_report="# POSTMORTEM: Test",
    )
    storage.update_rating(run_id, 1, "Чітка хронологія")
    storage.mark_saved_to_kb(run_id, "/vault/Inbox/postmortem_001.md")

    saved = storage.get_run(run_id)
    assert saved is not None
    assert saved["user_rating"] == 1
    assert saved["approved_to_kb"] is True

    csv_text = storage.export_csv()
    assert "id,created_at,mode,input_valid" in csv_text
    assert "Чітка хронологія" in csv_text
