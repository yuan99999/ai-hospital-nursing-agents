#!/usr/bin/env python3
"""按专利 S1-S11 流程融合多 AI 护士护理诊断输出。"""

from __future__ import annotations

import argparse
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


DEFAULT_CASE_TYPE_RULES_PATH = Path(__file__).resolve().parents[1] / "assets" / "case_type_rules.json"

DIAGNOSIS_LABEL_ALIASES = {
    "营养失衡：低于机体需要量": "营养摄入不足",
    "营养失衡:低于机体需要量": "营养摄入不足",
    "营养失衡: 低于机体需要量": "营养摄入不足",
}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def text_set(items: Any) -> set[str]:
    return {str(item).strip().lower() for item in as_list(items) if str(item).strip()}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def load_nanda_labels(path: str | None) -> set[str]:
    if not path:
        return set()
    data = load_json(Path(path).expanduser())
    entries = data.get("entries", data if isinstance(data, list) else [])
    labels = set()
    for entry in entries:
        if isinstance(entry, dict):
            label = entry.get("label") or entry.get("text")
        else:
            label = str(entry)
        if label:
            labels.add(str(label).split("/")[0].strip().lower())
    return labels


def complexity_label(score: float) -> tuple[str, str]:
    if score < 0.35:
        return "low", "低复杂度"
    if score < 0.65:
        return "moderate", "中复杂度"
    if score < 0.85:
        return "high", "高复杂度"
    return "critical", "极高复杂度"


def systolic_pressure(case: dict[str, Any]) -> float | None:
    value = (case.get("vital_signs") or {}).get("blood_pressure")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        first = value.split("/", 1)[0].strip()
        try:
            return float(first)
        except ValueError:
            return None
    return None


def assess_case_complexity(case: dict[str, Any]) -> dict[str, Any]:
    symptoms = len(as_list(case.get("symptoms")))
    diagnoses = len(as_list(case.get("medical_diagnoses") or case.get("diagnoses")))
    risks = len(as_list(case.get("risk_flags")))
    vital_signs = case.get("vital_signs") or {}
    abnormal_vitals = 0
    abnormal_vital_signals: list[str] = []

    spo2 = vital_signs.get("spo2")
    if isinstance(spo2, (int, float)) and spo2 < 95:
        abnormal_vitals += 1
        abnormal_vital_signals.append(f"SpO2 {spo2}%")
    temp = vital_signs.get("temperature")
    if isinstance(temp, (int, float)) and (temp >= 38.5 or temp < 36):
        abnormal_vitals += 1
        abnormal_vital_signals.append(f"体温 {temp}℃")
    rr = vital_signs.get("respiratory_rate")
    if isinstance(rr, (int, float)) and rr > 30:
        abnormal_vitals += 1
        abnormal_vital_signals.append(f"呼吸频率 {rr}次/分")
    hr = vital_signs.get("heart_rate")
    if isinstance(hr, (int, float)) and hr >= 140:
        abnormal_vitals += 1
        abnormal_vital_signals.append(f"心率 {hr}次/分")
    map_value = vital_signs.get("mean_arterial_pressure")
    if isinstance(map_value, (int, float)) and map_value < 65:
        abnormal_vitals += 1
        abnormal_vital_signals.append(f"平均动脉压 {map_value}mmHg")

    age = case.get("age")
    age_factor = 1 if isinstance(age, (int, float)) and (age < 3 or age > 80) else 0
    structural_score_raw = (
        min(symptoms, 8) * 0.025
        + min(diagnoses, 4) * 0.055
        + min(risks, 8) * 0.045
        + min(abnormal_vitals, 5) * 0.075
        + age_factor * 0.05
    )
    structural_score = min(structural_score_raw, 0.55)

    drivers: list[str] = []
    acuity_score = 0.0
    if isinstance(spo2, (int, float)) and spo2 < 92:
        acuity_score += 0.12
        drivers.append("重度低氧信号")
    elif isinstance(spo2, (int, float)) and spo2 < 95:
        acuity_score += 0.08
        drivers.append("低氧信号")

    systolic = systolic_pressure(case)
    if (isinstance(map_value, (int, float)) and map_value < 65) or (systolic is not None and systolic < 90) or case_has(case, ["低血压", "休克", "末梢凉"]):
        acuity_score += 0.12
        drivers.append("循环灌注不足信号")

    labs = case.get("laboratory_results") or {}
    lactate = labs.get("lactate_mmol_l")
    if isinstance(lactate, (int, float)) and lactate >= 2.5:
        acuity_score += 0.10
        drivers.append("乳酸升高")
    ph = labs.get("ph")
    if isinstance(ph, (int, float)) and ph < 7.25:
        acuity_score += 0.10
        drivers.append("明显酸中毒")

    if is_cardiac_case(case):
        acuity_score += 0.12
        drivers.append("心血管/心律失常风险")
    if is_dka_case(case):
        acuity_score += 0.10
        drivers.append("DKA代谢脱水风险")
    if is_seizure_case(case):
        acuity_score += 0.10
        drivers.append("抽搐/意识障碍风险")
    if is_neonatal_jaundice_case(case):
        acuity_score += 0.06
        drivers.append("新生儿黄疸安全风险")
    if is_asthma_case(case) and is_low_oxygen_case(case):
        acuity_score += 0.08
        drivers.append("哮喘急性呼吸负荷")
    if isinstance(temp, (int, float)) and temp >= 38.5:
        acuity_score += 0.04
        drivers.append("高热/感染进展风险")

    score = clamp(structural_score + min(acuity_score, 0.45))
    tier, level = complexity_label(score)
    return {
        "score": round(score, 3),
        "level": level,
        "tier": tier,
        "drivers": drivers or ["未识别明显急危重驱动因素。"],
        "signals": {
            "symptom_count": symptoms,
            "medical_diagnosis_count": diagnoses,
            "risk_flag_count": risks,
            "abnormal_vital_count": abnormal_vitals,
            "abnormal_vital_signals": abnormal_vital_signals,
            "age_factor": age_factor,
            "structural_score": round(structural_score, 3),
            "structural_score_raw": round(structural_score_raw, 3),
            "acuity_score": round(min(acuity_score, 0.45), 3),
        },
    }


def normalize_diagnosis_label(label: Any) -> str:
    text = str(label or "").strip()
    return DIAGNOSIS_LABEL_ALIASES.get(text, text)


def standardize_diagnosis(agent: dict[str, Any], diagnosis: dict[str, Any]) -> dict[str, Any]:
    raw_label = str(diagnosis.get("label", "")).strip()
    label = normalize_diagnosis_label(raw_label)
    raw = dict(diagnosis)
    raw["label"] = label
    if raw_label and raw_label != label:
        raw["standardization_note"] = f"原始诊断名称已按当前目录口径映射为“{label}”。"
    return {
        "agent": agent.get("agent", "unknown_agent"),
        "model": agent.get("model", agent.get("model_name", "unknown_model")),
        "specialty": agent.get("specialty"),
        "source": agent.get("source", "input_agent_output"),
        "label": label,
        "related_factors": as_list(diagnosis.get("related_factors")),
        "risk_factors": as_list(diagnosis.get("risk_factors")),
        "defining_characteristics": as_list(diagnosis.get("defining_characteristics")),
        "evidence": as_list(diagnosis.get("evidence")),
        "goals": as_list(diagnosis.get("goals")),
        "interventions": as_list(diagnosis.get("interventions")),
        "confidence": diagnosis.get("confidence"),
        "raw": raw,
    }


