# -*- coding: utf-8 -*-
"""
结构化提取层：把手册中的三类关键表格解析为 JSON。

三类核心表：
  1. 寄存器位图（位号31..0 + rw + 位段名）→ bit_layout
  2. 位段描述（位范围 → 位段名 → 枚举值/描述）→ fields
  3. 地址映像表（偏移 + 寄存器名 + 复位值）→ register_map

同时收集跨表/跨章节引用（"请参考表N"、"参见第N章"），建立引用关系网。
输出: <out>/tables.json
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pymupdf

# 位段描述识别
FIELD_DESC_RE = re.compile(
    r"^([^:：\[\]]*(?:\[[0-9,:]+\])?)\s*[：:]\s*(.*)$"
)
BIT_RANGE_RE = re.compile(r"位\s*([\d:,\s]+)")
REF_TABLE_RE = re.compile(r"表\s*(\d+)")
REF_CHAPTER_RE = re.compile(r"第\s*(\d+)\s*章")
REGISTER_MAP_RE = re.compile(r"^([A-Za-z0-9_]+)\s*$")
OFFSET_RE = re.compile(r"(?:偏移|地址偏移)[地址]?[:：]\s*(0x[0-9A-Fa-f]+)")
RESET_RE = re.compile(r"复位值[:：]\s*(0x[0-9A-Fa-f ]+)")

# 位图布局列数判断
BIT_HEADER_RE = re.compile(r"^\s*(?:3[01]|30|2[0-9]|1[0-9]|0)\s*$")


def _cells_text(row: list) -> list[str]:
    return ["" if c is None else c.replace("\n", " ").strip() for c in row]


def _looks_like_bitmap(rows: list) -> bool:
    """判断是否为寄存器位图（含 31..0 位号行 + rw 行）。"""
    flat = " ".join(" ".join(_cells_text(r)) for r in rows)
    return "rw" in flat and re.search(r"\b(31)\b", flat)


def _looks_like_field_desc(rows: list) -> bool:
    """判断是否为位段描述表（含 位xx:yy 前缀）。"""
    flat = " ".join(" ".join(_cells_text(r)) for r in rows)
    return "位" in flat and bool(BIT_RANGE_RE.search(flat))


def _looks_like_register_map(rows: list) -> bool:
    """判断是否为地址映像表。"""
    if not rows:
        return False
    first = _cells_text(rows[0])
    joined = " ".join(first)
    if "偏移" in joined and ("寄存器" in joined or "映象" in joined):
        return True
    # 形如 第一列偏移 第二列寄存器名
    return any("偏移" in c for c in first)


def _parse_bitmap(rows: list) -> dict:
    """解析寄存器位图 → {位号: {name, rw}}。"""
    result = {}
    cells = [["" if c is None else str(c).replace("\n", " ").strip() for c in r]
             for r in rows]
    # 找位号行和位段名行
    bit_row_idx = None
    name_row_idx = None
    for i, r in enumerate(cells):
        joined = " ".join(r)
        if re.search(r"\b3[01]\b", joined) and re.search(r"\b16\b", joined):
            bit_row_idx = i
        if re.search(r"\[1:0\]|\[15:0\]|\[2:0\]", joined):
            name_row_idx = i
    if bit_row_idx is None or name_row_idx is None:
        return {}
    # 简化：返回行列的原文，供上层理解
    return {"bit_row": cells[bit_row_idx] if bit_row_idx is not None else [],
            "name_row": cells[name_row_idx] if name_row_idx is not None else []}


def _parse_field_desc(rows: list) -> list[dict]:
    """解析位段描述表 → [{bits, name, rw, description, enum}]. """
    fields = []
    for row in rows:
        cells = _cells_text(row)
        if not cells:
            continue
        # 布局A: [位N:M, 位名：描述...] 或 [位N:M, 描述]
        bits = []
        desc_cell = ""
        bits_found = False
        for c in cells:
            if BIT_RANGE_RE.search(c) and not bits_found:
                bits = _parse_bit_ranges(c)
                bits_found = True
            elif c and not c.startswith("位"):
                desc_cell = c
                break
        if not bits_found:
            continue
        name = ""
        desc = desc_cell
        m = FIELD_DESC_RE.match(desc)
        if m and m.group(1) and not m.group(1).startswith(("在", "软", "保", "始终", "这", "当", "读", "写")):
            name = m.group(1)
            desc = m.group(2)
        enum = _extract_enum(desc)
        fields.append({
            "bits": bits,
            "name": name,
            "description": desc,
            "enum": enum,
        })
    return fields


def _parse_bit_ranges(bits_cell: str) -> list[str]:
    """把 '位31:30 27:26' / '9:8, 5:4' 拆成 ['31:30','27:26','9:8','5:4']。"""
    m = BIT_RANGE_RE.search(bits_cell)
    if not m:
        return []
    raw = m.group(1)
    # 先按逗号/空白/分号切分，再验证每段为 n:n 或 n
    parts = re.split(r"[,;，；\s]+", raw)
    out = []
    for p in parts:
        p = p.strip()
        if re.fullmatch(r"\d+:\d+", p) or re.fullmatch(r"\d+", p):
            out.append(p)
    return out


def _extract_enum(desc: str) -> list[dict]:
    """从描述中提取 枚举值→含义 对。"""
    enum = []
    # 匹配形如 00：xxx / 01：xxx ...（值限 00/01/10/11，遇引导语"在xxx模式"截断）
    pat = re.compile(
        r"(?:^|\s)\s*([01]{2})\s*[：:]\s*"
        r"([^\n]+?)(?=\s+(?:[01]{2})\s*[：:]|$)"
    )
    for m in pat.finditer(desc):
        val, meaning = m.group(1).strip(), m.group(2).strip()
        # 过滤被吞入的引导语（如"在输入模式..."）
        split_pt = re.search(r"\s+在.*模式\(MODE", meaning)
        if split_pt:
            meaning = meaning[:split_pt.start()]
        if val not in ("00", "01", "10", "11"):
            continue
        enum.append({"value": val, "meaning": meaning})
    return enum


def _parse_register_map(rows: list) -> list[dict]:
    """解析地址映像表 → [{offset, register, reset}]. """
    regs = []
    offset_re = re.compile(r"^(0x[0-9A-Fa-f]+|[0-9A-Fa-f]+h)$")
    name_re = re.compile(r"^[A-Za-z][A-Za-z0-9 _x]+$")
    seen_offsets = set()
    for row in rows:
        cells = _cells_text(row)
        if not cells:
            continue
        offset = ""
        name = ""
        reset = ""
        for c in cells:
            c = c.strip().replace("_", "").strip()
            if not c:
                continue
            if offset_re.match(c) and not offset:
                offset = c
            elif not name and name_re.match(c) \
                    and c.lower() not in ("偏移", "寄存器", "复位值", "保留") \
                    and c != "31":
                name = c
            elif "复位值" in c and not reset:
                reset = c.replace("复位值", "").strip()
        if not name:
            continue
        if offset in seen_offsets:
            continue
        seen_offsets.add(offset)
        regs.append({"offset": offset, "register": name.replace(" ", "_"),
                     "reset": reset})
    return regs


def _parse_text_fields(page, y_start: float) -> list[dict]:
    """解析文本型位段描述（非表格）。

    匹配几种行模式（AFIO/EXTI/RCC 等章节常见）：
      a. "位31:8 保留。" 或 "位N:M 保留，始终读为0。"
      b. "位名：描述 位N[:M]"
      c. "位N[:M] 位名：描述"（RCC 常见）
    """
    fields = []
    reserved_re = re.compile(r"^位\s*([\d:,]+)\s*(保留[^\n]*)")
    lead_bits_re = re.compile(r"^位\s*(\d+(?::\d+)?)\s+(.+)")
    field_re = re.compile(
        r"^([A-Za-z0-9_\s\[\]:]+?)\s*[：:]\s*"
        r"(.+?)\s*位\s*(\d+(?::\d+)?)\s*$"
    )
    field_re2 = re.compile(
        r"^([A-Za-z0-9_\s\[\]:]+?)\s*[：:]\s*"
        r"(.+?)\s*位\s*(\d+(?::\d+)?)"
    )

    for blk in page.get_text("blocks"):
        x0, y0, x1, y1, text, _bn, _bt = blk
        if y0 < y_start - 5:
            continue
        t = text.strip()
        if not t:
            continue
        for ln in t.split("\n"):
            ln = ln.strip()
            if not ln:
                continue
            m = reserved_re.match(ln)
            if m:
                bits = _parse_bit_ranges(m.group(1))
                fields.append({"bits": bits, "name": "",
                               "description": m.group(2).strip(),
                               "enum": _extract_enum(ln)})
                continue
            m = lead_bits_re.match(ln)
            if m:
                bits = [m.group(1)]
                rest = m.group(2)
                # rest 形如 "位名：描述" 或 "位名：描述 枚举"
                fm = FIELD_DESC_RE.match(rest)
                if fm:
                    name = fm.group(1)
                    desc = fm.group(2)
                else:
                    name = ""
                    desc = rest
                fields.append({"bits": bits, "name": name,
                               "description": desc,
                               "enum": _extract_enum(rest)})
                continue
            m = field_re.match(ln) or field_re2.match(ln)
            if m:
                name = m.group(1).strip()
                desc = m.group(2).strip()
                bits = [m.group(3)]
                fields.append({"bits": bits, "name": name,
                               "description": desc,
                               "enum": _extract_enum(desc)})
    return fields


def _fill_offsets_from_map(registers: list, register_maps: list) -> None:
    """用地址映像表回填寄存器偏移（xxxh → 0x00）。"""
    for reg in registers:
        rname = reg["register"]
        for m in register_maps:
            if m["register"] == rname and m["offset"]:
                off = m["offset"]
                if off.lower().endswith("h"):
                    off = "0x" + off[:-1].zfill(2)
                reg["offset"] = off
                if m["reset"]:
                    reg["reset"] = m["reset"]
                break


def _collect_refs(texts: list[str]) -> dict:
    """收集跨表/跨章节引用。"""
    refs = {"tables": set(), "chapters": set()}
    for t in texts:
        for m in REF_TABLE_RE.finditer(t):
            refs["tables"].add(int(m.group(1)))
        for m in REF_CHAPTER_RE.finditer(t):
            refs["chapters"].add(int(m.group(1)))
    return {"tables": sorted(refs["tables"]), "chapters": sorted(refs["chapters"])}


def parse_chapter_tables(pdf_path, chapter, out_dir) -> dict:
    """解析章节内所有页面 → 结构化 JSON。"""
    out_dir = Path(out_dir)
    doc = pymupdf.open(str(pdf_path))

    registers = []          # 位段级寄存器描述（含寄存器名归属）
    register_maps = []      # 地址映像表
    all_texts = []
    bitmap_layouts = []
    reg_head_re = re.compile(
        r"^(\d+\.\d+\.\d+)\s+(.+)寄存器\s*[（(]([A-Za-z0-9_x]+)[)）]"
    )
    # 页内已识别的寄存器标题（y0 顺序）
    page_reg_heads = []     # list of dict(y0, section, name, title)
    # 跨页状态：当前"最近的寄存器标题"（页面之间延续）
    last_reg_head = None    # dict(section, name, title)

    def _get_reg(head):
        reg = next((r for r in registers if r["register"] == head["name"]), None)
        if reg is None:
            reg = {"register": head["name"], "section": head["section"],
                   "title": head["title"], "offset": "", "reset": "",
                   "fields": []}
            registers.append(reg)
        return reg

    for pno in range(chapter.start_page, chapter.end_page + 1):
        page = doc[pno]
        page_text = page.get_text()
        all_texts.append(page_text)

        blocks = page.get_text("blocks")
        page_reg_heads = []
        # 扫描文本块：识别寄存器标题、偏移、复位值
        for blk in sorted(blocks, key=lambda b: (b[1], b[0])):
            x0, y0, x1, y1, text, _bn, _bt = blk
            t = " ".join(text.split())
            m = reg_head_re.match(t)
            if m:
                page_reg_heads.append({
                    "y0": y0, "section": m.group(1),
                    "name": m.group(3), "title": m.group(2),
                })

        try:
            found = page.find_tables()
        except Exception:
            continue
        for t in found.tables:
            rows = t.extract()
            if not rows:
                continue
            t_top = t.bbox[1]
            if _looks_like_bitmap(rows):
                bitmap_layouts.append({"page": pno + 1, "layout": _parse_bitmap(rows)})
            elif _looks_like_field_desc(rows):
                fields = _parse_field_desc(rows)
                if not fields:
                    continue
                # 归属：本页标题优先，其次继承上一页最近标题
                target = None
                for h in page_reg_heads:
                    if h["y0"] < t_top:
                        target = h
                    else:
                        break
                if target is None:
                    target = last_reg_head
                if target is None:
                    registers.append({"register": "", "fields": fields})
                else:
                    reg = _get_reg(target)
                    reg["fields"].extend(fields)
            elif _looks_like_register_map(rows):
                register_maps.extend(_parse_register_map(rows))

        # 更新跨页最近标题
        if page_reg_heads:
            last_reg_head = page_reg_heads[-1]

        # 页级补充偏移/复位值（从文本块）
        for h in page_reg_heads:
            reg = _get_reg(h)
            for blk in blocks:
                x0, y0, x1, y1, text, _bn, _bt = blk
                t = " ".join(text.split())
                if y0 < h["y0"]:
                    continue
                om = OFFSET_RE.search(t)
                if om and not reg["offset"]:
                    reg["offset"] = om.group(1)
                rm = RESET_RE.search(t)
                if rm and not reg["reset"]:
                    reg["reset"] = rm.group(1).strip()

            # 文本型位段描述（AFIO 等章节无表格，位段在正文文本块）
            if not reg["fields"]:
                reg["fields"] = _parse_text_fields(page, h["y0"])

    doc.close()

    # 去重 & 清理空字段
    registers = [r for r in registers if r["register"]]
    for r in registers:
        seen = set()
        uniq = []
        for f in r["fields"]:
            key = (f["name"], tuple(f["bits"]))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(f)
        r["fields"] = uniq

    refs = _collect_refs(all_texts)

    # 用寄存器地址映像表回填 registers 的偏移（权威来源）
    _fill_offsets_from_map(registers, register_maps)

    result = {
        "chapter": chapter.no,
        "title": chapter.title,
        "registers": registers,
        "register_maps": register_maps,
        "bitmap_layouts": bitmap_layouts,
        "references": refs,
        "source_pdf": str(pdf_path),
    }
    json_path = out_dir / "tables.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    _export_csv(registers, register_maps, out_dir)
    return result


def _export_csv(registers: list, register_maps: list, out_dir: Path) -> None:
    """导出字典式 CSV：
      registers.csv  — 寄存器名/偏移/复位值/章节（精确查询用）
      fields.csv     — 寄存器名/位段名/位范围/枚举（写代码查位段用）
    """
    # ---- registers.csv ----
    reg_path = out_dir / "registers.csv"
    with open(reg_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["register", "offset", "reset", "section", "title"])
        for r in registers:
            w.writerow([r["register"], r["offset"], r["reset"],
                        r["section"], r["title"]])

    # ---- fields.csv（一个位段一行；枚举序列化为 'val=含义;val=含义'）----
    field_path = out_dir / "fields.csv"
    with open(field_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["register", "field", "bits", "enum", "description", "role"])
        for r in registers:
            reg = r["register"]
            for fd in r["fields"]:
                bits = " ".join(fd["bits"])
                enum_str = ";".join(
                    f"{e['value']}={e['meaning']}" for e in fd["enum"]
                )
                desc = fd["description"].replace("\n", " ")
                role = _infer_field_role(reg, fd, desc)
                w.writerow([reg, fd["name"], bits, enum_str, desc, role])
    return


def _infer_field_role(reg: str, fd: dict, desc: str) -> str:
    """判定位段角色：config(可写配置) / flag(只读状态/标志) / data(数据寄存器)。

    判定优先级（避免误判）：
      1. data 寄存器特征：寄存器名含 _DR/_DATA/_IDR/_ODR，或描述明确"数据"
      2. flag 特征：描述含强标志词（就绪/中断标志/只读/挂起/清除标志/ready flag）
      3. 其余为 config（可写配置位）
    """
    field_name = fd.get("name", "")
    # 1) data：寄存器名含数据寄存器标记
    if re.search(r"_(DR|DATA|IDR|ODR)$", reg, re.IGNORECASE) \
            or "数据寄存器" in reg:
        return "data"
    # 2) flag：强标志词
    flag_kw = ["就绪标志", "中断标志", "中断标志清除", "只读",
               "始终读为", "挂起", "清除标志", "ready flag",
               "read only", "中断标志位", "标志位"]
    desc_low = desc.lower()
    if any(k in desc_low for k in flag_kw):
        return "flag"
    # 3) 否则 config
    return "config"
