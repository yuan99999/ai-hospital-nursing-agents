#!/usr/bin/env python3
"""批量运行AI医院护理病例套件并生成质量汇总。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ai_hospital_patent_pipeline import load_json, run_iterative_pipeline, save_json
from generate_word_report import build_document, write_docx
from validate_care_plan_output import validate as validate_care_plan


def case_id_from_input(path: Path, case_input: dict[str, Any]) -> str:
    case = case_input.get("case") or {}
    if case.get("case_id"):
        return str(case.get("case_id"))
    return path.stem.replace("_input", "")


def input_files(cases_dir: Path) -> list[Path]:
    return sorted(path for path in cases_dir.glob("*_input.json") if path.is_file())


def detected_case_type_ids(report: dict[str, Any]) -> list[str]:
    case_type_profile = report.get("case_type_profile") or {}
    detected: list[str] = []
    seen: set[str] = set()
    for item in case_type_profile.get("detected_case_types") or []:
        if not isinstance(item, dict):
            continue
        type_id = str(item.get("type_id") or "").strip()
        if type_id and type_id not in seen:
            detected.append(type_id)
            seen.add(type_id)
    return detected


def evaluate_expectations(case_input: dict[str, Any], report: dict[str, Any]) -> tuple[bool, list[str]]:
    checks = case_input.get("expected_suite_checks") or {}
    errors: list[str] = []
    primary = (report.get("primary_nursing_diagnosis") or {}).get("label", "")
    expected_primary = checks.get("primary_nursing_diagnosis")
    if expected_primary and primary != expected_primary:
        errors.append(f"首优护理诊断应为“{expected_primary}”，实际为“{primary}”。")

    specialties = {str(item.get("specialty")) for item in report.get("specialty_agent_outputs") or [] if isinstance(item, dict)}
    for specialty in checks.get("required_specialties") or []:
        if specialty not in specialties:
            errors.append(f"缺少预期专科Agent：{specialty}。")

    min_final = checks.get("min_final_diagnosis_count")
    if min_final is not None and len(report.get("final_diagnoses") or []) < int(min_final):
        errors.append(f"最终诊断数量少于预期：{min_final}。")

    case_type_profile = report.get("case_type_profile") or {}
    dominant_case_type = str(case_type_profile.get("dominant_case_type") or "")
    detected_case_types = set(detected_case_type_ids(report))

    expected_dominant = checks.get("expected_dominant_case_type")
    if expected_dominant and dominant_case_type != expected_dominant:
        errors.append(f"主导病例类型应为“{expected_dominant}”，实际为“{dominant_case_type}”。")

    for case_type in checks.get("expected_case_types") or []:
        if case_type not in detected_case_types:
            errors.append(f"缺少预期病例类型识别：{case_type}。")

    for case_type in checks.get("forbidden_case_types") or []:
        if case_type in detected_case_types:
            errors.append(f"不应命中的病例类型被识别：{case_type}。")

    expected_complexity_tier = checks.get("expected_complexity_tier")
    actual_complexity_tier = (report.get("case_complexity") or {}).get("tier", "")
    if expected_complexity_tier and actual_complexity_tier != expected_complexity_tier:
        errors.append(f"病例复杂度分层应为“{expected_complexity_tier}”，实际为“{actual_complexity_tier}”。")

    expected_intensity = checks.get("expected_arbitration_intensity")
    actual_intensity = ((report.get("head_nurse_arbitration") or {}).get("arbitration_intensity") or {}).get("tier", "")
    if expected_intensity and actual_intensity != expected_intensity:
        errors.append(f"护士长仲裁强度应为“{expected_intensity}”，实际为“{actual_intensity}”。")

    expected_min_teaching_score = checks.get("expected_min_teaching_score")
    actual_teaching_score = (report.get("teaching_evaluation") or {}).get("total_score")
    if expected_min_teaching_score is not None:
        if not isinstance(actual_teaching_score, (int, float)) or float(actual_teaching_score) < float(expected_min_teaching_score):
            errors.append(f"教学评分应不低于“{expected_min_teaching_score}”，实际为“{actual_teaching_score}”。")

    return not errors, errors


def collect_case_metrics(
    input_path: Path,
    case_input: dict[str, Any],
    json_out: Path,
    docx_out: Path | None,
    report: dict[str, Any],
    validation_errors: list[str],
) -> dict[str, Any]:
    iteration_log = report.get("iteration_log") or []
    applied_change_count = len(report.get("applied_changes") or [])
    applied_change_count += sum(len(item.get("applied_changes") or []) for item in iteration_log if isinstance(item, dict))
    expectations_met, expectation_errors = evaluate_expectations(case_input, report)
    validation_passed = not validation_errors
    case_passed = validation_passed and expectations_met
    detected_case_types = detected_case_type_ids(report)
    complexity = report.get("case_complexity") or {}
    intensity = ((report.get("head_nurse_arbitration") or {}).get("arbitration_intensity") or {})
    teaching = report.get("teaching_evaluation") or {}
    return {
        "case_id": report.get("case_id") or input_path.stem.replace("_input", ""),
        "input_path": str(input_path),
        "json_out": str(json_out),
        "docx_out": str(docx_out) if docx_out else "",
        "case_passed": case_passed,
        "validation_passed": validation_passed,
        "validation_errors": validation_errors,
        "primary_nursing_diagnosis": (report.get("primary_nursing_diagnosis") or {}).get("label", ""),
        "complexity_tier": complexity.get("tier", ""),
        "complexity_score": complexity.get("score", ""),
        "arbitration_intensity": intensity.get("tier", ""),
        "arbitration_intensity_label": intensity.get("label", ""),
        "teaching_score": teaching.get("total_score", ""),
        "teaching_grade": teaching.get("grade", ""),
        "dominant_case_type": (report.get("case_type_profile") or {}).get("dominant_case_type", ""),
        "detected_case_types": detected_case_types,
        "detected_case_type_count": len(detected_case_types),
        "selected_strategy": report.get("selected_strategy", ""),
        "final_diagnosis_count": len(report.get("final_diagnoses") or []),
        "care_plan_count": len(report.get("nursing_care_plan") or []),
        "specialty_agent_count": len(report.get("specialty_agent_outputs") or []),
        "head_nurse_arbitration": bool(report.get("head_nurse_arbitration")),
        "applied_change_count": applied_change_count,
        "iteration_count": len(iteration_log),
        "expectations_met": expectations_met,
        "expectation_errors": expectation_errors,
    }


def aggregate(cases: list[dict[str, Any]]) -> dict[str, Any]:
    if not cases:
        return {
            "min_specialty_agent_count": 0,
            "all_cases_have_arbitration": False,
            "all_cases_have_applied_changes": False,
        }
    return {
        "min_specialty_agent_count": min(int(item.get("specialty_agent_count") or 0) for item in cases),
        "max_specialty_agent_count": max(int(item.get("specialty_agent_count") or 0) for item in cases),
        "all_cases_have_arbitration": all(bool(item.get("head_nurse_arbitration")) for item in cases),
        "all_cases_have_applied_changes": all(int(item.get("applied_change_count") or 0) >= 1 for item in cases),
        "all_expectations_met": all(bool(item.get("expectations_met")) for item in cases),
        "primary_diagnoses": sorted({str(item.get("primary_nursing_diagnosis")) for item in cases if item.get("primary_nursing_diagnosis")}),
        "complexity_tiers": sorted({str(item.get("complexity_tier")) for item in cases if item.get("complexity_tier")}),
        "arbitration_intensities": sorted({str(item.get("arbitration_intensity")) for item in cases if item.get("arbitration_intensity")}),
        "teaching_grades": sorted({str(item.get("teaching_grade")) for item in cases if item.get("teaching_grade")}),
        "min_teaching_score": min(float(item.get("teaching_score") or 0) for item in cases),
        "dominant_case_types": sorted({str(item.get("dominant_case_type")) for item in cases if item.get("dominant_case_type")}),
        "case_type_coverage": [
            {
                "case_id": item.get("case_id", ""),
                "dominant_case_type": item.get("dominant_case_type", ""),
                "detected_case_types": item.get("detected_case_types") or [],
            }
            for item in cases
        ],
        "strategies": sorted({str(item.get("selected_strategy")) for item in cases if item.get("selected_strategy")}),
    }


def run_suite(
    cases_dir: Path,
    out_dir: Path,
    nanda_json: str | None,
    max_iterations: int,
    with_docx: bool,
    show_progress: bool,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    case_results = []
    for input_path in input_files(cases_dir):
        case_input = load_json(input_path)
        case_id = case_id_from_input(input_path, case_input)
        json_out = out_dir / f"{case_id}_report.json"
        docx_out = out_dir / f"{case_id}_report.docx" if with_docx else None

        if show_progress:
            print(f"[病例] {case_id}")
        try:
            report = run_iterative_pipeline(case_input, nanda_json, max_iterations)
            save_json(json_out, report)
            if docx_out:
                write_docx(docx_out, build_document(case_input, report))
            validation_errors = validate_care_plan(report)
            metrics = collect_case_metrics(input_path, case_input, json_out, docx_out, report, validation_errors)
        except Exception as exc:  # noqa: BLE001 - suite runner should continue across cases.
            metrics = {
                "case_id": case_id,
                "input_path": str(input_path),
                "json_out": str(json_out),
                "docx_out": str(docx_out) if docx_out else "",
                "case_passed": False,
                "validation_passed": False,
                "validation_errors": [f"运行失败：{exc}"],
                "primary_nursing_diagnosis": "",
                "complexity_tier": "",
                "complexity_score": "",
                "arbitration_intensity": "",
                "arbitration_intensity_label": "",
                "teaching_score": "",
                "teaching_grade": "",
                "dominant_case_type": "",
                "detected_case_types": [],
                "detected_case_type_count": 0,
                "selected_strategy": "",
                "final_diagnosis_count": 0,
                "care_plan_count": 0,
                "specialty_agent_count": 0,
                "head_nurse_arbitration": False,
                "applied_change_count": 0,
                "iteration_count": 0,
                "expectations_met": False,
                "expectation_errors": [f"运行失败，无法评价预期：{exc}"],
            }
        case_results.append(metrics)
        if show_progress:
            status = "通过" if metrics.get("case_passed") else "未通过"
            print(f"  - {status}：首优={metrics.get('primary_nursing_diagnosis')}；专科Agent={metrics.get('specialty_agent_count')}")

    passed = sum(1 for item in case_results if item.get("case_passed"))
    failed = len(case_results) - passed
    return {
        "suite_name": "ai_hospital_nursing_case_suite",
        "case_count": len(case_results),
        "passed_count": passed,
        "failed_count": failed,
        "cases": case_results,
        "aggregate": aggregate(case_results),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="批量运行AI医院护理病例套件。")
    parser.add_argument("--cases-dir", required=True, help="包含 *_input.json 的病例目录。")
    parser.add_argument("--out-dir", required=True, help="输出报告目录。")
    parser.add_argument("--summary-out", help="套件汇总JSON路径；默认写入out-dir/suite_summary.json。")
    parser.add_argument("--nanda-json", help="私有NANDA-I JSON目录路径。")
    parser.add_argument("--max-iterations", type=int, default=3, help="确定性质量审查迭代轮数。")
    parser.add_argument("--with-docx", action="store_true", help="同时为每个病例生成Word报告。")
    parser.add_argument("--show-progress", action="store_true", help="显示套件运行进度。")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    summary_out = Path(args.summary_out) if args.summary_out else out_dir / "suite_summary.json"
    summary = run_suite(
        Path(args.cases_dir),
        out_dir,
        args.nanda_json,
        args.max_iterations,
        args.with_docx,
        args.show_progress,
    )
    save_json(summary_out, summary)
    print(f"已生成病例套件汇总：{summary_out}")
    print(f"通过：{summary['passed_count']} / {summary['case_count']}")
    return 0 if summary["failed_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
