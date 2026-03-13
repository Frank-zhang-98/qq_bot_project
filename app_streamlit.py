# -*- coding: utf-8 -*-
import json
import os
import asyncio
import base64
import html
from pathlib import Path
from typing import Dict, List

import streamlit as st
import streamlit.components.v1 as components
import logging
import time
from dotenv import load_dotenv

from ingest.config import load_config
from ingest.handlers.image import parse_image_to_structured
from ingest.handlers.text import load_text, load_csv_documents, load_jsonl_documents
from ingest.normalize import (
    build_image_document,
    build_text_document,
    build_from_jsonl_item,
    make_document,
    make_doc_id,
)
from ingest.pipeline import ingest_documents, upsert_documents, delete_documents
from ingest.utils import read_jsonl, write_jsonl
from bot.config import load_bot_config
from bot.prompt import build_messages
from bot.llm import call_deepseek, stream_deepseek
from bot.rag import retrieve_worldbook
from bot.storage import init_db, add_message, get_recent_history, delete_session

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("ingest_ui")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
TEXT_EXTS = {".txt", ".md"}
CSV_EXTS = {".csv"}
JSONL_EXTS = {".jsonl"}


def list_files(root: str, exts: set[str]) -> List[str]:
    paths = []
    for p in Path(root).rglob("*"):
        if p.is_file() and p.suffix.lower() in exts:
            paths.append(str(p))
    return sorted(paths)


def parse_files(files: List[str], config) -> tuple[List[Dict], List[Dict]]:
    docs: List[Dict] = []
    errors: List[Dict] = []
    for file_path in files:
        ext = Path(file_path).suffix.lower()
        logger.info("parsing file: %s", file_path)
        try:
            if ext in IMAGE_EXTS:
                structured = None
                for attempt in range(2):  # 1 retry
                    try:
                        structured = parse_image_to_structured(
                            file_path, config.qwen_api_base, config.qwen_api_key, config.qwen_model
                        )
                        break
                    except Exception as exc:
                        logger.warning("image_parse_failed attempt=%s file=%s err=%s", attempt + 1, file_path, exc)
                        time.sleep(0.5)
                if structured is None:
                    raise ValueError("image_parse_failed_after_retry")
                docs.append(build_image_document(file_path, structured))
            elif ext in TEXT_EXTS:
                text = load_text(file_path)
                source = "md" if ext == ".md" else "txt"
                docs.append(build_text_document(file_path, text, source=source))
            elif ext in CSV_EXTS:
                rows = load_csv_documents(file_path)
                stem = Path(file_path).stem
                for i, row in enumerate(rows):
                    doc_id = make_doc_id("csv", f"{stem}_{i}")
                    meta = {"source": "csv", "path": file_path, "row": i}
                    docs.append(make_document(doc_id, row.get("text", ""), meta))
            elif ext in JSONL_EXTS:
                items = load_jsonl_documents(file_path)
                for item in items:
                    docs.append(build_from_jsonl_item(item, source_path=file_path))
            else:
                continue
        except Exception as exc:
            logger.exception("parse_failed_file: %s", file_path)
            errors.append({"file": file_path, "error": str(exc)})
    return docs, errors


def show_doc_editor(doc: Dict):
    doc_id = doc["id"]
    st.write(f"ID: {doc_id}")
    if doc.get("meta", {}).get("source") == "image":
        img_path = doc.get("meta", {}).get("path")
        if img_path and os.path.exists(img_path):
            st.image(img_path, caption=os.path.basename(img_path), use_column_width=True)

    text_key = f"text_{doc_id}"
    meta_key = f"meta_{doc_id}"

    st.text_area("text", value=doc.get("text", ""), key=text_key, height=120)
    st.text_area(
        "meta (JSON)",
        value=json.dumps(doc.get("meta", {}), ensure_ascii=False, indent=2),
        key=meta_key,
        height=160,
    )


def _render_chat_message(role: str, content: str, avatar: str | None = None) -> None:
    safe = html.escape(content).replace("\n", "<br/>")
    marker = f'<span class="role-marker {role}"></span>'
    if avatar:
        st.chat_message(role, avatar=avatar).markdown(marker + safe, unsafe_allow_html=True)
    else:
        st.chat_message(role).markdown(marker + safe, unsafe_allow_html=True)


