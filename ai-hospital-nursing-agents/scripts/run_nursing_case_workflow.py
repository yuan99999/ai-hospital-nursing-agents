#!/usr/bin/env python3
"""一键运行病例护理诊断工作流：JSON报告 + Word报告 + 迭代日志。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ai_hospital_patent_pipeline import load_json, run_iterative_pipeline, save_json
from generate_word_report import build_document, write_docx


def default_iteration_log_path(json_out: Path) -> Path:
    return json_out.with_name(f"{json_out.stem}_iteration_log.json")


def print_progress(result: dict) -> None:
    for event in result.get("progress_events", []):
        print(f"[{event['step']}/{event['total']}] {event['stage']} - {event['message']}")
    for item in result.get("iteration_log", []):
        print(f"[迭代{item['iteration']}] {item['stage']}：{item['summary']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="运行AI医院护理多Agent病例工作流。")
    parser.add_argument("--input", required=True, help="包含case和agent_outputs的病例JSON。")
    parser.add_argument("--json-out", required=True, help="输出结构化JSON报告。")
    parser.add_argument("--docx-out", required=True, help="输出Word docx报告。")
    parser.add_argument("--iteration-log-out", help="输出迭代日志JSON；默认与json-out同目录。")
    parser.add_argument("--nanda-json", help="私有NANDA-I JSON目录路径。")
    parser.add_argument("--max-iterations", type=int, default=3, help="确定性质量审查迭代轮数。")
    parser.add_argument("--show-progress", action="store_true", help="显示阶段性进度提示。")
    args = parser.parse_args()

    input_path = Path(args.input)
    json_out = Path(args.json_out)
    docx_out = Path(args.docx_out)
    iteration_out = Path(args.iteration_log_out) if args.iteration_log_out else default_iteration_log_path(json_out)

    case_input = load_json(input_path)
    result = run_iterative_pipeline(case_input, args.nanda_json, args.max_iterations)
    save_json(json_out, result)
    save_json(iteration_out, result.get("iteration_log", []))
    write_docx(docx_out, build_document(case_input, result))

    if args.show_progress:
        print_progress(result)
    print(f"已生成JSON报告：{json_out}")
    print(f"已生成Word报告：{docx_out}")
    print(f"已生成迭代日志：{iteration_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
