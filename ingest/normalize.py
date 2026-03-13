"""Normalize and build documents."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List
import os


def now_iso() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d")


def make_doc_id(prefix: str, stem: str) -> str:
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_stem = "".join(ch for ch in stem if ch.isalnum() or ch in ("-", "_"))
    return f"{prefix}_{safe_stem}_{ts}"


def make_document(doc_id: str, text: str, meta: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": doc_id, "text": text, "meta": meta}


def build_image_doc_text(image_desc: str, meme_meaning: str, trigger: List[str], reply_hint: str, title: str | None = None) -> str:
    parts = []
    if title:
        parts.append(f"梗名: {title}")
    if meme_meaning:
        parts.append(f"含义: {meme_meaning}")
    if image_desc:
        parts.append(f"描述: {image_desc}")
    if trigger:
        parts.append("触发: " + ", ".join(trigger))
    if reply_hint:
        parts.append(f"回应: {reply_hint}")
    return "\n".join(parts).strip()


def build_image_document(image_path: str, structured: Dict[str, Any]) -> Dict[str, Any]:
    stem = os.path.splitext(os.path.basename(image_path))[0]
    doc_id = structured.get("id") or make_doc_id("img", stem)
    image_desc = structured.get("image_desc", "")
    meme_meaning = structured.get("meme_meaning", "")
    trigger = structured.get("trigger", []) or []
    reply_hint = structured.get("reply_hint", "")
    title = structured.get("title") or stem
    text = build_image_doc_text(image_desc, meme_meaning, trigger, reply_hint, title=title)
    meta = {
        "source": "image",
        "path": image_path,
        "title": title,
        "image_desc": image_desc,
        "meme_meaning": meme_meaning,
        "trigger": trigger,
        "reply_hint": reply_hint,
        "updated_at": now_iso(),
    }
    return make_document(doc_id, text, meta)


def build_text_document(path: str, text: str, source: str) -> Dict[str, Any]:
    stem = os.path.splitext(os.path.basename(path))[0]
    doc_id = make_doc_id(source, stem)
    meta = {
        "source": source,
        "path": path,
        "title": stem,
        "updated_at": now_iso(),
    }
    return make_document(doc_id, text.strip(), meta)


def build_from_jsonl_item(item: Dict[str, Any], source_path: str | None = None) -> Dict[str, Any]:
    if "id" in item and "text" in item and "meta" in item:
        doc = item
        if source_path:
            doc["meta"] = dict(doc.get("meta", {}))
            doc["meta"]["path"] = source_path
        return doc

    text = item.get("text") or item.get("doc_text") or ""
    meta = item.get("meta") or {}
    if source_path:
        meta = dict(meta)
        meta["path"] = source_path
    doc_id = item.get("id") or make_doc_id("jsonl", "item")
    return make_document(doc_id, text, meta)
