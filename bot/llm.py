"""LLM client (DeepSeek OpenAI-compatible)."""
from __future__ import annotations

from typing import List, Dict
import httpx


def _build_url(api_base: str, path: str) -> str:
    base = api_base.rstrip("/")
    if base.endswith("/v1"):
        return base + path
    return base + "/v1" + path


async def call_deepseek(messages: List[Dict], api_base: str, api_key: str, model: str) -> str:
    if not api_base or not api_key or not model:
        raise ValueError("DeepSeek config is missing")
    url = _build_url(api_base, "/chat/completions")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
    }
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


async def stream_deepseek(messages: List[Dict], api_base: str, api_key: str, model: str):
    if not api_base or not api_key or not model:
        raise ValueError("DeepSeek config is missing")
    url = _build_url(api_base, "/chat/completions")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = httpx.Response(200, content=data).json()
                    delta = obj["choices"][0]["delta"].get("content", "")
                    if delta:
                        yield delta
                except Exception:
                    continue
