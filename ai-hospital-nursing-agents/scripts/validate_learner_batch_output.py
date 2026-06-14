#!/usr/bin/env python3
"""校验批量学习者护理诊断评分汇总。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set)):
        return bool(value)
    return True


def validate(summary: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = [
        "case_id",
        "learner_count",
        "average_score",
        "max_score",
        "min_score",
        "grade_counts",
        "dimension_averages",
        "common_missing_diagnoses",
        "common_feedback",
        "rankings",
        "source",
    ]
    for key in required:
        if key not in summary:
            errors.append(f"缺少 {key}。")
    if summary.get("source") != "deterministic_learner_answer_batch":
        errors.append("source 必须为 deterministic_learner_answer_batch。")
    rankings = summary.get("rankings") or []
    if int(summary.get("learner_count") or 0) != len(rankings):
        errors.append("learner_count 必须与 rankings 数量一致。")
    for key in ["average_score", "max_score", "min_score"]:
        score = summary.get(key)
        if not isinstance(score, (int, float)) or not 0 <= float(score) <= 100:
            errors.append(f"{key} 必须为0到100之间的数字。")
    expected_dimensions = {
        "diagnosis_coverage",
        "priority_reasoning",
        "evidence_support",
        "intervention_plan",
        "evaluation_safety",
    }
    if set((summary.get("dimension_averages") or {}).keys()) != expected_dimensions:
        errors.append("dimension_averages 必须包含5个固定维度。")
    for index, item in enumerate(rankings, 1):
        prefix = f"第{index}名"
        for key in ["rank", "learner_id", "total_score", "grade", "dimensions", "feedback_summary"]:
            if not non_empty(item.get(key)):
                errors.append(f"{prefix}缺少 {key}。")
        if item.get("rank") != index:
            errors.append(f"{prefix}排名序号不连续。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验批量学习者评分汇总。")
    parser.add_argument("summary", help="批量学习者评分汇总JSON。")
    args = parser.parse_args()

    errors = validate(load_json(Path(args.summary)))
    if errors:
        print("批量学习者评分校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("批量学习者评分校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