def _chat_row_html(role: str, content: str, avatar_b64: str | None) -> str:
    safe = html.escape(content).replace("\n", "<br/>")
    if role == "assistant":
        avatar_html = (
            f'<img class="chat-avatar assistant" src="data:image/png;base64,{avatar_b64}" />'
            if avatar_b64
            else '<div class="chat-avatar assistant">D</div>'
        )
    else:
        avatar_html = '<div class="chat-avatar user">我</div>'

    if role == "assistant":
        return (
            f'<div class="chat-row assistant">{avatar_html}'
            f'<div class="bubble assistant">{safe}</div></div>'
        )
    return (
        f'<div class="chat-row user"><div class="bubble user">{safe}</div>{avatar_html}</div>'
    )


def _build_chat_html(history: List[Dict], avatar_b64: str | None) -> str:
    rows = [_chat_row_html(m["role"], m["content"], avatar_b64) for m in history]
    return '<div class="chat-panel">' + "".join(rows) + '<div id="chat-bottom"></div></div>'


def _enable_chat_auto_scroll() -> None:
    """强制在内容更新时滚动到底部，并解决 Streamlit 重新渲染带来的抖动"""
    components.html(
        """
        <script>
        const scrollChatToBottom = () => {
            // 查找 Streamlit 的主容器
            const doc = window.parent.document;
            const chatBottom = doc.getElementById("chat-bottom");
            if (chatBottom) {
                chatBottom.scrollIntoView({ behavior: "smooth", block: "end" });
            }
        };

        // 1. 初始加载执行
        setTimeout(scrollChatToBottom, 100);

        // 2. 使用 MutationObserver 监听聊天面板内容变化
        const targetNode = window.parent.document.querySelector(".chat-panel");
        if (targetNode && !window.parent.__scrollObserverBound) {
            window.parent.__scrollObserverBound = true;
            const observer = new MutationObserver((mutations) => {
                scrollChatToBottom();
            });
            observer.observe(targetNode, { childList: true, subtree: true });
        }
        </script>
        """,
        height=0,
        width=0,
    )


def collect_docs_from_state(docs: List[Dict]) -> List[Dict]:
    updated = []
    for doc in docs:
        doc_id = doc["id"]
        text = st.session_state.get(f"text_{doc_id}", doc.get("text", ""))
        meta_raw = st.session_state.get(f"meta_{doc_id}", json.dumps(doc.get("meta", {}), ensure_ascii=False))
        try:
            meta = json.loads(meta_raw)
        except Exception:
            meta = doc.get("meta", {})
        updated.append({"id": doc_id, "text": text, "meta": meta})
    return updated


def render_ingest_buttons(parsed_docs: List[Dict], config, key_prefix: str) -> None:
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("入库(增量更新)", key=f"{key_prefix}_ingest_inc"):
            updated_docs = collect_docs_from_state(parsed_docs)
            with st.spinner("入库中..."):
                try:
                    logger.info("ingest_incremental_start: %s docs", len(updated_docs))
                    result = upsert_documents(updated_docs, config)
                    logger.info("ingest_incremental_done: docs=%s chunks=%s", result["docs"], result["chunks"])
                    st.success(f"入库完成: 文档 {result['docs']} 条, 分片 {result['chunks']} 条")
                except Exception as e:
                    logger.exception("ingest_incremental_failed")
                    st.error(f"入库失败: {e}")
    with col_b:
        if st.button("入库(重建索引)", key=f"{key_prefix}_ingest_rebuild"):
            updated_docs = collect_docs_from_state(parsed_docs)
            with st.spinner("入库中..."):
                try:
                    logger.info("ingest_rebuild_start: %s docs", len(updated_docs))
                    result = ingest_documents(updated_docs, config)
                    logger.info("ingest_rebuild_done: docs=%s chunks=%s", result["docs"], result["chunks"])
                    st.success(f"入库完成: 文档 {result['docs']} 条, 分片 {result['chunks']} 条")
                except Exception as e:
                    logger.exception("ingest_rebuild_failed")
                    st.error(f"入库失败: {e}")


st.set_page_config(page_title="赛博丁真 - 数据录入与维护", layout="wide")
st.title("赛博丁真 - 数据录入与维护")

config = load_config()
bot_config = load_bot_config()

with st.expander("环境配置"):
    st.write("Qwen API Base:", config.qwen_api_base or "(未配置)")
    st.write("Qwen Model:", config.qwen_model or "(未配置)")
    st.write("Embedding API Base:", config.embedding_api_base or "(未配置)")
    st.write("Embedding Model:", config.embedding_model or "(未配置)")
    st.write("Qdrant URL:", config.qdrant_url)
    st.write("Qdrant Collection:", config.qdrant_collection)


# Tabs

tab_ingest, tab_manage, tab_chat = st.tabs(["录入", "维护", "测试"])

