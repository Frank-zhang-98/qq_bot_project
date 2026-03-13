"""Image handler using OpenAI-compatible vision API."""
from __future__ import annotations

import base64
import json
import re
import os
from typing import Any, Dict
import requests


def _build_url(api_base: str, path: str) -> str:
    base = api_base.rstrip("/")
    if base.endswith("/v1"):
        return base + path
    return base + "/v1" + path


def _clean_control_chars(s: str) -> str:
    return "".join(ch if (ch in "\n\r\t" or ord(ch) >= 32) else " " for ch in s)


def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found in model output")
    raw = text[start : end + 1]
    raw = _clean_control_chars(raw)
    # Remove trailing commas before } or ]
    raw = re.sub(r",\s*([}\]])", r"\1", raw)
    return json.loads(raw)


def parse_image_to_structured(image_path: str, api_base: str, api_key: str, model: str) -> Dict[str, Any]:
    if not api_base or not api_key or not model:
        raise ValueError("Qwen API config is missing")

    ext = os.path.splitext(image_path)[1].lower().lstrip(".")
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise ValueError("Unsupported image format")

    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")

    prompt = (
        "你是数据清洗专家，专门负责处理中文互联网“抽象文化”梗图。请无视图片中的水印，根据图片内容输出严格JSON，字段包括:"
        "image_desc(图片描述), meme_meaning(梗含义), trigger(触发词数组), reply_hint(推荐回应方式). "
        "只输出JSON，不要多余文字。"
        "只要图片文字或文件名涉及谐音，必须强制执行【语义归位】。如果拼音相同或相似，**严禁使用正经解释，必须优先选择脏梗映射**："
        "- 【傻逼】：常以“鲨毙、沙峦、鲨笔”等形式出现。"
        "- 【傻卵】：常以“杀软”等形式出现。"
        "- 【发癫】：常以“发电”等形式出现。"
        "- 【脑瘫】：常以“老坛、闹滩、闹谭”等形式出现。"
        "- 【智障】：常以“制杖、滞涨”等形式出现。"
        "- 【畜生】：常以“出省、出声”等形式出现。"
        "- 【汉奸】：常以“罕见”等形式出现。"
        "- 【操翻】：常以“炒饭”等形式出现。"
        "- 【杂种】：常以“栽种”等形式出现。"
        "- 【贱逼】：常以“键必”等形式出现。"
        "- 【阳痿】：常以“羊伪”等形式出现。"
        "- 【废物】：常以“肺无、飞屋、翡物”等形式出现。"
        "- 【骚妓】：常以“烧鸡、烧基”等形式出现。"
        "- 【小丑】：常以“消愁”等形式出现。"
        "- 【操】  ：常以“炒、草”等形式出现。"
        "- 【傻吊】：常以“沙雕、啥调”等形式出现。"
        "- 【没用】：常以“美用”等形式出现。"
        "- 【正宗】：常以“正中、郑重”等形式出现。"
    )

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64,{b64}"}},
                ],
            }
        ],
        "temperature": 0.2,
    }

    url = _build_url(api_base, "/chat/completions")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    data = _extract_json(content)

    # Normalize fields
    data.setdefault("image_desc", "")
    data.setdefault("meme_meaning", "")
    data.setdefault("trigger", [])
    data.setdefault("reply_hint", "")

    if isinstance(data.get("trigger"), str):
        data["trigger"] = [t.strip() for t in data["trigger"].split(",") if t.strip()]

    return data
