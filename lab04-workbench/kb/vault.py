from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import frontmatter

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
IGNORED_DIRS = {".obsidian", "_templates", ".trash"}


@dataclass(slots=True)
class Note:
    rel_path: str
    title: str
    body: str
    tags: list[str] = field(default_factory=list)
    source: str = ""
    updated: str = ""
    links: list[str] = field(default_factory=list)
    sha256: str = ""


def resolve_safe_note_path(vault_root: Path, note_path: str) -> Path:
    """Проверяет, что путь не выходит за пределы хранилища (защита от path traversal)."""
    root = vault_root.resolve()
    cleaned = note_path.strip().lstrip("/")
    if not cleaned:
        raise ValueError("Пустой путь к заметке.")
    candidate = (root / cleaned).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"Запрещённый выход за пределы хранилища: {note_path}")
    if candidate.suffix != ".md" and (candidate.with_suffix(".md")).is_relative_to(root):
        if not candidate.exists() and candidate.with_suffix(".md").exists():
            candidate = candidate.with_suffix(".md")
    return candidate


def parse_note_file(vault_root: Path, file_path: Path) -> Note:
    raw_bytes = file_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    post = frontmatter.loads(raw_bytes.decode("utf-8"))

    raw_tags = post.metadata.get("tags", [])
    if isinstance(raw_tags, str):
        tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
    elif isinstance(raw_tags, list):
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
    else:
        tags = []

    links = list(dict.fromkeys(m.strip() for m in WIKILINK_RE.findall(post.content)))
    rel_path = file_path.resolve().relative_to(vault_root.resolve()).as_posix()

    return Note(
        rel_path=rel_path,
        title=file_path.stem,
        body=post.content.strip(),
        tags=tags,
        source=str(post.metadata.get("source", "")),
        updated=str(post.metadata.get("updated", "")),
        links=links,
        sha256=digest,
    )


def load_vault(vault_path: str | Path) -> list[Note]:
    root = Path(vault_path).resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Хранилище Obsidian не найдено: {root}")

    notes: list[Note] = []
    for md_file in sorted(root.rglob("*.md")):
        rel_parts = md_file.relative_to(root).parts
        if any(part in IGNORED_DIRS or part.startswith(".") for part in rel_parts):
            continue
        notes.append(parse_note_file(root, md_file))
    return notes
