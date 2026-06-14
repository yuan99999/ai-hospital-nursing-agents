#!/usr/bin/env python3
"""整理 AI医院 jsonl 输出文件的基本信息。"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"第 {line_number} 行不是有效 JSON：{exc}") from exc
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="整理 AI医院 jsonl 历史输出。")
    parser.add_argument("jsonl_path", help="对话或评估 jsonl 文件路径。")
    parser.add_argument("--sample", type=int, default=2, help="显示多少条样例。")
    args = parser.parse_args()

    path = Path(args.jsonl_path)
    rows = load_jsonl(path)
    print(f"文件：{path}")
    print(f"行数：{len(rows)}")

    key_counter: Counter[str] = Counter()
    for row in rows:
        key_counter.update(row.keys())
    print("顶层字段：")
    for key, count in key_counter.most_common():
        print(f"- {key}: {count}")

    for index, row in enumerate(rows[: args.sample], 1):
        print(f"\n样例 {index}：")
        print(json.dumps(row, ensure_ascii=False, indent=2)[:4000])

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