with tab_ingest:
    st.subheader("批量录入")

    col1, col2 = st.columns([3, 2])
    with col1:
        dir_path = st.text_input("目录路径(服务器本地)", value="")
        st.write("支持格式: 图片/文本/Markdown/JSONL/CSV")

    with col2:
        use_images = st.checkbox("图片", value=True)
        use_text = st.checkbox("文本(.txt)", value=True)
        use_md = st.checkbox("Markdown(.md)", value=True)
        use_jsonl = st.checkbox("JSONL", value=True)
        use_csv = st.checkbox("CSV", value=True)

    exts = set()
    if use_images:
        exts |= IMAGE_EXTS
    if use_text:
        exts |= {".txt"}
    if use_md:
        exts |= {".md"}
    if use_jsonl:
        exts |= JSONL_EXTS
    if use_csv:
        exts |= CSV_EXTS

    if st.button("扫描目录"):
        if not dir_path or not os.path.isdir(dir_path):
            st.error("目录不存在")
        else:
            files = list_files(dir_path, exts)
            st.session_state["scan_files"] = files
            st.success(f"找到 {len(files)} 个文件")

    files = st.session_state.get("scan_files", [])
    if files:
        selected = st.multiselect("选择要解析的文件", options=files, default=files)
    else:
        selected = []

    st.divider()
    st.subheader("上传文件(可选)")
    uploads = st.file_uploader("拖拽上传", accept_multiple_files=True, type=["jpg", "jpeg", "png", "webp", "txt", "md", "jsonl", "csv"])
    upload_paths = []
    if uploads:
        upload_dir = Path("data/raw/uploads")
        upload_dir.mkdir(parents=True, exist_ok=True)
        for f in uploads:
            dst = upload_dir / f.name
            dst.write_bytes(f.read())
            upload_paths.append(str(dst))
        st.info(f"已保存 {len(upload_paths)} 个上传文件")

    if st.button("解析并生成结构化文档"):
        target_files = list(set(selected + upload_paths))
        if not target_files:
            st.warning("没有选择文件")
        else:
            with st.spinner("解析中..."):
                try:
                    logger.info("parse_start: %s files", len(target_files))
                    parsed_docs, parse_errors = parse_files(target_files, config)
                    logger.info("parse_done: %s docs, errors=%s", len(parsed_docs), len(parse_errors))
                    st.session_state["parsed_docs"] = parsed_docs
                    st.session_state["parse_errors"] = parse_errors
                    st.success(f"解析完成: {len(parsed_docs)} 条")
                    if parse_errors:
                        st.warning(f"有 {len(parse_errors)} 条解析失败，见下方错误列表")
                except Exception as e:
                    logger.exception("parse_failed")
                    st.error(f"解析失败: {e}")

    parsed_docs = st.session_state.get("parsed_docs", [])
    if parsed_docs:
        st.subheader("入库")
        render_ingest_buttons(parsed_docs, config, key_prefix="top")

        st.subheader("预览与编辑")
        for doc in parsed_docs:
            with st.expander(doc["id"], expanded=False):
                show_doc_editor(doc)

    parse_errors = st.session_state.get("parse_errors", [])
    if parse_errors:
        st.subheader("解析失败列表")
        st.dataframe(parse_errors, use_container_width=True)

        st.divider()


