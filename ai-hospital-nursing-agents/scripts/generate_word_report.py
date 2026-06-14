#!/usr/bin/env python3
"""从专利对齐 JSON 报告生成 Word docx 护理诊断报告。"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def safe(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "；".join(safe(item) for item in value if safe(item))
    if isinstance(value, dict):
        return "；".join(f"{key}: {safe(val)}" for key, val in value.items())
    return escape(str(value))


def p(text: Any = "", style: str | None = None, bold: bool = False) -> str:
    style_xml = f'<w:pStyle w:val="{style}"/>' if style else ""
    bold_xml = "<w:b/>" if bold else ""
    return (
        "<w:p>"
        f"<w:pPr>{style_xml}<w:spacing w:after=\"120\"/></w:pPr>"
        f"<w:r><w:rPr>{bold_xml}<w:rFonts w:eastAsia=\"Microsoft YaHei\" w:ascii=\"Arial\"/><w:sz w:val=\"21\"/></w:rPr>"
        f"<w:t xml:space=\"preserve\">{safe(text)}</w:t></w:r>"
        "</w:p>"
    )


def bullet(text: Any) -> str:
    return (
        "<w:p>"
        "<w:pPr><w:ind w:left=\"420\" w:hanging=\"220\"/><w:spacing w:after=\"80\"/></w:pPr>"
        "<w:r><w:rPr><w:rFonts w:eastAsia=\"Microsoft YaHei\" w:ascii=\"Arial\"/><w:sz w:val=\"20\"/></w:rPr>"
        f"<w:t xml:space=\"preserve\">· {safe(text)}</w:t></w:r>"
        "</w:p>"
    )


def cell(text: Any, bold: bool = False) -> str:
    bold_xml = "<w:b/>" if bold else ""
    return (
        "<w:tc><w:tcPr><w:tcW w:w=\"2400\" w:type=\"dxa\"/><w:tcMar>"
        "<w:top w:w=\"100\" w:type=\"dxa\"/><w:left w:w=\"100\" w:type=\"dxa\"/>"
        "<w:bottom w:w=\"100\" w:type=\"dxa\"/><w:right w:w=\"100\" w:type=\"dxa\"/>"
        "</w:tcMar></w:tcPr>"
        "<w:p><w:r><w:rPr>"
        f"{bold_xml}<w:rFonts w:eastAsia=\"Microsoft YaHei\" w:ascii=\"Arial\"/><w:sz w:val=\"19\"/>"
        f"</w:rPr><w:t xml:space=\"preserve\">{safe(text)}</w:t></w:r></w:p></w:tc>"
    )


def table(headers: list[str], rows: list[list[Any]]) -> str:
    header_xml = "".join(cell(header, bold=True) for header in headers)
    row_xml = [f"<w:tr>{header_xml}</w:tr>"]
    for row in rows:
        row_xml.append("<w:tr>" + "".join(cell(item) for item in row) + "</w:tr>")
    return (
        "<w:tbl>"
        "<w:tblPr><w:tblW w:w=\"0\" w:type=\"auto\"/>"
        "<w:tblBorders><w:top w:val=\"single\" w:sz=\"4\"/><w:left w:val=\"single\" w:sz=\"4\"/>"
        "<w:bottom w:val=\"single\" w:sz=\"4\"/><w:right w:val=\"single\" w:sz=\"4\"/>"
        "<w:insideH w:val=\"single\" w:sz=\"4\"/><w:insideV w:val=\"single\" w:sz=\"4\"/></w:tblBorders>"
        "</w:tblPr>"
        + "".join(row_xml)
        + "</w:tbl>"
    )


def styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:rPr><w:rFonts w:eastAsia="Microsoft YaHei" w:ascii="Arial"/><w:sz w:val="21"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/>
    <w:pPr><w:spacing w:after="240"/></w:pPr>
    <w:rPr><w:b/><w:rFonts w:eastAsia="Microsoft YaHei" w:ascii="Arial"/><w:sz w:val="32"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:pPr><w:spacing w:before="220" w:after="120"/></w:pPr>
    <w:rPr><w:b/><w:rFonts w:eastAsia="Microsoft YaHei" w:ascii="Arial"/><w:sz w:val="26"/></w:rPr>
  </w:style>
</w:styles>"""


def content_types_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""


def rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def document_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""


def kv_rows(data: dict[str, Any], keys: list[tuple[str, str]]) -> list[list[str]]:
    return [[label, safe(data.get(key))] for key, label in keys]


