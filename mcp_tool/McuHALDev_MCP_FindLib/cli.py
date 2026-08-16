# -*- coding: utf-8 -*-
"""
本地测试 CLI。

用法:
  python cli.py --pdf <手册.pdf> --chapter 8 --out output
  python cli.py --pdf <手册.pdf> --keyword GPIO --out output
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).parent))
from converter.pdf_converter import (  # noqa: E402
    build_chapters, convert_chapter, chapter_to_json,
)


def list_chapters(pdf_path: str) -> None:
    doc = pymupdf.open(pdf_path)
    print(f"{'章':<6}{'起始页':<8}标题")
    for ch in build_chapters(doc):
        print(f"{ch.no:<6}{ch.start_page + 1:<8}{ch.title}")
    doc.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="参考手册章节转换器")
    ap.add_argument("--pdf", required=True, help="参考手册 PDF 路径")
    ap.add_argument("--chapter", help="章节号，如 8")
    ap.add_argument("--keyword", help="按关键字定位章节")
    ap.add_argument("--out", default="output", help="输出目录")
    ap.add_argument("--list", action="store_true", help="列出所有章节")
    args = ap.parse_args()

    if args.list:
        list_chapters(args.pdf)
        return

    doc = pymupdf.open(args.pdf)
    chapters = build_chapters(doc)
    target = None
    if args.chapter:
        target = next((c for c in chapters if c.no == args.chapter), None)
        if target is None:
            print(f"错误: 未找到第{args.chapter}章")
            doc.close()
            sys.exit(1)
    elif args.keyword:
        kw = args.keyword
        target = next((c for c in chapters if kw.lower() in (c.no + " " + c.title).lower()), None)
        if target is None:
            print(f"错误: 未找到包含[{kw}]的章节")
            doc.close()
            sys.exit(1)
    else:
        print("需指定 --chapter 或 --keyword")
        doc.close()
        sys.exit(1)

    doc.close()
    print(f"转换章节 {target.no} [{target.title}] 页 {target.start_page+1}-{target.end_page+1}")
    info = convert_chapter(args.pdf, target, args.out)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    jinfo = chapter_to_json(args.pdf, target, args.out)
    print(json.dumps({"structured_summary": {
        "registers": len(jinfo.get("registers", [])),
        "register_maps": len(jinfo.get("register_maps", [])),
        "references": jinfo.get("references", {}),
    }}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
