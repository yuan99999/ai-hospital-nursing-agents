#!/usr/bin/env python3
"""将个人授权使用的 NANDA-I docx 目录打包为本地私有 JSON。"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET


def extract_docx_text(path: Path) -> list[str]:
    texts: list[str] = []
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if not name.startswith("word/") or not name.endswith(".xml"):
                continue
            root = ET.fromstring(zf.read(name))
            for node in root.iter():
                if node.tag.endswith("}t") and node.text:
                    value = node.text.strip()
                    if value:
                        texts.append(value)
    merged = "\n".join(texts)
    return [line.strip() for line in re.split(r"[\r\n]+", merged) if line.strip()]


def parse_entries(lines: list[str]) -> list[dict[str, str | int | None]]:
    entries = []
    seen = set()
    pattern = re.compile(r"^(?P<label>.+?)\s*/\s*(?P<page>\d+)$")
    for line in lines:
        match = pattern.match(line)
        if match:
            label = match.group("label").strip()
            page = int(match.group("page"))
        else:
            label = line.strip()
            page = None
        if not label or label in seen:
            continue
        seen.add(label)
        entries.append({"label": label, "page": page, "text": line})
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description="打包个人授权使用的 NANDA-I docx 为私有 JSON。")
    parser.add_argument("--docx", required=True, help="NANDA-I docx 文件路径。")
    parser.add_argument("--out", required=True, help="输出 JSON 路径，建议放在 assets/private/ 下。")
    args = parser.parse_args()

    docx = Path(args.docx).expanduser()
    out = Path(args.out).expanduser()
    lines = extract_docx_text(docx)
    data = {
        "notice": "个人本地使用资产；不要上传到公开仓库，除非拥有相应再发布授权。",
        "source_filename": docx.name,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "entry_count": 0,
        "entries": parse_entries(lines),
    }
    data["entry_count"] = len(data["entries"])
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    print(f"已打包 {data['entry_count']} 条到：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
