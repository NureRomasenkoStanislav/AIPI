from __future__ import annotations

import re
from dataclasses import dataclass

from kb.vault import Note

H2_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)


@dataclass(slots=True)
class Chunk:
    chunk_id: str
    note_path: str
    note_title: str
    section: str
    citation: str
    text: str
    tags: list[str]
    source: str
    updated: str
    sha256: str


def _split_long_text(text: str, chunk_chars: int, overlap: int) -> list[str]:
    cleaned = text.strip()
    if len(cleaned) <= chunk_chars:
        return [cleaned] if cleaned else []

    parts: list[str] = []
    start = 0
    step = max(1, chunk_chars - overlap)
    while start < len(cleaned):
        end = start + chunk_chars
        piece = cleaned[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= len(cleaned):
            break
        start += step
    return parts


def chunk_note(note: Note, chunk_chars: int = 800, overlap: int = 120) -> list[Chunk]:
    matches = list(H2_RE.finditer(note.body))
    sections: list[tuple[str, str]] = []

    if not matches:
        sections.append(("Вступ", note.body))
    else:
        if matches[0].start() > 0:
            intro = note.body[: matches[0].start()].strip()
            if intro:
                sections.append(("Вступ", intro))
        for idx, match in enumerate(matches):
            sec_title = match.group(1).strip()
            sec_start = match.end()
            sec_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(note.body)
            sec_body = note.body[sec_start:sec_end].strip()
            if sec_body:
                sections.append((sec_title, sec_body))

    chunks: list[Chunk] = []
    chunk_idx = 0
    for sec_title, sec_body in sections:
        pieces = _split_long_text(sec_body, chunk_chars=chunk_chars, overlap=overlap)
        for piece in pieces:
            citation = f"[[{note.title}#{sec_title}]]" if sec_title != "Вступ" else f"[[{note.title}]]"
            contextual_text = f"{note.title} — {sec_title}\n{piece}"
            chunks.append(
                Chunk(
                    chunk_id=f"{note.rel_path}::chunk_{chunk_idx}",
                    note_path=note.rel_path,
                    note_title=note.title,
                    section=sec_title,
                    citation=citation,
                    text=contextual_text,
                    tags=note.tags,
                    source=note.source,
                    updated=note.updated,
                    sha256=note.sha256,
                )
            )
            chunk_idx += 1
    return chunks
