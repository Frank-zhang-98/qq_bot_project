# -*- coding: utf-8 -*-
import os
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
import win32com.client

out_dir = r"f:\\QQ_Robot\\output\\doc"
os.makedirs(out_dir, exist_ok=True)

docx_path = os.path.join(out_dir, "cyber_dingzhen_project_plan.docx")
pdf_path = os.path.join(out_dir, "cyber_dingzhen_project_plan.pdf")

# Build docx

doc = Document()

# Set default font to Microsoft YaHei
style = doc.styles['Normal']
style.font.name = '微软雅黑'
style.font.size = Pt(11)
style._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

# Title
p = doc.add_paragraph()
run = p.add_run('赛博丁真项目方案书')
run.bold = True
run.font.size = Pt(18)
run.font.name = '微软雅黑'
run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

# Meta
for line in [
    '版本: v3 (LangGraph + Qdrant + FlashRank)',
    '日期: 2026-03-10'
]:
    doc.add_paragraph(line)

# Sections
sections = [
    ("1. 项目目标", [
        "在QQ群内提供丁真风格的问答体验, 仅作为风格助手",
        "仅在群聊且 @赛博丁真 时回复",
        "支持多格式知识录入与检索, 保持易维护",
    ]),
    ("2. 范围与原则", [
        "不冒充现实人物身份, 仅模仿说话风格",
        "回答短句、口语化、友好积极",
        "对话上下文隔离, 群聊多人不串线",
        "RAG 结果优先, 大模型用于组织与表达",
    ]),
    ("3. 技术栈", [
        "QQ接入: NapCat + OneBot v11",
        "机器人框架: NoneBot2",
        "流程编排: LangGraph",
        "RAG检索: Qdrant + BM25 + FlashRank",
        "图像解析: Qwen-VL",
        "生成模型: DeepSeek API",
        "存储: SQLite + JSONL + BM25索引文件",
    ]),
    ("4. LangGraph 流程", [
        "1. ingress: 解析群消息并填充状态",
        "2. guard: 非群或无@直接结束",
        "3. load_character: 加载赛博丁真人设",
        "4. load_history: 读取最近10-12轮历史",
        "5. retrieve: Qdrant dense top30 + BM25 top30",
        "6. rerank: 合并去重top20后用FlashRank取top4",
        "7. build_prompt: 按ST顺序拼接提示词",
        "8. call_llm: 调用DeepSeek生成回复",
        "9. postprocess: 清理格式与长度",
        "10. persist: 写入消息与摘要",
        "11. reply: 回群",
    ]),
    ("5. Prompt 拼接顺序", [
        "System(角色卡) -> Scenario -> WorldBook命中Top4 -> Post-History规则 -> Recent History -> 当前问题",
    ]),
    ("6. RAG 策略", [
        "召回: dense top30 + bm25 top30, 合并去重top20",
        "重排: FlashRank, 取top4注入",
        "分片参数: chunk_size=300, chunk_overlap=60",
        "Qdrant HNSW建议: m=32, ef_construct=200, ef_search=120-200",
    ]),
    ("7. 数据录入与维护", [
        "支持格式: jpg/jpeg/png/webp, txt, md, jsonl, csv",
        "统一Document结构: id/text/meta",
        "原始文档写入 all_docs.jsonl, 便于维护",
        "分片结果写入 chunks.jsonl, 便于检索排查",
    ]),
    ("8. Streamlit 录入与维护工具", [
        "录入页: 选择目录或上传文件, 预览编辑后入库",
        "维护页: 查看/搜索/编辑 all_docs.jsonl, 可重新入库",
        "分片查看: 读取 chunks.jsonl 进行命中排查",
    ]),
    ("9. 目录结构", [
        "data/raw/ 原始文件",
        "data/images/ 图片",
        "data/structured/all_docs.jsonl 统一文档",
        "data/structured/chunks.jsonl 分片结果",
        "data/bm25/index.pkl BM25索引",
        "output/doc/ 方案书输出",
    ]),
    ("10. 配置项", [
        "DEEPSEEK_API_KEY, DEEPSEEK_MODEL",
        "BOT_QQ_ID, ONLY_AT=true",
        "LLM_TIMEOUT=12",
        "QDRANT_URL, QDRANT_COLLECTION",
    ]),
    ("11. 里程碑", [
        "M1: QQ收发 + @触发 + LLM单轮",
        "M2: RAG接入 + PromptBuilder + FlashRank",
        "M3: Streamlit录入与维护 + JSONL落盘",
        "M4: 日志与稳定性优化",
    ]),
    ("12. 风险与应对", [
        "CPU资源有限 -> 采用FlashRank与小批量重排",
        "数据质量不稳定 -> 维护页可编辑与重入库",
        "人设跑偏 -> 角色卡与示例对话约束",
    ]),
    ("13. 后续扩展", [
        "多角色与群级配置",
        "以图搜图或多模态检索",
        "更完善的监控与审计",
    ]),
]

for title, items in sections:
    p = doc.add_paragraph()
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(14)
    run.font.name = '微软雅黑'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    for item in items:
        doc.add_paragraph(item, style='List Bullet')

# Save docx

doc.save(docx_path)

# Convert to PDF using Word
word = win32com.client.Dispatch("Word.Application")
word.Visible = False
try:
    doc = word.Documents.Open(docx_path)
    # 17 = wdFormatPDF
    doc.SaveAs(pdf_path, FileFormat=17)
    doc.Close()
finally:
    word.Quit()

print(docx_path)
print(pdf_path)
