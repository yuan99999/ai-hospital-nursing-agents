#!/usr/bin/env python3
"""校验AI评分与教师评分校准报告。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


EXPECTED_DIMENSIONS = {
    "diagnosis_coverage",
    "priority_reasoning",
    "evidence_support",
    "intervention_plan",
    "evaluation_safety",
}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set)):
        return bool(value)
    return True


def validate(calibration: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = [
        "case_id",
        "paired_count",
        "mean_absolute_error",
        "mean_bias",
        "within_5_count",
        "within_5_rate",
        "dimension_biases",
        "learner_calibrations",
        "calibration_recommendations",
        "source",
    ]
    for key in required:
        if key not in calibration:
            errors.append(f"缺少 {key}。")

    if calibration.get("source") != "deterministic_teacher_score_calibration":
        errors.append("source 必须为 deterministic_teacher_score_calibration。")

    paired_count = calibration.get("paired_count")
    learner_calibrations = calibration.get("learner_calibrations") or []
    if not isinstance(paired_count, int) or paired_count < 1:
        errors.append("paired_count 必须为大于0的整数。")
    elif paired_count != len(learner_calibrations):
        errors.append("paired_count 必须与 learner_calibrations 数量一致。")

    for key in ["mean_absolute_error", "mean_bias", "within_5_rate"]:
        if not is_number(calibration.get(key)):
            errors.append(f"{key} 必须为数字。")
    if is_number(calibration.get("within_5_rate")) and not 0 <= float(calibration["within_5_rate"]) <= 1:
        errors.append("within_5_rate 必须在0到1之间。")

    dimension_biases = calibration.get("dimension_biases") or {}
    if set(dimension_biases.keys()) != EXPECTED_DIMENSIONS:
        errors.append("dimension_biases 必须包含5个固定维度。")
    for name, item in dimension_biases.items():
        if not isinstance(item, dict):
            errors.append(f"{name} 维度偏差必须为对象。")
            continue
        for key in ["ai_average", "teacher_average", "mean_bias", "mean_absolute_error", "max_score"]:
            if not is_number(item.get(key)):
                errors.append(f"{name}.{key} 必须为数字。")
        if not non_empty(item.get("label")):
            errors.append(f"{name}.label 不能为空。")
        if is_number(item.get("max_score")):
            max_score = float(item["max_score"])
            for key in ["ai_average", "teacher_average"]:
                if is_number(item.get(key)) and not 0 <= float(item[key]) <= max_score:
                    errors.append(f"{name}.{key} 必须在0到max_score之间。")

    for index, item in enumerate(learner_calibrations, 1):
        prefix = f"第{index}个学习者"
        for key in [
            "learner_id",
            "ai_total_score",
            "teacher_total_score",
            "difference",
            "absolute_error",
            "bias_direction",
            "dimension_differences",
        ]:
            if not non_empty(item.get(key)):
                errors.append(f"{prefix}缺少 {key}。")
        for key in ["ai_total_score", "teacher_total_score", "difference", "absolute_error"]:
            if not is_number(item.get(key)):
                errors.append(f"{prefix}.{key} 必须为数字。")
        if item.get("bias_direction") not in {"aligned", "ai_higher", "teacher_higher"}:
            errors.append(f"{prefix}.bias_direction 取值不合法。")
        if is_number(item.get("difference")) and is_number(item.get("absolute_error")):
            if abs(abs(float(item["difference"])) - float(item["absolute_error"])) > 0.05:
                errors.append(f"{prefix}.absolute_error 必须等于 difference 的绝对值。")
        dimension_differences = item.get("dimension_differences") or {}
        if set(dimension_differences.keys()) != EXPECTED_DIMENSIONS:
            errors.append(f"{prefix}.dimension_differences 必须包含5个固定维度。")
        for name, diff in dimension_differences.items():
            if not isinstance(diff, dict):
                errors.append(f"{prefix}.{name} 维度差异必须为对象。")
                continue
            for key in ["ai_score", "teacher_score", "difference", "max_score"]:
                if not is_number(diff.get(key)):
                    errors.append(f"{prefix}.{name}.{key} 必须为数字。")
            if is_number(diff.get("max_score")):
                max_score = float(diff["max_score"])
                for key in ["ai_score", "teacher_score"]:
                    if is_number(diff.get(key)) and not 0 <= float(diff[key]) <= max_score:
                        errors.append(f"{prefix}.{name}.{key} 必须在0到max_score之间。")

    if not non_empty(calibration.get("calibration_recommendations")):
        errors.append("calibration_recommendations 不能为空。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验教师评分校准输出。")
    parser.add_argument("calibration", help="教师评分校准JSON。")
    args = parser.parse_args()

    errors = validate(load_json(Path(args.calibration)))
    if errors:
        print("教师评分校准报告校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("教师评分校准报告校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