with tab_manage:
    st.subheader("维护与查看")

    all_docs = read_jsonl(config.all_docs_path)
    st.write(f"all_docs.jsonl: {len(all_docs)} 条")

    query = st.text_input("搜索(文本或元信息)", value="")
    if query:
        filtered = [d for d in all_docs if query in d.get("text", "") or query in json.dumps(d.get("meta", {}), ensure_ascii=False)]
    else:
        filtered = all_docs

    ids = [d["id"] for d in filtered]
    if ids:
        selected_id = st.selectbox("选择文档", ids)
        doc = next(d for d in filtered if d["id"] == selected_id)
        st.text_area("text", value=doc.get("text", ""), key="manage_text", height=140)
        st.text_area("meta (JSON)", value=json.dumps(doc.get("meta", {}), ensure_ascii=False, indent=2), key="manage_meta", height=180)

        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("保存修改"):
                try:
                    meta = json.loads(st.session_state["manage_meta"])
                except Exception:
                    meta = doc.get("meta", {})
                doc["text"] = st.session_state["manage_text"]
                doc["meta"] = meta

                all_docs_map = {d["id"]: d for d in all_docs}
                all_docs_map[doc["id"]] = doc
                write_jsonl(config.all_docs_path, list(all_docs_map.values()))
                st.success("已保存")
        with col2:
            if st.button("保存并同步索引(增量)"):
                try:
                    meta = json.loads(st.session_state["manage_meta"])
                except Exception:
                    meta = doc.get("meta", {})
                updated = {"id": doc["id"], "text": st.session_state["manage_text"], "meta": meta}
                with st.spinner("同步索引中..."):
                    try:
                        logger.info("manage_sync_start: doc=%s", updated["id"])
                        result = upsert_documents([updated], config)
                        logger.info("manage_sync_done: docs=%s chunks=%s", result["docs"], result["chunks"])
                        st.success(f"同步完成: 文档 {result['docs']} 条, 分片 {result['chunks']} 条")
                    except Exception as e:
                        logger.exception("manage_sync_failed")
                        st.error(f"同步失败: {e}")
        with col3:
            if st.button("删除该文档"):
                with st.spinner("删除中..."):
                    try:
                        logger.info("manage_delete_start: doc=%s", doc["id"])
                        delete_documents([doc["id"]], config)
                        logger.info("manage_delete_done: doc=%s", doc["id"])
                        st.success("已删除")
                        st.rerun()
                    except Exception as e:
                        logger.exception("manage_delete_failed")
                        st.error(f"删除失败: {e}")

    st.divider()
    st.subheader("分片查看")
    chunks = read_jsonl(config.chunks_path)
    st.write(f"chunks.jsonl: {len(chunks)} 条")

    filter_doc_id = st.text_input("按 doc_id 过滤", value="")
    if filter_doc_id:
        chunks = [c for c in chunks if c.get("doc_id") == filter_doc_id]

    if chunks:
        st.dataframe(chunks[:200])
    else:
        st.info("没有分片数据")

    if all_docs:
        data = "\n".join(json.dumps(d, ensure_ascii=False) for d in all_docs)
        st.download_button("下载 all_docs.jsonl", data=data, file_name="all_docs.jsonl", mime="application/json")


