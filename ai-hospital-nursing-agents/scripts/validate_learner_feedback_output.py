#!/usr/bin/env python3
"""校验学习者护理诊断作答反馈JSON。"""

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


def validate(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in [
        "case_id",
        "learner_id",
        "total_score",
        "grade",
        "primary_match",
        "standard_primary_diagnosis",
        "learner_primary_diagnosis",
        "matched_diagnoses",
        "missing_diagnoses",
        "dimensions",
        "actionable_feedback",
        "feedback_summary",
        "source",
    ]:
        if key not in data:
            errors.append(f"缺少 {key}。")
    score = data.get("total_score")
    if not isinstance(score, (int, float)) or not 0 <= float(score) <= 100:
        errors.append("total_score 必须为0到100之间的数字。")
    if data.get("grade") not in {"优秀", "良好", "合格", "需强化"}:
        errors.append("grade 取值不合法。")
    if data.get("source") != "deterministic_learner_answer_comparison":
        errors.append("source 必须为 deterministic_learner_answer_comparison。")
    dimensions = data.get("dimensions") or []
    if len(dimensions) < 5:
        errors.append("dimensions 至少需要5个评分维度。")
    for index, item in enumerate(dimensions, 1):
        if not isinstance(item, dict):
            errors.append(f"第{index}个维度格式错误。")
            continue
        for key in ["dimension", "label", "score", "max_score", "rationale", "suggestions"]:
            if not non_empty(item.get(key)):
                errors.append(f"第{index}个维度缺少 {key}。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验学习者作答反馈JSON。")
    parser.add_argument("feedback", help="学习者反馈JSON路径。")
    args = parser.parse_args()

    errors = validate(load_json(Path(args.feedback)))
    if errors:
        print("学习者反馈校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("学习者反馈校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
