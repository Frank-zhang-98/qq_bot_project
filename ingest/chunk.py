"""Chunking utilities."""
from __future__ import annotations

from typing import Any, Dict, List


def chunk_text(text: str, chunk_size: int, overlap: int) -> List[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    step = max(1, chunk_size - overlap)
    chunks = []
    for i in range(0, len(text), step):
        chunk = text[i : i + chunk_size]
        if chunk:
            chunks.append(chunk)
        if i + chunk_size >= len(text):
            break
    return chunks


def build_chunks(doc: Dict[str, Any], chunk_size: int, overlap: int) -> List[Dict[str, Any]]:
    texts = chunk_text(doc.get("text", ""), chunk_size, overlap)
    chunks: List[Dict[str, Any]] = []
    for idx, chunk_str in enumerate(texts):
        chunk_id = f"{doc['id']}_c{idx}"
        meta = dict(doc.get("meta", {}))
        meta["source_doc_id"] = doc["id"]
        meta["chunk_index"] = idx
        chunks.append({
            "id": chunk_id,
            "doc_id": doc["id"],
            "text": chunk_str,
            "meta": meta,
        })
    return chunks
