#!/usr/bin/env python3
"""校验AI医院护理病例套件运行汇总。"""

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
    cases = summary.get("cases") or []
    case_count = summary.get("case_count")
    passed_count = summary.get("passed_count")
    failed_count = summary.get("failed_count")

    if not cases:
        errors.append("套件汇总缺少病例结果 cases。")
    if case_count != len(cases):
        errors.append(f"case_count({case_count})与cases数量({len(cases)})不一致。")
    if case_count != (passed_count or 0) + (failed_count or 0):
        errors.append("case_count必须等于passed_count与failed_count之和。")
    if failed_count != 0:
        errors.append(f"存在未通过病例：{failed_count}个。")

    for index, item in enumerate(cases, 1):
        prefix = f"第{index}个病例"
        required = [
            "case_id",
            "input_path",
            "json_out",
            "case_passed",
            "validation_passed",
            "primary_nursing_diagnosis",
            "complexity_tier",
            "complexity_score",
            "arbitration_intensity",
            "arbitration_intensity_label",
            "teaching_score",
            "teaching_grade",
            "dominant_case_type",
            "detected_case_types",
            "detected_case_type_count",
            "care_plan_count",
            "specialty_agent_count",
            "head_nurse_arbitration",
            "applied_change_count",
            "iteration_count",
            "expectations_met",
            "expectation_errors",
        ]
        for key in required:
            if key not in item:
                errors.append(f"{prefix}缺少 {key}。")
        if item.get("validation_passed") is not True:
            errors.append(f"{prefix}护理计划校验未通过。")
        if item.get("case_passed") is not True:
            errors.append(f"{prefix}病例整体回归检查未通过。")
        if not non_empty(item.get("primary_nursing_diagnosis")):
            errors.append(f"{prefix}缺少首优护理诊断。")
        if not non_empty(item.get("complexity_tier")):
            errors.append(f"{prefix}缺少复杂度分层。")
        if item.get("complexity_tier") not in {"low", "moderate", "high", "critical"}:
            errors.append(f"{prefix}复杂度分层取值不合法。")
        if not non_empty(item.get("arbitration_intensity")):
            errors.append(f"{prefix}缺少护士长仲裁强度。")
        if item.get("arbitration_intensity") not in {"routine", "standard", "enhanced"}:
            errors.append(f"{prefix}护士长仲裁强度取值不合法。")
        if not non_empty(item.get("teaching_score")):
            errors.append(f"{prefix}缺少教学评分。")
        if isinstance(item.get("teaching_score"), (int, float)) and not 0 <= float(item.get("teaching_score")) <= 100:
            errors.append(f"{prefix}教学评分必须在0到100之间。")
        if not non_empty(item.get("teaching_grade")):
            errors.append(f"{prefix}缺少教学等级。")
        if not non_empty(item.get("dominant_case_type")):
            errors.append(f"{prefix}缺少主导病例类型。")
        if not non_empty(item.get("detected_case_types")):
            errors.append(f"{prefix}缺少病例类型明细 detected_case_types。")
        if isinstance(item.get("detected_case_types"), list):
            if int(item.get("detected_case_type_count") or 0) != len(item.get("detected_case_types")):
                errors.append(f"{prefix}病例类型数量与明细长度不一致。")
        if int(item.get("detected_case_type_count") or 0) < 1:
            errors.append(f"{prefix}病例类型识别数量不足。")
        if int(item.get("care_plan_count") or 0) < 1:
            errors.append(f"{prefix}护理计划数量不足。")
        if int(item.get("specialty_agent_count") or 0) < 3:
            errors.append(f"{prefix}专科Agent数量不足3个。")
        if not item.get("head_nurse_arbitration"):
            errors.append(f"{prefix}缺少护士长仲裁。")
        if int(item.get("applied_change_count") or 0) < 1:
            errors.append(f"{prefix}缺少已应用迭代修正。")
        if int(item.get("iteration_count") or 0) < 1:
            errors.append(f"{prefix}缺少迭代记录。")
        if item.get("expectations_met") is not True:
            errors.append(f"{prefix}未满足病例预期：{item.get('expectation_errors')}")

    aggregate = summary.get("aggregate") or {}
    if aggregate.get("min_specialty_agent_count", 0) < 3:
        errors.append("套件中存在专科Agent数量不足的病例。")
    if aggregate.get("all_cases_have_arbitration") is not True:
        errors.append("并非所有病例都有护士长仲裁。")
    if aggregate.get("all_cases_have_applied_changes") is not True:
        errors.append("并非所有病例都有已应用修正。")
    if aggregate.get("all_expectations_met") is not True:
        errors.append("并非所有病例都满足预期首优诊断/专科Agent检查。")
    if not non_empty(aggregate.get("dominant_case_types")):
        errors.append("套件汇总缺少主导病例类型集合。")
    if not non_empty(aggregate.get("complexity_tiers")):
        errors.append("套件汇总缺少复杂度分层集合。")
    if not non_empty(aggregate.get("arbitration_intensities")):
        errors.append("套件汇总缺少护士长仲裁强度集合。")
    if not non_empty(aggregate.get("teaching_grades")):
        errors.append("套件汇总缺少教学等级集合。")
    if not non_empty(aggregate.get("min_teaching_score")):
        errors.append("套件汇总缺少最低教学评分。")
    case_type_coverage = aggregate.get("case_type_coverage")
    if not non_empty(case_type_coverage):
        errors.append("套件汇总缺少病例类型覆盖明细 case_type_coverage。")
    elif isinstance(case_type_coverage, list) and len(case_type_coverage) != len(cases):
        errors.append("病例类型覆盖明细数量必须与病例数量一致。")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验护理病例套件运行汇总。")
    parser.add_argument("summary", help="suite_summary.json路径。")
    args = parser.parse_args()

    path = Path(args.summary)
    if not path.exists():
        print(f"病例套件校验未通过：文件不存在 {path}")
        return 1
    errors = validate(load_json(path))
    if errors:
        print("病例套件校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("病例套件校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
