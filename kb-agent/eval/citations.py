from __future__ import annotations

import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

from kb.vault import load_vault

CITATION_RE = re.compile(r"\[\[([^\]|#]+)(?:#([^\]|]+))?\]\]")


def verify_trace_citations(trace_file: Path, valid_titles: set[str]) -> tuple[bool, list[str], list[str]]:
    data = json.loads(trace_file.read_text(encoding="utf-8"))
    answer = data.get("final_answer", "")
    gathered_text = "\n".join(data.get("facts_gathered", []))

    found = CITATION_RE.findall(answer)
    if not found:
        # Если агент честно ответил NOT_FOUND / вне базы, ссылок может не быть
        if "немає" in answer.lower() or "відсутн" in answer.lower() or "не містить" in answer.lower():
            return True, [], []
        return False, [], ["У відповіді відсутні вікі-посилання [[Нотатка#Розділ]]."]

    valid_refs: list[str] = []
    errors: list[str] = []

    for note_title, section in found:
        title_clean = note_title.strip()
        full_ref = f"[[{title_clean}#{section.strip()}]]" if section else f"[[{title_clean}]]"
        if title_clean not in valid_titles:
            errors.append(f"Неіснуюча нотатка у посиланні: {full_ref}")
        elif f"[[{title_clean}" not in gathered_text:
            errors.append(f"Нотатка {full_ref} не була отримана під час пошуку/читання у цій сесії.")
        else:
            valid_refs.append(full_ref)

    return len(errors) == 0, valid_refs, errors


def main() -> None:
    load_dotenv()
    vault_path = os.getenv("VAULT_PATH", "/mnt/c/Users/Lenovo/Documents/kb-vault")
    notes = load_vault(vault_path)
    valid_titles = {n.title for n in notes}

    traces_dir = Path("traces")
    trace_files = sorted(traces_dir.glob("trace_*.json"))
    if not trace_files:
        print("У папці traces/ немає файлів трасування.")
        return

    all_ok = True
    for tf in trace_files:
        ok, refs, errs = verify_trace_citations(tf, valid_titles)
        status = "OK" if ok else "FAIL"
        print(f"[{status}] {tf.name} | Дійсні посилання: {refs}")
        for e in errs:
            all_ok = False
            print(f"       Помилка: {e}")

    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()