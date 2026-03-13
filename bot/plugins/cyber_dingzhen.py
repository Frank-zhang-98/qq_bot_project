"""赛博丁真 QQ 群机器人插件."""
from __future__ import annotations

import os
import time
import logging
from dotenv import load_dotenv
from nonebot import on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent

from bot.config import load_bot_config
from bot.graph import build_graph
from bot.storage import init_db
from bot.logging_utils import setup_logging

load_dotenv()
setup_logging()
logger = logging.getLogger("cyber_dingzhen")

CONFIG = load_bot_config()
init_db(CONFIG.db_path)
GRAPH = build_graph()

cyber = on_message(priority=5, block=False)


def _is_at_bot(event: GroupMessageEvent, bot_id: str) -> bool:
    for seg in event.get_message():
        if seg.type == "at" and str(seg.data.get("qq")) == str(bot_id):
            return True
    return False


@cyber.handle()
async def _(bot: Bot, event: GroupMessageEvent):
    if CONFIG.only_at and not _is_at_bot(event, CONFIG.bot_qq_id):
        return

    text = event.get_message().extract_plain_text().strip()
    if not text:
        await bot.send(event, "你想问啥子嘛？")
        return

    state = {
        "event": event,
        "bot": bot,
        "config": CONFIG,
    }

    t0 = time.perf_counter()
    try:
        result = await GRAPH.ainvoke(state)
        reply = (result or {}).get("reply", "").strip()
        if reply:
            await bot.send(event, reply)
        timings = (result or {}).get("timings", {})
        logger.info(
            "group=%s user=%s rag_ms=%s llm_ms=%s total_ms=%s qlen=%s rlen=%s",
            event.group_id,
            event.get_user_id(),
            timings.get("rag_ms"),
            timings.get("llm_ms"),
            int((time.perf_counter() - t0) * 1000),
            len(text),
            len(reply),
        )
    except Exception as exc:
        logger.exception("handler_failed: %s", exc)
