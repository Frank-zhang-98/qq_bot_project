"""Configuration loader."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class AppConfig:
    qdrant_url: str
    qdrant_api_key: str | None
    qdrant_collection: str

    embedding_api_base: str
    embedding_api_key: str
    embedding_model: str

    qwen_api_base: str
    qwen_api_key: str
    qwen_model: str

    chunk_size: int
    chunk_overlap: int

    all_docs_path: str
    chunks_path: str
    bm25_index_path: str


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def load_config() -> AppConfig:
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_dir = os.path.join(project_root, "data")
    structured_dir = os.path.join(data_dir, "structured")
    bm25_dir = os.path.join(data_dir, "bm25")

    return AppConfig(
        qdrant_url=_env("QDRANT_URL", "http://localhost:6333"),
        qdrant_api_key=_env("QDRANT_API_KEY", "") or None,
        qdrant_collection=_env("QDRANT_COLLECTION", "cyber_dingzhen"),
        embedding_api_base=_env("EMBEDDING_API_BASE", ""),
        embedding_api_key=_env("EMBEDDING_API_KEY", ""),
        embedding_model=_env("EMBEDDING_MODEL", ""),
        qwen_api_base=_env("QWEN_API_BASE", ""),
        qwen_api_key=_env("QWEN_API_KEY", ""),
        qwen_model=_env("QWEN_MODEL", ""),
        chunk_size=int(_env("CHUNK_SIZE", "300")),
        chunk_overlap=int(_env("CHUNK_OVERLAP", "60")),
        all_docs_path=_env("ALL_DOCS_PATH", os.path.join(structured_dir, "all_docs.jsonl")),
        chunks_path=_env("CHUNKS_PATH", os.path.join(structured_dir, "chunks.jsonl")),
        bm25_index_path=_env("BM25_INDEX_PATH", os.path.join(bm25_dir, "index.pkl")),
    )
