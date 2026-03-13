"""LangGraph pipeline."""
from __future__ import annotations

from typing import Dict, Any
import time
import logging

from langgraph.graph import StateGraph, END

from bot.config import BotConfig
from bot.storage import (
    init_db,
    get_recent_history,
    add_message,
    get_message_count,
    get_summary,
    upsert_summary,
)
from bot.prompt import build_messages
from bot.rag import retrieve_worldbook
from bot.llm import call_deepseek

logger = logging.getLogger("cyber_dingzhen")


def ingress(state: Dict[str, Any]) -> Dict[str, Any]:
    event = state["event"]
    config: BotConfig = state["config"]
    state["timings"] = {}
    state["t0"] = time.perf_counter()

    message = event.get_message()
    text = "".join(seg.data.get("text", "") for seg in message if seg.type == "text").strip()

    # Determine @ bot
    at_bot = False
    for seg in message:
        if seg.type == "at" and str(seg.data.get("qq")) == str(config.bot_qq_id):
            at_bot = True
            break

    sender = event.sender
    user_name = getattr(sender, "card", None) or getattr(sender, "nickname", None) or event.get_user_id()

    state.update({
        "group_id": str(event.group_id),
        "user_id": str(event.get_user_id()),
        "user_name": user_name,
        "text": text,
        "at_bot": at_bot,
    })
    return state


def guard(state: Dict[str, Any]) -> Dict[str, Any]:
    config: BotConfig = state["config"]
    if config.only_at and not state.get("at_bot"):
        state["should_reply"] = False
    else:
        state["should_reply"] = True
    return state


def route_guard(state: Dict[str, Any]) -> str:
    return "continue" if state.get("should_reply") else "end"


def load_character(state: Dict[str, Any]) -> Dict[str, Any]:
    state["character_name"] = "赛博丁真"
    return state


def load_history(state: Dict[str, Any]) -> Dict[str, Any]:
    config: BotConfig = state["config"]
    session_key = f"{state['group_id']}:{state['user_id']}:{state['character_name']}"
    state["session_key"] = session_key
    history = get_recent_history(config.db_path, session_key, limit=12)
    memory = get_summary(config.db_path, session_key)
    state["history"] = history
    state["memory"] = memory
    return state


def retrieve(state: Dict[str, Any]) -> Dict[str, Any]:
    config: BotConfig = state["config"]
    query = state.get("text", "")
    t0 = time.perf_counter()
    state["worldbook"] = retrieve_worldbook(query, config, top_k=4)
    state["timings"]["rag_ms"] = int((time.perf_counter() - t0) * 1000)
    return state


def build_prompt(state: Dict[str, Any]) -> Dict[str, Any]:
    messages = build_messages(
        history=state.get("history", []),
        user_query=state.get("text", ""),
        worldbook=state.get("worldbook", ""),
        memory=state.get("memory", ""),
    )
    state["messages"] = messages
    return state


def postprocess(state: Dict[str, Any]) -> Dict[str, Any]:
    text = state.get("reply", "").strip()
    # Length guard
    if len(text) > 500:
        text = text[:500]
    state["reply"] = text
    return state


def persist(state: Dict[str, Any]) -> Dict[str, Any]:
    config: BotConfig = state["config"]
    session_key = state.get("session_key")
    if session_key:
        add_message(config.db_path, session_key, "user", state.get("text", ""))
        add_message(config.db_path, session_key, "assistant", state.get("reply", ""))
        count = get_message_count(config.db_path, session_key)
        state["should_summarize"] = (count % 12 == 0)
    return state


def build_graph() -> Any:
    graph = StateGraph(dict)
    graph.add_node("ingress", ingress)
    graph.add_node("guard", guard)
    graph.add_node("load_character", load_character)
    graph.add_node("load_history", load_history)
    graph.add_node("retrieve", retrieve)
    graph.add_node("build_prompt", build_prompt)

    async def call_llm_node(state: Dict[str, Any]) -> Dict[str, Any]:
        config: BotConfig = state["config"]
        t0 = time.perf_counter()
        reply = await call_deepseek(state["messages"], config.deepseek_api_base, config.deepseek_api_key, config.deepseek_model)
        state["timings"]["llm_ms"] = int((time.perf_counter() - t0) * 1000)
        state["reply"] = reply
        return state

    graph.add_node("call_llm", call_llm_node)
    graph.add_node("postprocess", postprocess)
    graph.add_node("persist", persist)

    async def summarize_node(state: Dict[str, Any]) -> Dict[str, Any]:
        if not state.get("should_summarize"):
            return state
        config: BotConfig = state["config"]
        session_key = state.get("session_key")
        if not session_key:
            return state
        history = get_recent_history(config.db_path, session_key, limit=12)
        history_text = "\n".join([f"{r}: {c}" for r, c in history])
        prev = state.get("memory", "")
        summary_prompt = (
            "你是对话记录整理助手。请用不超过150字总结关键信息、用户偏好与事实。"
            "只输出摘要文本。\n\n"
        )
        if prev:
            summary_prompt += f"已有摘要: {prev}\n\n"
        summary_prompt += f"最近对话:\n{history_text}"
        messages = [
            {"role": "system", "content": "你是严谨的摘要助手。"},
            {"role": "user", "content": summary_prompt},
        ]
        try:
            summary = await call_deepseek(messages, config.deepseek_api_base, config.deepseek_api_key, config.deepseek_model)
            upsert_summary(config.db_path, session_key, summary.strip())
            state["summary"] = summary.strip()
        except Exception as exc:
            logger.warning("summary_failed: %s", exc)
        return state

    graph.add_node("summarize", summarize_node)

    graph.set_entry_point("ingress")
    graph.add_edge("ingress", "guard")
    graph.add_conditional_edges("guard", route_guard, {"continue": "load_character", "end": END})
    graph.add_edge("load_character", "load_history")
    graph.add_edge("load_history", "retrieve")
    graph.add_edge("retrieve", "build_prompt")
    graph.add_edge("build_prompt", "call_llm")
    graph.add_edge("call_llm", "postprocess")
    graph.add_edge("postprocess", "persist")
    graph.add_conditional_edges(
        "persist",
        lambda s: "summarize" if s.get("should_summarize") else "end",
        {"summarize": "summarize", "end": END},
    )
    graph.add_edge("summarize", END)

    return graph.compile()
