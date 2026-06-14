#!/usr/bin/env python3
"""检索已打包的本地私有 NANDA-I JSON 目录。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="检索本地私有 NANDA-I JSON 目录。")
    parser.add_argument("query", help="检索关键词。")
    parser.add_argument("--catalog", required=True, help="package_nanda_docx.py 生成的 JSON 文件。")
    parser.add_argument("--limit", type=int, default=20, help="最多显示多少条。")
    args = parser.parse_args()

    data = json.loads(Path(args.catalog).expanduser().read_text(encoding="utf-8"))
    query = args.query.lower()
    hits = []
    for entry in data.get("entries", []):
        text = " ".join(str(entry.get(key, "")) for key in ("label", "text")).lower()
        if query in text:
            hits.append(entry)
            if len(hits) >= args.limit:
                break

    if not hits:
        print("未找到匹配结果。")
        return 0

    for index, hit in enumerate(hits, 1):
        page = f" /{hit.get('page')}" if hit.get("page") else ""
        print(f"{index}. {hit.get('label')}{page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
