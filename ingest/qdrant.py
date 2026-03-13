"""Qdrant helpers."""
from __future__ import annotations

from typing import Any, Dict, List
from qdrant_client import QdrantClient
import uuid
from qdrant_client.http.models import (
    Distance,
    VectorParams,
    HnswConfigDiff,
    PointStruct,
    Filter,
    FieldCondition,
    MatchAny,
)


def get_client(url: str, api_key: str | None = None) -> QdrantClient:
    return QdrantClient(url=url, api_key=api_key)


def recreate_collection(client: QdrantClient, name: str, vector_size: int) -> None:
    client.recreate_collection(
        collection_name=name,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        hnsw_config=HnswConfigDiff(m=32, ef_construct=200),
    )


def ensure_collection(client: QdrantClient, name: str, vector_size: int) -> None:
    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            hnsw_config=HnswConfigDiff(m=32, ef_construct=200),
        )


def upsert_points(client: QdrantClient, name: str, chunks: List[Dict[str, Any]], vectors: List[List[float]]) -> None:
    points = []
    for chunk, vec in zip(chunks, vectors):
        payload = dict(chunk.get("meta", {}))
        payload.update({
            "doc_id": chunk.get("doc_id"),
            "chunk_id": chunk.get("id"),
            "text": chunk.get("text"),
        })
        # Qdrant point id must be int or UUID. Use stable UUID derived from chunk id.
        point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, str(chunk["id"])))
        points.append(PointStruct(id=point_id, vector=vec, payload=payload))
    client.upsert(collection_name=name, points=points)


def delete_by_doc_ids(client: QdrantClient, name: str, doc_ids: List[str]) -> None:
    if not doc_ids:
        return
    flt = Filter(
        must=[FieldCondition(key="doc_id", match=MatchAny(any=doc_ids))]
    )
    client.delete(collection_name=name, points_selector=flt)
