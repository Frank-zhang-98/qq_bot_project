"""Embedding client (OpenAI-compatible)."""
from __future__ import annotations

from typing import List
import os
import time
import random
import requests


def _build_url(api_base: str, path: str) -> str:
    base = api_base.rstrip("/")
    if base.endswith("/v1"):
        return base + path
    return base + "/v1" + path


class EmbeddingClient:
    def __init__(self, api_base: str, api_key: str, model: str, timeout: int = 60):
        if not api_base or not api_key or not model:
            raise ValueError("Embedding API config is missing")
        self.api_base = api_base
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def embed_texts(self, texts: List[str], batch_size: int = 10) -> List[List[float]]:
        vectors: List[List[float]] = []
        url = _build_url(self.api_base, "/embeddings")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        # DashScope text-embedding-v4 max rows per request is 10
        max_batch = int(os.environ.get("EMBEDDING_MAX_BATCH", "10"))
        if batch_size > max_batch:
            batch_size = max_batch
        max_retries = int(os.environ.get("EMBEDDING_MAX_RETRIES", "3"))
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            payload = {
                "model": self.model,
                "input": batch,
                "encoding_format": "float",
            }
            resp = None
            for attempt in range(max_retries + 1):
                resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if resp.ok:
                    break
                if resp.status_code in (429, 500, 502, 503, 504):
                    sleep_s = 0.5 * (2 ** attempt) + random.uniform(0, 0.3)
                    time.sleep(sleep_s)
                    continue
                raise RuntimeError(f"Embedding API error {resp.status_code}: {resp.text}")
            if resp is None or not resp.ok:
                status = resp.status_code if resp is not None else "no-response"
                text = resp.text if resp is not None else ""
                raise RuntimeError(f"Embedding API error {status}: {text}")
            data = resp.json()
            # OpenAI-compatible embeddings: data = {data: [{embedding: [...]}, ...]}
            for item in data.get("data", []):
                vectors.append(item["embedding"])
        return vectors