def intervention_rows(report: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for item in report.get("ranked_interventions", []):
        rows.append([item.get("rank"), item.get("text"), item.get("priority_score")])
    return rows or [["", "未生成干预措施排序", ""]]


def diagnosis_rows(report: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for item in report.get("final_diagnoses", []):
        rows.append([
            item.get("label"),
            item.get("care_priority_level"),
            item.get("care_priority_score"),
            item.get("support_count"),
            item.get("mean_quality_score"),
            item.get("fusion_strategy"),
        ])
    return rows or [["未生成", "", "", "", "", ""]]


def agent_rows(report: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for item in report.get("standardized_outputs", []):
        quality = item.get("quality", {})
        rows.append([
            item.get("agent"),
            item.get("model"),
            item.get("label"),
            quality.get("quality_score"),
            safe(item.get("evidence")),
        ])
    return rows or [["", "", "未生成", "", ""]]


def primary_rows(report: dict[str, Any]) -> list[list[Any]]:
    primary = report.get("primary_nursing_diagnosis") or {}
    return [
        ["首优护理诊断", primary.get("label") or "未生成"],
        ["优先级", f"{primary.get('priority_level', '')}（{primary.get('priority_score', '')}）"],
        ["优先级理由", primary.get("priority_rationale")],
        ["关键证据", safe(primary.get("key_evidence"))],
        ["首要措施", safe(primary.get("first_line_actions"))],
        ["评价重点", safe(primary.get("evaluation_focus"))],
    ]


def specialty_rows(report: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for item in report.get("specialty_perspectives", []):
        rows.append([
            item.get("specialty"),
            item.get("focus"),
            item.get("assessment_angle"),
            safe(item.get("recommendations")),
            safe(item.get("escalation_triggers")),
        ])
    return rows or [["未生成", "", "", "", ""]]


def specialty_agent_rows(report: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for item in report.get("specialty_agent_outputs", []):
        diagnoses = [diagnosis.get("label") for diagnosis in item.get("diagnoses", []) if isinstance(diagnosis, dict)]
        recommendation = item.get("priority_recommendation") or {}
        rows.append([
            item.get("specialty"),
            item.get("agent_id"),
            safe(diagnoses),
            recommendation.get("label"),
            safe(item.get("safety_alerts")),
        ])
    return rows or [["未生成", "", "", "", ""]]


def case_type_rows(report: dict[str, Any]) -> list[list[Any]]:
    profile = report.get("case_type_profile") or {}
    rows = [[
        "主导病例类型",
        f"{profile.get('dominant_label', '')}（{profile.get('dominant_case_type', '')}）",
    ], [
        "建议首优诊断",
        profile.get("recommended_primary_nursing_diagnosis"),
    ], [
        "优先规则",
        profile.get("priority_rule"),
    ], [
        "触发信号",
        safe(profile.get("high_risk_signals")),
    ], [
        "建议专科Agent",
        safe(profile.get("required_specialties")),
    ], [
        "识别来源",
        profile.get("source"),
    ]]
    return rows


def recommendation_text(items: Any) -> str:
    parts = []
    for item in items or []:
        if not isinstance(item, dict):
            parts.append(str(item))
            continue
        if item.get("message"):
            parts.append(str(item.get("message")))
            continue
        text = f"{item.get('specialty', '专科')}：建议“{item.get('recommendation', '未说明')}”"
        if item.get("rationale"):
            text += f"，理由：{item.get('rationale')}"
        if item.get("defer_reason"):
            text += f"，延后原因：{item.get('defer_reason')}"
        parts.append(text)
    return "；".join(parts)


def arbitration_rows(report: dict[str, Any]) -> list[list[Any]]:
    arbitration = report.get("head_nurse_arbitration") or {}
    decision = arbitration.get("primary_diagnosis_decision") or {}
    intensity = arbitration.get("arbitration_intensity") or {}
    return [
        ["触发原因", safe(arbitration.get("trigger_reason"))],
        ["仲裁摘要", arbitration.get("review_summary")],
        ["仲裁强度", f"{intensity.get('label', '')}（{intensity.get('score', '')}）：{safe(intensity.get('drivers'))}；复核频率：{intensity.get('review_frequency', '')}"],
        ["首优诊断决策", f"{decision.get('decision', '')}：{decision.get('label', '')}"],
        ["决策理由", decision.get("rationale")],
        ["采纳的专科建议", recommendation_text(arbitration.get("accepted_specialty_recommendations"))],
        ["延后/未采纳建议", recommendation_text(arbitration.get("rejected_or_deferred_recommendations"))],
        ["修正动作", safe(arbitration.get("revision_actions"))],
        ["人工复核要求", safe(arbitration.get("required_human_review"))],
        ["安全提示", safe(arbitration.get("safety_notes"))],
    ]


def severity_label(level: Any) -> str:
    return {"high": "高风险", "medium": "中风险", "low": "低风险"}.get(str(level), str(level))


def care_plan_blocks(report: dict[str, Any]) -> list[str]:
    blocks: list[str] = []
    for item in report.get("nursing_care_plan", []):
        blocks.append(p(f"{item.get('rank')}. {item.get('diagnosis')}（{item.get('priority_level')}，评分 {item.get('priority_score')}）", bold=True))
        blocks.append(bullet(f"诊断类型：{item.get('diagnosis_type')}"))
        blocks.append(bullet(f"排序依据：{item.get('priority_rationale')}"))
        blocks.append(bullet(f"病例证据：{safe(item.get('evidence'))}"))
        blocks.append(bullet(f"相关/危险因素：{safe(item.get('related_or_risk_factors'))}"))
        goals = []
        for goal in item.get("goals", []):
            goals.append(f"{goal.get('timeframe')}：{goal.get('goal')}；评价标准：{goal.get('evaluation_criteria')}")
        blocks.append(bullet(f"护理目标：{safe(goals)}"))
        measures = []
        for intervention in item.get("interventions", []):
            measures.append(
                f"{intervention.get('rank')}. {intervention.get('measure')}（依据：{intervention.get('rationale')}；参与角色：{safe(intervention.get('specialty_roles'))}）"
            )
        blocks.append(bullet(f"护理措施：{safe(measures)}"))
        evaluations = []
        for evaluation in item.get("evaluation", []):
            evaluations.append(
                f"{evaluation.get('timeframe')}复评：{evaluation.get('target')}；状态：{evaluation.get('current_status')}；未达标处理：{evaluation.get('not_met_action')}"
            )
        blocks.append(bullet(f"护理评价：{safe(evaluations)}"))
    if not blocks:
        blocks.append(bullet("未生成完整护理计划。"))
    return blocks


def teaching_summary_rows(report: dict[str, Any]) -> list[list[Any]]:
    teaching = report.get("teaching_evaluation") or {}
    return [
        ["教学总分", f"{teaching.get('total_score', '')} / 100"],
        ["等级", teaching.get("grade", "")],
        ["教学重点", safe(teaching.get("teaching_focus"))],
        ["改进建议", safe(teaching.get("improvement_suggestions"))],
        ["学习者反馈", teaching.get("learner_feedback", "")],
    ]


def teaching_dimension_rows(report: dict[str, Any]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    teaching = report.get("teaching_evaluation") or {}
    for item in teaching.get("dimensions") or []:
        rows.append([
            item.get("label", ""),
            f"{item.get('score', '')}/{item.get('max_score', '')}",
            item.get("rationale", ""),
            item.get("improvement_suggestion", ""),
        ])
    return rows or [["未生成", "", "", ""]]


def build_document(case_input: dict[str, Any], report: dict[str, Any]) -> str:
    case = case_input.get("case", {})
    body: list[str] = []
    body.append(p("儿科CCU模拟病例护理诊断报告", "Title"))
    body.append(p("本报告由 AI医院护理多Agent skill 根据模拟病例生成，仅用于教学、科研和平台测试，不作为真实临床决策依据。"))

    body.append(p("一、病例基本资料", "Heading1"))
    body.append(table(["项目", "内容"], kv_rows(case, [
        ("case_id", "病例编号"),
        ("case_source", "病例来源"),
        ("unit", "科室/单元"),
        ("age", "年龄"),
        ("sex", "性别"),
        ("weight_kg", "体重kg"),
        ("chief_complaint", "主诉"),
        ("present_illness", "现病史"),
        ("past_history", "既往史"),
        ("family_context", "家庭/陪护背景"),
    ])))

    body.append(p("二、入院评估与关键风险", "Heading1"))
    body.append(table(["项目", "内容"], [
        ["症状", safe(case.get("symptoms"))],
        ["体格检查", safe(case.get("physical_findings"))],
        ["医学诊断", safe(case.get("medical_diagnoses"))],
        ["生命体征", safe(case.get("vital_signs"))],
        ["实验室结果", safe(case.get("laboratory_results"))],
        ["辅助检查", safe(case.get("examinations"))],
        ["当前治疗", safe(case.get("current_treatment"))],
        ["风险标记", safe(case.get("risk_flags"))],
    ]))
    body.append(p("病例类型识别与优先规则", bold=True))
    body.append(table(["项目", "内容"], case_type_rows(report)))

    body.append(p("三、多AI护士初步诊断", "Heading1"))
    body.append(table(["Agent", "模型", "诊断", "质量评分", "证据摘要"], agent_rows(report)))

    body.append(p("四、专科Agent独立输出", "Heading1"))
    body.append(table(["专科", "Agent ID", "诊断", "优先建议", "安全提示"], specialty_agent_rows(report)))

    body.append(p("五、诊断标准化与质量评分", "Heading1"))
    for item in report.get("standardized_outputs", []):
        quality = item.get("quality", {})
        body.append(bullet(f"{item.get('agent')} - {item.get('label')}：完整性 {quality.get('completeness')}，逻辑一致性 {quality.get('logical_consistency')}，知识匹配 {quality.get('knowledge_match')}，综合评分 {quality.get('quality_score')}"))

    body.append(p("六、一致性分析与自适应策略", "Heading1"))
    agreement = report.get("agreement_analysis", {})
    complexity = report.get("case_complexity", {})
    body.append(table(["指标", "结果"], [
        ["病例复杂度", f"{complexity.get('level')} / {complexity.get('tier')}（{complexity.get('score')}）"],
        ["复杂度驱动因素", safe(complexity.get("drivers"))],
        ["一致性指数", agreement.get("agreement_index")],
        ["诊断标签一致性", agreement.get("label_agreement")],
        ["因素一致性", agreement.get("factor_agreement")],
        ["证据一致性", agreement.get("evidence_agreement")],
        ["干预一致性", agreement.get("intervention_agreement")],
        ["选择策略", report.get("selected_strategy")],
    ]))

    body.append(p("七、首优护理诊断", "Heading1"))
    body.append(table(["项目", "内容"], primary_rows(report)))

    body.append(p("八、最终护理诊断与完整护理计划", "Heading1"))
    body.append(table(["诊断名称", "优先级", "优先分", "支持Agent数", "平均质量评分", "融合策略"], diagnosis_rows(report)))
    for item in report.get("final_diagnoses", []):
        body.append(bullet(f"{item.get('label')}：证据={safe(item.get('evidence'))}；相关/危险因素={safe(item.get('related_factors') or item.get('risk_factors'))}"))
    body.extend(care_plan_blocks(report))
    body.append(p("全局护理措施优先级排序", bold=True))
    body.append(table(["排序", "干预措施", "优先级分"], intervention_rows(report)))

    body.append(p("九、多专科护士视角", "Heading1"))
    body.append(table(["专科视角", "关注重点", "评估角度", "建议", "升级触发点"], specialty_rows(report)))

    body.append(p("十、护士长仲裁意见", "Heading1"))
    body.append(table(["项目", "内容"], arbitration_rows(report)))

    body.append(p("十一、护士长/人工复核提示", "Heading1"))
    notes = report.get("human_review_notes") or ["未生成额外复核提示。"]
    for note in notes:
        body.append(bullet(note))

    body.append(p("十二、S1-S11流程追踪", "Heading1"))
    for item in report.get("s1_s11_trace", []):
        body.append(bullet(item))
    for event in report.get("progress_events", []):
        body.append(bullet(f"[{event.get('step')}/{event.get('total')}] {event.get('stage')}：{event.get('message')}"))

    body.append(p("十三、迭代质量审查记录", "Heading1"))
    for entry in report.get("iteration_log", []):
        body.append(p(f"第{entry.get('iteration')}轮：{entry.get('stage')} - {entry.get('summary')}", bold=True))
        issues = entry.get("issues") or []
        if not issues:
            body.append(bullet("未发现明显结构问题。"))
        for issue in issues:
            body.append(bullet(f"{severity_label(issue.get('level'))}：{issue.get('message')} 建议：{issue.get('recommendation')}"))
        body.append(bullet(f"修正动作：{safe(entry.get('revision_actions'))}"))
        body.append(bullet(f"已应用修正：{safe(entry.get('applied_changes'))}"))
        body.append(bullet(f"剩余风险：{safe(entry.get('remaining_risks'))}"))

    body.append(p("十四、教学评分与反馈", "Heading1"))
    body.append(table(["项目", "内容"], teaching_summary_rows(report)))
    body.append(table(["评分维度", "得分", "评分依据", "改进建议"], teaching_dimension_rows(report)))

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


def write_docx(out: Path, document_xml: str) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml())
        zf.writestr("_rels/.rels", rels_xml())
        zf.writestr("word/_rels/document.xml.rels", document_rels_xml())
        zf.writestr("word/styles.xml", styles_xml())
        zf.writestr("word/document.xml", document_xml)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成儿科CCU护理诊断Word报告。")
    parser.add_argument("--input", required=True, help="原始病例JSON。")
    parser.add_argument("--report", required=True, help="专利管线生成的JSON报告。")
    parser.add_argument("--out", required=True, help="输出docx路径。")
    args = parser.parse_args()

    case_input = load_json(Path(args.input))
    report = load_json(Path(args.report))
    write_docx(Path(args.out), build_document(case_input, report))
    print(f"已生成Word报告：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
