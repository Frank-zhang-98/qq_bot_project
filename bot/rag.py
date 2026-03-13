"""RAG retrieval with Qdrant + BM25 + FlashRank."""
from __future__ import annotations

import os
import pickle
from typing import Any, Dict, List, Tuple

from qdrant_client import QdrantClient
from ingest.embedding import EmbeddingClient
from ingest.utils import read_jsonl
from bot.config import BotConfig


_CHUNK_CACHE: Dict[str, Dict[str, Any]] | None = None
_BM25_CACHE: Dict[str, Any] | None = None


def _load_chunk_map(chunks_path: str) -> Dict[str, Dict[str, Any]]:
    global _CHUNK_CACHE
    if _CHUNK_CACHE is None:
        chunks = read_jsonl(chunks_path)
        _CHUNK_CACHE = {c["id"]: c for c in chunks}
    return _CHUNK_CACHE


def _load_bm25(index_path: str) -> Dict[str, Any]:
    global _BM25_CACHE
    if _BM25_CACHE is None:
        with open(index_path, "rb") as f:
            _BM25_CACHE = pickle.load(f)
    return _BM25_CACHE


def _bm25_search(query: str, chunk_map: Dict[str, Dict[str, Any]], bm25_pack: Dict[str, Any], top_k: int = 30) -> List[Dict[str, Any]]:
    bm25 = bm25_pack["bm25"]
    chunk_ids = bm25_pack["chunk_ids"]
    tokens = _tokenize(query)
    scores = bm25.get_scores(tokens)
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
    results = []
    for i in ranked:
        cid = chunk_ids[i]
        if cid in chunk_map:
            c = chunk_map[cid]
            results.append({"id": cid, "text": c["text"], "score": float(scores[i])})
    return results


def _tokenize(text: str) -> List[str]:
    try:
        import jieba
        return [t.strip() for t in jieba.lcut(text) if t.strip()]
    except Exception:
        return [ch for ch in text if ch.strip()]


def _dense_search(query: str, config: BotConfig, top_k: int = 30) -> List[Dict[str, Any]]:
    embedder = EmbeddingClient(config.embedding_api_base, config.embedding_api_key, config.embedding_model)
    query_vec = embedder.embed_texts([query])[0]

    client = QdrantClient(url=config.qdrant_url, api_key=config.qdrant_api_key)
    if hasattr(client, "search"):
        hits = client.search(
            collection_name=config.qdrant_collection,
            query_vector=query_vec,
            limit=top_k,
            with_payload=True,
        )
    else:
        resp = client.query_points(
            collection_name=config.qdrant_collection,
            query=query_vec,
            limit=top_k,
            with_payload=True,
        )
        hits = resp.points
    results = []
    for h in hits:
        payload = h.payload or {}
        results.append({
            "id": payload.get("chunk_id") or h.id,
            "text": payload.get("text", ""),
            "score": float(h.score),
        })
    return results


def _merge_candidates(dense: List[Dict[str, Any]], bm25: List[Dict[str, Any]], limit: int = 20) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    for item in dense + bm25:
        if item["id"] not in by_id:
            by_id[item["id"]] = item
    return list(by_id.values())[:limit]


def _flashrank(query: str, candidates: List[Dict[str, Any]], top_k: int = 4) -> List[Dict[str, Any]]:
    try:
        from flashrank import Ranker, RerankRequest

        model_name = os.environ.get("FLASHRANK_MODEL", "ms-marco-MiniLM-L-12-v2")
        ranker = Ranker(model_name=model_name)
        passages = [{"id": c["id"], "text": c["text"]} for c in candidates]
        req = RerankRequest(query=query, passages=passages)
        results = ranker.rerank(req)

        ordered = []
        id_map = {c["id"]: c for c in candidates}
        for r in results:
            rid = r.get("id") if isinstance(r, dict) else getattr(r, "id", None)
            if rid in id_map:
                ordered.append(id_map[rid])
        return ordered[:top_k] if ordered else candidates[:top_k]
    except Exception:
        return candidates[:top_k]


def _filter_by_overlap(query: str, candidates: List[Dict[str, Any]], min_hits: int = 1) -> List[Dict[str, Any]]:
    q_tokens = {t for t in _tokenize(query) if t.strip()}
    if not q_tokens:
        return candidates
    filtered: List[Dict[str, Any]] = []
    for c in candidates:
        text = c.get("text", "")
        t_tokens = {t for t in _tokenize(text) if t.strip()}
        if len(q_tokens & t_tokens) >= min_hits:
            filtered.append(c)
    return filtered


def retrieve_worldbook(query: str, config: BotConfig, top_k: int = 4) -> str:
    if os.environ.get("SKIP_RAG", "").lower() in {"1", "true", "yes"}:
        return ""
    if not os.path.exists(config.chunks_path) or not os.path.exists(config.bm25_index_path):
        return ""
    chunk_map = _load_chunk_map(config.chunks_path)
    bm25_pack = _load_bm25(config.bm25_index_path)

    dense = _dense_search(query, config, top_k=30)
    bm25 = _bm25_search(query, chunk_map, bm25_pack, top_k=30)
    candidates = _merge_candidates(dense, bm25, limit=20)
    reranked = _flashrank(query, candidates, top_k=top_k)

    reranked = _filter_by_overlap(query, reranked, min_hits=1)
    lines = [c["text"] for c in reranked if c.get("text")]
    return "\n".join(lines)
