#!/usr/bin/env python3
"""将学习者护理诊断答案与标准护理计划报告进行确定性对比评分。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from generate_word_report import bullet, p, safe, table, write_docx


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def normalize_label(value: Any) -> str:
    text = str(value or "").strip().lower()
    return re.sub(r"[\s：:，,。、“”\"'（）()\[\]【】/\\-]", "", text)


def answer_label(answer: dict[str, Any]) -> str:
    return str(answer.get("diagnosis") or answer.get("label") or "").strip()


def standard_items(report: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    for plan in report.get("nursing_care_plan") or []:
        label = str(plan.get("diagnosis") or "").strip()
        if not label:
            continue
        items.append(
            {
                "label": label,
                "rank": plan.get("rank"),
                "evidence": as_list(plan.get("evidence")),
                "factors": as_list(plan.get("related_or_risk_factors")),
                "goals": as_list(plan.get("goals")),
                "interventions": as_list(plan.get("interventions")),
                "evaluation": as_list(plan.get("evaluation")),
            }
        )
    return items


def learner_answers(learner: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in as_list(learner.get("answers")) if isinstance(item, dict) and answer_label(item)]


def joined(items: Any) -> str:
    return " ".join(str(item) for item in as_list(items))


def text_overlap_count(learner_items: list[Any], standard_items_: list[Any]) -> int:
    learner_text = joined(learner_items)
    count = 0
    for item in standard_items_:
        standard_text = joined(item if not isinstance(item, dict) else item.values())
        if not standard_text:
            continue
        if standard_text in learner_text or any(part and part in standard_text for part in re.split(r"[；;，,\s]+", learner_text)):
            count += 1
    return count


def grade(score: float) -> str:
    if score >= 90:
        return "优秀"
    if score >= 80:
        return "良好"
    if score >= 70:
        return "合格"
    return "需强化"


def dimension(name: str, label: str, score: float, max_score: int, rationale: str, suggestions: list[str]) -> dict[str, Any]:
    bounded = round(max(0, min(max_score, score)), 1)
    return {
        "dimension": name,
        "label": label,
        "score": bounded,
        "max_score": max_score,
        "rationale": rationale,
        "suggestions": suggestions,
    }


def compare_answers(standard_report: dict[str, Any], learner_answer: dict[str, Any]) -> dict[str, Any]:
    standards = standard_items(standard_report)
    answers = learner_answers(learner_answer)
    standard_by_norm = {normalize_label(item["label"]): item for item in standards}
    answer_by_norm = {normalize_label(answer_label(item)): item for item in answers}

    matched_norms = sorted(set(standard_by_norm) & set(answer_by_norm))
    matched_labels = [standard_by_norm[label]["label"] for label in matched_norms]
    missing_labels = [item["label"] for key, item in standard_by_norm.items() if key not in answer_by_norm]
    extra_labels = [answer_label(item) for key, item in answer_by_norm.items() if key not in standard_by_norm]

    primary_label = str((standard_report.get("primary_nursing_diagnosis") or {}).get("label") or "")
    primary_norm = normalize_label(primary_label)
    ranked_answers = sorted(answers, key=lambda item: int(item.get("priority_rank") or 999))
    learner_primary = answer_label(ranked_answers[0]) if ranked_answers else ""
    primary_match = normalize_label(learner_primary) == primary_norm

    coverage_score = (len(matched_norms) / max(1, len(standards))) * 20
    coverage_score += 5 if primary_match else 0

    primary_answer = answer_by_norm.get(primary_norm, {})
    primary_evidence_count = len(as_list(primary_answer.get("evidence")))
    priority_score = 0
    priority_score += 10 if primary_match else 4 if primary_norm in answer_by_norm else 0
    priority_score += min(primary_evidence_count, 3) / 3 * 5
    priority_score += 3 if as_list(primary_answer.get("related_or_risk_factors")) else 0
    priority_score += 2 if primary_answer.get("priority_rationale") else 0

    evidence_score = 0.0
    evidence_rationale_parts = []
    for norm in matched_norms:
        standard = standard_by_norm[norm]
        answer = answer_by_norm[norm]
        evidence_count = len(as_list(answer.get("evidence")))
        overlap = text_overlap_count(as_list(answer.get("evidence")), as_list(standard.get("evidence")))
        evidence_score += min(evidence_count, 3) / 3 * 2
        evidence_score += min(overlap, 2) / 2 * 2
        evidence_score += 1 if as_list(answer.get("related_or_risk_factors")) else 0
        evidence_rationale_parts.append(f"{standard['label']}：证据{evidence_count}条，匹配线索{overlap}条")
    evidence_score = min(20, evidence_score)

    intervention_score = 0.0
    for norm in matched_norms:
        answer = answer_by_norm[norm]
        intervention_score += 2 if as_list(answer.get("goals")) else 0
        intervention_score += min(len(as_list(answer.get("interventions"))), 3) / 3 * 5
        intervention_score += 1 if any("观察" in str(item) or "监测" in str(item) for item in as_list(answer.get("interventions"))) else 0
    intervention_score = min(20, intervention_score)

    evaluation_score = 0.0
    for norm in matched_norms:
        answer = answer_by_norm[norm]
        evaluation_items = as_list(answer.get("evaluation"))
        evaluation_score += 3 if evaluation_items else 0
        evaluation_text = joined(evaluation_items + as_list(answer.get("interventions")))
        evaluation_score += 2 if any(keyword in evaluation_text for keyword in ["复评", "观察", "记录", "报告", "未达标"]) else 0
    if learner_answer.get("do_not_use_for_clinical_decision") or learner_answer.get("answer_source"):
        evaluation_score += 2
    evaluation_score = min(15, evaluation_score)

    dimensions = [
        dimension(
            "diagnosis_coverage",
            "诊断覆盖",
            coverage_score,
            25,
            f"命中{len(matched_labels)}/{len(standards)}个标准护理诊断；首优诊断{'正确' if primary_match else '不一致'}。",
            ["补充遗漏的标准护理诊断。"] if missing_labels else ["诊断覆盖较完整。"],
        ),
        dimension(
            "priority_reasoning",
            "首优与排序",
            priority_score,
            20,
            f"标准首优为“{primary_label}”，学习者首优为“{learner_primary or '未填写'}”。",
            ["将最直接关联氧合、循环或急危重风险的诊断排在首位，并写出排序依据。"] if not primary_match else ["首优排序较准确，可继续强化排序依据。"],
        ),
        dimension(
            "evidence_support",
            "证据支持",
            evidence_score,
            20,
            "；".join(evidence_rationale_parts) or "未匹配到标准诊断证据。",
            ["为每个护理诊断补充病例原始证据和相关/危险因素。"],
        ),
        dimension(
            "intervention_plan",
            "目标与措施",
            intervention_score,
            20,
            "根据命中诊断的目标、干预数量和监测性措施评分。",
            ["补充可测量护理目标、具体干预措施和观察指标。"],
        ),
        dimension(
            "evaluation_safety",
            "评价与安全",
            evaluation_score,
            15,
            "根据评价记录、复评表达和安全/用途边界评分。",
            ["补充复评时间、达标标准、未达标处理和人工复核触发点。"],
        ),
    ]
    total_score = round(sum(item["score"] for item in dimensions), 1)
    suggestions: list[str] = []
    for item in dimensions:
        if float(item["score"]) < float(item["max_score"]) * 0.85:
            suggestions.extend(str(text) for text in as_list(item.get("suggestions")))

    return {
        "case_id": standard_report.get("case_id") or learner_answer.get("case_id"),
        "learner_id": learner_answer.get("learner_id", "unknown_learner"),
        "total_score": total_score,
        "grade": grade(total_score),
        "primary_match": primary_match,
        "standard_primary_diagnosis": primary_label,
        "learner_primary_diagnosis": learner_primary,
        "matched_diagnoses": matched_labels,
        "missing_diagnoses": missing_labels,
        "extra_diagnoses": extra_labels,
        "dimensions": dimensions,
        "actionable_feedback": suggestions or ["整体表现较完整，可继续提升证据表述和复评标准的精确性。"],
        "feedback_summary": f"学习者得分{total_score}分（{grade(total_score)}），命中{len(matched_labels)}/{len(standards)}个标准护理诊断。",
        "source": "deterministic_learner_answer_comparison",
    }


def build_feedback_document(standard_report: dict[str, Any], learner_answer: dict[str, Any], comparison: dict[str, Any]) -> str:
    body = [
        p("护理诊断学习者作答对比反馈", "Title"),
        p("本反馈由 AI医院护理多Agent skill 根据模拟病例和标准护理计划生成，仅用于教学、科研和平台测试。"),
        p("一、总体反馈", "Heading1"),
        table(["项目", "内容"], [
            ["病例编号", comparison.get("case_id")],
            ["学习者", comparison.get("learner_id")],
            ["总分", f"{comparison.get('total_score')} / 100"],
            ["等级", comparison.get("grade")],
            ["首优是否一致", "是" if comparison.get("primary_match") else "否"],
            ["反馈摘要", comparison.get("feedback_summary")],
        ]),
        p("二、诊断命中情况", "Heading1"),
        table(["项目", "内容"], [
            ["标准首优诊断", comparison.get("standard_primary_diagnosis")],
            ["学习者首优诊断", comparison.get("learner_primary_diagnosis")],
            ["命中诊断", safe(comparison.get("matched_diagnoses"))],
            ["遗漏诊断", safe(comparison.get("missing_diagnoses"))],
            ["额外诊断", safe(comparison.get("extra_diagnoses"))],
        ]),
        p("三、维度评分", "Heading1"),
        table(
            ["维度", "得分", "依据", "建议"],
            [
                [item.get("label"), f"{item.get('score')}/{item.get('max_score')}", item.get("rationale"), safe(item.get("suggestions"))]
                for item in comparison.get("dimensions", [])
            ],
        ),
        p("四、可执行改进建议", "Heading1"),
    ]
    for item in comparison.get("actionable_feedback", []):
        body.append(bullet(item))
    body.append(p("五、学习者原始答案摘要", "Heading1"))
    rows = []
    for answer in learner_answers(learner_answer):
        rows.append([
            answer.get("priority_rank", ""),
            answer_label(answer),
            safe(answer.get("evidence")),
            safe(answer.get("interventions")),
            safe(answer.get("evaluation")),
        ])
    body.append(table(["排序", "诊断", "证据", "措施", "评价"], rows))
    body.append(
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(body)
        + "</w:body></w:document>"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="对比学习者护理诊断答案与标准护理计划报告。")
    parser.add_argument("--standard-report", required=True, help="标准护理计划JSON报告。")
    parser.add_argument("--learner-answer", required=True, help="学习者答案JSON。")
    parser.add_argument("--json-out", required=True, help="输出对比反馈JSON。")
    parser.add_argument("--docx-out", help="可选输出Word反馈报告。")
    args = parser.parse_args()

    standard_report = load_json(Path(args.standard_report))
    learner_answer = load_json(Path(args.learner_answer))
    comparison = compare_answers(standard_report, learner_answer)
    save_json(Path(args.json_out), comparison)
    if args.docx_out:
        write_docx(Path(args.docx_out), build_feedback_document(standard_report, learner_answer, comparison))
    print(f"已生成学习者反馈：{args.json_out}")
    if args.docx_out:
        print(f"已生成Word反馈：{args.docx_out}")
    print(f"得分：{comparison['total_score']}（{comparison['grade']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
