# -*- coding: utf-8 -*-
"""
PDF 参考手册 → Markdown 转换器核心。

策略：
  1. 基于书签(TOC)定位章节 → 章节页范围
  2. 每页拆成三种内容，分别处理再按坐标合并：
     - 表格区域: find_tables() 提取，保留单元格逻辑
     - 嵌入图片(框图/波形图): 裁剪导出 PNG，关联图标题
     - 普通文本: 按文本块坐标流式重排，保留段落顺序
  3. 页眉/页脚/页码噪音过滤
  4. 输出 Markdown + 图片目录，供结构化提取层(tables.json)消费
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

# ---------------------------------------------------------------------------
# 页眉/页脚/页码噪音识别
# ---------------------------------------------------------------------------

HEADER_FOOTER_PATTERNS = [
    re.compile(r"^\s*STM32F10xxx参考手册\s*$"),
    re.compile(r"^\s*\d{3}/754\s*$"),
    re.compile(r"^\s*参照2009年12月 RM0008 Reference Manual\s*.*$"),
    re.compile(r"^\s*本译文仅供参考.*$"),
    re.compile(r"^\s*请读者随时注意在ST网站下载更新版本\s*$"),
    re.compile(r"^\s*意法半导体.*$"),
    re.compile(r"^\s*通用和复用功能I/O\s*$"),
]

SECTION_HEADING_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)*)\s+(.*?)\s*$"
)

TABLE_CAPTION_RE = re.compile(r"^\s*表\s*(\d+)\s+(.*)$")
FIGURE_CAPTION_RE = re.compile(r"^\s*图\s*(\d+)\s+(.*)$")

# 寄存器描述特征（P113 观察到）：
#   "偏移地址：0x00" / "复位值：0x4444 4444"
OFFSET_RE = re.compile(r"(?:偏移|地址偏移)[地址]?[:：]\s*(0x[0-9A-Fa-f]+)")
RESET_RE = re.compile(r"复位值[:：]\s*(0x[0-9A-Fa-f ]+)")
REGISTER_HEADING_RE = re.compile(
    r"^\s*(\d+\.\d+\.\d+)\s+(.+)寄存器\(([A-Za-z0-9_x]+)\)\s*$"
)


@dataclass
class TableBlock:
    """一页内检测到的一张表。"""

    bbox: tuple
    rows: list = field(default_factory=list)   # list[list[str|None]]
    caption: str = ""
    table_no: str = ""


@dataclass
class ImageBlock:
    """一页内的一张嵌入图片(框图/波形图)。"""

    bbox: tuple
    caption: str = ""
    figure_no: str = ""
    out_name: str = ""


@dataclass
class PageContent:
    """单页解析结果，三种内容按 y 坐标有序存放。"""

    items: list = field(default_factory=list)   # 有序元素列表

    def add(self, kind: str, data, y0: float):
        self.items.append({"kind": kind, "data": data, "y0": y0})

    def sorted_items(self):
        return sorted(self.items, key=lambda x: x["y0"])


# ---------------------------------------------------------------------------
# 解析辅助
# ---------------------------------------------------------------------------

def clean_text(s: str) -> str:
    """清洗文本块: 去除多余空白但保留内部换行。"""
    if not s:
        return ""
    s = s.replace("\u00ad", "")  # 软连字符
    lines = [ln.rstrip() for ln in s.split("\n")]
    lines = [ln for ln in lines if ln.strip()]
    return "\n".join(lines)


def is_noise(text: str) -> bool:
    for p in HEADER_FOOTER_PATTERNS:
        if p.match(text.strip()):
            return True
    return False


def _norm(s: str) -> str:
    """规范化文本用于匹配（去空白换行）。"""
    return re.sub(r"\s+", "", s or "")


def parse_page(doc: pymupdf.Document, pno: int) -> PageContent:
    """解析单页为有序内容流。"""
    page = doc[pno]
    content = PageContent()

    # 1. 表格区域（先检测，后面文本过滤掉表格内文本）
    tables = []
    try:
        found = page.find_tables()
        for t in found.tables:
            rows = t.extract()
            tables.append(TableBlock(bbox=t.bbox, rows=rows))
    except Exception:
        tables = []

    # 2. 嵌入图片区域
    images = []
    for im in page.get_image_info():
        images.append(ImageBlock(bbox=tuple(im["bbox"])))

    # 页眉/页脚位置区间（本 PDF 布局：顶部 y<80 页眉，底部 y>760 页码+参照）
    page_rect = page.rect
    header_bottom = 80.0
    footer_top = page_rect.height - 90.0

    # 3. 文本块，过滤表格内文本 + 噪音 + 页眉页脚
    blocks = page.get_text("blocks")
    # 收集表格内所有单元格文本（用于内容级去重，规范化后匹配）
    table_cell_norm = set()
    for t in tables:
        for row in t.rows:
            for c in row:
                if c:
                    table_cell_norm.add(_norm(str(c)))

    for blk in blocks:
        x0, y0, x1, y1, text, _bn, _bt = blk
        text = clean_text(text)
        if not text:
            continue
        if y1 <= header_bottom or y0 >= footer_top:
            continue
        if is_noise(text):
            continue
        # 落在任何表格 bbox 内 → 跳过（表格已单独提取）
        if any(_in_bbox((x0, y0, x1, y1), t.bbox) for t in tables):
            continue
        # 内容级去重：块文本被某表格单元格包含 → 表格已含此内容
        flat_norm = _norm(text)
        if flat_norm and any(
                fn and fn in flat_norm for fn in table_cell_norm):
            continue
        content.add("text", text, y0)

    # 4. 表格与图片按 y0 并入有序流
    for t in tables:
        content.add("table", t, t.bbox[1])
    for im in images:
        content.add("image", im, im.bbox[1])

    return content


def _in_bbox(a: tuple, b: tuple, margin: float = 2.0) -> bool:
    """a 是否完全落在 b 内部（带边距容差）。"""
    return (a[0] >= b[0] - margin and a[1] >= b[1] - margin
            and a[2] <= b[2] + margin and a[3] <= b[3] + margin)


# ---------------------------------------------------------------------------
# 章节定位
# ---------------------------------------------------------------------------

@dataclass
class Chapter:
    no: str
    title: str
    start_page: int   # 0-based PDF 页号
    end_page: int     # 0-based，含


def build_chapters(doc: pymupdf.Document) -> list[Chapter]:
    """从书签构建一级/二级章节列表。"""
    toc = doc.get_toc()
    chapters: list[Chapter] = []
    stack: dict[int, tuple] = {}

    for level, title, page in toc:
        pno = page - 1  # 书签页号是 1-based
        if level == 1:
            # 过滤伪一级标题（如 "时钟控制寄存器(RCC_CR)"，实为寄存器小节）
            if re.search(r"寄存器[（(][A-Za-z0-9_]+[)）]$", title):
                continue
            if chapters:
                chapters[-1].end_page = max(chapters[-1].end_page, pno - 1)
            m = re.match(r"^\s*(\d+)\s+(.*)$", title)
            no = m.group(1) if m else ""
            title_clean = m.group(2) if m else title
            chapters.append(Chapter(no, title_clean, pno, pno))
            stack = {1: (no, title_clean)}
        elif level == 2 and chapters:
            # 二级章节追加为子信息（当前实现以一级为准，子章节后续展开）
            parent = chapters[-1]
            m = re.match(r"^\s*(\d+\.\d+)\s+(.*)$", title)
            if m:
                stack[2] = (m.group(1), m.group(2))

    if chapters:
        chapters[-1].end_page = doc.page_count - 1
    return chapters


def find_chapter(doc: pymupdf.Document, keyword: str) -> Chapter | None:
    """按关键字定位章节。"""
    for ch in build_chapters(doc):
        if keyword.lower() in (ch.no + " " + ch.title).lower():
            return ch
    return None


# ---------------------------------------------------------------------------
# Markdown 渲染
# ---------------------------------------------------------------------------

def table_to_markdown(rows: list) -> str:
    """普通二维表 → Markdown 表格（含表头分隔）。"""
    if not rows:
        return ""
    max_cols = max(len(r) for r in rows)

    def _norm(row):
        cells = list(row) + [None] * (max_cols - len(row))
        return ["" if c is None else c.replace("\n", " ").replace("|", "\\|").strip()
                for c in cells]

    header = _norm(rows[0])
    body = [_norm(r) for r in rows[1:]]
    lines = ["| " + " | ".join(header) + " |"]
    lines.append("|" + "---|" * max_cols)
    for row in body:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def render_page_markdown(content: PageContent) -> list[str]:
    """把单页内容流渲染为 Markdown 片段（图占位/表格/文本）。

    位图表格(图形布局) + 其后紧邻的位段描述表 会合并为一张规范表：
      | 位 | 位段 | 读写 | 描述 | 枚举值 |
    """
    out = []
    items = content.sorted_items()
    i = 0
    n = len(items)
    while i < n:
        it = items[i]
        kind = it["kind"]
        if kind == "text":
            text = it["data"]
            # 合并块内换行，便于标题识别
            flat = " ".join(text.split())
            # 章节小标题
            m = SECTION_HEADING_RE.match(flat)
            if m:
                depth = min(m.group(1).count(".") + 2, 4)
                out.append(f"\n{'#' * depth} {m.group(1)} {m.group(2)}\n")
            elif text.count("\n") <= 2 and len(flat) < 60 \
                    and re.match(r"^[0-9]+[.、][0-9]", flat):
                # 其他编号型小标题
                out.append(f"\n**{flat}**\n")
            else:
                out.append(text)
            i += 1
        elif kind == "table":
            t: TableBlock = it["data"]
            # 尝试与下一个 table 合并为寄存器规范表
            if _is_bitmap_table(t):
                merged_md = _render_register_table(items, i)
                if merged_md:
                    out.append(merged_md)
                    i = _consume_bitmap_block(items, i)
                    continue
            if t.caption:
                out.append(f"\n**{t.caption}**\n")
            md = table_to_markdown(t.rows)
            if md:
                out.append(md)
            i += 1
        elif kind == "image":
            im: ImageBlock = it["data"]
            out.append(f"\n![{im.caption or 'figure'}](images/{im.out_name})\n")
            i += 1
        else:
            i += 1
    return out


def _is_bitmap_table(t: TableBlock) -> bool:
    """判断是否为寄存器位图（图形布局）表格。"""
    if not t.rows:
        return False
    flat = " ".join(" ".join(_cell_str(c) for c in r) for r in t.rows)
    return "rw" in flat and re.search(r"\b3[01]\b", flat)


def _cell_str(c) -> str:
    return "" if c is None else str(c)


def _render_register_table(items: list, idx: int) -> str:
    """把位图 + 其后位段描述表 合并为规范寄存器表。"""
    bitmap = items[idx]["data"]
    if idx + 1 >= len(items) or items[idx + 1]["kind"] != "table":
        return ""
    desc = items[idx + 1]["data"]
    rows = desc.rows
    # 位段描述行: [位范围, 位名：描述 枚举]
    fields = []
    for r in rows:
        cells = [_cell_str(c).strip() for c in r]
        cells = [c for c in cells if c]
        if not cells:
            continue
        bits = ""
        desc_text = ""
        if re.match(r"^位[\d:,\s]+$", cells[0]):
            bits = cells[0].lstrip("位").replace(" ", "")
            desc_text = cells[1] if len(cells) > 1 else ""
        else:
            # 位范围可能在描述末尾
            m = re.search(r"位\s*([\d:,\s]+)\s*$", cells[0])
            if m:
                desc_text = cells[0][:m.start()].strip()
                bits = m.group(1).replace(" ", "")
            else:
                desc_text = cells[0]
        fields.append({"bits": bits, "desc": desc_text})

    # 渲染规范表（一个位范围一行）
    lines = ["| 位 | 位段 | 描述 |", "|---|---|---|"]
    for f in fields:
        # 提取位段名（描述开头 名称：xxx）
        name, rest = _split_field_name(f["desc"])
        # 位范围可能含多个: "31:30 27:26" "9:8,5:4" → 拆成多行
        ranges = re.findall(r"\d+:\d+", f["bits"])
        if not ranges:
            ranges = [f["bits"]]
        for rng in ranges:
            lines.append(f"| {rng} | {name} | {rest} |")
    return "\n".join(lines)


def _split_field_name(desc: str) -> tuple:
    """从描述中分离 位段名 与 描述正文。"""
    m = re.match(r"^([A-Za-z0-9_\s\[\]:]+?)\s*[：:]\s*(.*)$", desc)
    if m and not m.group(1).startswith(("在", "软", "保", "始终", "这", "当", "读")):
        return m.group(1).strip(), m.group(2).strip()
    return "", desc


def _consume_bitmap_block(items: list, idx: int) -> int:
    """跳过已合并的位图+位段描述两块。"""
    end = idx + 1
    while end < len(items) and items[end]["kind"] == "table":
        end += 1
        if end - idx > 2:
            break
    return end


# ---------------------------------------------------------------------------
# 图片导出
# ---------------------------------------------------------------------------

def extract_images(doc: pymupdf.Document, pno: int, img_dir: Path,
                   blocks: list, images: list) -> list:
    """裁剪页面中的图片区域导出 PNG，返回 ImageBlock 列表（含文件名）。"""
    page = doc[pno]
    result = []
    # 过滤掉太小的装饰图（如 logo）
    min_area = 40 * 40
    used = set()
    # 先按面积降序，合并相邻/重叠的图片块（同图被切成多块的场景）
    images_sorted = sorted(images, key=lambda im: -(im.bbox[2]-im.bbox[0])*(im.bbox[3]-im.bbox[1]))
    merged: list[ImageBlock] = []
    for im in images_sorted:
        x0, y0, x1, y1 = im.bbox
        w, h = x1 - x0, y1 - y0
        if w * h < min_area:
            continue
        placed = False
        for m in merged:
            # 水平或垂直相邻拼接（间距 < 8pt）
            if _is_adjacent(m.bbox, im.bbox, gap=8.0):
                m.bbox = (
                    min(m.bbox[0], x0), min(m.bbox[1], y0),
                    max(m.bbox[2], x1), max(m.bbox[3], y1))
                placed = True
                break
        if not placed:
            merged.append(ImageBlock(bbox=im.bbox))
    for im in merged:
        x0, y0, x1, y1 = im.bbox
        key = (round(x0), round(y0))
        if key in used:
            continue
        used.add(key)
        clip = pymupdf.Rect(x0, y0, x1, y1)
        # 找图下方的标题文本
        cap_no, cap_text = _find_caption(page, y1, blocks)
        name = f"p{pno+1:03d}_{cap_no or 'fig'}.png"
        try:
            pix = page.get_pixmap(clip=clip, dpi=150)
            pix.save(str(img_dir / name))
            result.append(ImageBlock(bbox=im.bbox, caption=cap_text,
                                     figure_no=cap_no, out_name=name))
        except Exception:
            continue
    return result


def _is_adjacent(a: tuple, b: tuple, gap: float = 8.0) -> bool:
    """两图是否相邻（垂直拼接或水平拼接，可合并为同一图）。"""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    # 垂直相邻：x 重叠 && y 相接
    x_overlap = min(ax1, bx1) - max(ax0, bx0)
    y_gap = max(by0 - ay1, ay0 - by1)
    if x_overlap > 10 and 0 <= y_gap <= gap:
        return True
    # 水平相邻：y 重叠 && x 相接
    y_overlap = min(ay1, by1) - max(ay0, by0)
    x_gap = max(bx0 - ax1, ax0 - bx1)
    if y_overlap > 10 and 0 <= x_gap <= gap:
        return True
    return False


def _find_caption(page, y_bottom: float, blocks: list, look_below: float = 60.0) -> tuple:
    """在图片下方附近查找 图N xxx 标题。"""
    for blk in blocks:
        x0, y0, x1, y1, text, _bn, _bt = blk
        if y0 < y_bottom - 2:
            continue
        if y0 > y_bottom + look_below:
            continue
        text = clean_text(text)
        m = FIGURE_CAPTION_RE.match(text)
        if m:
            return m.group(1), text.strip()
    return "", ""


# ---------------------------------------------------------------------------
# 章节级转换（主入口）
# ---------------------------------------------------------------------------

def convert_chapter(pdf_path: str | Path, chapter: Chapter,
                    out_dir: str | Path) -> dict:
    """转换一个章节 → Markdown + 图片。返回输出信息。"""
    pdf_path = Path(pdf_path)
    out_dir = Path(out_dir)
    md_dir = out_dir / "md"
    img_dir = md_dir / "images"
    md_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(str(pdf_path))
    md_lines = []
    md_lines.append(f"# 第{chapter.no}章 {chapter.title}\n")
    dup_title = re.compile(
        rf"^#+\s*{re.escape(chapter.no)}\s+{re.escape(chapter.title)}\s*$"
    )

    stats = {"pages": 0, "tables": 0, "images": 0}
    for pno in range(chapter.start_page, chapter.end_page + 1):
        stats["pages"] += 1
        page = doc[pno]
        blocks = page.get_text("blocks")
        content = parse_page(doc, pno)

        # 图片导出（单独处理，避免占位重复）
        images = []
        for im in page.get_image_info():
            images.append(ImageBlock(bbox=tuple(im["bbox"])))
        extracted = extract_images(doc, pno, img_dir, blocks, images)
        stats["images"] += len(extracted)

        # 把已导出图片并入 content（替换原 image 占位为带文件名的）
        new_items = []
        used_img = set()
        for it in content.sorted_items():
            if it["kind"] == "image":
                matched = None
                for ex in extracted:
                    if id(ex) in used_img:
                        continue
                    if abs(ex.bbox[1] - it["y0"]) < 12:
                        matched = ex
                        break
                if matched is not None:
                    used_img.add(id(matched))
                    new_items.append({"kind": "image", "data": matched, "y0": it["y0"]})
                else:
                    # 未匹配到导出图（可能太小被过滤），跳过
                    pass
            elif it["kind"] == "table":
                t: TableBlock = it["data"]
                # 尝试匹配表标题
                cap_no, cap_text = _find_caption_before(page, t.bbox[1], blocks)
                t.caption = cap_text
                stats["tables"] += 1
                new_items.append({"kind": "table", "data": t, "y0": it["y0"]})
            else:
                new_items.append(it)

        content.items = new_items
        for frag in render_page_markdown(content):
            if dup_title.match(frag.strip()):
                continue
            md_lines.append(frag)
            if not frag.startswith(("#", "|", "**", "!", "-")):
                md_lines.append("")

    doc.close()

    md_file = md_dir / f"ch{chapter.no}_{_safe(chapter.title)}.md"
    md_file.write_text("\n".join(md_lines), encoding="utf-8")

    return {
        "chapter": chapter.no,
        "title": chapter.title,
        "pages": stats["pages"],
        "tables": stats["tables"],
        "images": stats["images"],
        "md_file": str(md_file),
        "img_dir": str(img_dir),
    }


def _safe(name: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", name).strip("_")


def _find_caption_before(page, y_top: float, blocks: list, look_up: float = 30.0) -> tuple:
    """在表格/图片上方查找 表N xxx 标题。"""
    for blk in blocks:
        x0, y0, x1, y1, text, _bn, _bt = blk
        if y1 > y_top + 2:
            continue
        if y1 < y_top - look_up:
            continue
        text = clean_text(text)
        m = TABLE_CAPTION_RE.match(text)
        if m:
            return m.group(1), text.strip()
    return "", ""


def chapter_to_json(pdf_path: str | Path, chapter: Chapter,
                    out_dir: str | Path) -> dict:
    """结构化提取层：位图/位段/地址映像 → JSON（tables.json）。"""
    from .table_parser import parse_chapter_tables
    return parse_chapter_tables(pdf_path, chapter, out_dir)


# 供 MCP server 使用
def convert_and_extract(pdf_path: str, chapter_no: str | None = None,
                        keyword: str | None = None, out_dir: str = "output") -> dict:
    """一键转换：定位章节 → Markdown + 图片 + 结构化 JSON。"""
    doc = pymupdf.open(pdf_path)
    if chapter_no:
        chapter = None
        for ch in build_chapters(doc):
            if ch.no == chapter_no:
                chapter = ch
                break
        if chapter is None:
            raise ValueError(f"未找到第{chapter_no}章")
    elif keyword:
        chapter = find_chapter(doc, keyword)
        if chapter is None:
            raise ValueError(f"未找到包含[{keyword}]的章节")
    else:
        raise ValueError("需指定 chapter_no 或 keyword")
    doc.close()

    md_info = convert_chapter(pdf_path, chapter, out_dir)
    json_info = chapter_to_json(pdf_path, chapter, out_dir)
    return {"markdown": md_info, "structured": json_info}
