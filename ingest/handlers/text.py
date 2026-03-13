"""Text handlers."""
from __future__ import annotations

import csv
import json
from typing import Any, Dict, List


def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def load_csv_documents(path: str, text_column: str | None = None) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if text_column and text_column in row:
                text = row.get(text_column, "")
            elif "text" in row:
                text = row.get("text", "")
            else:
                # join all fields
                text = " ".join(f"{k}:{v}" for k, v in row.items() if v)
            docs.append({"id": row.get("id") or f"row_{i}", "text": text, "meta": {"row": i}})
    return docs


def load_jsonl_documents(path: str) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            docs.append(json.loads(line))
    return docs
