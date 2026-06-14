#!/usr/bin/env python3
"""校验AI医院护理计划输出是否包含完整护理计划要素。"""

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
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def collect_strings(value: Any) -> list[str]:
    strings: list[str] = []
    if isinstance(value, dict):
        for item in value.values():
            strings.extend(collect_strings(item))
    elif isinstance(value, list):
        for item in value:
            strings.extend(collect_strings(item))
    elif isinstance(value, str):
        strings.append(value)
    return strings


def report_is_neonatal_jaundice(report: dict[str, Any]) -> bool:
    profile = report.get("case_type_profile") or {}
    profile_text = " ".join(collect_strings(profile))
    diagnosis_text = " ".join(str(item.get("label") or item.get("diagnosis") or "") for item in report.get("final_diagnoses") or [])
    return any(keyword in f"{profile_text} {diagnosis_text}" for keyword in ["新生儿黄疸", "胆红素", "蓝光", "neonatal_jaundice"])


def validate(report: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    final_diagnoses = report.get("final_diagnoses") or []
    care_plan = report.get("nursing_care_plan") or []
    primary = report.get("primary_nursing_diagnosis") or {}
    case_complexity = report.get("case_complexity") or {}
    case_type_profile = report.get("case_type_profile") or {}
    perspectives = report.get("specialty_perspectives") or []
    specialty_agent_outputs = report.get("specialty_agent_outputs") or []
    head_nurse_arbitration = report.get("head_nurse_arbitration") or {}
    teaching_evaluation = report.get("teaching_evaluation") or {}
    iteration_log = report.get("iteration_log") or []

    if not non_empty(primary.get("label")):
        errors.append("缺少首优护理诊断 primary_nursing_diagnosis.label。")
    if not non_empty(primary.get("priority_rationale")):
        errors.append("首优护理诊断缺少优先级理由 primary_nursing_diagnosis.priority_rationale。")

    if not case_complexity:
        errors.append("缺少病例复杂度 case_complexity。")
    else:
        for key in ["score", "level", "tier", "signals", "drivers"]:
            if not non_empty(case_complexity.get(key)):
                errors.append(f"病例复杂度缺少 {key}。")
        if case_complexity.get("tier") and case_complexity.get("tier") not in {"low", "moderate", "high", "critical"}:
            errors.append("case_complexity.tier 必须为 low、moderate、high 或 critical。")
        score = case_complexity.get("score")
        if isinstance(score, (int, float)) and not 0 <= float(score) <= 1:
            errors.append("case_complexity.score 必须在0到1之间。")

    if not case_type_profile:
        errors.append("缺少病例类型识别 case_type_profile。")
    else:
        for key in [
            "dominant_case_type",
            "dominant_label",
            "detected_case_types",
            "recommended_primary_nursing_diagnosis",
            "required_specialties",
            "priority_rule",
            "source",
        ]:
            if not non_empty(case_type_profile.get(key)):
                errors.append(f"病例类型识别缺少 {key}。")
        if case_type_profile.get("source") and case_type_profile.get("source") != "deterministic_case_type_profiler":
            errors.append("case_type_profile.source 必须为 deterministic_case_type_profiler。")

    if not care_plan:
        errors.append("缺少完整护理计划 nursing_care_plan。")
    if len(care_plan) != len(final_diagnoses):
        errors.append(f"护理计划数量({len(care_plan)})与最终诊断数量({len(final_diagnoses)})不一致。")

    for index, item in enumerate(care_plan, 1):
        prefix = f"第{index}个护理计划"
        if not non_empty(item.get("diagnosis")):
            errors.append(f"{prefix}缺少护理诊断 diagnosis。")
        if not non_empty(item.get("goals")):
            errors.append(f"{prefix}缺少护理目标 goals。")
        if not non_empty(item.get("interventions")):
            errors.append(f"{prefix}缺少护理措施 interventions。")
        if not non_empty(item.get("evaluation")):
            errors.append(f"{prefix}缺少护理评价 evaluation。")
        if not non_empty(item.get("evidence")):
            errors.append(f"{prefix}缺少病例证据 evidence。")

    if len(perspectives) < 3:
        errors.append("专科护士视角 specialty_perspectives 至少需要3个。")
    for index, item in enumerate(perspectives, 1):
        prefix = f"第{index}个专科视角"
        for key in ["specialty", "focus", "assessment_angle", "recommendations"]:
            if not non_empty(item.get(key)):
                errors.append(f"{prefix}缺少 {key}。")

    if len(specialty_agent_outputs) < 3:
        errors.append("多专科Agent输出 specialty_agent_outputs 至少需要3个。")
    for index, item in enumerate(specialty_agent_outputs, 1):
        prefix = f"第{index}个专科Agent输出"
        for key in [
            "agent_id",
            "specialty",
            "role_goal",
            "focus",
            "diagnoses",
            "care_plan_comments",
            "safety_alerts",
            "priority_recommendation",
            "confidence",
            "source",
        ]:
            if not non_empty(item.get(key)):
                errors.append(f"{prefix}缺少 {key}。")
        if item.get("source") and item.get("source") != "deterministic_simulated_agent":
            errors.append(f"{prefix} source 必须为 deterministic_simulated_agent。")

    if not head_nurse_arbitration:
        errors.append("缺少护士长仲裁 head_nurse_arbitration。")
    else:
        for key in [
            "trigger_reason",
            "review_summary",
            "primary_diagnosis_decision",
            "accepted_specialty_recommendations",
            "rejected_or_deferred_recommendations",
            "revision_actions",
            "required_human_review",
            "safety_notes",
        ]:
            if not non_empty(head_nurse_arbitration.get(key)):
                errors.append(f"护士长仲裁缺少 {key}。")
        intensity = head_nurse_arbitration.get("arbitration_intensity") or {}
        if not intensity:
            errors.append("护士长仲裁缺少 arbitration_intensity。")
        else:
            for key in ["tier", "label", "score", "drivers", "required_actions", "review_frequency", "source"]:
                if not non_empty(intensity.get(key)):
                    errors.append(f"护士长仲裁强度缺少 {key}。")
            if intensity.get("tier") and intensity.get("tier") not in {"routine", "standard", "enhanced"}:
                errors.append("arbitration_intensity.tier 必须为 routine、standard 或 enhanced。")
            if intensity.get("source") and intensity.get("source") != "deterministic_arbitration_intensity_rule":
                errors.append("arbitration_intensity.source 必须为 deterministic_arbitration_intensity_rule。")

    if not teaching_evaluation:
        errors.append("缺少教学评分 teaching_evaluation。")
    else:
        for key in ["total_score", "grade", "dimensions", "teaching_focus", "improvement_suggestions", "source"]:
            if not non_empty(teaching_evaluation.get(key)):
                errors.append(f"教学评分缺少 {key}。")
        total_score = teaching_evaluation.get("total_score")
        if isinstance(total_score, (int, float)) and not 0 <= float(total_score) <= 100:
            errors.append("teaching_evaluation.total_score 必须在0到100之间。")
        if teaching_evaluation.get("source") and teaching_evaluation.get("source") != "deterministic_teaching_evaluation_rule":
            errors.append("teaching_evaluation.source 必须为 deterministic_teaching_evaluation_rule。")
        dimensions = teaching_evaluation.get("dimensions") or []
        if len(dimensions) < 5:
            errors.append("教学评分至少需要5个维度。")
        for index, item in enumerate(dimensions, 1):
            if not isinstance(item, dict):
                errors.append(f"第{index}个教学评分维度格式错误。")
                continue
            for key in ["dimension", "label", "score", "max_score", "rationale"]:
                if not non_empty(item.get(key)):
                    errors.append(f"第{index}个教学评分维度缺少 {key}。")

    applied_changes = []
    for item in iteration_log:
        if not isinstance(item, dict):
            continue
        if "revision_actions" not in item:
            errors.append(f"第{item.get('iteration', '?')}轮迭代缺少 revision_actions。")
        if "applied_changes" not in item:
            errors.append(f"第{item.get('iteration', '?')}轮迭代缺少 applied_changes。")
        if "remaining_risks" not in item:
            errors.append(f"第{item.get('iteration', '?')}轮迭代缺少 remaining_risks。")
        applied_changes.extend(item.get("applied_changes") or [])
    if iteration_log and not applied_changes:
        errors.append("迭代日志中至少需要1条已应用修正 applied_changes。")

    report_text = " ".join(collect_strings(report))
    if "营养失衡：低于机体需要量" in report_text:
        errors.append("存在旧版营养诊断标签“营养失衡：低于机体需要量”，请统一为当前目录口径“营养摄入不足”或重新核对NANDA-I名称。")
    if not report_is_neonatal_jaundice(report) and "蓝光治疗" in report_text:
        errors.append("非新生儿黄疸病例中出现“蓝光治疗”模板内容，请检查营养/喂养专科输出是否串用模板。")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验护理计划JSON输出完整性。")
    parser.add_argument("report", help="护理诊断/护理计划JSON报告路径。")
    args = parser.parse_args()

    report = load_json(Path(args.report))
    errors = validate(report)
    if errors:
        print("护理计划校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("护理计划校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
