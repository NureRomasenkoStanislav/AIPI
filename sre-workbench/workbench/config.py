from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(slots=True)
class WorkbenchConfig:
    gemini_api_key: str
    gemini_model: str
    embed_model: str
    embed_dim: int
    vault_path: Path
    obsidian_vault_name: str
    chroma_path: Path
    collection_name: str
    kb_max_distance: float
    kb_top_k: int
    db_path: Path
    max_runs_per_session: int

    @classmethod
    def from_env(cls, env_file: str | Path | None = None) -> WorkbenchConfig:
        if env_file:
            load_dotenv(env_file, override=False)
        else:
            load_dotenv(override=False)

        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            embed_model=os.getenv("EMBED_MODEL", "gemini-embedding-001").strip(),
            embed_dim=int(os.getenv("EMBED_DIM", "768")),
            vault_path=Path(os.getenv("VAULT_PATH", "/mnt/c/Users/Lenovo/Documents/kb-vault")),
            obsidian_vault_name=os.getenv("OBSIDIAN_VAULT", "kb-vault").strip(),
            chroma_path=Path(os.getenv("CHROMA_PATH", "./chroma_data")),
            collection_name=os.getenv("COLLECTION_NAME", "refactoring_kb").strip(),
            kb_max_distance=float(os.getenv("KB_MAX_DISTANCE", "0.45")),
            kb_top_k=int(os.getenv("KB_TOP_K", "4")),
            db_path=Path(os.getenv("WORKBENCH_DB_PATH", "./workbench.db")),
            max_runs_per_session=int(os.getenv("MAX_RUNS_PER_SESSION", "15")),
        )

    def validate_live_ready(self) -> tuple[bool, list[str]]:
        errors: list[str] = []
        if not self.gemini_api_key:
            errors.append("Відсутній GEMINI_API_KEY у файлі .env або змінних оточення.")
        if not self.vault_path.exists():
            errors.append(f"Шлях до сховища Obsidian не знайдено: {self.vault_path}")
        return len(errors) == 0, errors
