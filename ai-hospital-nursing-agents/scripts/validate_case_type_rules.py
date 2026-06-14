#!/usr/bin/env python3
"""校验AI医院护理病例类型识别规则表。"""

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


def validate_rule(rule: dict[str, Any], index: int) -> list[str]:
    errors: list[str] = []
    prefix = f"第{index}条规则"
    required = [
        "type_id",
        "label",
        "dominance_rank",
        "recommended_primary_nursing_diagnosis",
        "required_specialties",
        "priority_rule",
        "confidence",
    ]
    for key in required:
        if not non_empty(rule.get(key)):
            errors.append(f"{prefix}缺少 {key}。")
    if not rule.get("fallback") and not non_empty(rule.get("keywords")) and not non_empty(rule.get("vital_thresholds")):
        errors.append(f"{prefix}非兜底规则至少需要 keywords 或 vital_thresholds。")
    try:
        int(rule.get("dominance_rank"))
    except (TypeError, ValueError):
        errors.append(f"{prefix} dominance_rank 必须为整数。")
    confidence = rule.get("confidence")
    if not isinstance(confidence, (int, float)) or not 0 <= float(confidence) <= 1:
        errors.append(f"{prefix} confidence 必须为0到1之间的数字。")
    for threshold_index, threshold in enumerate(rule.get("vital_thresholds") or [], 1):
        if not isinstance(threshold, dict):
            errors.append(f"{prefix}第{threshold_index}个 vital_thresholds 不是对象。")
            continue
        for key in ["key", "operator", "value"]:
            if key not in threshold:
                errors.append(f"{prefix}第{threshold_index}个 vital_thresholds 缺少 {key}。")
        if threshold.get("operator") not in {"<", "<=", ">", ">=", "=="}:
            errors.append(f"{prefix}第{threshold_index}个 vital_thresholds operator 不支持。")
    return errors


def validate(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    rules = data.get("rules") or []
    if not isinstance(rules, list) or not rules:
        return ["规则表缺少 rules 列表。"]

    seen: set[str] = set()
    fallback_count = 0
    for index, rule in enumerate(rules, 1):
        if not isinstance(rule, dict):
            errors.append(f"第{index}条规则不是对象。")
            continue
        type_id = str(rule.get("type_id", ""))
        if type_id in seen:
            errors.append(f"重复 type_id：{type_id}。")
        if type_id:
            seen.add(type_id)
        if rule.get("fallback"):
            fallback_count += 1
        errors.extend(validate_rule(rule, index))

    if fallback_count != 1:
        errors.append(f"规则表必须且只能有1条 fallback 规则，当前为{fallback_count}条。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验AI医院护理病例类型识别规则表。")
    parser.add_argument("rules_json", help="case_type_rules.json 路径。")
    args = parser.parse_args()

    path = Path(args.rules_json)
    errors = validate(load_json(path))
    if errors:
        print("病例类型规则表校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("病例类型规则表校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
