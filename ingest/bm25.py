"""BM25 index helpers."""
from __future__ import annotations

from typing import Dict, List
import pickle

from rank_bm25 import BM25Okapi


def tokenize(text: str) -> List[str]:
    text = text.strip()
    if not text:
        return []
    try:
        import jieba
        tokens = [t.strip() for t in jieba.lcut(text) if t.strip()]
        return tokens if tokens else list(text)
    except Exception:
        return [ch for ch in text if ch.strip()]


def build_bm25(chunks: List[Dict[str, str]]):
    corpus = [tokenize(c["text"]) for c in chunks]
    return BM25Okapi(corpus)


def save_bm25(path: str, bm25, chunk_ids: List[str]) -> None:
    with open(path, "wb") as f:
        pickle.dump({"bm25": bm25, "chunk_ids": chunk_ids}, f)
