"""Bot config."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


@dataclass
class BotConfig:
    bot_qq_id: str
    only_at: bool

    deepseek_api_base: str
    deepseek_api_key: str
    deepseek_model: str

    qdrant_url: str
    qdrant_api_key: str | None
    qdrant_collection: str

    embedding_api_base: str
    embedding_api_key: str
    embedding_model: str

    chunk_size: int
    chunk_overlap: int

    chunks_path: str
    bm25_index_path: str
    db_path: str


def load_bot_config() -> BotConfig:
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_dir = os.path.join(project_root, "data")
    structured_dir = os.path.join(data_dir, "structured")
    bm25_dir = os.path.join(data_dir, "bm25")
    default_db_path = os.path.join(data_dir, "bot.sqlite")
    db_path = _env("BOT_DB_PATH", "") or default_db_path

    return BotConfig(
        bot_qq_id=_env("BOT_QQ_ID", ""),
        only_at=_env("ONLY_AT", "true").lower() == "true",
        deepseek_api_base=_env("DEEPSEEK_API_BASE", ""),
        deepseek_api_key=_env("DEEPSEEK_API_KEY", ""),
        deepseek_model=_env("DEEPSEEK_MODEL", ""),
        qdrant_url=_env("QDRANT_URL", "http://localhost:6333"),
        qdrant_api_key=_env("QDRANT_API_KEY", "") or None,
        qdrant_collection=_env("QDRANT_COLLECTION", "cyber_dingzhen"),
        embedding_api_base=_env("EMBEDDING_API_BASE", ""),
        embedding_api_key=_env("EMBEDDING_API_KEY", ""),
        embedding_model=_env("EMBEDDING_MODEL", ""),
        chunk_size=int(_env("CHUNK_SIZE", "300")),
        chunk_overlap=int(_env("CHUNK_OVERLAP", "60")),
        chunks_path=_env("CHUNKS_PATH", os.path.join(structured_dir, "chunks.jsonl")),
        bm25_index_path=_env("BM25_INDEX_PATH", os.path.join(bm25_dir, "index.pkl")),
        db_path=db_path,
    )
