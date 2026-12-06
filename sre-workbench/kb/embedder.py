from __future__ import annotations

import os
from typing import Protocol

from google import genai
from google.genai import types


class EmbedderProtocol(Protocol):
    model_name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class GeminiEmbedder:
    def __init__(
        self,
        model_name: str | None = None,
        dim: int | None = None,
        api_key: str | None = None,
    ) -> None:
        self.model_name = model_name or os.getenv("EMBED_MODEL", "gemini-embedding-001")
        self.dim = dim or int(os.getenv("EMBED_DIM", "768"))
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Не задан GEMINI_API_KEY в переменных окружения (.env).")
        self._client = genai.Client(api_key=key)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for text in texts:
            resp = self._client.models.embed_content(
                model=self.model_name,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_DOCUMENT",
                    output_dimensionality=self.dim,
                ),
            )
            vectors.append(list(resp.embeddings[0].values))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        resp = self._client.models.embed_content(
            model=self.model_name,
            contents=text,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=self.dim,
            ),
        )
        return list(resp.embeddings[0].values)
