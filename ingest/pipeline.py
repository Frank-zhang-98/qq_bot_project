"""Ingest pipeline."""
from __future__ import annotations

from typing import Any, Dict, List

from ingest.utils import read_jsonl, write_jsonl, merge_by_id
from ingest.chunk import build_chunks
from ingest.embedding import EmbeddingClient
from ingest.qdrant import get_client, recreate_collection, upsert_points, ensure_collection, delete_by_doc_ids
from ingest.bm25 import build_bm25, save_bm25
from ingest.config import AppConfig


def ingest_documents(new_docs: List[Dict[str, Any]], config: AppConfig) -> Dict[str, int]:
    # Merge docs
    existing = read_jsonl(config.all_docs_path)
    merged = merge_by_id(existing, new_docs)
    write_jsonl(config.all_docs_path, merged)

    # Build chunks
    chunks: List[Dict[str, Any]] = []
    for doc in merged:
        chunks.extend(build_chunks(doc, config.chunk_size, config.chunk_overlap))
    write_jsonl(config.chunks_path, chunks)

    if not chunks:
        return {"docs": len(merged), "chunks": 0}

    # Embeddings
    embedder = EmbeddingClient(
        api_base=config.embedding_api_base,
        api_key=config.embedding_api_key,
        model=config.embedding_model,
    )
    vectors = embedder.embed_texts([c["text"] for c in chunks])

    # Qdrant (full rebuild)
    client = get_client(config.qdrant_url, config.qdrant_api_key)
    recreate_collection(client, config.qdrant_collection, vector_size=len(vectors[0]))
    upsert_points(client, config.qdrant_collection, chunks, vectors)

    # BM25
    bm25 = build_bm25(chunks)
    save_bm25(config.bm25_index_path, bm25, [c["id"] for c in chunks])

    return {"docs": len(merged), "chunks": len(chunks)}


def upsert_documents(new_docs: List[Dict[str, Any]], config: AppConfig) -> Dict[str, int]:
    if not new_docs:
        return {"docs": 0, "chunks": 0}

    existing = read_jsonl(config.all_docs_path)
    merged = merge_by_id(existing, new_docs)
    write_jsonl(config.all_docs_path, merged)

    affected_ids = {d["id"] for d in new_docs}

    existing_chunks = read_jsonl(config.chunks_path)
    keep_chunks = [c for c in existing_chunks if c.get("doc_id") not in affected_ids]

    new_chunks: List[Dict[str, Any]] = []
    for doc in merged:
        if doc["id"] in affected_ids:
            new_chunks.extend(build_chunks(doc, config.chunk_size, config.chunk_overlap))

    all_chunks = keep_chunks + new_chunks
    write_jsonl(config.chunks_path, all_chunks)

    # Qdrant incremental update
    client = get_client(config.qdrant_url, config.qdrant_api_key)
    if new_chunks:
        embedder = EmbeddingClient(
            api_base=config.embedding_api_base,
            api_key=config.embedding_api_key,
            model=config.embedding_model,
        )
        vectors = embedder.embed_texts([c["text"] for c in new_chunks])
        ensure_collection(client, config.qdrant_collection, vector_size=len(vectors[0]))
        delete_by_doc_ids(client, config.qdrant_collection, list(affected_ids))
        upsert_points(client, config.qdrant_collection, new_chunks, vectors)
    else:
        delete_by_doc_ids(client, config.qdrant_collection, list(affected_ids))

    # BM25 rebuild (lightweight and consistent)
    if all_chunks:
        bm25 = build_bm25(all_chunks)
        save_bm25(config.bm25_index_path, bm25, [c["id"] for c in all_chunks])

    return {"docs": len(merged), "chunks": len(all_chunks)}


def delete_documents(doc_ids: List[str], config: AppConfig) -> Dict[str, int]:
    if not doc_ids:
        return {"docs": 0, "chunks": 0}

    existing = read_jsonl(config.all_docs_path)
    remaining = [d for d in existing if d.get("id") not in doc_ids]
    write_jsonl(config.all_docs_path, remaining)

    existing_chunks = read_jsonl(config.chunks_path)
    remaining_chunks = [c for c in existing_chunks if c.get("doc_id") not in doc_ids]
    write_jsonl(config.chunks_path, remaining_chunks)

    client = get_client(config.qdrant_url, config.qdrant_api_key)
    delete_by_doc_ids(client, config.qdrant_collection, doc_ids)

    if remaining_chunks:
        bm25 = build_bm25(remaining_chunks)
        save_bm25(config.bm25_index_path, bm25, [c["id"] for c in remaining_chunks])

    return {"docs": len(remaining), "chunks": len(remaining_chunks)}
