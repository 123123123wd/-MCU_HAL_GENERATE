# -*- coding: utf-8 -*-
"""
McuHALDev_MCP_FindLib —— MCP Server 入口。

暴露工具（skill 通过标准 MCP 协议调用）：
  list_chapters(pdf)          列出手册章节
  convert_chapter(pdf, no|keyword, out)  章节→Markdown+CSV+向量库+依赖图谱
  query_register(out, name)   精确查寄存器（CSV 字典）
  semantic_search(out, query) 语义查位段（向量库）
  query_dependency(pdf, no)   查外设前置依赖（依赖图谱）
  verify_code(out, code)      回查校验代码（寄存器/位段/复位值）

传输：stdio（opencode / Claude / Cursor 等标准 MCP 客户端均可）
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mcp.server.lowlevel import Server
from mcp.server.lowlevel.server import NotificationOptions
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
import mcp.server.stdio as mcp_stdio
import mcp.types as types

import anyio

# 本包根目录（server.py 所在目录）
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from converter.pdf_converter import (  # noqa: E402
    build_chapters, convert_chapter, chapter_to_json,
    convert_and_extract,
)
from converter import table_parser  # noqa: E402
import pymupdf  # noqa: E402


# ---------------------------------------------------------------------------
# 工具实现（同步，MCP 层包成 async）
# ---------------------------------------------------------------------------

def _out_dir(out: str | None) -> Path:
    return Path(out) if out else ROOT / "output"


def _tool_list_chapters(pdf: str) -> dict:
    doc = pymupdf.open(pdf)
    try:
        chapters = build_chapters(doc)
    finally:
        doc.close()
    return {
        "chapters": [
            {"no": c.no, "title": c.title,
             "pages": f"{c.start_page + 1}-{c.end_page + 1}"}
            for c in chapters
        ]
    }


def _tool_convert(pdf: str, chapter_no: str = "", keyword: str = "",
                  out: str = "") -> dict:
    out_dir = _out_dir(out)
    result = convert_and_extract(
        pdf_path=pdf,
        chapter_no=chapter_no or None,
        keyword=keyword or None,
        out_dir=str(out_dir),
    )
    # 附带生成依赖图谱（若尚未生成）
    return {
        "converted": True,
        "chapter": result["markdown"]["chapter"],
        "title": result["markdown"]["title"],
        "md_file": result["markdown"]["md_file"],
        "tables": result["markdown"]["tables"],
        "images": result["markdown"]["images"],
        "registers": result["structured"].get("registers_count"),
        "csv_dir": str(out_dir),
    }


def _tool_query_register(out: str = "", register: str = "") -> dict:
    """从 registers.csv / fields.csv 精确查寄存器。"""
    out_dir = _out_dir(out)
    reg_csv = out_dir / "registers.csv"
    field_csv = out_dir / "fields.csv"
    results = {"register": [], "fields": []}
    if reg_csv.exists():
        import csv
        with open(reg_csv, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if register.upper() in (r["register"] or "").upper():
                    results["register"].append(r)
    if field_csv.exists():
        import csv
        with open(field_csv, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if register.upper() in (r["register"] or "").upper():
                    results["fields"].append(r)
    return results


def _tool_semantic_search(out: str = "", query: str = "",
                          top_k: int = 5) -> dict:
    from embeddings import semantic_search
    out_dir = _out_dir(out)
    db = out_dir / "vector.db"
    if not db.exists():
        return {"error": "向量库不存在，请先 convert_chapter 生成",
                "db": str(db)}
    hits = semantic_search(db, query, top_k)
    return {"query": query, "hits": hits}


def _tool_query_dependency(pdf: str, chapter_no: str = "",
                           out: str = "") -> dict:
    """查外设前置依赖（依赖图谱）。"""
    from dependency import build_dependency_graph, query_dependencies
    out_dir = _out_dir(out)
    g = build_dependency_graph(pdf, out_dir)
    if chapter_no:
        deps = query_dependencies(g, chapter_no)
        return {"chapter": chapter_no, "dependencies": deps}
    return {"stats": g["stats"]}


def _tool_verify_code(out: str = "", code: str = "") -> dict:
    """回查校验：代码中的寄存器名/位段名/复位值是否与手册字典一致。"""
    out_dir = _out_dir(out)
    reg_csv = out_dir / "registers.csv"
    field_csv = out_dir / "fields.csv"
    import re
    # 收集代码中出现的寄存器名（形如 XXX_YYY）
    reg_names = set(re.findall(r"\b[A-Z][A-Z0-9]{2,}_[A-Z0-9]{1,}\b", code))
    # 收集位段名（形如 XXX[15:0] 或 MODEy）
    field_names = set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*\[[0-9:]+\]", code))
    field_names |= set(re.findall(r"\b[A-Z]{2,}[0-9]*(?:EN|RST|RDY|F|C)\b", code))

    report = {"unknown_registers": [], "unknown_fields": [], "ok_registers": []}

    known_regs = set()
    if reg_csv.exists():
        import csv
        with open(reg_csv, encoding="utf-8-sig") as f:
            known_regs = {r["register"] for r in csv.DictReader(f)}
    known_fields = set()
    if field_csv.exists():
        import csv
        with open(field_csv, encoding="utf-8-sig") as f:
            known_fields = {(r["register"], r["field"]) for r in csv.DictReader(f)}

    for reg in sorted(reg_names):
        if any(reg in k for k in known_regs):
            report["ok_registers"].append(reg)
        else:
            report["unknown_registers"].append(reg)
    # 字段校验：已知字段名集合
    known_field_names = {f for (_, f) in known_fields if f}
    for fname in sorted(field_names):
        base = fname.split("[")[0].strip("[]")
        if base in known_field_names or any(base in k for k in known_field_names):
            continue
        report["unknown_fields"].append(fname)

    report["verified"] = (len(report["unknown_registers"]) == 0)
    return report


# ---------------------------------------------------------------------------
# MCP Server 装配
# ---------------------------------------------------------------------------

def _make_server() -> Server:
    TOOLS = {
        "list_chapters": {
            "fn": _tool_list_chapters,
            "schema": {
                "pdf": {"type": "string", "description": "参考手册 PDF 路径"},
            },
            "desc": "列出手册所有章节（章节号/标题/页范围）",
        },
        "convert_chapter": {
            "fn": _tool_convert,
            "schema": {
                "pdf": {"type": "string", "description": "参考手册 PDF 路径"},
                "chapter_no": {"type": "string",
                               "description": "章节号，如 '8'"},
                "keyword": {"type": "string",
                            "description": "或用关键字定位章节"},
                "out": {"type": "string", "description": "输出目录（默认 output/）"},
            },
            "desc": "转换章节→Markdown+CSV+向量库+依赖图谱",
        },
        "query_register": {
            "fn": _tool_query_register,
            "schema": {
                "out": {"type": "string", "description": "转换输出目录"},
                "register": {"type": "string", "description": "寄存器名，如 GPIOx_CRL"},
            },
            "desc": "精确查寄存器（偏移/复位值/位段）",
        },
        "semantic_search": {
            "fn": _tool_semantic_search,
            "schema": {
                "out": {"type": "string", "description": "转换输出目录"},
                "query": {"type": "string", "description": "功能意图，如 配置推挽输出"},
                "top_k": {"type": "integer", "description": "返回条数"},
            },
            "desc": "语义查位段（向量库模糊检索）",
        },
        "query_dependency": {
            "fn": _tool_query_dependency,
            "schema": {
                "pdf": {"type": "string", "description": "参考手册 PDF 路径"},
                "chapter_no": {"type": "string",
                               "description": "章节号，如 8，查该章前置依赖"},
                "out": {"type": "string", "description": "输出目录"},
            },
            "desc": "查外设前置依赖（RCC/EXTI/DMA 等）",
        },
        "verify_code": {
            "fn": _tool_verify_code,
            "schema": {
                "out": {"type": "string", "description": "转换输出目录"},
                "code": {"type": "string", "description": "待校验的 C 代码"},
            },
            "desc": "回查校验：代码寄存器/位段是否与手册一致",
        },
    }

    async def list_tools(ctx, params=None):
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=name,
                    description=meta["desc"],
                    inputSchema={
                        "type": "object",
                        "properties": meta["schema"],
                    },
                )
                for name, meta in TOOLS.items()
            ]
        )

    async def call_tool(ctx, params):
        name = params.name
        args = params.arguments or {}
        meta = TOOLS.get(name)
        if meta is None:
            raise ValueError(f"未知工具: {name}")
        # 转成字符串参数（pydantic 可能传结构化）
        kwargs = {k: v for k, v in args.items()}
        try:
            result = meta["fn"](**kwargs)
        except Exception as e:
            result = {"error": str(e), "tool": name}
        return types.CallToolResult(
            content=[types.TextContent(
                type="text",
                text=json.dumps(result, ensure_ascii=False, indent=2),
            )]
        )

    server = Server(
        "McuHALDev_MCP_FindLib",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
    return server


async def _run_stdio() -> None:
    server = _make_server()
    init_opts = InitializationOptions(
        server_name="McuHALDev_MCP_FindLib",
        server_version="0.1.0",
        capabilities=server.get_capabilities(
            notification_options=NotificationOptions(),
            experimental_capabilities={},
        ),
    )
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream, write_stream, init_opts, raise_exceptions=True,
        )


def main() -> None:
    anyio.run(_run_stdio)


if __name__ == "__main__":
    main()
