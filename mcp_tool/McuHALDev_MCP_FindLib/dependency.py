# -*- coding: utf-8 -*-
"""
依赖图谱自动构建（来源1+2+3，带置信度）。

来源1 显式引用（auto_ref）：扫描章节全文，抓"第N章/第N.N节/表N/寄存器名"引用
来源2 动词语义（heuristic）：检测"应当首先/必须/使能/复位/参考"等前置依赖动词
来源3 种子模板（template）：内置 STM32 常见外设依赖先验

输出：<out>/dependency_graph.json
  {
    "source": "GPIO",
    "target": "RCC",
    "type": "clock_enable",      # 前置/复用/中断/DMA/复位/引用
    "confidence": "auto_ref",     # 置信度
    "evidence": ["参考第6.3.7节..."]
  }
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pymupdf

# ---------------------------------------------------------------------------
# 引用模式
# ---------------------------------------------------------------------------
REF_CHAPTER_RE = re.compile(r"第\s*(\d+)\s*章")
REF_SECTION_RE = re.compile(r"第?\s*(\d+\.\d+(?:\.\d+)?)\s*[节]/?")
REF_TABLE_RE = re.compile(r"表\s*(\d+)")
REF_REG_RE = re.compile(r"([A-Z][A-Z0-9_]*(?:x|N)?[A-Z0-9]*)(?:寄存器)?")

# 前置依赖动词（来源2）
PREREQ_VERBS = [
    "应当首先", "必须先", "必须", "需要先", "应首先",
    "使能", "复位", "打开", "配置时钟", "时钟使能",
    "启动", "初始化前", "操作前", "在此之前",
]

# 依赖类型判定
TYPE_VERB_MAP = [
    (["时钟", "使能", "RCC"], "clock_enable"),
    (["复位"], "reset"),
    (["中断", "EXTI", "NVIC"], "interrupt"),
    (["DMA"], "dma"),
    (["复用", "重映射", "AFIO", "映像"], "remap"),
]


# ---------------------------------------------------------------------------
# 种子模板（来源3）—— STM32 常见外设
# ---------------------------------------------------------------------------
SEED_TEMPLATE = {
    # source_keyword: [(target_chapter_keyword, type)]
    "GPIO": [
        ("RCC", "clock_enable"),
        ("EXTI", "interrupt"),
        ("AFIO", "remap"),
    ],
    "USART": [
        ("RCC", "clock_enable"),
        ("GPIO", "remap"),
        ("NVIC", "interrupt"),
        ("DMA", "dma"),
    ],
    "SPI": [
        ("RCC", "clock_enable"),
        ("GPIO", "remap"),
        ("DMA", "dma"),
    ],
    "I2C": [
        ("RCC", "clock_enable"),
        ("GPIO", "remap"),
        ("DMA", "dma"),
    ],
    "TIM": [
        ("RCC", "clock_enable"),
        ("NVIC", "interrupt"),
        ("DMA", "dma"),
        ("GPIO", "remap"),
    ],
    "ADC": [
        ("RCC", "clock_enable"),
        ("DMA", "dma"),
        ("GPIO", "remap"),
    ],
    "DMA": [
        ("RCC", "clock_enable"),
    ],
    "EXTI": [
        ("AFIO", "remap"),
        ("NVIC", "interrupt"),
    ],
    "RCC": [],
}


# ---------------------------------------------------------------------------
# 章节信息
# ---------------------------------------------------------------------------
def _load_chapters(doc) -> list[dict]:
    """从书签构建 章节号→标题/页范围。"""
    chapters = []
    toc = doc.get_toc()
    stack = {}
    for level, title, page in toc:
        if re.search(r"寄存器[（(][A-Za-z0-9_]+[)）]$", title):
            continue
        if level == 1:
            m = re.match(r"^\s*(\d+)\s+(.*)$", title)
            if m:
                chapters.append({
                    "no": m.group(1), "title": m.group(2),
                    "start": page - 1, "end": page - 1,
                })
        elif level == 2 and chapters:
            pass
    # 计算 end（下一个一级标题-1）
    chs = []
    for i, ch in enumerate(chapters):
        end = doc.page_count - 1
        if i + 1 < len(chapters):
            end = chapters[i + 1]["start"] - 1
        ch["end"] = end
        chs.append(ch)
    return chs


def _chapter_name(ch: dict) -> str:
    return f"{ch['no']} {ch['title']}"


# ---------------------------------------------------------------------------
# 来源1 + 来源2：扫描章节文本
# ---------------------------------------------------------------------------
def _scan_chapter(doc, ch: dict, reg_to_chapter: dict) -> list[dict]:
    """扫描一个章节，返回依赖边。"""
    edges = []
    page_texts = []
    for pno in range(ch["start"], ch["end"] + 1):
        try:
            page_texts.append(doc[pno].get_text())
        except Exception:
            continue
    full = "\n".join(page_texts)

    # 来源1a：章节引用
    for m in REF_CHAPTER_RE.finditer(full):
        tgt_no = m.group(1)
        if tgt_no != ch["no"]:
            edges.append({
                "target": f"ch{tgt_no}", "type": "reference",
                "confidence": "auto_ref",
                "evidence": m.group(0),
            })

    # 来源1b：寄存器名引用 → 映射到所属章节（带上下文校验）
    LOW_INFO_CHAPTERS = {"1", "2"}  # 缩写/存储架构说明
    for reg, chapter in reg_to_chapter.items():
        if reg == ch.get("_self_reg"):
            continue
        tgt_no = chapter.split(" ")[0]
        if tgt_no == ch["no"] or tgt_no in LOW_INFO_CHAPTERS:
            continue
        # 上下文校验：寄存器必须出现在"前置依赖"语境才判依赖
        for m in re.finditer(re.escape(reg), full):
            ctx = full[max(0, m.start() - 40):m.start() + 30]
            if _is_prereq_context(ctx):
                edges.append({
                    "target": chapter, "type": "register_ref",
                    "confidence": "auto_ref",
                    "evidence": f"上下文[{ctx.strip()}]",
                })
                break

    # 来源2：动词语义 → 前置依赖
    for verb in PREREQ_VERBS:
        for m in re.finditer(verb + r"[^。\n]{0,60}", full):
            snippet = m.group(0)
            tgt = _snippet_target(snippet, reg_to_chapter)
            if tgt:
                edges.append({
                    "target": tgt, "type": _infer_type(snippet),
                    "confidence": "heuristic",
                    "evidence": snippet.strip(),
                })
    return edges


def _snippet_target(snippet: str, reg_to_chapter: dict) -> str:
    """从片段里找目标章节。"""
    # 寄存器
    for reg, chapter in reg_to_chapter.items():
        if reg in snippet:
            return chapter
    # 章节引用
    m = REF_CHAPTER_RE.search(snippet)
    if m:
        return f"ch{m.group(1)}"
    m = REF_SECTION_RE.search(snippet)
    if m:
        return f"ch{m.group(1).split('.')[0]}"
    return ""


def _is_prereq_context(ctx: str) -> bool:
    """寄存器出现的上下文是否暗示前置依赖。"""
    # 排除表格/引脚映射语境（非依赖）
    table_words = ["引脚", "GPIO配置", "复用功能", "复用", "重映像",
                   "重映射", "映象", "映像"]
    ctx_compact = "".join(ctx.split())
    if any(w in ctx_compact for w in table_words):
        return False
    prereq_words = [
        "使能", "复位", "参考", "参见", "请看", "配置", "必须", "需要",
        "打开", "时钟", "启动", "操作", "访问", "首先", "写入", "读取",
        "寄存器", "看门狗", "中断",
    ]
    return any(w in ctx_compact for w in prereq_words)


def _infer_type(snippet: str) -> str:
    for kws, t in TYPE_VERB_MAP:
        if any(k in snippet for k in kws):
            return t
    return "prerequisite"


# ---------------------------------------------------------------------------
# 寄存器→章节映射（从书签中提取寄存器名）
# ---------------------------------------------------------------------------
def _build_reg_to_chapter(doc, chapters: list[dict]) -> dict:
    """寄存器名 → 所属章节（从书签标题提取）。"""
    mapping = {}
    toc = doc.get_toc()
    for level, title, page in toc:
        m = re.search(r"寄存器[（(]([A-Za-z0-9_]+)[)）]", title)
        if m:
            reg = m.group(1)
            page_no = page - 1
            # 找所在章节
            for ch in chapters:
                if ch["start"] <= page_no <= ch["end"]:
                    mapping[reg] = f"{ch['no']} {ch['title']}"
                    break
    return mapping


# ---------------------------------------------------------------------------
# 来源3：种子模板
# ---------------------------------------------------------------------------
def _seed_edges(ch: dict) -> list[dict]:
    edges = []
    for src_kw, deps in SEED_TEMPLATE.items():
        if src_kw in ch["title"]:
            for tgt_kw, t in deps:
                edges.append({
                    "target": f"keyword:{tgt_kw}",
                    "type": t, "confidence": "template",
                    "evidence": f"种子模板:{src_kw}→{tgt_kw}",
                })
    return edges


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def build_dependency_graph(pdf_path: str | Path,
                           out_dir: str | Path | None = None) -> dict:
    """构建整个手册的依赖图谱。"""
    pdf_path = Path(pdf_path)
    doc = pymupdf.open(str(pdf_path))
    chapters = _load_chapters(doc)
    reg_to_chapter = _build_reg_to_chapter(doc, chapters)

    graph = {"nodes": [], "edges": []}
    for ch in chapters:
        name = _chapter_name(ch)
        graph["nodes"].append({
            "id": f"ch{ch['no']}", "no": ch["no"],
            "title": ch["title"], "pages": f"{ch['start']+1}-{ch['end']+1}",
        })
        edges = _scan_chapter(doc, ch, reg_to_chapter)
        edges += _seed_edges(ch)
        for e in edges:
            e = dict(e)
            e["source"] = f"ch{ch['no']}"
            graph["edges"].append(e)

    doc.close()

    # 去重 + 过滤自引用
    seen = set()
    dedup = []
    for e in graph["edges"]:
        src_no = e["source"].replace("ch", "")
        # 过滤自引用（目标章节 == 源章节）
        if e["target"].startswith(f"{src_no} "):
            continue
        if e["target"] == f"ch{src_no}":
            continue
        key = (e["source"], e["target"], e["type"])
        if key in seen:
            continue
        seen.add(key)
        dedup.append(e)
    graph["edges"] = dedup

    # 统计
    graph["stats"] = {
        "nodes": len(graph["nodes"]),
        "edges": len(graph["edges"]),
        "by_confidence": {
            c: sum(1 for e in graph["edges"] if e["confidence"] == c)
            for c in ("auto_ref", "heuristic", "template")
        },
    }

    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "dependency_graph.json").write_text(
            json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    return graph


def query_dependencies(graph: dict, chapter_no: str) -> list[dict]:
    """查询某章节的依赖边。"""
    return [e for e in graph["edges"] if e["source"] == f"ch{chapter_no}"]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="依赖图谱构建")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default="output")
    ap.add_argument("--query", help="查询某章节依赖，如 8")
    args = ap.parse_args()

    g = build_dependency_graph(args.pdf, args.out)
    print(json.dumps(g["stats"], ensure_ascii=False))
    if args.query:
        for e in query_dependencies(g, args.query):
            print(f"  [{e['confidence']}/{e['type']}] "
                  f"ch{args.query} → {e['target']} | {e['evidence'][:40]}")
