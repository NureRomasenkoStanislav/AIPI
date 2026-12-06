from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import chromadb


class EmbedderMismatch(RuntimeError):
    """Исключение при несовпадении модели или размерности эмбеддингов в коллекции."""


class ChromaStore:
    def __init__(
        self,
        persist_dir: str | Path = "./chroma_data",
        collection_name: str = "refactoring_kb",
        embed_model: str = "gemini-embedding-001",
        embed_dim: int = 768,
        chroma_host: str | None = None,
    ) -> None:
        host = chroma_host if chroma_host is not None else os.getenv("CHROMA_HOST", "").strip()
        if host:
            hostname, _, port_str = host.partition(":")
            port = int(port_str) if port_str else 8000
            self.client = chromadb.HttpClient(host=hostname, port=port)
        else:
            Path(persist_dir).mkdir(parents=True, exist_ok=True)
            self.client = chromadb.PersistentClient(path=str(persist_dir))

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={
                "hnsw:space": "cosine",
                "embed_model": embed_model,
                "embed_dim": int(embed_dim),
            },
        )

        meta = self.collection.metadata or {}
        saved_model = meta.get("embed_model")
        saved_dim = meta.get("embed_dim")
        if saved_model and saved_model != embed_model:
            raise EmbedderMismatch(
                f"Несовпадение модели эмбеддингов: в коллекции '{saved_model}', передано '{embed_model}'."
            )
        if saved_dim is not None and int(saved_dim) != int(embed_dim):
            raise EmbedderMismatch(
                f"Несовпадение размерности эмбеддингов: в коллекции {saved_dim}, передано {embed_dim}."
            )

    def get_indexed_hashes(self) -> dict[str, str]:
        existing = self.collection.get(include=["metadatas"])
        hashes: dict[str, str] = {}
        for meta in existing.get("metadatas") or []:
            if meta and "note_path" in meta and "sha256" in meta:
                hashes[str(meta["note_path"])] = str(meta["sha256"])
        return hashes

    def delete_by_note_path(self, note_path: str) -> None:
        self.collection.delete(where={"note_path": note_path})

    def upsert_chunks(self, chunks: list[Any], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                "note_path": c.note_path,
                "note_title": c.note_title,
                "section": c.section,
                "citation": c.citation,
                "tags_csv": f",{','.join(c.tags)},",
                "source": c.source,
                "updated": c.updated,
                "sha256": c.sha256,
            }
            for c in chunks
        ]
        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def query(
        self,
        query_embedding: list[float],
        top_k: int = 4,
        tag: str | None = None,
    ) -> list[dict[str, Any]]:
        where_filter = {"tags_csv": {"$contains": f",{tag.strip()},"}} if tag and tag.strip() else None
        total = self.collection.count()
        if total == 0:
            return []
        n_results = min(top_k, total)
        res = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        hits: list[dict[str, Any]] = []
        for doc, meta, dist in zip(docs, metas, dists, strict=False):
            hits.append(
                {
                    "text": doc,
                    "metadata": meta or {},
                    "distance": float(dist),
                }
            )
        return hits
