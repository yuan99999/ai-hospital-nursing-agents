#!/usr/bin/env python3
"""检索本地 NANDA-I docx 标准目录，不复制完整目录内容。"""

from __future__ import annotations

import argparse
import os
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

DEFAULT_DOCX = os.environ.get("AI_HOSPITAL_NANDA_DOCX")


def iter_docx_text(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"Cannot find docx: {path}")

    texts: list[str] = []
    with zipfile.ZipFile(path) as zf:
        names = [
            name
            for name in zf.namelist()
            if name.startswith("word/") and name.endswith(".xml")
        ]
        for name in names:
            root = ET.fromstring(zf.read(name))
            for node in root.iter():
                if node.tag.endswith("}t") and node.text:
                    text = node.text.strip()
                    if text:
                        texts.append(text)

    merged = "\n".join(texts)
    paragraphs = [p.strip() for p in re.split(r"[\r\n]+", merged) if p.strip()]
    return paragraphs


def search(paragraphs: list[str], query: str, limit: int) -> list[str]:
    query_lower = query.lower()
    hits = []
    for paragraph in paragraphs:
        if query_lower in paragraph.lower():
            hits.append(paragraph)
            if len(hits) >= limit:
                break
    return hits


def main() -> int:
    parser = argparse.ArgumentParser(description="检索 NANDA-I docx 标准目录。")
    parser.add_argument("query", help="检索关键词，可用中文或英文。")
    parser.add_argument(
        "--docx",
        default=DEFAULT_DOCX,
        help="docx 标准目录路径；也可用 AI_HOSPITAL_NANDA_DOCX 环境变量指定。",
    )
    parser.add_argument("--limit", type=int, default=20, help="最多显示多少条结果。")
    args = parser.parse_args()

    if not args.docx:
        print("错误：请通过 --docx 或 AI_HOSPITAL_NANDA_DOCX 指定已授权的 NANDA-I docx 文件。", file=sys.stderr)
        return 2

    try:
        paragraphs = iter_docx_text(Path(args.docx).expanduser())
        hits = search(paragraphs, args.query, args.limit)
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    if not hits:
        print("未找到匹配结果。")
        return 0

    for index, hit in enumerate(hits, 1):
        print(f"{index}. {hit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
