from __future__ import annotations

import csv
import io
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class RunStorage:
    """SQLite-журнал запусків мультиагентної системи, метрик та оцінок SRE-інженера."""

    def __init__(self, db_path: str | Path = "./workbench.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    input_preview TEXT NOT NULL,
                    input_valid INTEGER NOT NULL,
                    elapsed_sec REAL NOT NULL,
                    llm_calls INTEGER NOT NULL,
                    revision_count INTEGER NOT NULL,
                    kb_sources_json TEXT NOT NULL,
                    trace_json TEXT NOT NULL,
                    timeline_json TEXT NOT NULL,
                    final_report TEXT NOT NULL,
                    approved_to_kb INTEGER NOT NULL DEFAULT 0,
                    saved_kb_path TEXT NOT NULL DEFAULT '',
                    user_rating INTEGER,
                    user_comment TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.commit()

    def record_run(
        self,
        *,
        mode: str,
        input_preview: str,
        input_valid: bool,
        elapsed_sec: float,
        llm_calls: int,
        revision_count: int,
        kb_sources: list[str],
        trace_nodes: list[str],
        timeline: list[dict[str, Any]],
        final_report: str,
    ) -> int:
        now_iso = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO runs (
                    created_at, mode, input_preview, input_valid, elapsed_sec,
                    llm_calls, revision_count, kb_sources_json, trace_json,
                    timeline_json, final_report
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_iso,
                    mode,
                    input_preview[:160],
                    1 if input_valid else 0,
                    round(float(elapsed_sec), 3),
                    int(llm_calls),
                    int(revision_count),
                    json.dumps(kb_sources, ensure_ascii=False),
                    json.dumps(trace_nodes, ensure_ascii=False),
                    json.dumps(timeline, ensure_ascii=False),
                    final_report,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if not row:
                return None
            return self._row_to_dict(row)

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_dict(r) for r in rows]

    def update_rating(self, run_id: int, rating: int, comment: str = "") -> None:
        if rating not in (-1, 1):
            raise ValueError("Оцінка має бути 1 (корисно) або -1 (потребує покращення).")
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET user_rating = ?, user_comment = ? WHERE id = ?",
                (rating, comment.strip(), run_id),
            )
            conn.commit()

    def mark_saved_to_kb(self, run_id: int, saved_path: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET approved_to_kb = 1, saved_kb_path = ? WHERE id = ?",
                (saved_path, run_id),
            )
            conn.commit()

    def export_csv(self) -> str:
        runs = self.list_runs(limit=1000)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "created_at",
                "mode",
                "input_valid",
                "elapsed_sec",
                "llm_calls",
                "revision_count",
                "kb_sources_count",
                "approved_to_kb",
                "user_rating",
                "user_comment",
            ]
        )
        for r in runs:
            writer.writerow(
                [
                    r["id"],
                    r["created_at"],
                    r["mode"],
                    r["input_valid"],
                    r["elapsed_sec"],
                    r["llm_calls"],
                    r["revision_count"],
                    len(r["kb_sources"]),
                    r["approved_to_kb"],
                    r["user_rating"] if r["user_rating"] is not None else "",
                    r["user_comment"],
                ]
            )
        return buf.getvalue()

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["input_valid"] = bool(d["input_valid"])
        d["approved_to_kb"] = bool(d["approved_to_kb"])
        d["kb_sources"] = json.loads(d.pop("kb_sources_json"))
        d["trace_nodes"] = json.loads(d.pop("trace_json"))
        d["timeline"] = json.loads(d.pop("timeline_json"))
        return d
