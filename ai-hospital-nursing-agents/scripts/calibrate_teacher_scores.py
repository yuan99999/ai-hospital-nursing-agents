#!/usr/bin/env python3
"""比较AI批量评分与教师评分，生成评分校准报告。"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from generate_word_report import bullet, p, safe, table, write_docx


DIMENSIONS = [
    ("diagnosis_coverage", "诊断覆盖", 25),
    ("priority_reasoning", "首优与排序", 20),
    ("evidence_support", "证据支持", 20),
    ("intervention_plan", "目标与措施", 20),
    ("evaluation_safety", "评价与安全", 15),
]


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def read_teacher_scores(path: Path) -> dict[str, dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit(f"教师评分表为空：{path}")

    required = {"learner_id", "total_score", *(name for name, _, _ in DIMENSIONS)}
    missing = required - set(rows[0].keys())
    if missing:
        raise SystemExit(f"教师评分表缺少字段：{', '.join(sorted(missing))}")

    teacher_by_id: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows, 2):
        learner_id = str(row.get("learner_id") or "").strip()
        if not learner_id:
            raise SystemExit(f"教师评分表第{index}行缺少 learner_id。")
        if learner_id in teacher_by_id:
            raise SystemExit(f"教师评分表 learner_id 重复：{learner_id}")
        teacher_by_id[learner_id] = row
    return teacher_by_id


def parse_score(value: Any, field: str, learner_id: str, max_allowed: float = 100) -> float:
    text = str(value if value is not None else "").strip()
    if not text:
        raise SystemExit(f"{learner_id} 缺少教师评分字段 {field}。")
    try:
        score = float(text)
    except ValueError as exc:
        raise SystemExit(f"{learner_id} 的 {field} 不是数字：{text}") from exc
    if score < 0 or score > max_allowed:
        raise SystemExit(f"{learner_id} 的 {field} 超出0到{max_allowed:g}范围：{score}")
    return score


def dimension_score_map(feedback: dict[str, Any]) -> dict[str, float]:
    return {
        str(item.get("dimension")): float(item.get("score") or 0)
        for item in feedback.get("dimensions") or []
        if isinstance(item, dict)
    }


def grade(score: float) -> str:
    if score >= 90:
        return "优秀"
    if score >= 80:
        return "良好"
    if score >= 70:
        return "合格"
    return "需强化"


def bias_direction(difference: float) -> str:
    if abs(difference) <= 2:
        return "aligned"
    return "ai_higher" if difference > 0 else "teacher_higher"


def round_score(value: float) -> float:
    return round(value, 2)


def mean(values: list[float]) -> float:
    return round_score(sum(values) / len(values)) if values else 0.0


def build_dimension_biases(calibrations: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    biases: dict[str, dict[str, Any]] = {}
    for name, label, max_score in DIMENSIONS:
        ai_scores = [float(item["dimension_differences"][name]["ai_score"]) for item in calibrations]
        teacher_scores = [float(item["dimension_differences"][name]["teacher_score"]) for item in calibrations]
        differences = [float(item["dimension_differences"][name]["difference"]) for item in calibrations]
        biases[name] = {
            "label": label,
            "max_score": max_score,
            "ai_average": mean(ai_scores),
            "teacher_average": mean(teacher_scores),
            "mean_bias": mean(differences),
            "mean_absolute_error": mean([abs(value) for value in differences]),
        }
    return biases


def build_recommendations(
    paired_count: int,
    mean_bias_value: float,
    within_5_rate: float,
    dimension_biases: dict[str, dict[str, Any]],
    calibrations: list[dict[str, Any]],
) -> list[str]:
    recommendations: list[str] = []
    if paired_count < 5:
        recommendations.append("当前配对样本少于5人，建议作为小样本试校准，后续纳入更多教师评分后再调整正式评分权重。")

    if mean_bias_value > 5:
        recommendations.append("AI总分整体高于教师评分，建议收紧证据支持、复评闭环和安全复核维度的给分阈值。")
    elif mean_bias_value < -5:
        recommendations.append("AI总分整体低于教师评分，建议检查是否对简洁但正确的护理目标和措施扣分过重。")
    else:
        recommendations.append("AI总分与教师评分总体接近，可优先校准偏差较大的单项维度。")

    if within_5_rate < 0.7:
        recommendations.append("5分以内一致率低于70%，建议先由教师复核评分细则，再调整自动评分规则。")

    for name, item in dimension_biases.items():
        diff = float(item.get("mean_bias") or 0)
        if abs(diff) > 2:
            direction = "偏高" if diff > 0 else "偏低"
            recommendations.append(f"{item.get('label')}维度AI评分平均{direction}{abs(diff):.2f}分，建议优先人工抽查该维度扣分点。")

    large_errors = [item["learner_id"] for item in calibrations if float(item.get("absolute_error") or 0) > 10]
    if large_errors:
        recommendations.append(f"以下学习者AI与教师总分差异超过10分，建议重点复核：{'、'.join(large_errors)}。")
    return recommendations


def build_calibration(batch_summary: dict[str, Any], teacher_scores: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rankings = [item for item in batch_summary.get("rankings") or [] if isinstance(item, dict)]
    ai_by_id = {str(item.get("learner_id")): item for item in rankings if item.get("learner_id")}
    calibrations: list[dict[str, Any]] = []

    for item in rankings:
        learner_id = str(item.get("learner_id") or "").strip()
        if learner_id not in teacher_scores:
            continue
        teacher_row = teacher_scores[learner_id]
        ai_total = round_score(float(item.get("total_score") or 0))
        teacher_total = round_score(parse_score(teacher_row.get("total_score"), "total_score", learner_id))
        difference = round_score(ai_total - teacher_total)
        ai_dimensions = dimension_score_map(item)
        dimension_differences: dict[str, dict[str, Any]] = {}
        for name, label, max_score in DIMENSIONS:
            ai_score = round_score(float(ai_dimensions.get(name, 0)))
            teacher_score = round_score(parse_score(teacher_row.get(name), name, learner_id, max_score))
            dimension_differences[name] = {
                "label": label,
                "max_score": max_score,
                "ai_score": ai_score,
                "teacher_score": teacher_score,
                "difference": round_score(ai_score - teacher_score),
            }
        calibrations.append(
            {
                "learner_id": learner_id,
                "rank": item.get("rank"),
                "ai_total_score": ai_total,
                "teacher_total_score": teacher_total,
                "difference": difference,
                "absolute_error": round_score(abs(difference)),
                "bias_direction": bias_direction(difference),
                "ai_grade": item.get("grade") or grade(ai_total),
                "teacher_grade": grade(teacher_total),
                "dimension_differences": dimension_differences,
                "teacher_comment": teacher_row.get("teacher_comment", ""),
            }
        )

    if not calibrations:
        raise SystemExit("未找到可配对的 learner_id，请检查批量评分汇总和教师评分表。")

    total_differences = [float(item["difference"]) for item in calibrations]
    absolute_errors = [float(item["absolute_error"]) for item in calibrations]
    within_5_count = sum(1 for value in absolute_errors if value <= 5)
    within_10_count = sum(1 for value in absolute_errors if value <= 10)
    dimension_biases = build_dimension_biases(calibrations)
    paired_count = len(calibrations)
    mean_bias_value = mean(total_differences)
    within_5_rate = round_score(within_5_count / paired_count)

    return {
        "case_id": batch_summary.get("case_id"),
        "paired_count": paired_count,
        "unpaired_ai_learners": sorted(set(ai_by_id) - set(teacher_scores)),
        "unpaired_teacher_learners": sorted(set(teacher_scores) - set(ai_by_id)),
        "mean_absolute_error": mean(absolute_errors),
        "mean_bias": mean_bias_value,
        "within_5_count": within_5_count,
        "within_5_rate": within_5_rate,
        "within_10_count": within_10_count,
        "within_10_rate": round_score(within_10_count / paired_count),
        "dimension_biases": dimension_biases,
        "learner_calibrations": calibrations,
        "calibration_recommendations": build_recommendations(
            paired_count,
            mean_bias_value,
            within_5_rate,
            dimension_biases,
            calibrations,
        ),
        "source": "deterministic_teacher_score_calibration",
    }


def write_csv(path: Path, calibration: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "learner_id",
        "rank",
        "ai_total_score",
        "teacher_total_score",
        "difference",
        "absolute_error",
        "bias_direction",
        "ai_grade",
        "teacher_grade",
        "teacher_comment",
    ]
    for name, _, _ in DIMENSIONS:
        fieldnames.extend([f"{name}_ai", f"{name}_teacher", f"{name}_diff"])

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for item in calibration.get("learner_calibrations") or []:
            row = {key: item.get(key, "") for key in fieldnames}
            for name, _, _ in DIMENSIONS:
                diff = item.get("dimension_differences", {}).get(name, {})
                row[f"{name}_ai"] = diff.get("ai_score")
                row[f"{name}_teacher"] = diff.get("teacher_score")
                row[f"{name}_diff"] = diff.get("difference")
            writer.writerow(row)


def format_rate(value: Any) -> str:
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return ""


def build_word_report(calibration: dict[str, Any]) -> str:
    direction_map = {
        "aligned": "基本一致",
        "ai_higher": "AI偏高",
        "teacher_higher": "教师评分更高",
    }
    body = [
        p("AI医院护理诊断学习者评分校准报告", "Title"),
        p("本报告由 AI医院护理多Agent skill 根据学习者批量评分与教师人工评分生成，仅用于教学、科研和平台测试，不作为学习者最终成绩认定依据。"),
        p("一、校准概况", "Heading1"),
        table(
            ["项目", "内容"],
            [
                ["病例编号", calibration.get("case_id")],
                ["配对人数", calibration.get("paired_count")],
                ["平均绝对误差", calibration.get("mean_absolute_error")],
                ["AI-教师平均偏差", calibration.get("mean_bias")],
                ["5分以内一致率", format_rate(calibration.get("within_5_rate"))],
                ["10分以内一致率", format_rate(calibration.get("within_10_rate"))],
                ["未匹配AI学习者", safe(calibration.get("unpaired_ai_learners"))],
                ["未匹配教师评分", safe(calibration.get("unpaired_teacher_learners"))],
            ],
        ),
        p("二、维度偏差", "Heading1"),
        table(
            ["维度", "AI均分", "教师均分", "平均偏差", "平均绝对误差"],
            [
                [
                    item.get("label"),
                    item.get("ai_average"),
                    item.get("teacher_average"),
                    item.get("mean_bias"),
                    item.get("mean_absolute_error"),
                ]
                for item in (calibration.get("dimension_biases") or {}).values()
            ],
        ),
        p("三、逐学习者差异", "Heading1"),
        table(
            ["学习者", "排名", "AI总分", "教师总分", "差值", "方向"],
            [
                [
                    item.get("learner_id"),
                    item.get("rank"),
                    item.get("ai_total_score"),
                    item.get("teacher_total_score"),
                    item.get("difference"),
                    direction_map.get(str(item.get("bias_direction")), item.get("bias_direction")),
                ]
                for item in calibration.get("learner_calibrations", [])
            ],
        ),
        p("教师评语摘要", "Heading1"),
    ]
    for item in calibration.get("learner_calibrations", []):
        comment = item.get("teacher_comment") or "未填写教师评语。"
        body.append(bullet(f"{item.get('learner_id')}：{comment}"))
    body.extend([
        p("四、校准建议", "Heading1"),
    ])
    for item in calibration.get("calibration_recommendations") or []:
        body.append(bullet(item))
    body.extend(
        [
            p("五、使用边界", "Heading1"),
            bullet("本报告用于比较自动评分规则与教师人工评分的一致性，不替代教师最终评价。"),
            bullet("小样本校准只能提示方向，正式调权应累计多批病例和多名教师评分。"),
            bullet("若单名学习者差异较大，应回看原始答案、标准护理计划和教师评语后再判断原因。"),
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>',
        ]
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(body)
        + "</w:body></w:document>"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="校准AI学习者评分与教师人工评分。")
    parser.add_argument("--batch-summary", required=True, help="run_learner_answer_batch.py 生成的批量评分JSON。")
    parser.add_argument("--teacher-scores", required=True, help="教师评分CSV，需包含 learner_id、total_score 和五个维度分。")
    parser.add_argument("--json-out", required=True, help="输出评分校准JSON。")
    parser.add_argument("--csv-out", required=True, help="输出逐学习者校准CSV。")
    parser.add_argument("--docx-out", help="可选：输出教师评分校准Word报告。")
    args = parser.parse_args()

    batch_summary = load_json(Path(args.batch_summary))
    teacher_scores = read_teacher_scores(Path(args.teacher_scores))
    calibration = build_calibration(batch_summary, teacher_scores)
    save_json(Path(args.json_out), calibration)
    write_csv(Path(args.csv_out), calibration)
    if args.docx_out:
        write_docx(Path(args.docx_out), build_word_report(calibration))
    print(f"已生成教师评分校准报告：{args.json_out}")
    print(f"已生成教师评分校准CSV：{args.csv_out}")
    if args.docx_out:
        print(f"已生成教师评分校准Word报告：{args.docx_out}")
    print(
        f"配对人数：{calibration['paired_count']}；平均绝对误差：{calibration['mean_absolute_error']}；"
        f"AI-教师平均偏差：{calibration['mean_bias']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
