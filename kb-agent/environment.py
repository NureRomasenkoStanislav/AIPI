from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from kb.embedder import EmbedderProtocol, GeminiEmbedder
from kb.store import ChromaStore
from kb.vault import resolve_safe_note_path

load_dotenv()


class KnowledgeEnvironment:
    def __init__(
        self,
        vault_path: str | Path | None = None,
        store: ChromaStore | None = None,
        embedder: EmbedderProtocol | None = None,
        max_distance: float | None = None,
        top_k: int | None = None,
    ) -> None:
        self.vault_root = Path(
            vault_path or os.getenv("VAULT_PATH", "/mnt/c/Users/Lenovo/Documents/kb-vault")
        ).resolve()
        self.max_distance = (
            max_distance if max_distance is not None else float(os.getenv("KB_MAX_DISTANCE", "0.35"))
        )
        self.top_k = top_k if top_k is not None else int(os.getenv("KB_TOP_K", "4"))

        self.embedder = embedder or GeminiEmbedder(
            model_name=os.getenv("EMBED_MODEL", "gemini-embedding-001"),
            dim=int(os.getenv("EMBED_DIM", "768")),
        )
        self.store = store or ChromaStore(
            persist_dir=os.getenv("CHROMA_DIR", "./chroma_data"),
            collection_name=os.getenv("COLLECTION_NAME", "refactoring_kb"),
            embed_model=self.embedder.model_name,
            embed_dim=self.embedder.dim,
        )

    def search_knowledge(self, query: str, tag: str | None = None) -> str:
        if not query or not query.strip():
            return "NOT_FOUND: Порожній пошуковий запит."

        q_vec = self.embedder.embed_query(query.strip())
        hits = self.store.query(q_vec, top_k=self.top_k, tag=tag)
        accepted = [h for h in hits if h["distance"] <= self.max_distance]

        if not accepted:
            return "NOT_FOUND: У базі знань немає релевантних фрагментів нижче порогу відстані."

        blocks: list[str] = []
        for h in accepted:
            meta = h["metadata"]
            citation = meta.get("citation", "[[Невідома нотатка]]")
            note_path = meta.get("note_path", "")
            dist = h["distance"]
            blocks.append(
                f'<fragment source="{citation}" path="{note_path}" distance="{dist:.4f}">\n'
                f"{h['text']}\n"
                f"</fragment>"
            )
        return "\n\n".join(blocks)

    def read_note(self, note_path: str) -> str:
        try:
            target = resolve_safe_note_path(self.vault_root, note_path)
        except ValueError as exc:
            return f"ACCESS_DENIED: {exc}"

        if not target.exists() or not target.is_file():
            return f"NOT_FOUND: Нотатку '{note_path}' не знайдено у сховищі."

        rel = target.relative_to(self.vault_root).as_posix()
        content = target.read_text(encoding="utf-8")
        return f'<note path="{rel}" citation="[[{target.stem}]]">\n{content}\n</note>'