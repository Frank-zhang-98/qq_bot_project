# -*- coding: utf-8 -*-
"""Local chat REPL without QQ."""
from __future__ import annotations

import asyncio
import sys
import os
from pathlib import Path
from types import SimpleNamespace
from dotenv import load_dotenv

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.config import load_bot_config
from bot.graph import build_graph
from bot.storage import init_db


class Seg:
    def __init__(self, type_: str, data: dict):
        self.type = type_
        self.data = data


class FakeEvent:
    def __init__(self, text: str, group_id: str = "local", user_id: str = "local_user"):
        self.group_id = group_id
        self._user_id = user_id
        self.sender = SimpleNamespace(card=None, nickname="LocalUser")
        self._message = [Seg("text", {"text": text})]

    def get_user_id(self):
        return self._user_id

    def get_message(self):
        return self._message


def main() -> None:
    load_dotenv()
    cfg = load_bot_config()
    cfg.only_at = False
    init_db(cfg.db_path)

    # If embedding config missing, skip RAG for local chat
    if not (cfg.embedding_api_base and cfg.embedding_api_key and cfg.embedding_model):
        os.environ["SKIP_RAG"] = "1"
        print("Embedding config missing. RAG disabled for local chat.")
    graph = build_graph()

    print("Local chat started. Type 'exit' to quit.")
    while True:
        try:
            text = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye")
            break
        if not text:
            continue
        if text.lower() in {"exit", "quit"}:
            print("Bye")
            break

        event = FakeEvent(text)
        state = {"event": event, "config": cfg}
        try:
            result = asyncio.run(graph.ainvoke(state))
            reply = (result or {}).get("reply", "")
            print("Bot>", reply)
        except Exception as exc:
            print("Error:", exc)


if __name__ == "__main__":
    main()
