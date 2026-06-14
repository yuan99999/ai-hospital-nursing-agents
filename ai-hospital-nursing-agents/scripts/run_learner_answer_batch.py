#!/usr/bin/env python3
"""批量评分学习者护理诊断答案并生成排名汇总。"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
from typing import Any

from compare_learner_answer import compare_answers, load_json, save_json


def answer_files(answers_dir: Path) -> list[Path]:
    return sorted(path for path in answers_dir.glob("*.json") if path.is_file())


def dimension_score_map(feedback: dict[str, Any]) -> dict[str, float]:
    return {
        str(item.get("dimension")): float(item.get("score") or 0)
        for item in feedback.get("dimensions") or []
        if isinstance(item, dict)
    }


def grade_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counter = Counter(str(item.get("grade", "")) for item in items)
    return {key: counter[key] for key in ["优秀", "良好", "合格", "需强化"] if counter[key]}


def build_summary(standard_report: dict[str, Any], feedback_items: list[dict[str, Any]]) -> dict[str, Any]:
    ranked = sorted(feedback_items, key=lambda item: float(item.get("total_score") or 0), reverse=True)
    for index, item in enumerate(ranked, 1):
        item["rank"] = index

    dimension_names = [
        "diagnosis_coverage",
        "priority_reasoning",
        "evidence_support",
        "intervention_plan",
        "evaluation_safety",
    ]
    dimension_averages: dict[str, float] = {}
    for name in dimension_names:
        scores = [dimension_score_map(item).get(name, 0.0) for item in ranked]
        dimension_averages[name] = round(sum(scores) / len(scores), 2) if scores else 0.0

    missing_counter: Counter[str] = Counter()
    feedback_counter: Counter[str] = Counter()
    for item in ranked:
        missing_counter.update(str(label) for label in item.get("missing_diagnoses") or [])
        feedback_counter.update(str(text) for text in item.get("actionable_feedback") or [])

    scores = [float(item.get("total_score") or 0) for item in ranked]
    return {
        "case_id": standard_report.get("case_id"),
        "learner_count": len(ranked),
        "average_score": round(sum(scores) / len(scores), 2) if scores else 0.0,
        "max_score": round(max(scores), 2) if scores else 0.0,
        "min_score": round(min(scores), 2) if scores else 0.0,
        "grade_counts": grade_counts(ranked),
        "dimension_averages": dimension_averages,
        "common_missing_diagnoses": [
            {"diagnosis": label, "count": count}
            for label, count in missing_counter.most_common()
        ],
        "common_feedback": [
            {"feedback": text, "count": count}
            for text, count in feedback_counter.most_common(10)
        ],
        "rankings": ranked,
        "source": "deterministic_learner_answer_batch",
    }


def write_csv(path: Path, summary: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "rank",
        "learner_id",
        "total_score",
        "grade",
        "primary_match",
        "matched_count",
        "missing_diagnoses",
        "extra_diagnoses",
        "diagnosis_coverage",
        "priority_reasoning",
        "evidence_support",
        "intervention_plan",
        "evaluation_safety",
        "feedback_summary",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for item in summary.get("rankings") or []:
            scores = dimension_score_map(item)
            writer.writerow(
                {
                    "rank": item.get("rank"),
                    "learner_id": item.get("learner_id"),
                    "total_score": item.get("total_score"),
                    "grade": item.get("grade"),
                    "primary_match": item.get("primary_match"),
                    "matched_count": len(item.get("matched_diagnoses") or []),
                    "missing_diagnoses": "；".join(str(label) for label in item.get("missing_diagnoses") or []),
                    "extra_diagnoses": "；".join(str(label) for label in item.get("extra_diagnoses") or []),
                    "diagnosis_coverage": scores.get("diagnosis_coverage", 0),
                    "priority_reasoning": scores.get("priority_reasoning", 0),
                    "evidence_support": scores.get("evidence_support", 0),
                    "intervention_plan": scores.get("intervention_plan", 0),
                    "evaluation_safety": scores.get("evaluation_safety", 0),
                    "feedback_summary": item.get("feedback_summary"),
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="批量评分学习者护理诊断答案。")
    parser.add_argument("--standard-report", required=True, help="标准护理计划JSON报告。")
    parser.add_argument("--answers-dir", required=True, help="包含学习者答案JSON的目录。")
    parser.add_argument("--json-out", required=True, help="输出批量汇总JSON。")
    parser.add_argument("--csv-out", required=True, help="输出CSV排名表，可用Excel打开。")
    parser.add_argument("--feedback-dir", help="可选：保存每个学习者的单人反馈JSON。")
    args = parser.parse_args()

    standard_report = load_json(Path(args.standard_report))
    files = answer_files(Path(args.answers_dir))
    if not files:
        raise SystemExit(f"未找到学习者答案JSON：{args.answers_dir}")

    feedback_items = []
    feedback_dir = Path(args.feedback_dir) if args.feedback_dir else None
    if feedback_dir:
        feedback_dir.mkdir(parents=True, exist_ok=True)
    for path in files:
        learner_answer = load_json(path)
        feedback = compare_answers(standard_report, learner_answer)
        feedback["input_path"] = str(path)
        feedback_items.append(feedback)
        if feedback_dir:
            save_json(feedback_dir / f"{feedback.get('learner_id', path.stem)}_feedback.json", feedback)

    summary = build_summary(standard_report, feedback_items)
    save_json(Path(args.json_out), summary)
    write_csv(Path(args.csv_out), summary)
    print(f"已生成批量学习者评分汇总：{args.json_out}")
    print(f"已生成CSV排名表：{args.csv_out}")
    print(f"人数：{summary['learner_count']}；平均分：{summary['average_score']}；最高分：{summary['max_score']}；最低分：{summary['min_score']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
