from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path


def sanitize_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-")
    return cleaned[:48] or "incident-postmortem"


def format_postmortem_artifact(
    *,
    run_id: int,
    report_markdown: str,
    kb_sources: list[str],
    created_at: str | None = None,
) -> tuple[str, str]:
    """Формує артефакт етапу 'Postmortem .md' з YAML frontmatter для передачі команді розробки."""
    ts = created_at or datetime.now(UTC).strftime("%Y-%m-%d")
    first_line = report_markdown.splitlines()[0] if report_markdown.strip() else "incident"
    slug = sanitize_slug(first_line.lstrip("# ").replace("POSTMORTEM:", ""))
    filename = f"postmortem_{run_id:03d}_{slug}.md"

    sources_yaml = ", ".join(f'"{s}"' for s in kb_sources)
    frontmatter = (
        "---\n"
        f"postmortem_id: PM-{run_id:03d}\n"
        "stage: Maintenance / Operations\n"
        "owner_role: SRE Engineer\n"
        f"created_at: {ts}\n"
        f"kb_references: [{sources_yaml}]\n"
        "status: approved_for_next_stage\n"
        "---\n\n"
    )
    content = report_markdown if report_markdown.startswith("---") else frontmatter + report_markdown
    return filename, content


def save_approved_to_vault_inbox(
    *,
    vault_root: Path,
    filename: str,
    content: str,
    confirmed: bool,
) -> Path:
    """Human-in-the-Loop запис погодженого Postmortem у папку Inbox/ без перезапису наявних файлів."""
    if not confirmed:
        raise PermissionError(
            "Збереження в базу знань заблоковано: потрібне явне підтвердження людини (confirmed=True)."
        )

    inbox_dir = (vault_root / "Inbox").resolve()
    root_resolved = vault_root.resolve()
    if not inbox_dir.is_relative_to(root_resolved):
        raise ValueError("Некоректний шлях до директорії Inbox сховища.")

    inbox_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    if not safe_name.endswith(".md"):
        safe_name += ".md"

    target = inbox_dir / safe_name
    stem = target.stem
    suffix = target.suffix
    counter = 1
    while target.exists():
        target = inbox_dir / f"{stem}_{counter}{suffix}"
        counter += 1

    target.write_text(content, encoding="utf-8")
    return target
