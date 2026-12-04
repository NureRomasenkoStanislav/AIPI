from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from kb.embedder import GeminiEmbedder
from kb.store import ChromaStore


def evaluate_thresholds(
    dataset_path: Path,
    store: ChromaStore,
    embedder: GeminiEmbedder,
    thresholds: list[float],
    top_k: int = 4,
) -> None:
    items = json.loads(dataset_path.read_text(encoding="utf-8"))
    cached_results: list[tuple[dict, list[dict]]] = []

    for item in items:
        q_vec = embedder.embed_query(item["query"])
        hits = store.query(q_vec, top_k=top_k)
        cached_results.append((item, hits))

    print("\n=== ДЕТАЛІ ЗАПИТІВ (TOP-1 ВІДСТАНЬ) ===")
    for item, hits in cached_results:
        best_dist = hits[0]["distance"] if hits else 1.0
        best_note = hits[0]["metadata"].get("note_title", "-") if hits else "-"
        tag = "IN_KB " if item["in_kb"] else "OUT_KB"
        print(f"[{item['id']}] ({tag}) min_dist={best_dist:.4f} | top1='{best_note}' | {item['query']}")

    print("\n=== ТАБЛИЦЯ КАЛІБРУВАННЯ ПОРОГУ KB_MAX_DISTANCE ===")
    header = f"{'Поріг':<8} | {'hit@4':<8} | {'MRR':<8} | {'Хибні прийняття (OUT_KB)':<25} | {'Пропуски (IN_KB)'}"
    print(header)
    print("-" * len(header))

    in_kb_items = [(it, hits) for it, hits in cached_results if it["in_kb"]]
    out_kb_items = [(it, hits) for it, hits in cached_results if not it["in_kb"]]

    for th in thresholds:
        hits_at_k = 0
        rr_sum = 0.0
        false_misses = 0

        for item, hits in in_kb_items:
            accepted = [h for h in hits if h["distance"] <= th]
            if not accepted:
                false_misses += 1
                continue
            expected = set(item["expected_notes"])
            rank = None
            for idx, h in enumerate(accepted, start=1):
                if h["metadata"].get("note_title") in expected:
                    rank = idx
                    break
            if rank is not None:
                hits_at_k += 1
                rr_sum += 1.0 / rank

        false_accepts = sum(
            1 for _, hits in out_kb_items if any(h["distance"] <= th for h in hits)
        )

        hit_rate = hits_at_k / len(in_kb_items) if in_kb_items else 0.0
        mrr = rr_sum / len(in_kb_items) if in_kb_items else 0.0
        print(
            f"{th:<8.2f} | {hit_rate:<8.3f} | {mrr:<8.3f} | "
            f"{false_accepts}/{len(out_kb_items):<23} | {false_misses}/{len(in_kb_items)}"
        )


def main() -> None:
    load_dotenv()
    store = ChromaStore(
        persist_dir=os.getenv("CHROMA_DIR", "./chroma_data"),
        collection_name=os.getenv("COLLECTION_NAME", "refactoring_kb"),
        embed_model=os.getenv("EMBED_MODEL", "gemini-embedding-001"),
        embed_dim=int(os.getenv("EMBED_DIM", "768")),
    )
    embedder = GeminiEmbedder(
        model_name=os.getenv("EMBED_MODEL", "gemini-embedding-001"),
        dim=int(os.getenv("EMBED_DIM", "768")),
    )
    thresholds = [0.30, 0.35, 0.40, 0.45, 0.50, 0.60]
    evaluate_thresholds(Path("eval/retrieval_set.json"), store, embedder, thresholds, top_k=4)


if __name__ == "__main__":
    main()