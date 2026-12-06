from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from kb.chunker import chunk_note
from kb.embedder import EmbedderProtocol, GeminiEmbedder
from kb.store import ChromaStore
from kb.vault import load_vault


@dataclass(slots=True)
class IndexStats:
    total_notes: int
    added_or_updated: int
    skipped: int
    deleted: int
    total_chunks: int


def run_incremental_index(
    vault_path: str | Path,
    store: ChromaStore,
    embedder: EmbedderProtocol,
    chunk_chars: int = 800,
    overlap: int = 120,
) -> IndexStats:
    notes = load_vault(vault_path)
    current_by_path = {n.rel_path: n for n in notes}
    indexed_hashes = store.get_indexed_hashes()

    added_or_updated = 0
    skipped = 0
    deleted = 0

    for old_path in set(indexed_hashes.keys()) - set(current_by_path.keys()):
        store.delete_by_note_path(old_path)
        deleted += 1

    for rel_path, note in current_by_path.items():
        if indexed_hashes.get(rel_path) == note.sha256:
            skipped += 1
            continue

        store.delete_by_note_path(rel_path)
        chunks = chunk_note(note, chunk_chars=chunk_chars, overlap=overlap)
        if chunks:
            vectors = embedder.embed_documents([c.text for c in chunks])
            store.upsert_chunks(chunks, vectors)
        added_or_updated += 1

    return IndexStats(
        total_notes=len(notes),
        added_or_updated=added_or_updated,
        skipped=skipped,
        deleted=deleted,
        total_chunks=store.collection.count(),
    )


def main() -> None:
    load_dotenv()
    vault_path = os.getenv("VAULT_PATH", "/mnt/c/Users/Lenovo/Documents/kb-vault")
    chroma_dir = os.getenv("CHROMA_DIR", "./chroma_data")
    collection_name = os.getenv("COLLECTION_NAME", "refactoring_kb")
    embed_model = os.getenv("EMBED_MODEL", "gemini-embedding-001")
    embed_dim = int(os.getenv("EMBED_DIM", "768"))

    embedder = GeminiEmbedder(model_name=embed_model, dim=embed_dim)
    store = ChromaStore(
        persist_dir=chroma_dir,
        collection_name=collection_name,
        embed_model=embed_model,
        embed_dim=embed_dim,
    )
    stats = run_incremental_index(vault_path=vault_path, store=store, embedder=embedder)
    print(
        f"[INDEXER] Нотаток у сховищі: {stats.total_notes} | "
        f"Оновлено/додано: {stats.added_or_updated} | "
        f"Пропущено без змін: {stats.skipped} | "
        f"Видалено: {stats.deleted} | "
        f"Усього фрагментів у Chroma: {stats.total_chunks}"
    )


if __name__ == "__main__":
    main()