def standardize_outputs(agent_outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    standardized: list[dict[str, Any]] = []
    for agent in agent_outputs:
        for diagnosis in as_list(agent.get("diagnoses")):
            if isinstance(diagnosis, dict):
                standardized.append(standardize_diagnosis(agent, diagnosis))
    return standardized


def score_quality(diagnosis: dict[str, Any], nanda_labels: set[str]) -> dict[str, float]:
    required = [
        diagnosis.get("label"),
        diagnosis.get("evidence"),
        diagnosis.get("goals"),
        diagnosis.get("interventions"),
    ]
    factor_present = bool(diagnosis.get("related_factors") or diagnosis.get("risk_factors"))
    characteristic_present = bool(diagnosis.get("defining_characteristics") or diagnosis.get("evidence"))
    completeness = (sum(bool(item) for item in required) + factor_present + characteristic_present) / 6

    logical_signals = 0
    logical_total = 3
    if diagnosis.get("label") and characteristic_present:
        logical_signals += 1
    if factor_present and diagnosis.get("interventions"):
        logical_signals += 1
    if diagnosis.get("goals") and diagnosis.get("evidence"):
        logical_signals += 1
    logical_consistency = logical_signals / logical_total

    label = str(diagnosis.get("label", "")).strip().lower()
    if nanda_labels:
        knowledge_match = 1.0 if label in nanda_labels else 0.45
    else:
        knowledge_match = 0.65 if label else 0.0

    confidence = diagnosis.get("confidence")
    if isinstance(confidence, (int, float)):
        confidence_score = clamp(float(confidence))
    else:
        confidence_score = 0.65

    total = completeness * 0.35 + logical_consistency * 0.25 + knowledge_match * 0.25 + confidence_score * 0.15
    return {
        "completeness": round(completeness, 3),
        "logical_consistency": round(logical_consistency, 3),
        "knowledge_match": round(knowledge_match, 3),
        "confidence": round(confidence_score, 3),
        "quality_score": round(total, 3),
    }


def jaccard(values: list[set[str]]) -> float:
    if len(values) < 2:
        return 1.0 if values else 0.0
    union = set().union(*values)
    if not union:
        return 0.0
    intersection = set.intersection(*values) if all(values) else set()
    return len(intersection) / len(union)


def analyze_agreement(diagnoses: list[dict[str, Any]]) -> dict[str, Any]:
    if not diagnoses:
        return {"agreement_index": 0.0, "label_agreement": 0.0, "dominant_labels": []}

    label_counts = Counter(d.get("label", "").strip() for d in diagnoses if d.get("label"))
    most_common = label_counts.most_common()
    label_agreement = most_common[0][1] / len(diagnoses) if most_common else 0.0

    factor_sets = [text_set(d.get("related_factors")) | text_set(d.get("risk_factors")) for d in diagnoses]
    evidence_sets = [text_set(d.get("defining_characteristics")) | text_set(d.get("evidence")) for d in diagnoses]
    intervention_sets = []
    for diagnosis in diagnoses:
        interventions = []
        for item in as_list(diagnosis.get("interventions")):
            if isinstance(item, dict):
                interventions.append(item.get("text", ""))
            else:
                interventions.append(str(item))
        intervention_sets.append(text_set(interventions))

    factor_agreement = jaccard(factor_sets)
    evidence_agreement = jaccard(evidence_sets)
    intervention_agreement = jaccard(intervention_sets)
    agreement = label_agreement * 0.4 + factor_agreement * 0.2 + evidence_agreement * 0.2 + intervention_agreement * 0.2

    return {
        "agreement_index": round(agreement, 3),
        "label_agreement": round(label_agreement, 3),
        "factor_agreement": round(factor_agreement, 3),
        "evidence_agreement": round(evidence_agreement, 3),
        "intervention_agreement": round(intervention_agreement, 3),
        "dominant_labels": [{"label": label, "count": count} for label, count in most_common],
    }


def select_strategy(complexity: dict[str, Any], agreement: dict[str, Any]) -> str:
    high_complexity = complexity["score"] >= 0.67
    high_agreement = agreement["agreement_index"] >= 0.75
    if not high_complexity and high_agreement:
        return "快速一致认可"
    if not high_complexity and not high_agreement:
        return "多数投票并提示复核"
    if high_complexity and high_agreement:
        return "加权融合"
    return "仲裁策略"


def fuse_diagnoses(diagnoses: list[dict[str, Any]], strategy: str) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for diagnosis in diagnoses:
        label = diagnosis.get("label") or "未命名护理诊断"
        grouped[label].append(diagnosis)

    fused = []
    for label, group in grouped.items():
        weight_sum = sum(float(d.get("quality", {}).get("quality_score", 0.5)) for d in group) or 1
        avg_quality = weight_sum / len(group)
        merged = {
            "label": label,
            "supporting_agents": [d.get("agent") for d in group],
            "support_count": len(group),
            "mean_quality_score": round(avg_quality, 3),
            "related_factors": sorted(set().union(*(text_set(d.get("related_factors")) for d in group))),
            "risk_factors": sorted(set().union(*(text_set(d.get("risk_factors")) for d in group))),
            "defining_characteristics": sorted(set().union(*(text_set(d.get("defining_characteristics")) for d in group))),
            "evidence": sorted(set().union(*(text_set(d.get("evidence")) for d in group))),
            "goals": sorted(set().union(*(text_set(d.get("goals")) for d in group))),
            "interventions": rank_interventions([i for d in group for i in as_list(d.get("interventions"))]),
            "fusion_strategy": strategy,
        }
        fused.append(merged)

    fused.sort(key=lambda item: (item["support_count"], item["mean_quality_score"]), reverse=True)
    return fused


def intervention_score(item: Any) -> float:
    if isinstance(item, dict):
        urgency = float(item.get("urgency", 1))
        vital = float(item.get("vital_sign_relevance", 1))
        dependency = float(item.get("dependency", 1))
        prevention = float(item.get("complication_prevention", 1))
        return urgency * 0.4 + vital * 0.25 + dependency * 0.15 + prevention * 0.2
    return 1.0


def rank_interventions(interventions: list[Any]) -> list[dict[str, Any]]:
    normalized = []
    seen = set()
    for item in interventions:
        text = item.get("text", "") if isinstance(item, dict) else str(item)
        text = text.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        normalized.append({"text": text, "priority_score": round(intervention_score(item), 3)})
    normalized.sort(key=lambda item: item["priority_score"], reverse=True)
    for index, item in enumerate(normalized, 1):
        item["rank"] = index
    return normalized


def joined_text(*values: Any) -> str:
    pieces: list[str] = []
    for value in values:
        for item in as_list(value):
            if isinstance(item, dict):
                pieces.append(json.dumps(item, ensure_ascii=False))
            else:
                pieces.append(str(item))
    return " ".join(pieces).lower()


def case_text(case: dict[str, Any]) -> str:
    return joined_text(case)


def case_has(case: dict[str, Any], keywords: list[str]) -> bool:
    text = case_text(case)
    return any(keyword.lower() in text for keyword in keywords)


def is_pediatric_case(case: dict[str, Any]) -> bool:
    age = case.get("age")
    if isinstance(age, (int, float)):
        return age < 18
    return case_has(case, ["儿童", "儿科", "患儿", "PICU", "CCU"])


def matched_keywords(case: dict[str, Any], keywords: list[str]) -> list[str]:
    text = case_text(case)
    return [keyword for keyword in keywords if keyword.lower() in text]


def vital_number(case: dict[str, Any], key: str) -> float | None:
    value = (case.get("vital_signs") or {}).get(key)
    if isinstance(value, (int, float)):
        return float(value)
    return None


def is_low_oxygen_case(case: dict[str, Any]) -> bool:
    spo2 = vital_number(case, "spo2")
    return (
        (spo2 is not None and spo2 < 95)
        or case_has(case, ["低氧", "低氧血症", "发绀", "三凹征", "气促", "喘息", "哮鸣", "呼吸不规则", "分泌物增多", "窒息"])
    )


def is_cardiac_case(case: dict[str, Any]) -> bool:
    return case_has(case, ["ccu", "心肌炎", "心功能", "心律", "室早", "室速", "低血压", "心输出量", "血管活性", "米力农"])


def is_dka_case(case: dict[str, Any]) -> bool:
    return case_has(case, ["糖尿病酮症酸中毒", "dka", "高血糖", "血糖", "尿酮", "酮症", "酸中毒", "胰岛素", "脱水", "多饮", "多尿"])


def is_seizure_case(case: dict[str, Any]) -> bool:
    return case_has(case, ["抽搐", "癫痫", "惊厥", "止惊", "意识不清", "牙关紧闭", "阵挛", "受伤风险"])


def is_neonatal_jaundice_case(case: dict[str, Any]) -> bool:
    return case_has(case, ["新生儿", "出生第", "黄疸", "胆红素", "蓝光", "高胆红素"])


def is_asthma_case(case: dict[str, Any]) -> bool:
    return case_has(case, ["哮喘", "喘息", "支气管痉挛", "支气管舒张剂", "雾化", "三凹征", "哮鸣", "呼气相延长"])


def has_feeding_risk(case: dict[str, Any]) -> bool:
    return case_has(case, ["喂养", "吃乳", "吃奶", "吸吮", "吃奶", "营养", "体重下降", "喂养不足"])


def case_type_entry(
    type_id: str,
    label: str,
    matched_signals: list[str],
    recommended_primary: str,
    required_specialties: list[str],
    priority_rule: str,
    confidence: float,
) -> dict[str, Any]:
    return {
        "type_id": type_id,
        "label": label,
        "matched_signals": matched_signals,
        "recommended_primary_nursing_diagnosis": recommended_primary,
        "required_specialties": required_specialties,
        "priority_rule": priority_rule,
        "confidence": round(confidence, 3),
    }


def builtin_case_type_rules() -> list[dict[str, Any]]:
    return [
        {
            "type_id": "general_pediatric_safety",
            "label": "综合护理安全型",
            "dominance_rank": 999,
            "keywords": [],
            "fallback": True,
            "recommended_primary_nursing_diagnosis": "有感染的危险",
            "required_specialties": ["综合安全复核护士"],
            "priority_rule": "未命中特定专科模板时，优先补齐护理目标、措施、评价和人工复核。",
            "confidence": 0.55,
        }
    ]


def load_case_type_rules(path: Path | None = None) -> list[dict[str, Any]]:
    env_path = os.environ.get("AI_HOSPITAL_CASE_TYPE_RULES_JSON")
    rules_path = path or (Path(env_path).expanduser() if env_path else DEFAULT_CASE_TYPE_RULES_PATH)
    if not rules_path.exists():
        return builtin_case_type_rules()
    data = load_json(rules_path)
    rules = data.get("rules", []) if isinstance(data, dict) else []
    return [rule for rule in rules if isinstance(rule, dict)] or builtin_case_type_rules()


def threshold_matches(case: dict[str, Any], threshold: dict[str, Any]) -> bool:
    key = threshold.get("key")
    value = vital_number(case, str(key)) if key else None
    target = threshold.get("value")
    if value is None or not isinstance(target, (int, float)):
        return False
    operator = threshold.get("operator")
    if operator == "<":
        return value < float(target)
    if operator == "<=":
        return value <= float(target)
    if operator == ">":
        return value > float(target)
    if operator == ">=":
        return value >= float(target)
    if operator == "==":
        return value == float(target)
    return False


def rule_matched_signals(case: dict[str, Any], rule: dict[str, Any]) -> list[str]:
    signals = matched_keywords(case, [str(item) for item in as_list(rule.get("keywords"))])
    for threshold in as_list(rule.get("vital_thresholds")):
        if isinstance(threshold, dict) and threshold_matches(case, threshold):
            signals.append(str(threshold.get("signal") or f"{threshold.get('key')}{threshold.get('operator')}{threshold.get('value')}"))
    unique: list[str] = []
    for signal in signals:
        if signal and signal not in unique:
            unique.append(signal)
    return unique


def case_type_entry_from_rule(rule: dict[str, Any], signals: list[str]) -> dict[str, Any]:
    return case_type_entry(
        str(rule.get("type_id") or "unknown_case_type"),
        str(rule.get("label") or "未命名病例类型"),
        signals,
        str(rule.get("recommended_primary_nursing_diagnosis") or "待人工复核"),
        [str(item) for item in as_list(rule.get("required_specialties"))],
        str(rule.get("priority_rule") or "需要人工复核病例类型优先规则。"),
        float(rule.get("confidence", 0.5)),
    )


def build_case_type_profile(case: dict[str, Any]) -> dict[str, Any]:
    rules = sorted(load_case_type_rules(), key=lambda item: int(item.get("dominance_rank", 500)))
    detected: list[dict[str, Any]] = []

    for rule in rules:
        if rule.get("fallback"):
            continue
        excluded = set(str(item) for item in as_list(rule.get("excluded_if_detected")))
        if excluded & {item.get("type_id") for item in detected}:
            continue
        signals = rule_matched_signals(case, rule)
        if signals:
            detected.append(case_type_entry_from_rule(rule, signals))

    if not detected:
        fallback = next((rule for rule in rules if rule.get("fallback")), builtin_case_type_rules()[0])
        fallback_signals = as_list(case.get("risk_flags"))[:5] or as_list(case.get("symptoms"))[:5]
        detected.append(case_type_entry_from_rule(fallback, [str(item) for item in fallback_signals]))

    dominant = detected[0]
    if dominant.get("type_id") == "infection_fever" and is_low_oxygen_case(case):
        dominant["recommended_primary_nursing_diagnosis"] = "气体交换受损"
    specialties = sorted({
        specialty
        for item in detected
        for specialty in as_list(item.get("required_specialties"))
    })
    high_risk_signals = sorted({
        signal
        for item in detected
        for signal in as_list(item.get("matched_signals"))
        if str(signal).strip()
    })
    return {
        "dominant_case_type": dominant.get("type_id"),
        "dominant_label": dominant.get("label"),
        "detected_case_types": detected,
        "recommended_primary_nursing_diagnosis": dominant.get("recommended_primary_nursing_diagnosis"),
        "required_specialties": specialties,
        "priority_rule": dominant.get("priority_rule"),
        "high_risk_signals": high_risk_signals,
        "confidence": dominant.get("confidence"),
        "source": "deterministic_case_type_profiler",
    }


def vital_value(case: dict[str, Any], key: str, label: str, suffix: str = "") -> str | None:
    value = (case.get("vital_signs") or {}).get(key)
    if value is None:
        return None
    return f"{label}{value}{suffix}"


def lab_value(case: dict[str, Any], key: str, label: str, suffix: str = "") -> str | None:
    value = (case.get("laboratory_results") or {}).get(key)
    if value is None:
        return None
    return f"{label}{value}{suffix}"


def present_items(*items: str | None) -> list[str]:
    return [item for item in items if item]


def intervention(text: str, urgency: int = 2, vital: int = 2, dependency: int = 1, prevention: int = 2) -> dict[str, Any]:
    return {
        "text": text,
        "urgency": urgency,
        "vital_sign_relevance": vital,
        "dependency": dependency,
        "complication_prevention": prevention,
    }


def specialty_output(
    agent_id: str,
    specialty: str,
    role_goal: str,
    focus: str,
    diagnoses: list[dict[str, Any]],
    care_plan_comments: list[str],
    safety_alerts: list[str],
    priority_label: str,
    priority_rationale: str,
    confidence: float,
) -> dict[str, Any]:
    return {
        "agent_id": agent_id,
        "agent": agent_id,
        "model": "deterministic-specialty-agent-v2",
        "specialty": specialty,
        "role_goal": role_goal,
        "focus": focus,
        "diagnoses": diagnoses,
        "care_plan_comments": care_plan_comments,
        "safety_alerts": safety_alerts,
        "priority_recommendation": {
            "label": priority_label,
            "rationale": priority_rationale,
        },
        "confidence": round(confidence, 3),
        "source": "deterministic_simulated_agent",
    }


def build_specialty_agent_outputs(case: dict[str, Any]) -> list[dict[str, Any]]:
    outputs: list[dict[str, Any]] = []
    pediatric_priority_label = "有心输出量减少的危险"
    pediatric_priority_rationale = "儿童暴发性心肌炎进展快，循环灌注变化优先于一般舒适问题。"
    if is_neonatal_jaundice_case(case):
        pediatric_priority_label = "新生儿黄疸"
        pediatric_priority_rationale = "新生儿胆红素升高和胆红素脑病风险优先于一般活动耐受问题。"
    elif is_dka_case(case):
        pediatric_priority_label = "体液不足"
        pediatric_priority_rationale = "DKA患儿脱水、酸中毒和电解质波动需要优先稳定循环容量。"
    elif is_seizure_case(case):
        pediatric_priority_label = "有受伤的危险"
        pediatric_priority_rationale = "持续抽搐和意识不清时，防止继发损伤与保持安全体位优先。"
    elif is_asthma_case(case) or is_low_oxygen_case(case):
        pediatric_priority_label = "气体交换受损"
        pediatric_priority_rationale = "儿童低氧、呼吸费力或支气管痉挛需优先处理氧合。"

    if is_pediatric_case(case):
        outputs.append(specialty_output(
            "pediatric_specialty_nurse_agent",
            "儿科专科护士",
            "从儿童病情变化、沟通配合和家属照护角度独立审查护理诊断。",
            "儿童危重症照护、症状表达、家属配合和安全约束",
            [{
                "label": "活动耐受性降低",
                "related_factors": ["儿童急性病情变化", "氧供需或代谢负荷增加", "急性期活动可加重不适"],
                "risk_factors": [],
                "defining_characteristics": ["明显乏力或精神反应差", "活动后不适加重", "心率或呼吸频率增快"],
                "evidence": present_items(vital_value(case, "heart_rate", "心率", "次/分"), vital_value(case, "respiratory_rate", "呼吸频率", "次/分"), "患儿处于急性期需减少刺激"),
                "goals": ["急性期减少不必要活动，护理操作集中进行，操作中生命体征波动可控"],
                "interventions": [intervention("急性期协助患儿卧床休息，集中护理操作，减少哭闹和不必要刺激", 2, 2, 1, 2)],
                "confidence": 0.78,
            }],
            ["护理目标需要使用患儿和家属都能理解的表述。", "护理操作应尽量集中，减少耗氧和心肌负荷。"],
            ["哭闹烦躁、意识改变或家属无法配合观察时需升级复核。"],
            pediatric_priority_label,
            pediatric_priority_rationale,
            0.82,
        ))

    if is_cardiac_case(case):
        outputs.append(specialty_output(
            "cardiac_ccu_specialty_nurse_agent",
            "心血管/CCU专科护士",
            "从血流动力学、心律失常和抢救准备角度独立输出护理诊断。",
            "循环灌注、心律失常、低心排和抢救准备",
            [{
                "label": "有心输出量减少的危险",
                "related_factors": [],
                "risk_factors": ["暴发性心肌炎", "左室射血分数下降", "频发室性早搏", "低血压", "乳酸升高"],
                "defining_characteristics": [],
                "evidence": present_items(
                    "左室射血分数35%",
                    vital_value(case, "blood_pressure", "血压"),
                    vital_value(case, "capillary_refill_seconds", "毛细血管再充盈时间", "秒"),
                    lab_value(case, "lactate_mmol_l", "乳酸", " mmol/L"),
                    "四肢末梢稍凉",
                ),
                "goals": ["本班内平均动脉压、意识、尿量和末梢循环无进一步恶化"],
                "interventions": [
                    intervention("连续心电监护，重点观察室早增多、室速、心率突变和ST-T变化", 3, 3, 1, 3),
                    intervention("确认除颤仪、抢救药品和静脉通路处于可立即使用状态", 3, 2, 1, 3),
                ],
                "confidence": 0.92,
            }],
            ["首优护理诊断应优先考虑循环灌注和恶性心律失常风险。", "护理计划应包含除颤和抢救准备检查。"],
            ["持续低血压、室速/室颤、尿量进一步减少或乳酸升高。"],
            "有心输出量减少的危险",
            "低血压、EF下降、乳酸升高和室性心律失常提示低心排/循环恶化风险最高。",
            0.93,
        ))

    if is_neonatal_jaundice_case(case):
        outputs.append(specialty_output(
            "neonatal_specialty_nurse_agent",
            "新生儿专科护士",
            "从新生儿黄疸进展、蓝光治疗安全和胆红素脑病风险角度独立输出护理诊断。",
            "胆红素水平、黄疸范围、蓝光治疗、体温和神经反应",
            [{
                "label": "新生儿黄疸",
                "related_factors": ["胆红素水平升高", "新生儿胆红素代谢特点"],
                "risk_factors": [],
                "defining_characteristics": ["皮肤巩膜黄染", "总胆红素升高", "准备蓝光治疗"],
                "evidence": present_items(
                    lab_value(case, "total_bilirubin_umol_l", "总胆红素", " μmol/L"),
                    "皮肤巩膜黄染",
                    "躯干及面部黄染",
                    "蓝光治疗准备",
                ),
                "goals": ["蓝光治疗期间体温、水分状态和皮肤情况稳定，胆红素按医嘱复查且黄疸不继续明显加重"],
                "interventions": [
                    intervention("按蓝光治疗护理规范保护眼部和会阴，监测体温、皮肤完整性和水分状态", 3, 2, 1, 3),
                    intervention("观察嗜睡、吸吮减弱、尖叫或肌张力改变等胆红素脑病警示信号", 3, 2, 1, 3),
                ],
                "confidence": 0.9,
            }],
            ["护理计划应突出蓝光治疗安全、体温管理和胆红素脑病早期警示信号。", "需要把吃奶量、大小便和体重趋势纳入复评。"],
            ["嗜睡加重、吸吮明显减弱、尖叫、肌张力异常、胆红素继续升高。"],
            "新生儿黄疸",
            "胆红素升高和胆红素脑病风险直接决定新生儿黄疸病例的首要护理重点。",
            0.9,
        ))

    if is_dka_case(case):
        outputs.append(specialty_output(
            "endocrine_metabolic_specialty_nurse_agent",
            "内分泌/代谢专科护士",
            "从DKA代谢紊乱、血糖、电解质、酸中毒和脑水肿风险角度独立输出护理诊断。",
            "血糖、酮体、酸中毒、补液节奏、电解质和意识状态",
            [{
                "label": "体液不足",
                "related_factors": ["高血糖导致渗透性利尿", "呕吐", "摄入不足"],
                "risk_factors": [],
                "defining_characteristics": ["口渴", "皮肤黏膜干燥", "心率增快", "眼窝稍凹", "精神反应差"],
                "evidence": present_items(
                    lab_value(case, "blood_glucose_mmol_l", "血糖", " mmol/L"),
                    lab_value(case, "bicarbonate_mmol_l", "碳酸氢根", " mmol/L"),
                    "尿酮阳性",
                    "皮肤黏膜干燥",
                    vital_value(case, "heart_rate", "心率", "次/分"),
                ),
                "goals": ["补液和胰岛素治疗准备期间循环状态逐步稳定，脱水体征不加重，意识状态无恶化"],
                "interventions": [
                    intervention("严密记录出入量、尿量、心率、血压、意识状态和脱水体征变化", 3, 3, 1, 3),
                    intervention("按医嘱节律复核血糖、血气、酮体和电解质，警惕低钾和脑水肿风险", 3, 2, 2, 3),
                ],
                "confidence": 0.9,
            }],
            ["护理计划应将补液速度、血糖下降速度、电解质复核和意识变化写入复核重点。", "DKA首优通常不应被单纯心电或氧合模板覆盖。"],
            ["意识加深、头痛呕吐加重、血糖下降过快、血钾降低、尿量不足。"],
            "体液不足",
            "DKA的脱水、酸中毒和电解质风险首先需要容量与代谢状态稳定。",
            0.9,
        ))

    if is_seizure_case(case):
        outputs.append(specialty_output(
            "neurologic_emergency_specialty_nurse_agent",
            "神经急症专科护士",
            "从持续抽搐、意识状态、继发损伤和气道保护角度独立输出护理诊断。",
            "抽搐持续时间、意识、受伤防护、气道分泌物和止惊药物观察",
            [{
                "label": "有受伤的危险",
                "related_factors": [],
                "risk_factors": ["持续抽搐", "意识不清", "牙关紧闭", "四肢阵挛"],
                "defining_characteristics": [],
                "evidence": present_items("抽搐持续约8分钟", "意识不清", "四肢阵挛", "牙关紧闭"),
                "goals": ["抢救期患儿无跌落、碰撞、舌咬伤、误吸等继发损伤，抽搐过程防护措施持续有效"],
                "interventions": [
                    intervention("保持侧卧安全体位，保护头部和肢体，移除周围危险物，避免强行按压肢体", 3, 2, 1, 3),
                    intervention("记录抽搐开始时间、持续时间、表现和意识恢复过程，按医嘱准备止惊药物并观察反应", 3, 2, 2, 3),
                ],
                "confidence": 0.9,
            }],
            ["护理计划应把防跌落、防碰撞、防舌咬伤、误吸风险和抽搐时间记录作为核心措施。", "气道保护需要与受伤防护同步执行。"],
            ["抽搐持续或反复、SpO2下降、分泌物堵塞、意识不恢复、外伤或误吸迹象。"],
            "有受伤的危险",
            "持续抽搐和意识不清时，防止继发损伤是抢救现场的首要护理安全目标。",
            0.9,
        ))

    if has_feeding_risk(case) or is_neonatal_jaundice_case(case):
        if is_neonatal_jaundice_case(case):
            nutrition_role_goal = "从摄入不足、吸吮能力、大小便和体重趋势角度独立补充护理诊断。"
            nutrition_focus = "喂养量、吸吮、大小便、体重和脱水风险"
            nutrition_diagnosis = {
                "label": "营养摄入不足",
                "related_factors": ["吸吮稍弱", "吃奶稍差", "疾病状态下摄入不足"],
                "risk_factors": [],
                "defining_characteristics": ["吃奶稍差", "吸吮稍弱", "喂养不足风险"],
                "evidence": present_items("吃奶稍差", "吸吮稍弱", "喂养不足风险"),
                "goals": ["24小时内喂养量、大小便次数和体重/水分状态记录完整，无脱水表现加重"],
                "interventions": [
                    intervention("评估吸吮、喂养量、呕吐/溢奶、大小便次数和体重变化", 2, 1, 1, 2),
                    intervention("结合蓝光治疗或急性病情需要，按医嘱调整喂养支持并记录耐受情况", 2, 1, 2, 2),
                ],
                "confidence": 0.82,
            }
            nutrition_comments = ["喂养评价应具体到量、次数、耐受情况和大小便记录。", "营养/喂养问题通常作为黄疸或急性病情的并行支持重点。"]
            nutrition_alerts = ["吸吮明显减弱、尿量减少、体重下降、呕吐频繁或精神反应变差。"]
            nutrition_priority_label = "新生儿黄疸"
            nutrition_priority_rationale = "喂养不足会影响水分状态和胆红素排泄，但黄疸相关神经系统风险仍需优先。"
        else:
            nutrition_role_goal = "从经口摄入、肠内营养耐受、体重趋势和重症恢复期代谢需求角度独立补充护理诊断。"
            nutrition_focus = "经口进食、鼻饲/肠内营养、胃肠耐受、体重和营养指标"
            nutrition_diagnosis = {
                "label": "营养摄入不足",
                "related_factors": ["重症感染后代谢需求增加", "经口进食耐受差", "长期住院和呼吸支持后恢复期"],
                "risk_factors": [],
                "defining_characteristics": ["经口进食耐受差", "需要鼻饲或肠内营养支持", "营养摄入逐步增加中"],
                "evidence": present_items("经口进食耐受差", "鼻饲肠内营养液", "加强肠内营养支持", "逐步增加营养摄入"),
                "goals": ["72小时内肠内营养按医嘱逐步推进，胃肠耐受情况稳定，摄入量和体重趋势记录完整"],
                "interventions": [
                    intervention("记录经口和鼻饲/肠内营养摄入量，观察腹胀、呕吐、腹泻、便秘和胃潴留等耐受情况", 2, 1, 1, 2),
                    intervention("结合感染恢复、手术引流和活动康复需要，按医嘱与营养团队协作调整营养目标量", 2, 1, 2, 2),
                ],
                "confidence": 0.84,
            }
            nutrition_comments = ["重症恢复期营养计划应写明摄入量、耐受情况、体重趋势和营养指标复评。", "经口进食差时应区分吞咽/口腔问题、胃肠耐受和整体代谢需求。"]
            nutrition_alerts = ["持续呕吐或腹胀、摄入量明显不足、体重下降、低血糖/电解质紊乱或营养支持中断。"]
            nutrition_priority_label = "营养摄入不足"
            nutrition_priority_rationale = "经口进食耐受差和肠内营养支持提示需要独立跟踪营养摄入，但首优仍需结合循环和氧合风险确定。"
        outputs.append(specialty_output(
            "nutrition_feeding_specialty_nurse_agent",
            "营养/喂养专科护士",
            nutrition_role_goal,
            nutrition_focus,
            [nutrition_diagnosis],
            nutrition_comments,
            nutrition_alerts,
            nutrition_priority_label,
            nutrition_priority_rationale,
            0.82,
        ))

    if is_low_oxygen_case(case):
        outputs.append(specialty_output(
            "respiratory_support_specialty_nurse_agent",
            "呼吸支持专科护士",
            "从氧疗反应、呼吸功和升级呼吸支持角度独立输出护理诊断。",
            "氧合、呼吸频率、呼吸费力和肺淤血",
            [{
                "label": "气体交换受损",
                "related_factors": ["急性心功能不全导致肺淤血", "氧供需失衡"],
                "risk_factors": [],
                "defining_characteristics": ["SpO2下降", "呼吸频率增快", "口唇发绀", "湿啰音"],
                "evidence": present_items(
                    vital_value(case, "spo2", "SpO2 ", "%"),
                    vital_value(case, "respiratory_rate", "呼吸频率", "次/分"),
                    "口唇轻度发绀",
                    "双肺底湿啰音",
                ),
                "goals": ["2小时内SpO2达到医嘱目标范围，呼吸费力和发绀不加重"],
                "interventions": [
                    intervention("持续监测SpO2、呼吸频率、呼吸费力程度和口唇颜色", 3, 3, 1, 3),
                    intervention("观察氧疗效果，若SpO2持续下降或呼吸功增加，立即报告评估升级呼吸支持", 3, 3, 2, 3),
                ],
                "confidence": 0.9,
            }],
            ["需要明确氧疗后复评时间和升级呼吸支持触发点。", "氧合目标应与医嘱目标范围一致。"],
            ["SpO2持续低于医嘱目标、呼吸功增加、发绀加重或意识反应变差。"],
            "气体交换受损",
            "低氧和呼吸功变化需要与循环问题同步优先处理。",
            0.9,
        ))

    if is_dka_case(case) or case_has(case, ["脱水", "补液", "出入量", "尿量"]):
        if is_dka_case(case):
            outputs.append(specialty_output(
                "fluid_balance_specialty_nurse_agent",
                "液体管理专科护士",
                "从脱水、补液节奏、尿量和循环灌注角度独立输出护理诊断。",
                "补液速度、出入量、尿量、血压心率和脱水体征",
                [{
                    "label": "体液不足",
                    "related_factors": ["高血糖渗透性利尿", "呕吐", "摄入不足"],
                    "risk_factors": [],
                    "defining_characteristics": ["皮肤黏膜干燥", "口渴", "心率增快", "眼窝稍凹"],
                    "evidence": present_items(
                        "多饮多尿",
                        "皮肤黏膜干燥",
                        "眼窝稍凹",
                        vital_value(case, "heart_rate", "心率", "次/分"),
                        vital_value(case, "blood_pressure", "血压"),
                    ),
                    "goals": ["补液过程中血压、心率、尿量、意识和脱水体征逐步稳定，无容量不足或补液过快相关恶化"],
                    "interventions": [
                        intervention("严格记录每小时尿量、总出入量、补液速度、心率、血压和意识状态", 3, 3, 1, 3),
                        intervention("交接班重点核对补液医嘱、输液泵速度、电解质复查时间和脑水肿警示信号", 3, 2, 2, 3),
                    ],
                    "confidence": 0.88,
                }],
                ["液体管理应同时防止补液不足和补液过快。", "DKA补液复评必须与意识状态、尿量和电解质结果联动。"],
                ["尿量不足、意识加深、头痛呕吐加重、血压下降、血糖下降过快或低钾。"],
                "体液不足",
                "脱水与补液安全是DKA护理计划的核心优先事项。",
                0.88,
            ))
        elif case_has(case, ["液体", "出入量", "尿量", "nt_pro_bnp", "肺淤血", "水肿"]):
            outputs.append(specialty_output(
                "fluid_balance_specialty_nurse_agent",
                "液体管理专科护士",
                "从容量平衡、尿量趋势和肺淤血角度独立输出护理诊断。",
                "液体限制、尿量、肺淤血和容量过负荷",
                [{
                    "label": "体液容量过多",
                    "related_factors": ["心功能不全", "液体排出减少"],
                    "risk_factors": [],
                    "defining_characteristics": ["尿量减少", "肺淤血", "湿啰音", "NT-proBNP升高"],
                    "evidence": present_items(
                        "尿量减少",
                        lab_value(case, "nt_pro_bnp_pg_ml", "NT-proBNP ", " pg/mL"),
                        "胸片提示肺淤血",
                        "限制液体入量",
                    ),
                    "goals": ["24小时内出入量记录完整，液体平衡趋势可解释，肺部湿啰音和气促不加重"],
                    "interventions": [
                        intervention("严格记录每小时尿量和总出入量，交接班重点交接输液速度和液体限制目标", 3, 2, 1, 3),
                        intervention("按医嘱限制液体入量并使用输液泵控制速度，避免快速扩容", 3, 2, 2, 3),
                    ],
                    "confidence": 0.86,
                }],
                ["护理计划应把尿量趋势、输液速度和限液目标放入交接重点。", "容量评价需同时看氧合、肺部体征和尿量。"],
                ["尿量持续减少、湿啰音增多、气促加重或体重快速增加。"],
                "体液容量过多",
                "容量过负荷会加重肺淤血和氧合问题，但首优仍需结合循环灌注判断。",
                0.86,
            ))
    elif case_has(case, ["液体", "出入量", "尿量", "nt_pro_bnp", "肺淤血", "水肿"]):
        outputs.append(specialty_output(
            "fluid_balance_specialty_nurse_agent",
            "液体管理专科护士",
            "从容量平衡、尿量趋势和肺淤血角度独立输出护理诊断。",
            "液体限制、尿量、肺淤血和容量过负荷",
            [{
                "label": "体液容量过多",
                "related_factors": ["心功能不全", "液体排出减少"],
                "risk_factors": [],
                "defining_characteristics": ["尿量减少", "肺淤血", "湿啰音", "NT-proBNP升高"],
                "evidence": present_items(
                    "尿量减少",
                    lab_value(case, "nt_pro_bnp_pg_ml", "NT-proBNP ", " pg/mL"),
                    "胸片提示肺淤血",
                    "限制液体入量",
                ),
                "goals": ["24小时内出入量记录完整，液体平衡趋势可解释，肺部湿啰音和气促不加重"],
                "interventions": [
                    intervention("严格记录每小时尿量和总出入量，交接班重点交接输液速度和液体限制目标", 3, 2, 1, 3),
                    intervention("按医嘱限制液体入量并使用输液泵控制速度，避免快速扩容", 3, 2, 2, 3),
                ],
                "confidence": 0.86,
            }],
            ["护理计划应把尿量趋势、输液速度和限液目标放入交接重点。", "容量评价需同时看氧合、肺部体征和尿量。"],
            ["尿量持续减少、湿啰音增多、气促加重或体重快速增加。"],
            "体液容量过多",
            "容量过负荷会加重肺淤血和氧合问题，但首优仍需结合循环灌注判断。",
            0.86,
        ))

    if is_asthma_case(case):
        outputs.append(specialty_output(
            "medication_safety_specialty_nurse_agent",
            "用药安全专科护士",
            "从雾化吸入、支气管舒张剂、糖皮质激素和心率反应角度独立审查护理计划。",
            "雾化治疗、药物反应、心率变化、吸入装置配合和不良反应",
            [{
                "label": "气体交换受损",
                "related_factors": ["支气管痉挛", "气道阻塞", "急性哮喘发作"],
                "risk_factors": [],
                "defining_characteristics": ["SpO2下降", "三凹征", "喘息", "说话断续"],
                "evidence": present_items(vital_value(case, "spo2", "SpO2 ", "%"), "雾化吸入支气管舒张剂", "双肺广泛哮鸣音"),
                "goals": ["雾化和氧疗后SpO2达到医嘱目标范围，喘息、三凹征和说话断续不加重"],
                "interventions": [
                    intervention("核对雾化药物、剂量、装置连接和吸入配合情况，观察心率、震颤和烦躁变化", 3, 2, 2, 3),
                    intervention("按医嘱使用糖皮质激素后观察呼吸功、SpO2和不良反应，及时记录治疗反应", 2, 2, 2, 2),
                ],
                "confidence": 0.84,
            }],
            ["用药安全应与氧合复评联动，记录雾化前后呼吸功和SpO2。", "心率明显增快或烦躁加重时需复核药物反应与缺氧程度。"],
            ["雾化后SpO2仍下降、心率显著增快、震颤明显、烦躁/意识改变或呼吸功增加。"],
            "气体交换受损",
            "哮喘急性发作的用药观察服务于改善氧合和防止呼吸衰竭。",
            0.84,
        ))
    elif is_dka_case(case):
        outputs.append(specialty_output(
            "medication_safety_specialty_nurse_agent",
            "用药安全专科护士",
            "从胰岛素泵、补钾、电解质复核和低血糖/脑水肿风险角度独立审查护理计划。",
            "胰岛素泵速、血糖下降速度、电解质、补钾和神经系统变化",
            [{
                "label": "有电解质失衡的危险",
                "related_factors": [],
                "risk_factors": ["DKA治疗过程中胰岛素使用", "低钾", "呕吐", "酸中毒纠正过程"],
                "defining_characteristics": [],
                "evidence": present_items(
                    lab_value(case, "potassium_mmol_l", "血钾", " mmol/L"),
                    lab_value(case, "blood_glucose_mmol_l", "血糖", " mmol/L"),
                    "胰岛素泵治疗准备",
                    "呕吐",
                ),
                "goals": ["治疗过程中血糖、电解质和血气按医嘱及时复核，无低钾、低血糖或意识恶化信号"],
                "interventions": [
                    intervention("核对胰岛素泵医嘱、泵速、通路和血糖复测时间，记录血糖下降趋势", 3, 2, 2, 3),
                    intervention("关注血钾变化、补钾医嘱执行和心律风险，异常时及时报告", 3, 2, 2, 3),
                ],
                "confidence": 0.84,
            }],
            ["胰岛素和补钾安全必须与补液计划同步交接。", "血糖下降速度、低钾和意识变化需要写入复核触发点。"],
            ["血糖下降过快、低钾、心律异常、意识加深、头痛或呕吐加重。"],
            "体液不足",
            "用药安全支持DKA首优的容量与代谢稳定目标。",
            0.84,
        ))
    elif is_seizure_case(case):
        outputs.append(specialty_output(
            "medication_safety_specialty_nurse_agent",
            "用药安全专科护士",
            "从止惊药物准备、给药后呼吸抑制和意识复评角度独立审查护理计划。",
            "止惊药物、给药时机、呼吸抑制、SpO2和意识状态",
            [{
                "label": "有受伤的危险",
                "related_factors": [],
                "risk_factors": ["持续抽搐", "止惊药物使用后意识和呼吸变化", "气道分泌物增多"],
                "defining_characteristics": [],
                "evidence": present_items("遵医嘱准备止惊药物", "抽搐持续约8分钟", "意识不清", vital_value(case, "spo2", "SpO2 ", "%")),
                "goals": ["止惊药物使用前后安全防护持续有效，呼吸、SpO2和意识状态得到连续复评"],
                "interventions": [
                    intervention("核对止惊药物、剂量、给药途径和抢救准备，给药后重点观察呼吸抑制和SpO2变化", 3, 3, 2, 3),
                    intervention("记录抽搐控制时间、意识恢复情况和再次抽搐风险，交接未达标处理", 3, 2, 2, 3),
                ],
                "confidence": 0.82,
            }],
            ["止惊药物安全应服务于防继发损伤和气道安全。", "给药后呼吸抑制风险必须写入复评。"],
            ["呼吸变慢、SpO2下降、意识不恢复、抽搐反复或出现外伤。"],
            "有受伤的危险",
            "止惊用药的安全观察与抽搐防护共同支持首优护理诊断。",
            0.82,
        ))
    elif case_has(case, ["米力农", "血管活性"]) or (is_cardiac_case(case) and case_has(case, ["药", "钾", "potassium"])):
        outputs.append(specialty_output(
            "medication_safety_specialty_nurse_agent",
            "用药安全专科护士",
            "从血管活性药物、强心药、电解质和静脉通路安全角度独立审查护理计划。",
            "药物泵速、用药反应、电解质和静脉通路",
            [{
                "label": "有心输出量减少的危险",
                "related_factors": [],
                "risk_factors": ["血管活性药物使用", "暴发性心肌炎", "低钾相关心律失常风险"],
                "defining_characteristics": [],
                "evidence": present_items(
                    "遵医嘱使用米力农及血管活性药物",
                    lab_value(case, "potassium_mmol_l", "血钾", " mmol/L"),
                    "频发室性早搏",
                ),
                "goals": ["本班内药物泵速、通路标识和用药反应记录完整，心律失常无进一步加重"],
                "interventions": [
                    intervention("核对血管活性药物泵速、浓度、通路标识和交接记录", 3, 2, 2, 3),
                    intervention("关注血钾变化与心律失常风险之间的关联，异常时及时报告", 2, 2, 2, 3),
                ],
                "confidence": 0.82,
            }],
            ["用药安全应写入护理措施，而不只作为医嘱背景。", "交接班需明确血管活性药物泵速、通路和反应。"],
            ["药物外渗、心律失常增加、血压对药物反应不稳定或电解质异常加重。"],
            "有心输出量减少的危险",
            "血管活性药物和低钾线索会放大心律失常与低心排风险。",
            0.82,
        ))

    if case_has(case, ["担心", "焦虑", "家属", "母亲", "家庭"]):
        outputs.append(specialty_output(
            "family_education_specialty_nurse_agent",
            "心理/家庭教育护士",
            "从家属焦虑、病情解释和共同观察角度独立补充护理诊断。",
            "家属理解、焦虑反应、共同观察和告知一致性",
            [{
                "label": "焦虑",
                "related_factors": ["病情进展快", "家属对心脏骤停风险担忧"],
                "risk_factors": [],
                "defining_characteristics": ["家属反复询问预后和是否会心脏骤停", "母亲陪护并明显担心"],
                "evidence": present_items(case.get("family_context")),
                "goals": ["本班内家属能复述需要立即呼叫护士的危险信号，焦虑表达较前可被安抚"],
                "interventions": [
                    intervention("用简明语言解释监护、氧疗、限液和抢救准备的目的", 1, 1, 1, 1),
                    intervention("告知家属出现胸闷气促加重、意识改变、发绀或监护报警时立即呼叫护士", 2, 1, 1, 2),
                ],
                "confidence": 0.76,
            }],
            ["家庭教育内容应与抢救准备、监护报警和观察触发点一致。", "家属焦虑不应排在生命安全问题之前。"],
            ["家属极度焦虑影响治疗配合，或无法理解需要立即呼叫护士的危险信号。"],
            "有心输出量减少的危险",
            "家庭教育重要但不应覆盖循环灌注和氧合问题的首优地位。",
            0.76,
        ))

    if case_has(case, ["发热", "感染", "肺炎", "crp"]):
        outputs.append(specialty_output(
            "infection_fever_specialty_nurse_agent",
            "感染/发热管理专科护士",
            "从发热、感染进展和舒适护理角度独立补充护理诊断。",
            "体温、感染症状、退热反应和液体摄入",
            [{
                "label": "体温过高",
                "related_factors": ["感染或炎症反应"],
                "risk_factors": [],
                "defining_characteristics": ["体温升高", "发热"],
                "evidence": present_items(vital_value(case, "temperature", "体温", "℃"), "发热"),
                "goals": ["本班内体温按医嘱处理后下降或不再继续升高，患儿舒适度改善"],
                "interventions": [
                    intervention("按医嘱监测体温变化，观察退热处理后反应和出汗、寒战情况", 2, 1, 1, 2),
                    intervention("鼓励或协助适量摄入液体，结合病情记录发热期间出入量变化", 1, 1, 1, 1),
                ],
                "confidence": 0.78,
            }],
            ["发热护理不能覆盖低氧、循环灌注等生命安全问题的优先级。", "退热后需复评呼吸频率、心率和精神反应。"],
            ["持续高热、精神反应变差、呼吸加快或循环状态恶化。"],
            "气体交换受损" if case_has(case, ["低氧", "spo2", "气促", "肺炎"]) else "体温过高",
            "感染/发热需要复评，但首优应结合氧合和循环风险判断。",
            0.78,
        ))

    while len(outputs) < 3:
        output_index = len(outputs) + 1
        outputs.append(specialty_output(
            f"general_safety_specialty_nurse_agent_{output_index}",
            "综合安全复核护士",
            "从护理计划完整性、交接安全和未达标处理角度进行兜底复核。",
            "目标可测量、措施可执行、评价可追踪和交接清晰",
            [{
                "label": "气体交换受损" if case_has(case, ["低氧", "spo2", "气促", "肺炎"]) else "有感染的危险",
                "related_factors": ["病例存在需要持续复核的急性护理风险"],
                "risk_factors": ["儿童", "病情变化需连续观察"],
                "defining_characteristics": as_list(case.get("symptoms"))[:3],
                "evidence": as_list(case.get("symptoms"))[:3] or ["病例资料提示需持续护理复核"],
                "goals": ["下一次评估前护理目标、措施和评价记录完整，异常变化可及时上报"],
                "interventions": [intervention("交接班时复核首优诊断、观察指标、未达标处理和需立即上报的触发点", 2, 2, 1, 2)],
                "confidence": 0.7,
            }],
            ["确保每项护理计划都有目标、措施、评价和上报触发点。"],
            ["目标无法评价、措施缺乏责任人或交接信息不完整。"],
            "气体交换受损" if case_has(case, ["低氧", "spo2", "气促", "肺炎"]) else "有感染的危险",
            "综合安全复核不覆盖专科判断，只用于补齐闭环质量。",
            0.7,
        ))

    return outputs


def priority_signal_score(diagnosis: dict[str, Any]) -> tuple[float, list[str]]:
    text = joined_text(
        diagnosis.get("label"),
        diagnosis.get("related_factors"),
        diagnosis.get("risk_factors"),
        diagnosis.get("defining_characteristics"),
        diagnosis.get("evidence"),
        diagnosis.get("interventions"),
    )
    weighted_signals = [
        ("心输出量", 38, "循环灌注/心输出量风险"),
        ("低血压", 30, "低血压"),
        ("休克", 34, "休克风险"),
        ("乳酸", 18, "组织灌注不足线索"),
        ("毛细血管", 16, "末梢循环异常"),
        ("心律失常", 28, "严重心律失常风险"),
        ("室早", 24, "室性心律失常线索"),
        ("室速", 30, "恶性心律失常风险"),
        ("气体交换", 34, "氧合受损"),
        ("低氧", 28, "低氧风险"),
        ("spo2", 22, "氧饱和度异常"),
        ("气促", 14, "呼吸困难"),
        ("发绀", 18, "缺氧体征"),
        ("体液容量", 18, "容量管理风险"),
        ("体液不足", 38, "脱水/容量不足"),
        ("脱水", 32, "脱水风险"),
        ("高血糖", 24, "高血糖"),
        ("血糖", 16, "血糖异常"),
        ("尿酮", 20, "酮症线索"),
        ("酮症", 24, "酮症酸中毒"),
        ("酸中毒", 24, "代谢性酸中毒"),
        ("碳酸氢根", 18, "酸中毒指标"),
        ("低钾", 18, "低钾风险"),
        ("脑水肿", 28, "脑水肿风险"),
        ("皮肤黏膜干燥", 18, "脱水体征"),
        ("眼窝", 12, "脱水体征"),
        ("呕吐", 10, "体液丢失"),
        ("液体", 12, "液体平衡问题"),
        ("尿量", 14, "尿量变化"),
        ("有受伤的危险", 38, "抽搐继发损伤风险"),
        ("受伤", 22, "继发损伤风险"),
        ("抽搐", 36, "持续抽搐"),
        ("癫痫", 28, "癫痫/惊厥风险"),
        ("惊厥", 28, "惊厥风险"),
        ("意识不清", 22, "意识障碍"),
        ("牙关", 16, "抽搐防护线索"),
        ("阵挛", 16, "抽搐表现"),
        ("窒息", 26, "窒息风险"),
        ("分泌物", 14, "气道分泌物"),
        ("新生儿黄疸", 42, "新生儿黄疸"),
        ("胆红素", 36, "胆红素升高"),
        ("黄疸", 28, "黄疸进展"),
        ("蓝光", 20, "蓝光治疗安全"),
        ("胆红素脑病", 36, "胆红素脑病风险"),
        ("低效呼吸型态", 24, "呼吸型态异常"),
        ("哮喘", 24, "哮喘急性发作"),
        ("喘息", 18, "喘息"),
        ("支气管痉挛", 22, "支气管痉挛"),
        ("三凹征", 22, "呼吸费力"),
        ("哮鸣", 18, "哮鸣音"),
        ("呼气相", 14, "呼气受限"),
        ("活动耐受", 8, "活动耐受受限"),
    ]
    score = 0.0
    signals: list[str] = []
    for keyword, weight, label in weighted_signals:
        if keyword in text:
            score += weight
            signals.append(label)
    if "受损" in text or "减少" in text:
        score += 5
    if str(diagnosis.get("label", "")).startswith("有") and score < 45:
        score -= 4
    return max(score, 0), sorted(set(signals))


def care_priority_score(diagnosis: dict[str, Any]) -> tuple[float, list[str]]:
    signal_score, signals = priority_signal_score(diagnosis)
    quality_score = float(diagnosis.get("mean_quality_score", 0.5))
    support_count = float(diagnosis.get("support_count", 1))
    intervention_scores = [float(item.get("priority_score", 1)) for item in as_list(diagnosis.get("interventions")) if isinstance(item, dict)]
    intervention_score_max = max(intervention_scores) if intervention_scores else 1.0
    score = signal_score + quality_score * 10 + support_count * 4 + intervention_score_max * 4
    return round(score, 1), signals


def priority_level(rank: int, score: float) -> str:
    if rank == 1:
        return "首优"
    if score >= 70:
        return "高优先级"
    if score >= 45:
        return "中高优先级"
    if score >= 25:
        return "中优先级"
    return "常规优先级"


def detect_timeframe(goal: Any) -> str:
    text = str(goal)
    for marker in ["15-30分钟", "30分钟", "1小时", "2小时", "4小时", "6小时", "8小时", "12小时", "24小时", "48小时"]:
        if marker in text:
            return marker
    if "急性期" in text:
        return "急性期"
    if "住院" in text:
        return "住院期间"
    return "本班/下一次评估前"


def default_goals_for_label(label: str) -> list[str]:
    if "气体交换" in label or "低氧" in label:
        return ["2小时内SpO2达到医嘱目标范围，呼吸费力和发绀不加重。"]
    if "心输出量" in label or "灌注" in label:
        return ["本班内血压、心率、末梢循环、意识和尿量无进一步恶化。"]
    if "体液不足" in label:
        return ["补液过程中血压、心率、尿量、意识和脱水体征逐步稳定。"]
    if "体液" in label or "容量" in label:
        return ["24小时内出入量记录完整，液体平衡趋势可解释且无容量过负荷加重。"]
    if "电解质" in label:
        return ["治疗过程中血糖、电解质和血气按医嘱及时复核，无低钾或意识恶化信号。"]
    if "受伤" in label:
        return ["抢救/急性期患儿无跌落、碰撞、舌咬伤、误吸等继发损伤。"]
    if "新生儿黄疸" in label or "黄疸" in label:
        return ["蓝光治疗期间体温、水分状态和皮肤情况稳定，胆红素按医嘱复查且黄疸不继续明显加重。"]
    if "营养" in label or "喂养" in label:
        return ["24小时内喂养量、大小便次数和体重/水分状态记录完整，无脱水表现加重。"]
    if "活动" in label:
        return ["急性期减少不必要活动，护理操作中生命体征波动可控。"]
    return [f"围绕“{label}”建立可量化护理目标，并在下一次评估时复核达成情况。"]


def build_goal_entries(diagnosis: dict[str, Any]) -> list[dict[str, Any]]:
    goals = as_list(diagnosis.get("goals")) or default_goals_for_label(str(diagnosis.get("label", "")))
    entries = []
    for goal in goals:
        text = str(goal).strip()
        if not text:
            continue
        entries.append({
            "timeframe": detect_timeframe(text),
            "goal": text,
            "evaluation_criteria": f"按目标复评：{text}",
        })
    return entries


def infer_intervention_rationale(label: str, text: str) -> str:
    combined = f"{label} {text}"
    if "除颤" in combined or "抢救" in combined:
        return "保证高危心律失常或循环骤变时能够立即启动抢救。"
    if "心电" in combined or "室早" in combined or "室速" in combined:
        return "及早识别心律失常恶化和循环灌注改变。"
    if "血压" in combined or "毛细血管" in combined or "尿量" in combined:
        return "连续观察组织灌注和循环状态，支持及时升级处理。"
    if "氧" in combined or "spo2" in combined.lower() or "呼吸" in combined:
        return "改善氧合并及时发现呼吸支持不足。"
    if "出入量" in combined or "液体" in combined or "输液" in combined:
        return "减少容量过负荷或容量不足造成的二次风险。"
    if any(keyword in combined for keyword in ["血糖", "胰岛素", "电解质", "血钾", "酮", "酸中毒"]):
        return "动态识别代谢紊乱、低钾或治疗反应异常，支持安全纠正。"
    if any(keyword in combined for keyword in ["抽搐", "止惊", "侧卧", "舌咬伤", "跌落", "碰撞"]):
        return "减少抽搐相关继发损伤，并为气道和用药安全复评保留证据。"
    if any(keyword in combined for keyword in ["黄疸", "胆红素", "蓝光", "吸吮", "喂养"]):
        return "降低胆红素相关并发症风险，并维持蓝光治疗期间水分和营养安全。"
    if any(keyword in combined for keyword in ["雾化", "支气管", "哮喘", "喘息", "哮鸣"]):
        return "观察支气管痉挛缓解程度和用药反应，及时发现呼吸支持不足。"
    if "卧床" in combined or "活动" in combined:
        return "降低耗氧和心肌负荷，避免症状诱发或加重。"
    return "依据护理诊断证据执行，并根据患儿反应动态调整。"


def infer_intervention_specialty_roles(label: str, text: str) -> list[str]:
    combined = f"{label} {text}"
    roles = ["责任护士"]
    if any(keyword in combined for keyword in ["心电", "心输出量", "血压", "除颤", "室早", "室速"]):
        roles.append("心血管/CCU专科护士")
    if any(keyword in combined.lower() for keyword in ["氧", "spo2", "呼吸", "气体交换"]):
        roles.append("呼吸支持专科护士")
    if any(keyword in combined for keyword in ["液体", "出入量", "尿量", "输液"]):
        roles.append("液体管理专科护士")
    if any(keyword in combined for keyword in ["药", "米力农", "血管活性", "钾"]):
        roles.append("用药安全专科护士")
    if any(keyword in combined for keyword in ["血糖", "酮", "酸中毒", "胰岛素", "电解质"]):
        roles.append("内分泌/代谢专科护士")
    if any(keyword in combined for keyword in ["抽搐", "癫痫", "惊厥", "止惊", "受伤"]):
        roles.append("神经急症专科护士")
    if any(keyword in combined for keyword in ["新生儿", "黄疸", "胆红素", "蓝光"]):
        roles.append("新生儿专科护士")
    if any(keyword in combined for keyword in ["喂养", "吸吮", "吃奶", "营养"]):
        roles.append("营养/喂养专科护士")
    return sorted(set(roles))


def build_intervention_entries(diagnosis: dict[str, Any]) -> list[dict[str, Any]]:
    label = str(diagnosis.get("label", ""))
    interventions = as_list(diagnosis.get("interventions"))
    if not interventions:
        interventions = rank_interventions([f"围绕“{label}”补充具体、可执行并可评价的护理措施。"])
    entries = []
    for index, item in enumerate(interventions, 1):
        text = str(item.get("text", item)) if isinstance(item, dict) else str(item)
        text = text.strip()
        if not text:
            continue
        priority_score = item.get("priority_score") if isinstance(item, dict) else None
        entries.append({
            "rank": item.get("rank", index) if isinstance(item, dict) else index,
            "measure": text,
            "priority_score": priority_score if priority_score is not None else round(intervention_score(item), 3),
            "rationale": infer_intervention_rationale(label, text),
            "specialty_roles": infer_intervention_specialty_roles(label, text),
            "evaluation_focus": "观察措施后生命体征、症状、检查指标或家属/患儿反馈是否向护理目标改善。",
        })
    return entries


def build_evaluation_entries(diagnosis: dict[str, Any], goals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    label = str(diagnosis.get("label", ""))
    evidence = as_list(diagnosis.get("evidence"))
    entries = []
    for goal in goals:
        entries.append({
            "target": goal.get("goal"),
            "timeframe": goal.get("timeframe"),
            "current_status": "待复评",
            "evaluation_method": "结合生命体征趋势、症状变化、出入量/检查结果和护理记录进行目标达成评价。",
            "not_met_action": "若未达标或出现恶化信号，立即报告医生并由护士长/专科护士复核护理计划。",
        })
    if not entries:
        entries.append({
            "target": f"复评“{label}”相关护理问题。",
            "timeframe": "下一次护理评估前",
            "current_status": "待复评",
            "evaluation_method": f"重点复查病例证据：{'；'.join(str(item) for item in evidence[:3])}。",
            "not_met_action": "补充证据并重新排序护理诊断优先级。",
        })
    return entries


def build_priority_rationale(diagnosis: dict[str, Any], rank: int, signals: list[str]) -> str:
    signal_text = "、".join(signals[:4]) if signals else "病例证据与护理措施相关性"
    base = (
        f"依据{signal_text}、支持Agent数{diagnosis.get('support_count')}、"
        f"平均质量评分{diagnosis.get('mean_quality_score')}和干预紧急度综合排序。"
    )
    if rank == 1:
        return f"首优原因：该诊断最直接关联患儿当前生命安全或病情快速恶化风险；{base}"
    return base


def build_nursing_care_plan(final_diagnoses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored = []
    for diagnosis in final_diagnoses:
        score, signals = care_priority_score(diagnosis)
        scored.append((score, signals, diagnosis))
    scored.sort(key=lambda item: item[0], reverse=True)

    care_plan: list[dict[str, Any]] = []
    for rank, (score, signals, diagnosis) in enumerate(scored, 1):
        goals = build_goal_entries(diagnosis)
        interventions = build_intervention_entries(diagnosis)
        evaluation = build_evaluation_entries(diagnosis, goals)
        level = priority_level(rank, score)
        rationale = build_priority_rationale(diagnosis, rank, signals)
        diagnosis["care_priority_rank"] = rank
        diagnosis["care_priority_level"] = level
        diagnosis["care_priority_score"] = score
        diagnosis["care_priority_rationale"] = rationale
        care_plan.append({
            "rank": rank,
            "priority_level": level,
            "priority_score": score,
            "diagnosis": diagnosis.get("label"),
            "diagnosis_type": "风险型" if str(diagnosis.get("label", "")).startswith("有") else "问题型/综合判断",
            "priority_rationale": rationale,
            "supporting_agents": diagnosis.get("supporting_agents"),
            "evidence": diagnosis.get("evidence"),
            "related_or_risk_factors": diagnosis.get("related_factors") or diagnosis.get("risk_factors"),
            "goals": goals,
            "interventions": interventions,
            "evaluation": evaluation,
            "human_review_focus": "核对NANDA-I名称、证据充分性、目标可测量性和措施安全性。",
        })
    return care_plan


def build_primary_nursing_diagnosis(care_plan: list[dict[str, Any]]) -> dict[str, Any]:
    if not care_plan:
        return {}
    first = care_plan[0]
    return {
        "label": first.get("diagnosis"),
        "rank": first.get("rank"),
        "priority_level": first.get("priority_level"),
        "priority_score": first.get("priority_score"),
        "priority_rationale": first.get("priority_rationale"),
        "key_evidence": as_list(first.get("evidence"))[:5],
        "first_line_actions": [item.get("measure") for item in as_list(first.get("interventions"))[:3] if isinstance(item, dict)],
        "evaluation_focus": [item.get("target") for item in as_list(first.get("evaluation"))[:2] if isinstance(item, dict)],
    }


def related_plan_labels(care_plan: list[dict[str, Any]], keywords: list[str]) -> list[str]:
    labels = []
    for item in care_plan:
        text = joined_text(item.get("diagnosis"), item.get("evidence"), item.get("related_or_risk_factors"), item.get("interventions"))
        if any(keyword.lower() in text for keyword in keywords):
            labels.append(str(item.get("diagnosis")))
    return labels[:4]


def infer_specialty_perspectives(case: dict[str, Any], care_plan: list[dict[str, Any]]) -> list[dict[str, Any]]:
    case_text = joined_text(case)
    perspectives: list[dict[str, Any]] = []

    def add(specialty: str, focus: str, keywords: list[str], angle: str, recommendations: list[str], triggers: list[str]) -> None:
        if any(item.get("specialty") == specialty for item in perspectives):
            return
        perspectives.append({
            "specialty": specialty,
            "focus": focus,
            "assessment_angle": angle,
            "related_diagnoses": related_plan_labels(care_plan, keywords),
            "recommendations": recommendations,
            "escalation_triggers": triggers,
        })

    if is_pediatric_case(case):
        add(
            "儿科专科护士",
            "儿童病情变化、沟通配合和家庭照护",
            ["儿童", "患儿", "家属", "活动", "气促"],
            "从年龄、发育水平、家属焦虑、症状表达能力和安全约束角度审查护理计划。",
            ["使用适合儿童的解释方式，减少不必要刺激。", "将家属焦虑和照护配合作为护理计划的一部分记录。"],
            ["意识改变", "哭闹/烦躁明显加重", "家属无法配合治疗或观察"],
        )
    if is_neonatal_jaundice_case(case):
        add(
            "新生儿专科护士",
            "新生儿黄疸、蓝光治疗安全和胆红素脑病风险",
            ["新生儿黄疸", "黄疸", "胆红素", "蓝光"],
            "从胎龄/日龄、黄疸进展、胆红素水平、蓝光护理和神经反应角度审查护理计划。",
            ["明确蓝光治疗期间眼部/会阴保护、体温、水分状态和皮肤观察。", "将嗜睡、吸吮减弱、尖叫、肌张力改变列为升级触发点。"],
            ["胆红素继续升高", "嗜睡加重", "吸吮明显减弱", "肌张力异常"],
        )
    if is_dka_case(case):
        add(
            "内分泌/代谢专科护士",
            "DKA代谢紊乱、血糖、电解质和脑水肿风险",
            ["体液不足", "血糖", "酮", "酸中毒", "电解质", "低钾"],
            "从血糖下降速度、酸中毒纠正、电解质复核、补液节奏和意识变化角度审查护理计划。",
            ["补液、胰岛素和电解质复核应在同一护理计划中联动。", "意识状态变化、头痛呕吐和血糖下降过快需作为脑水肿警示信号。"],
            ["意识加深", "血糖下降过快", "低钾", "尿量不足", "头痛或呕吐加重"],
        )
    if is_seizure_case(case):
        add(
            "神经急症专科护士",
            "持续抽搐、意识状态、继发损伤和气道保护",
            ["受伤", "抽搐", "癫痫", "意识", "分泌物", "止惊"],
            "从抽搐持续时间、体位安全、继发损伤防护、气道清理和止惊药物反应角度审查护理计划。",
            ["首轮措施应包含侧卧安全体位、保护头部肢体、移除危险物和记录抽搐表现。", "止惊药物使用后必须复评呼吸抑制、SpO2和意识恢复。"],
            ["抽搐持续或反复", "SpO2下降", "意识不恢复", "误吸或外伤迹象"],
        )
    if has_feeding_risk(case) or is_neonatal_jaundice_case(case):
        if is_neonatal_jaundice_case(case):
            nutrition_focus = "摄入不足、吸吮能力、大小便和体重趋势"
            nutrition_keywords = ["营养", "喂养", "吸吮", "吃奶", "体重", "大小便"]
            nutrition_angle = "从喂养量、吸吮、呕吐/溢奶、大小便、体重和水分状态角度审查支持性护理计划。"
            nutrition_recommendations = ["喂养评价需记录量、次数、耐受和大小便。", "蓝光治疗期间需同步关注体温、水分状态和皮肤完整性。"]
            nutrition_triggers = ["吸吮明显减弱", "尿量减少", "体重下降", "呕吐频繁", "精神反应变差"]
        else:
            nutrition_focus = "经口摄入、肠内营养耐受、体重趋势和重症恢复期代谢需求"
            nutrition_keywords = ["营养", "经口", "鼻饲", "肠内营养", "体重", "摄入量"]
            nutrition_angle = "从经口进食、鼻饲/肠内营养耐受、胃肠反应、体重趋势和营养指标角度审查支持性护理计划。"
            nutrition_recommendations = ["营养评价需记录经口和肠内营养摄入量、耐受情况、体重趋势及相关营养指标。", "重症感染恢复期应把营养支持与感染控制、手术引流和康复活动需求联动复评。"]
            nutrition_triggers = ["持续呕吐或腹胀", "摄入量明显不足", "体重下降", "低血糖或电解质紊乱", "营养支持中断"]
        add(
            "营养/喂养专科护士",
            nutrition_focus,
            nutrition_keywords,
            nutrition_angle,
            nutrition_recommendations,
            nutrition_triggers,
        )
    if is_cardiac_case(case):
        add(
            "心血管/CCU专科护士",
            "循环灌注、心律失常和心功能恶化风险",
            ["心输出量", "心律", "血压", "乳酸", "毛细血管", "尿量", "除颤"],
            "从血流动力学、心电事件、血管活性药物反应和抢救准备角度审查首优诊断。",
            ["持续趋势化记录心率、血压、末梢循环、尿量和心电事件。", "确保护理计划包含除颤仪、抢救药品和静脉通路可用性检查。"],
            ["持续低血压", "室速/室颤或频发室早增加", "尿量进一步减少", "乳酸升高"],
        )
    if is_low_oxygen_case(case):
        add(
            "呼吸支持专科护士",
            "氧合、呼吸功和肺淤血相关风险",
            ["气体交换", "低氧", "spo2", "呼吸", "发绀", "湿啰音"],
            "从氧疗反应、呼吸费力、肺部体征和升级呼吸支持触发点角度审查护理措施。",
            ["明确SpO2目标范围和氧疗后复评时间。", "观察呼吸频率、三凹征、口唇颜色和肺部湿啰音变化。"],
            ["SpO2持续低于医嘱目标", "呼吸功增加", "发绀加重", "意识反应变差"],
        )
    if any(keyword in case_text for keyword in ["液体", "出入量", "尿量", "nt_pro_bnp", "肺淤血", "水肿", "补液", "脱水"]):
        add(
            "液体管理专科护士",
            "容量平衡、尿量趋势和肺淤血",
            ["体液", "容量", "出入量", "尿量", "液体", "肺淤血"],
            "从液体限制、输液速度、尿量趋势和肺部淤血变化角度审查护理计划。",
            ["建立每小时尿量和总出入量趋势。", "交接班重点交接输液速度、液体限制目标和容量过负荷信号。"],
            ["尿量持续减少", "湿啰音增多", "体重快速增加", "气促加重"],
        )
    if any(keyword in case_text for keyword in ["米力农", "血管活性", "药", "钾", "potassium", "胰岛素", "雾化", "支气管舒张剂", "糖皮质激素", "止惊"]):
        add(
            "用药安全专科护士",
            "高风险药物、泵速、电解质和治疗反应相关安全",
            ["药", "米力农", "血管活性", "钾", "心律", "胰岛素", "雾化", "止惊"],
            "从药物核对、泵速/剂量、用药反应、电解质、呼吸抑制或心率变化角度审查措施。",
            ["核对药物名称、剂量、泵速/给药途径、通路标识和复评时间。", "把用药后生命体征、意识、SpO2和电解质变化写入交接重点。"],
            ["药物外渗", "心律失常增加", "低钾或低血糖", "呼吸抑制", "用药后病情未改善"],
        )
    if any(keyword in case_text for keyword in ["担心", "焦虑", "家属", "母亲", "家庭"]):
        add(
            "心理/家庭教育护士",
            "家属焦虑、病情解释和共同观察",
            ["家属", "焦虑", "家庭", "配合"],
            "从家属理解程度、焦虑反应、共同观察能力和告知一致性角度补充护理计划。",
            ["用简明语言解释监护、氧疗、限液和抢救准备的目的。", "告知家属需要立即呼叫护士的症状变化。"],
            ["家属极度焦虑影响配合", "反复误解治疗目标", "患儿突发胸闷气促或意识改变"],
        )

    while len(perspectives) < 3:
        add(
            f"综合护理视角{len(perspectives) + 1}",
            "护理计划完整性与交接安全",
            ["护理", "评估", "目标", "措施"],
            "从目标可测量、措施可执行、评价可追踪和交接清晰度角度补充审查。",
            ["确保每项诊断均有目标、措施和评价标准。"],
            ["目标无法评价", "措施缺乏执行责任", "交接信息不完整"],
        )
    return perspectives


def find_plan(care_plan: list[dict[str, Any]], label: str | None) -> dict[str, Any] | None:
    if not label:
        return None
    for item in care_plan:
        if item.get("diagnosis") == label:
            return item
    return None


def head_nurse_target_label(case: dict[str, Any], care_plan: list[dict[str, Any]], specialty_agent_outputs: list[dict[str, Any]]) -> str | None:
    if is_neonatal_jaundice_case(case) and find_plan(care_plan, "新生儿黄疸"):
        return "新生儿黄疸"
    if is_dka_case(case) and find_plan(care_plan, "体液不足"):
        return "体液不足"
    if is_seizure_case(case) and find_plan(care_plan, "有受伤的危险"):
        return "有受伤的危险"
    if is_asthma_case(case) and find_plan(care_plan, "气体交换受损"):
        return "气体交换受损"

    high_risk_cardiac = case_has(case, ["低血压", "乳酸", "毛细血管", "室早", "室速", "心功能", "心肌炎", "血管活性"])
    if high_risk_cardiac and find_plan(care_plan, "有心输出量减少的危险"):
        return "有心输出量减少的危险"

    recommendations = Counter()
    for output in specialty_agent_outputs:
        label = (output.get("priority_recommendation") or {}).get("label")
        if label and find_plan(care_plan, label):
            recommendations[label] += 1
    if recommendations:
        return recommendations.most_common(1)[0][0]
    if care_plan:
        return care_plan[0].get("diagnosis")
    return None


def build_arbitration_intensity(
    case: dict[str, Any],
    complexity: dict[str, Any],
    agreement: dict[str, Any],
    strategy: str,
) -> dict[str, Any]:
    agreement_index = float(agreement.get("agreement_index") or 0)
    complexity_score = float(complexity.get("score") or 0)
    drivers = list(as_list(complexity.get("drivers")))
    score = complexity_score * 0.55 + (1 - agreement_index) * 0.25

    if strategy == "仲裁策略":
        score += 0.12
        drivers.append("自适应策略进入仲裁")
    elif strategy == "多数投票并提示复核":
        score += 0.06
        drivers.append("低一致性需复核")

    critical_keywords = ["低血压", "休克", "乳酸", "室速", "室颤", "血管活性", "尿量减少", "意识不清", "窒息"]
    if case_has(case, critical_keywords):
        score += 0.10
        drivers.append("存在急危重升级信号")
    if is_dka_case(case) or is_seizure_case(case) or is_neonatal_jaundice_case(case):
        score += 0.05
        drivers.append("专病安全风险需人工复核")

    score = clamp(score)
    if score >= 0.72 or complexity.get("tier") == "critical":
        tier = "enhanced"
        label = "强化仲裁"
        review_frequency = "急性期每班至少1次护士长/专科护士复核，病情波动时即时复核。"
        required_actions = [
            "护士长复核首优护理诊断、目标、首要措施和未达标处理。",
            "专科护士复核高危监测指标、抢救准备和用药/液体安全边界。",
            "责任护士在交接班中单独交接高危信号和仲裁结论。",
        ]
    elif score >= 0.45 or complexity.get("tier") == "high":
        tier = "standard"
        label = "标准仲裁"
        review_frequency = "本班内完成护士长复核；指标恶化或目标未达成时提前复核。"
        required_actions = [
            "护士长复核首优护理诊断与专科Agent建议是否一致。",
            "责任护士按评价标准记录目标达成情况和未达标处理。",
        ]
    else:
        tier = "routine"
        label = "常规复核"
        review_frequency = "按病区常规交接班复核；出现新高危信号时升级。"
        required_actions = [
            "责任护士完成护理计划闭环记录。",
            "护士长抽查首优诊断、目标和评价标准是否完整。",
        ]

    escalation_triggers = [
        "生命体征持续恶化或出现新的急危重信号。",
        "首优护理目标未达标且经常规处理无改善。",
        "多Agent输出与责任护士评估出现关键分歧。",
    ]
    unique_drivers: list[str] = []
    for driver in drivers:
        text = str(driver)
        if text and text not in unique_drivers:
            unique_drivers.append(text)

    return {
        "tier": tier,
        "label": label,
        "score": round(score, 3),
        "drivers": unique_drivers or ["常规质量复核。"],
        "required_actions": required_actions,
        "review_frequency": review_frequency,
        "escalation_triggers": escalation_triggers,
        "source": "deterministic_arbitration_intensity_rule",
    }


def build_head_nurse_arbitration(
    case: dict[str, Any],
    complexity: dict[str, Any],
    agreement: dict[str, Any],
    strategy: str,
    care_plan: list[dict[str, Any]],
    primary: dict[str, Any],
    specialty_agent_outputs: list[dict[str, Any]],
) -> dict[str, Any]:
    intensity = build_arbitration_intensity(case, complexity, agreement, strategy)
    trigger_reason = []
    if complexity.get("score", 0) >= 0.67:
        trigger_reason.append(f"病例复杂度为{complexity.get('level')}（{complexity.get('score')}）。")
    if agreement.get("agreement_index", 1) < 0.75:
        trigger_reason.append(f"多Agent一致性指数为{agreement.get('agreement_index')}，需要仲裁。")
    if strategy == "仲裁策略":
        trigger_reason.append("自适应策略已选择仲裁策略。")
    if case_has(case, ["低血压", "乳酸", "室早", "室速", "低氧", "血管活性", "尿量减少"]):
        trigger_reason.append("存在循环、氧合或休克相关高危信号。")
    if is_dka_case(case):
        trigger_reason.append("存在DKA相关脱水、酸中毒、电解质或脑水肿风险，需要护士长复核。")
    if is_seizure_case(case):
        trigger_reason.append("存在持续抽搐、意识不清、继发损伤或气道风险，需要护士长复核。")
    if is_neonatal_jaundice_case(case):
        trigger_reason.append("存在新生儿黄疸、胆红素升高或蓝光治疗安全风险，需要护士长复核。")
    if not trigger_reason:
        trigger_reason.append("常规护士长复核。")
    trigger_reason.append(f"护士长复核强度为{intensity.get('label')}（{intensity.get('score')}）。")

    target_label = head_nurse_target_label(case, care_plan, specialty_agent_outputs)
    current_label = primary.get("label")
    decision = "确认首优护理诊断" if target_label == current_label else "覆盖首优护理诊断"
    target_plan = find_plan(care_plan, target_label)
    target_evidence = as_list(target_plan.get("evidence"))[:5] if target_plan else []

    accepted = []
    deferred = []
    priority_specialties = {
        "心血管/CCU专科护士",
        "呼吸支持专科护士",
        "液体管理专科护士",
        "用药安全专科护士",
        "内分泌/代谢专科护士",
        "神经急症专科护士",
        "新生儿专科护士",
        "营养/喂养专科护士",
    }
    for output in specialty_agent_outputs:
        recommendation = output.get("priority_recommendation") or {}
        item = {
            "specialty": output.get("specialty"),
            "recommendation": recommendation.get("label"),
            "rationale": recommendation.get("rationale"),
        }
        if recommendation.get("label") == target_label or output.get("specialty") in priority_specialties:
            accepted.append(item)
        else:
            deferred.append({**item, "defer_reason": "作为教育/支持性问题保留，但不提升为首优护理诊断。"})

    safety_notes = []
    for output in specialty_agent_outputs:
        for alert in as_list(output.get("safety_alerts")):
            if alert not in safety_notes:
                safety_notes.append(str(alert))

    revision_actions = [
        f"{decision}：{target_label}。",
        "将专科Agent安全警示写入护理计划复核重点。",
        "将护士长仲裁结论写入首优护理诊断和Word报告。",
    ]
    if target_plan:
        revision_actions.append(f"围绕“{target_label}”强化关键证据、首要措施和未达标处理。")

    required_review = [
        "责任护士需结合实时生命体征复核首优护理诊断。",
        "若血压、心律、SpO2、尿量或意识状态恶化，需立即报告医生并启动护士长/专科护士复核。",
    ]
    if strategy == "仲裁策略":
        required_review.append("因当前为仲裁策略，最终护理计划不得自动替代人工临床判断。")
    required_review.extend(as_list(intensity.get("required_actions")))

    return {
        "trigger_reason": trigger_reason,
        "review_summary": f"护士长依据复杂度、一致性、专科Agent建议和急危重优先原则，按{intensity.get('label')}执行复核，并{decision}。",
        "arbitration_intensity": intensity,
        "primary_diagnosis_decision": {
            "decision": decision,
            "label": target_label,
            "previous_label": current_label,
            "rationale": "优先处理直接关联生命安全、循环灌注、氧合和病情快速恶化的护理问题。",
            "key_evidence": target_evidence,
        },
        "accepted_specialty_recommendations": accepted or [{"message": "未形成可采纳的专科建议。"}],
        "rejected_or_deferred_recommendations": deferred or [{"message": "暂无延后建议；所有专科建议均作为复核参考。"}],
        "revision_actions": revision_actions,
        "required_human_review": required_review,
        "safety_notes": safety_notes or ["未生成额外安全警示。"],
    }


def apply_head_nurse_arbitration(
    final_diagnoses: list[dict[str, Any]],
    care_plan: list[dict[str, Any]],
    primary: dict[str, Any],
    arbitration: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    applied_changes: list[str] = []
    decision = arbitration.get("primary_diagnosis_decision") or {}
    target_label = decision.get("label")

    target_index = next((index for index, item in enumerate(care_plan) if item.get("diagnosis") == target_label), None)
    if target_index is not None and target_index != 0:
        target_item = care_plan.pop(target_index)
        care_plan.insert(0, target_item)
        applied_changes.append(f"护士长将首优护理诊断调整为“{target_label}”。")
    elif target_label:
        applied_changes.append(f"护士长确认首优护理诊断为“{target_label}”。")

    for rank, item in enumerate(care_plan, 1):
        item["rank"] = rank
        item["priority_level"] = "首优" if rank == 1 else item.get("priority_level", "中优先级")
        if item.get("diagnosis") == target_label:
            item["head_nurse_review"] = {
                "decision": decision.get("decision"),
                "rationale": decision.get("rationale"),
                "arbitration_intensity": arbitration.get("arbitration_intensity"),
                "required_human_review": arbitration.get("required_human_review"),
                "safety_notes": arbitration.get("safety_notes"),
            }
            item["human_review_focus"] = "护士长已仲裁：重点复核生命体征趋势、首要措施执行情况和未达标处理。"

    rank_by_label = {item.get("diagnosis"): item.get("rank") for item in care_plan}
    for diagnosis in final_diagnoses:
        label = diagnosis.get("label")
        if label in rank_by_label:
            diagnosis["care_priority_rank"] = rank_by_label[label]
            diagnosis["care_priority_level"] = "首优" if rank_by_label[label] == 1 else diagnosis.get("care_priority_level")

    primary = build_primary_nursing_diagnosis(care_plan)
    primary["head_nurse_decision"] = decision
    applied_changes.append("已将护士长仲裁结论写入首优诊断、护理计划和复核提示。")
    return care_plan, primary, applied_changes


def build_trace() -> list[str]:
    return [
        "S1 病例信息输入与预处理",
        "S2 病例复杂度初步评估",
        "S3 多 AI 护士与多专科Agent并行诊断",
        "S4 诊断结果标准化",
        "S5 诊断质量多维度评估",
        "S6 诊断一致性分析",
        "S7 自适应协作策略选择与护士长仲裁",
        "S8 协作整合生成最终诊断",
        "S9 干预措施优先级排序",
        "S10 知识库学习与更新候选记录",
        "S11 生成并输出完整护理计划报告",
    ]


def collect_progress_events() -> list[dict[str, Any]]:
    stages = [
        ("读取病例资料", "完成病例信息载入与基本字段识别。"),
        ("核对NANDA标准诊断", "使用私有目录时执行标准诊断名称匹配；未接入时保守评分。"),
        ("识别病例类型与优先规则", "识别CCU低心排、DKA、癫痫、新生儿黄疸、哮喘/低氧等病例类型。"),
        ("生成多专科Agent独立输出", "根据病例风险生成儿科、CCU、呼吸、液体、用药、代谢、神经、新生儿或家庭教育Agent输出。"),
        ("执行多AI护士标准化", "将基础护士与专科Agent输出映射为统一护理诊断对象。"),
        ("计算病例复杂度", "依据症状、医学诊断、风险标记、生命体征和年龄因素评分。"),
        ("执行质量评分", "按完整性、逻辑一致性、知识匹配度和置信度评分。"),
        ("执行一致性分析", "比较诊断标签、因素、证据和干预措施一致性。"),
        ("选择协作策略", "依据复杂度和一致性选择快速认可、投票、加权融合或仲裁。"),
        ("生成完整护理计划", "为每个最终诊断生成护理目标、措施、评价和优先级说明。"),
        ("执行护士长仲裁", "审查首优诊断、专科建议、措施安全性和人工复核重点。"),
        ("应用迭代修正", "将护士长仲裁和专科安全提示写入护理计划。"),
        ("组织多专科护士视角", "根据病例风险补充儿科、CCU、呼吸、液体、用药或家庭教育角度。"),
        ("生成教学评分", "从证据、首优判断、干预执行、复评闭环和安全复核意识评价教学质量。"),
        ("生成最终报告数据", "输出最终诊断、首优护理诊断、护理计划、复核提示和S1-S11轨迹。"),
    ]
    return [
        {"step": index, "total": len(stages), "stage": stage, "status": "done", "message": message}
        for index, (stage, message) in enumerate(stages, 1)
    ]


def validate_report_quality(result: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    final_diagnoses = result.get("final_diagnoses", [])
    standardized = result.get("standardized_outputs", [])
    care_plan = result.get("nursing_care_plan", [])
    primary = result.get("primary_nursing_diagnosis", {})
    case_type_profile = result.get("case_type_profile", {})
    specialty_perspectives = result.get("specialty_perspectives", [])
    specialty_agent_outputs = result.get("specialty_agent_outputs", [])
    head_nurse_arbitration = result.get("head_nurse_arbitration", {})
    agreement = result.get("agreement_analysis", {}).get("agreement_index", 0)

    if not final_diagnoses:
        issues.append({"level": "high", "message": "未生成最终护理诊断。", "recommendation": "检查agent_outputs是否包含diagnoses。"})

    if not primary.get("label"):
        issues.append({"level": "high", "message": "未生成首优护理诊断。", "recommendation": "根据生命安全风险和护理优先级补充primary_nursing_diagnosis。"})

    if not case_type_profile.get("dominant_case_type"):
        issues.append({"level": "medium", "message": "未生成病例类型识别结果。", "recommendation": "补充case_type_profile以解释专科Agent触发和首优诊断规则。"})

    if not care_plan:
        issues.append({"level": "high", "message": "未生成完整护理计划。", "recommendation": "为每个最终护理诊断补充护理目标、护理措施和护理评价。"})
    elif len(care_plan) != len(final_diagnoses):
        issues.append({"level": "medium", "message": "护理计划数量与最终诊断数量不一致。", "recommendation": "检查nursing_care_plan与final_diagnoses的映射。"})

    if len(specialty_perspectives) < 3:
        issues.append({"level": "medium", "message": "多专科护士视角不足。", "recommendation": "根据病例风险补充儿科、重症、呼吸、用药、液体管理或家庭教育视角。"})

    if len(specialty_agent_outputs) < 3:
        issues.append({"level": "high", "message": "多专科Agent独立输出不足。", "recommendation": "生成至少3个deterministic_simulated_agent专科输出。"})

    if not head_nurse_arbitration:
        issues.append({"level": "high", "message": "缺少护士长仲裁。", "recommendation": "复杂或分歧病例需生成head_nurse_arbitration。"})

    for plan in care_plan:
        label = plan.get("diagnosis") or "未命名护理计划"
        if not plan.get("goals"):
            issues.append({"level": "high", "message": f"{label} 缺少护理目标。", "recommendation": "补充可观察、可复评的目标。"})
        if not plan.get("interventions"):
            issues.append({"level": "high", "message": f"{label} 缺少护理措施。", "recommendation": "补充具体、可执行的护理措施及依据。"})
        if not plan.get("evaluation"):
            issues.append({"level": "high", "message": f"{label} 缺少护理评价。", "recommendation": "补充评价时间、指标和未达标处理。"})

    if agreement < 0.5:
        issues.append({"level": "medium", "message": f"多Agent一致性偏低（{agreement}）。", "recommendation": "建议进入护士长仲裁或补充专科护士Agent。"})

    if result.get("selected_strategy") == "仲裁策略":
        issues.append({"level": "medium", "message": "当前策略为仲裁策略。", "recommendation": "在Word报告中突出人工复核和护士长评价。"})

    for diagnosis in standardized:
        quality = diagnosis.get("quality", {})
        label = diagnosis.get("label") or "未命名护理诊断"
        if quality.get("quality_score", 1) < 0.75:
            issues.append({"level": "medium", "message": f"{label} 综合质量评分偏低。", "recommendation": "补充证据、因素、目标或干预措施。"})
        if quality.get("knowledge_match", 1) < 0.6:
            issues.append({"level": "high", "message": f"{label} 未充分命中标准护理诊断目录。", "recommendation": "核对NANDA-I标准名称或标记为候选护理问题。"})
        if not diagnosis.get("evidence"):
            issues.append({"level": "high", "message": f"{label} 缺少病例证据。", "recommendation": "补充生命体征、检查或主诉依据。"})

    return issues


def build_revision_actions(result: dict[str, Any], issues: list[dict[str, Any]]) -> list[str]:
    actions = []
    arbitration = result.get("head_nurse_arbitration") or {}
    actions.extend(as_list(arbitration.get("revision_actions")))
    for issue in issues:
        recommendation = issue.get("recommendation")
        if recommendation and recommendation not in actions:
            actions.append(str(recommendation))
    return actions or ["继续维持当前护理计划，并在下一轮复核证据、措施和评价标准。"]


def build_remaining_risks(result: dict[str, Any], issues: list[dict[str, Any]]) -> list[str]:
    risks = []
    arbitration = result.get("head_nurse_arbitration") or {}
    risks.extend(as_list(arbitration.get("safety_notes")))
    for issue in issues:
        if issue.get("level") in {"high", "medium"}:
            risks.append(issue.get("message"))
    unique = []
    for risk in risks:
        text = str(risk)
        if text and text not in unique:
            unique.append(text)
    return unique or ["暂无额外结构性风险，仍需人工护士结合实时病情复核。"]


def build_iteration_feedback(result: dict[str, Any], iteration: int, max_iterations: int) -> dict[str, Any]:
    issues = validate_report_quality(result)
    revision_actions = build_revision_actions(result, issues)
    base_applied = as_list(result.get("applied_changes"))
    applied_changes = base_applied if iteration >= 2 else []
    if iteration == 1:
        stage = "初稿生成"
    elif iteration < max_iterations:
        stage = "质量审查与修正建议"
    else:
        stage = "最终版确认"

    return {
        "iteration": iteration,
        "stage": stage,
        "issue_count": len(issues),
        "issues": issues,
        "revision_actions": revision_actions,
        "applied_changes": applied_changes,
        "remaining_risks": build_remaining_risks(result, issues),
        "summary": "未发现明显结构问题。" if not issues else "发现需要关注的问题，已写入复核建议与应用修正。",
    }


def ratio_score(numerator: int, denominator: int, max_score: float) -> float:
    if denominator <= 0:
        return 0.0
    return clamp(numerator / denominator) * max_score


def teaching_dimension(
    dimension: str,
    label: str,
    score: float,
    max_score: int,
    rationale: str,
    suggestion: str,
) -> dict[str, Any]:
    bounded = round(clamp(score, 0, max_score), 1)
    return {
        "dimension": dimension,
        "label": label,
        "score": bounded,
        "max_score": max_score,
        "rationale": rationale,
        "improvement_suggestion": suggestion if bounded < max_score * 0.9 else "当前维度表现较完整，后续结合真实复评数据继续校准。",
    }


def teaching_grade(total_score: float) -> str:
    if total_score >= 90:
        return "优秀"
    if total_score >= 80:
        return "良好"
    if total_score >= 70:
        return "合格"
    return "需强化"


def build_teaching_evaluation(result: dict[str, Any]) -> dict[str, Any]:
    care_plan = result.get("nursing_care_plan") or []
    final_diagnoses = result.get("final_diagnoses") or []
    primary = result.get("primary_nursing_diagnosis") or {}
    case_type_profile = result.get("case_type_profile") or {}
    arbitration = result.get("head_nurse_arbitration") or {}
    ranked_interventions = result.get("ranked_interventions") or []
    iteration_log = result.get("iteration_log") or []

    plan_count = len(care_plan)
    evidence_count = sum(1 for item in care_plan if as_list(item.get("evidence")))
    factor_count = sum(1 for item in care_plan if as_list(item.get("related_or_risk_factors")))
    evidence_score = (
        ratio_score(evidence_count, plan_count, 9)
        + ratio_score(factor_count, plan_count, 5)
        + (3 if case_type_profile.get("detected_case_types") else 0)
        + (3 if result.get("standardized_outputs") else 0)
    )

    primary_score = 0.0
    primary_score += 4 if primary.get("label") else 0
    primary_score += 5 if primary.get("priority_rationale") else 0
    primary_score += 4 if as_list(primary.get("key_evidence")) else 0
    primary_score += 4 if primary.get("head_nurse_decision") else 0
    recommended = case_type_profile.get("recommended_primary_nursing_diagnosis")
    primary_score += 3 if recommended and primary.get("label") == recommended else 1.5 if recommended else 0

    interventions_total = sum(len(as_list(item.get("interventions"))) for item in care_plan)
    interventions_with_rationale = 0
    interventions_with_roles = 0
    interventions_with_focus = 0
    for item in care_plan:
        for intervention_item in as_list(item.get("interventions")):
            if isinstance(intervention_item, dict):
                interventions_with_rationale += 1 if intervention_item.get("rationale") else 0
                interventions_with_roles += 1 if intervention_item.get("specialty_roles") else 0
                interventions_with_focus += 1 if intervention_item.get("evaluation_focus") else 0
    intervention_score = (
        ratio_score(interventions_with_rationale, interventions_total, 7)
        + ratio_score(interventions_with_roles, interventions_total, 5)
        + ratio_score(interventions_with_focus, interventions_total, 5)
        + (3 if ranked_interventions else 0)
    )

    goals_count = sum(len(as_list(item.get("goals"))) for item in care_plan)
    goals_with_criteria = 0
    eval_count = 0
    eval_pending_count = 0
    eval_action_count = 0
    for item in care_plan:
        for goal in as_list(item.get("goals")):
            if isinstance(goal, dict) and goal.get("evaluation_criteria"):
                goals_with_criteria += 1
        for evaluation in as_list(item.get("evaluation")):
            eval_count += 1
            if isinstance(evaluation, dict):
                eval_pending_count += 1 if evaluation.get("current_status") == "待复评" else 0
                eval_action_count += 1 if evaluation.get("not_met_action") else 0
    evaluation_score = (
        ratio_score(goals_with_criteria, goals_count, 8)
        + ratio_score(eval_pending_count, eval_count, 5)
        + ratio_score(eval_action_count, eval_count, 5)
        + (2 if iteration_log else 0)
    )

    intensity = arbitration.get("arbitration_intensity") or {}
    safety_score = 0.0
    safety_score += 5 if arbitration.get("required_human_review") else 0
    safety_score += 4 if arbitration.get("safety_notes") else 0
    safety_score += 4 if intensity.get("tier") else 0
    safety_score += 3 if result.get("human_review_notes") else 0
    safety_score += 2 if result.get("progress_events") else 0
    safety_score += 2 if result.get("s1_s11_trace") else 0

    dimensions = [
        teaching_dimension(
            "evidence_completeness",
            "证据完整性",
            evidence_score,
            20,
            f"{evidence_count}/{plan_count}个护理计划含病例证据，{factor_count}/{plan_count}个计划含相关/危险因素。",
            "补齐每个护理诊断的病例证据、定义性特征或危险因素，并说明与病例类型的关系。",
        ),
        teaching_dimension(
            "primary_priority_reasoning",
            "首优判断",
            primary_score,
            20,
            f"首优诊断为“{primary.get('label', '未生成')}”，病例类型建议为“{recommended or '未生成'}”。",
            "补充首优诊断与生命安全、循环、氧合或专病风险之间的排序理由。",
        ),
        teaching_dimension(
            "intervention_executability",
            "干预可执行性",
            intervention_score,
            20,
            f"共{interventions_total}条干预，已检查依据、角色和评价关注点。",
            "为干预措施补充执行责任、依据、观察重点和优先级，避免只写笼统建议。",
        ),
        teaching_dimension(
            "evaluation_loop",
            "复评闭环",
            evaluation_score,
            20,
            f"共{goals_count}个目标、{eval_count}条评价记录，使用待复评和未达标处理保护真实性。",
            "为每个护理目标补充复评时间、评价标准和未达标处理路径。",
        ),
        teaching_dimension(
            "safety_review_awareness",
            "安全复核意识",
            safety_score,
            20,
            f"护士长仲裁强度为“{intensity.get('label', '未生成')}”，人工复核提示{len(as_list(result.get('human_review_notes')))}条。",
            "明确人工复核边界、升级触发点和教学/科研用途声明。",
        ),
    ]
    total = round(sum(item["score"] for item in dimensions), 1)
    improvement_suggestions = [
        str(item.get("improvement_suggestion"))
        for item in dimensions
        if float(item.get("score") or 0) < float(item.get("max_score") or 0) * 0.9
    ]
    if not improvement_suggestions:
        improvement_suggestions = ["当前报告结构完整，下一步可结合真实学习者反馈和人工评分继续校准。"]

    teaching_focus = [
        "训练学习者区分护理诊断与医学诊断。",
        "训练首优护理诊断排序，尤其是循环、氧合、抽搐、DKA和新生儿安全风险。",
        "训练护理目标、措施、评价和人工复核的闭环表达。",
    ]
    if final_diagnoses:
        teaching_focus.append(f"围绕{len(final_diagnoses)}个最终护理诊断进行分层讨论。")

    return {
        "total_score": total,
        "grade": teaching_grade(total),
        "dimensions": dimensions,
        "teaching_focus": teaching_focus,
        "improvement_suggestions": improvement_suggestions,
        "learner_feedback": f"本例教学评分为{total}分（{teaching_grade(total)}），重点关注首优诊断依据、护理措施可执行性和复评闭环。",
        "source": "deterministic_teaching_evaluation_rule",
    }


def run_pipeline(input_data: dict[str, Any], nanda_json: str | None = None) -> dict[str, Any]:
    case = input_data.get("case", {})
    agent_outputs = input_data.get("agent_outputs", [])
    nanda_labels = load_nanda_labels(nanda_json)

    case_type_profile = build_case_type_profile(case)
    specialty_agent_outputs = build_specialty_agent_outputs(case)
    all_agent_outputs = list(agent_outputs) + specialty_agent_outputs
    complexity = assess_case_complexity(case)
    standardized = standardize_outputs(all_agent_outputs)
    for diagnosis in standardized:
        diagnosis["quality"] = score_quality(diagnosis, nanda_labels)

    agreement = analyze_agreement(standardized)
    strategy = select_strategy(complexity, agreement)
    final_diagnoses = fuse_diagnoses(standardized, strategy)
    nursing_care_plan = build_nursing_care_plan(final_diagnoses)
    primary_nursing_diagnosis = build_primary_nursing_diagnosis(nursing_care_plan)
    head_nurse_arbitration = build_head_nurse_arbitration(
        case,
        complexity,
        agreement,
        strategy,
        nursing_care_plan,
        primary_nursing_diagnosis,
        specialty_agent_outputs,
    )
    nursing_care_plan, primary_nursing_diagnosis, applied_changes = apply_head_nurse_arbitration(
        final_diagnoses,
        nursing_care_plan,
        primary_nursing_diagnosis,
        head_nurse_arbitration,
    )
    specialty_perspectives = infer_specialty_perspectives(case, nursing_care_plan)
    ranked = rank_interventions([i for d in final_diagnoses for i in as_list(d.get("interventions"))])

    notes = []
    if strategy in {"仲裁策略", "多数投票并提示复核"}:
        notes.append("模型分歧或病例复杂度提示需要护士长/人工复核。")
    if not nanda_labels:
        notes.append("未接入 NANDA-I 私有目录，知识匹配度为保守估计。")
    if primary_nursing_diagnosis:
        notes.append(f"首优护理诊断为“{primary_nursing_diagnosis.get('label')}”，需由责任护士结合实时生命体征复核。")
    notes.extend(as_list(head_nurse_arbitration.get("required_human_review")))

    return {
        "case_id": case.get("case_id"),
        "case_type_profile": case_type_profile,
        "case_complexity": complexity,
        "specialty_agent_outputs": specialty_agent_outputs,
        "standardized_outputs": standardized,
        "agreement_analysis": agreement,
        "selected_strategy": strategy,
        "final_diagnoses": final_diagnoses,
        "primary_nursing_diagnosis": primary_nursing_diagnosis,
        "nursing_care_plan": nursing_care_plan,
        "specialty_perspectives": specialty_perspectives,
        "head_nurse_arbitration": head_nurse_arbitration,
        "applied_changes": applied_changes,
        "ranked_interventions": ranked,
        "human_review_notes": notes,
        "s1_s11_trace": build_trace(),
        "progress_events": collect_progress_events(),
    }


def run_iterative_pipeline(input_data: dict[str, Any], nanda_json: str | None = None, max_iterations: int = 3) -> dict[str, Any]:
    max_iterations = max(1, int(max_iterations))
    result = run_pipeline(input_data, nanda_json)
    iteration_log = []
    for iteration in range(1, max_iterations + 1):
        feedback = build_iteration_feedback(result, iteration, max_iterations)
        iteration_log.append(feedback)
        if not feedback["issues"] and iteration >= 2:
            break
    result["iteration_log"] = iteration_log
    result["quality_review"] = iteration_log[-1] if iteration_log else {"issues": []}
    result["teaching_evaluation"] = build_teaching_evaluation(result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="按专利流程融合多 AI 护士护理诊断输出。")
    parser.add_argument("--input", required=True, help="包含 case 和 agent_outputs 的 JSON 文件。")
    parser.add_argument("--out", required=True, help="输出 JSON 报告路径。")
    parser.add_argument("--nanda-json", help="私有 NANDA-I JSON 目录路径，可选。")
    parser.add_argument("--max-iterations", type=int, default=1, help="确定性质量审查迭代轮数。")
    parser.add_argument("--show-progress", action="store_true", help="在控制台显示阶段性进度提示。")
    args = parser.parse_args()

    result = run_iterative_pipeline(load_json(Path(args.input)), args.nanda_json, args.max_iterations)
    if args.show_progress:
        for event in result.get("progress_events", []):
            print(f"[{event['step']}/{event['total']}] {event['stage']} - {event['message']}")
        for item in result.get("iteration_log", []):
            print(f"[迭代{item['iteration']}] {item['stage']}：{item['summary']}")
    save_json(Path(args.out), result)
    print(f"已生成：{args.out}")
    print(f"策略：{result['selected_strategy']}")
    print(f"最终诊断数：{len(result['final_diagnoses'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