with tab_chat:
    st.subheader("本地对话测试")

    if not (bot_config.deepseek_api_base and bot_config.deepseek_api_key and bot_config.deepseek_model):
        st.warning("DeepSeek 配置未完成，无法对话。请先填写 .env 中的 DEEPSEEK_*")

    # Keep chat input fixed at the bottom
    st.markdown(
        """
        <style>
        /* 1. 聊天区域容器 */
        .chat-panel {
            background: #fdfaf5;
            padding: 1.5rem 1.25rem 6rem 1.25rem;
            border-radius: 20px;
            border: 1px solid #f1e4d3;
            box-shadow: inset 0 2px 10px rgba(0,0,0,0.02);
            min-height: 45vh;
        }

        /* 2. 行布局 */
        .chat-row {
            display: flex;
            align-items: flex-end;
            gap: 0.6rem;
            margin: 0.4rem 0;
        }

        .chat-row.assistant {
            justify-content: flex-start;
        }

        .chat-row.user {
            justify-content: flex-end;
        }

        /* 3. 气泡 */
        .bubble {
            max-width: 68%;
            padding: 0.65rem 0.9rem;
            border-radius: 16px;
            line-height: 1.5;
            border: 1px solid #f1e4d3;
            background: #ffffff;
            box-shadow: 0 1px 2px rgba(0,0,0,0.03);
            word-break: break-word;
        }

        .bubble.user {
            background: #fff1d6;
            border-color: #f3c482;
        }

        /* 4. 头像 */
        .chat-avatar {
            width: 34px;
            height: 34px;
            border-radius: 50%;
            object-fit: cover;
            flex: 0 0 auto;
        }

        .chat-avatar.user {
            background: #f1a34b;
            color: #fff;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 600;
            font-size: 14px;
        }

        /* 3. 彻底干掉那个红框及其残留 */
        div[data-testid="stChatInput"] {
            position: fixed;
            bottom: 0;
            left: 0;
            right: 0;
            background: rgba(255, 247, 234, 0.95); /* 半透明背景 */
            backdrop-filter: blur(10px); /* 磨砂玻璃效果 */
            padding: 1.5rem;
            z-index: 1000;
            border-top: 2px solid #f1c27b !important;
        }

        /* 关键：穿透 Streamlit 的多层嵌套容器 */
        div[data-testid="stChatInputContainer"],
        div[data-testid="stChatInputContainer"] > div,
        div[data-testid="stChatInputContainer"]::before,
        div[data-testid="stChatInputContainer"]::after {
            border: none !important;
            box-shadow: none !important;
            outline: none !important;
            background: transparent !important;
        }

        /* 4. 输入框本体极致调优 */
        div[data-testid="stChatInput"] textarea {
            border: 2px solid #f1c27b !important;
            border-radius: 16px !important;
            background: #ffffff !important;
            padding: 12px !important;
            font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
            transition: all 0.3s ease;
        }

        div[data-testid="stChatInput"] textarea:focus {
            border-color: #e67e22 !important; /* 聚焦时颜色加深 */
            box-shadow: 0 0 8px rgba(230, 126, 34, 0.2) !important;
        }

        /* 5. 发送按钮美化 */
        div[data-testid="stChatInput"] button {
            background-color: #f1a34b !important;
            border-radius: 50% !important; /* 圆形按钮 */
            transform: scale(1.1);
            transition: transform 0.2s ease;
        }

        div[data-testid="stChatInput"] button:hover {
            transform: scale(1.2) rotate(-5deg);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    controls = st.columns([1, 1, 1, 6])
    with controls[0]:
        use_rag = st.checkbox("启用RAG", value=True)
    with controls[1]:
        show_worldbook = st.checkbox("显示RAG命中", value=False)
    with controls[2]:
        if st.button("清空对话"):
            try:
                delete_session(bot_config.db_path, "streamlit_local")
            except Exception as exc:
                st.warning(f"清空数据库失败: {exc}")
            st.session_state["chat_history"] = []
            st.rerun()

    db_ready = False
    try:
        Path(bot_config.db_path).parent.mkdir(parents=True, exist_ok=True)
        init_db(bot_config.db_path)
        db_ready = True
    except Exception as exc:
        st.warning(f"初始化本地数据库失败: {exc}")

    if "chat_history" not in st.session_state:
        history_seed = []
        if db_ready:
            try:
                rows = get_recent_history(bot_config.db_path, "streamlit_local", limit=50)
                history_seed = [{"role": r, "content": c} for r, c in rows]
            except Exception as exc:
                st.warning(f"读取历史记录失败: {exc}")
        st.session_state["chat_history"] = history_seed

    history = st.session_state.get("chat_history", [])
    avatar_path = Path("dingzhen.png")
    avatar_b64 = None
    if avatar_path.exists():
        try:
            avatar_b64 = base64.b64encode(avatar_path.read_bytes()).decode("utf-8")
        except Exception:
            avatar_b64 = None

    # 调用新的滚动辅助函数
    _enable_chat_auto_scroll()
    
    # 使用 container 包裹，确保 DOM 结构相对稳定
    with st.container():
        chat_area = st.empty()
        chat_area.markdown(_build_chat_html(history, avatar_b64), unsafe_allow_html=True)

    user_input = st.chat_input("输入消息...")
    if user_input:
        # 立即显示用户消息
        history.append({"role": "user", "content": user_input})
        st.session_state["chat_history"] = history
        chat_area.markdown(_build_chat_html(history, avatar_b64), unsafe_allow_html=True)
        if db_ready:
            try:
                add_message(bot_config.db_path, "streamlit_local", "user", user_input)
            except Exception as exc:
                st.warning(f"写入用户消息失败: {exc}")

        # Build history tuples for prompt
        history_tuples = [(m["role"], m["content"]) for m in history]

        worldbook = ""
        if use_rag:
            if bot_config.embedding_api_base and bot_config.embedding_api_key and bot_config.embedding_model:
                try:
                    worldbook = retrieve_worldbook(user_input, bot_config, top_k=4)
                except Exception as exc:
                    st.warning(f"RAG 检索失败: {exc}")
                    worldbook = ""
            else:
                st.warning("Embedding 配置缺失，已跳过 RAG")

        messages = build_messages(history=history_tuples, user_query=user_input, worldbook=worldbook, memory="")

        # 流式输出助手回复
        placeholder = chat_area
        full_reply = ""
        try:
            async def _run_stream():
                collected = []
                async for delta in stream_deepseek(messages, bot_config.deepseek_api_base, bot_config.deepseek_api_key, bot_config.deepseek_model):
                    collected.append(delta)
                    temp_history = history + [{"role": "assistant", "content": "".join(collected)}]
                    placeholder.markdown(_build_chat_html(temp_history, avatar_b64), unsafe_allow_html=True)
                return "".join(collected)

            full_reply = asyncio.run(_run_stream())
        except Exception as exc:
            st.error(f"调用失败: {exc}")

        if full_reply:
            history.append({"role": "assistant", "content": full_reply})
            st.session_state["chat_history"] = history
            if db_ready:
                try:
                    add_message(bot_config.db_path, "streamlit_local", "assistant", full_reply)
                except Exception as exc:
                    st.warning(f"写入助手消息失败: {exc}")

        if show_worldbook and worldbook:
            st.info(worldbook)


