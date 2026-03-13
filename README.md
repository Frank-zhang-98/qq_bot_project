# 赛博丁真 QQ 群机器人

本项目包含两个部分：

1. 数据录入与维护工具（Streamlit）
2. QQ 群机器人主流程（NoneBot2 + LangGraph）

## 快速开始

1. 安装依赖

```bash
pip install -r requirements.txt
```

2. 配置环境变量  
复制 `.env.example` 为 `.env` 并填写（不要提交 `.env`）。

3. 启动 Qdrant  
确保 `QDRANT_URL` 对应的 Qdrant 服务已启动。

4. 启动数据录入工具

```bash
streamlit run app_streamlit.py
```

5. 启动机器人

```bash
python -m bot.main
```

6. 本地对话测试（不走 QQ）

```bash
python tools/chat_local.py
```

输入内容直接与机器人对话，输入 `exit` 退出。

## 目录结构

- `app_streamlit.py` 数据录入与维护界面
- `ingest/` 录入、分片、向量与 BM25 索引
- `bot/` 机器人主流程
- `data/structured/all_docs.jsonl` 原始文档（未分片）
- `data/structured/chunks.jsonl` 分片结果（用于排查）
- `data/bm25/index.pkl` BM25 索引

## 依赖安装

```bash
pip install -r requirements.txt
```

## 环境变量

复制 `.env.example` 为 `.env` 并填写：

- Qwen 图像解析：`QWEN_API_BASE / QWEN_API_KEY / QWEN_MODEL`
- Embedding：`EMBEDDING_API_BASE / EMBEDDING_API_KEY / EMBEDDING_MODEL`
- Qdrant：`QDRANT_URL / QDRANT_COLLECTION`
- Bot：`BOT_QQ_ID / DEEPSEEK_API_BASE / DEEPSEEK_API_KEY / DEEPSEEK_MODEL`

## 启动数据录入工具

```bash
streamlit run app_streamlit.py
```

功能：
- 扫描目录或上传文件
- 图片调用 Qwen‑VL 结构化
- 预览/编辑文档
- 增量入库或重建索引
- 维护页支持编辑与删除
- 查看 `chunks.jsonl` 分片结果

## 启动 Qdrant

确保 `QDRANT_URL` 对应的 Qdrant 服务已启动。

## 启动机器人

```bash
python -m bot.main
```

## 本地对话测试(不走QQ)

```bash
python tools/chat_local.py
```

输入内容直接与机器人对话，输入 `exit` 退出。

### OneBot 连接说明

- 本机器人使用 OneBot v11 适配器。
- 请在 NapCat/LLOneBot 中配置反向 WS 指向本机/服务器地址与端口。
- 机器人只在群聊中响应 `@赛博丁真`。

## 维护说明

- `all_docs.jsonl` 为原始文档，可直接查看和手工修改。
- `chunks.jsonl` 为分片结果，可用于检索排查。
- 维护页支持：编辑 -> 增量同步索引；删除 -> 同步移除索引。
