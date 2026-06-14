# 结构化输出格式

本文件定义 AI医院护理多 Agent 平台的标准输出结构，用于代码、提示词、论文结果整理和专利实现说明。

## 输入对象

### case

```json
{
  "case_id": "demo-001",
  "age": 6,
  "sex": "男",
  "chief_complaint": "发热、咳嗽3天",
  "symptoms": ["发热", "咳嗽", "气促"],
  "medical_diagnoses": ["肺炎"],
  "vital_signs": {
    "temperature": 39.1,
    "spo2": 92,
    "heart_rate": 128,
    "respiratory_rate": 34
  },
  "risk_flags": ["低氧风险", "儿童"]
}
```

### agent_outputs

```json
[
  {
    "agent": "NurseA",
    "model": "DeepSeek",
    "diagnoses": [
      {
        "label": "气体交换受损",
        "related_factors": ["肺部感染", "通气/换气功能改变"],
        "risk_factors": [],
        "defining_characteristics": ["SpO2下降", "气促"],
        "evidence": ["SpO2 92%", "呼吸频率34次/分"],
        "goals": ["患儿氧饱和度维持在95%以上"],
        "interventions": [
          {
            "text": "监测SpO2和呼吸频率",
            "urgency": 3,
            "vital_sign_relevance": 3,
            "dependency": 1,
            "complication_prevention": 2
          }
        ],
        "confidence": 0.82
      }
    ]
  }
]
```

### expected_suite_checks

批量病例套件可在输入 JSON 顶层加入 `expected_suite_checks`，用于回归测试和持续迭代。该字段不参与护理诊断生成，只用于校验输出是否符合病例设计意图：

```json
{
  "expected_suite_checks": {
    "primary_nursing_diagnosis": "体液不足",
    "required_specialties": ["儿科专科护士", "内分泌/代谢专科护士", "液体管理专科护士"],
    "expected_case_types": ["dka_metabolic_dehydration"],
    "expected_dominant_case_type": "dka_metabolic_dehydration",
    "expected_complexity_tier": "high",
    "expected_arbitration_intensity": "enhanced",
    "expected_min_teaching_score": 95,
    "forbidden_case_types": ["asthma_respiratory_distress", "cardiac_ccu_low_output", "neonatal_jaundice"],
    "min_final_diagnosis_count": 3
  }
}
```

典型场景：DKA 可锁定 `体液不足`、`dka_metabolic_dehydration`、`high` 和 `enhanced`；新生儿黄疸可锁定 `新生儿黄疸`、`neonatal_jaundice`、`moderate` 和 `standard`。`forbidden_case_types` 用于防止低氧、发热等通用信号误触发不相干病例类型。

## 标准诊断对象

每个护理诊断至少包含：

- `label`：护理诊断名称。
- `related_factors`：问题型诊断的相关因素。
- `risk_factors`：风险型诊断的危险因素。
- `defining_characteristics`：定义性特征或诊断依据。
- `evidence`：病例证据。
- `goals`：护理目标。
- `interventions`：护理措施。
- `confidence`：模型输出置信度，可为空。
- `quality_score`：质量评分，由脚本或评价模块生成。

## 输出对象

专利对齐管线输出应包含：

- `case_complexity`：病例复杂度。
- `case_type_profile`：病例类型识别、触发信号和优先规则。
- `standardized_outputs`：标准化后的各 Agent 诊断。
- `quality_assessment`：每个诊断的质量评分。
- `agreement_analysis`：一致性分析。
- `selected_strategy`：自适应选择的融合策略。
- `final_diagnoses`：融合后的最终护理诊断。
- `primary_nursing_diagnosis`：首优护理诊断，包含优先级理由、关键证据、首要措施和评价重点。
- `nursing_care_plan`：完整护理计划列表，每个最终诊断对应一个护理计划。
- `specialty_agent_outputs`：离线确定性多专科Agent独立输出。
- `specialty_perspectives`：多专科护士视角审查结果。
- `head_nurse_arbitration`：护士长仲裁结果。
- `teaching_evaluation`：教学评分与学习反馈。
- `ranked_interventions`：排序后的护理措施。
- `human_review_notes`：人工复核提示。
- `s1_s11_trace`：对应专利 S1-S11 的处理痕迹。
- `progress_events`：阶段性进度记录。
- `iteration_log`：多轮质量审查、修正动作、已应用变更和剩余风险记录。

### nursing_care_plan

每个护理计划对象应包含：

```json
{
  "rank": 1,
  "priority_level": "首优",
  "priority_score": 96.4,
  "diagnosis": "有心输出量减少的危险",
  "diagnosis_type": "风险型",
  "priority_rationale": "首优原因：该诊断最直接关联患儿当前生命安全或病情快速恶化风险……",
  "evidence": ["血压82/48 mmHg", "左室射血分数35%"],
  "related_or_risk_factors": ["暴发性心肌炎", "左室射血分数下降"],
  "goals": [
    {
      "timeframe": "本班/下一次评估前",
      "goal": "患儿平均动脉压维持在医嘱目标范围",
      "evaluation_criteria": "按目标复评：患儿平均动脉压维持在医嘱目标范围"
    }
  ],
  "interventions": [
    {
      "rank": 1,
      "measure": "连续心电监护……",
      "rationale": "及早识别心律失常恶化和循环灌注改变。",
      "specialty_roles": ["责任护士", "心血管/CCU专科护士"],
      "evaluation_focus": "观察措施后生命体征、症状、检查指标或家属/患儿反馈是否向护理目标改善。"
    }
  ],
  "evaluation": [
    {
      "target": "患儿平均动脉压维持在医嘱目标范围",
      "timeframe": "本班/下一次评估前",
      "current_status": "待复评",
      "evaluation_method": "结合生命体征趋势、症状变化、出入量/检查结果和护理记录进行目标达成评价。",
      "not_met_action": "若未达标或出现恶化信号，立即报告医生并由护士长/专科护士复核护理计划。"
    }
  ]
}
```

护理评价不应伪造治疗后结局。没有真实复评数据时，统一写为“待复评”，并给出达标标准和未达标处理。

### case_complexity

病例复杂度用于解释自适应策略和护士长复核强度。`tier` 使用稳定英文枚举，`level` 用中文显示：

```json
{
  "score": 0.75,
  "level": "高复杂度",
  "tier": "high",
  "drivers": ["明显酸中毒", "DKA代谢脱水风险"],
  "signals": {
    "symptom_count": 6,
    "medical_diagnosis_count": 3,
    "risk_flag_count": 5,
    "abnormal_vital_count": 1,
    "structural_score": 0.55,
    "acuity_score": 0.2
  }
}
```

`tier` 取值为 `low`、`moderate`、`high` 或 `critical`。当前规则将结构负荷与急危重信号分开计分，再合成为0到1之间的复杂度分数。

### case_type_profile

病例类型识别用于解释专科Agent触发、护士长仲裁目标和首优护理诊断排序。该字段由离线确定性规则生成，不代表真实临床分型：

```json
{
  "dominant_case_type": "dka_metabolic_dehydration",
  "dominant_label": "DKA代谢脱水型",
  "detected_case_types": [
    {
      "type_id": "dka_metabolic_dehydration",
      "label": "DKA代谢脱水型",
      "matched_signals": ["糖尿病酮症酸中毒", "血糖", "尿酮", "酸中毒"],
      "recommended_primary_nursing_diagnosis": "体液不足",
      "required_specialties": ["儿科专科护士", "内分泌/代谢专科护士", "液体管理专科护士"],
      "priority_rule": "优先稳定容量状态，同时联动血糖、电解质、酸中毒和脑水肿风险复核。",
      "confidence": 0.91
    }
  ],
  "recommended_primary_nursing_diagnosis": "体液不足",
  "required_specialties": ["儿科专科护士", "内分泌/代谢专科护士", "液体管理专科护士"],
  "priority_rule": "优先稳定容量状态，同时联动血糖、电解质、酸中毒和脑水肿风险复核。",
  "high_risk_signals": ["血糖", "尿酮", "酸中毒", "脱水"],
  "confidence": 0.91,
  "source": "deterministic_case_type_profiler"
}
```

当前内置类型包括：`cardiac_ccu_low_output`、`respiratory_oxygenation_risk`、`asthma_respiratory_distress`、`dka_metabolic_dehydration`、`neurologic_seizure_emergency`、`neonatal_jaundice`、`infection_fever` 和 `general_pediatric_safety`。

病例类型规则默认存放在 `assets/case_type_rules.json`。公开规则表只包含病例触发词、生命体征阈值、建议首优护理诊断、建议专科Agent和优先规则，不包含 NANDA-I 全量目录。可用 `AI_HOSPITAL_CASE_TYPE_RULES_JSON` 临时指定另一份规则表。

规则对象基本字段：

- `type_id`：病例类型唯一标识。
- `label`：中文病例类型名。
- `dominance_rank`：主导类型排序，数字越小越优先。
- `keywords`：触发词。
- `vital_thresholds`：生命体征阈值触发，例如 SpO2<95%。
- `excluded_if_detected`：已识别某类型时排除当前类型。
- `recommended_primary_nursing_diagnosis`：建议首优护理诊断。
- `required_specialties`：建议触发的专科Agent。
- `priority_rule`：优先规则说明。
- `fallback`：兜底规则，规则表必须且只能有1条。

### specialty_perspectives

专科护士视角至少包含3个，复杂病例可包含儿科、重症/CCU、呼吸支持、液体管理、用药安全、内分泌/代谢、神经急症、新生儿、营养/喂养、心理/家庭教育等角度：

```json
{
  "specialty": "心血管/CCU专科护士",
  "focus": "循环灌注、心律失常和心功能恶化风险",
  "assessment_angle": "从血流动力学、心电事件、血管活性药物反应和抢救准备角度审查首优诊断。",
  "related_diagnoses": ["有心输出量减少的危险"],
  "recommendations": ["持续趋势化记录心率、血压、末梢循环、尿量和心电事件。"],
  "escalation_triggers": ["持续低血压", "室速/室颤或频发室早增加"]
}
```

### specialty_agent_outputs

多专科Agent输出用于模拟独立护理会诊。每个对象必须保留来源标记，避免与真实LLM或真实临床护士混淆：

```json
{
  "agent_id": "cardiac_ccu_specialty_nurse_agent",
  "specialty": "心血管/CCU专科护士",
  "role_goal": "从血流动力学、心律失常和抢救准备角度独立输出护理诊断。",
  "focus": "循环灌注、心律失常、低心排和抢救准备",
  "diagnoses": [],
  "care_plan_comments": [],
  "safety_alerts": [],
  "priority_recommendation": {
    "label": "有心输出量减少的危险",
    "rationale": "低血压、EF下降、乳酸升高和室性心律失常提示低心排/循环恶化风险最高。"
  },
  "confidence": 0.93,
  "source": "deterministic_simulated_agent"
}
```

### head_nurse_arbitration

复杂病例、低一致性或仲裁策略下必须生成护士长仲裁：

```json
{
  "trigger_reason": ["病例复杂度为高复杂度。"],
  "review_summary": "护士长依据复杂度、一致性、专科Agent建议和急危重优先原则确认首优护理诊断。",
  "arbitration_intensity": {
    "tier": "enhanced",
    "label": "强化仲裁",
    "score": 0.82,
    "drivers": ["明显酸中毒", "DKA代谢脱水风险"],
    "required_actions": ["护士长复核首优护理诊断、目标、首要措施和未达标处理。"],
    "review_frequency": "急性期每班至少1次护士长/专科护士复核，病情波动时即时复核。",
    "source": "deterministic_arbitration_intensity_rule"
  },
  "primary_diagnosis_decision": {
    "decision": "确认首优护理诊断",
    "label": "有心输出量减少的危险",
    "previous_label": "有心输出量减少的危险",
    "rationale": "优先处理直接关联生命安全、循环灌注、氧合和病情快速恶化的护理问题。"
  },
  "accepted_specialty_recommendations": [],
  "rejected_or_deferred_recommendations": [],
  "revision_actions": [],
  "required_human_review": [],
  "safety_notes": []
}
```

### iteration_log

每轮迭代除 `issues` 外，还必须包含：

- `revision_actions`：本轮建议或需要执行的修正动作。
- `applied_changes`：已实际写回报告或护理计划的修正。
- `remaining_risks`：即使修正后仍需人工复核的风险。

### teaching_evaluation

教学评分用于评价报告作为训练材料的结构完整性，不代表真实临床能力评价：

```json
{
  "total_score": 100,
  "grade": "优秀",
  "dimensions": [
    {
      "dimension": "evidence_completeness",
      "label": "证据完整性",
      "score": 20,
      "max_score": 20,
      "rationale": "每个护理计划均包含病例证据和相关/危险因素。",
      "improvement_suggestion": "当前维度表现较完整，后续结合真实复评数据继续校准。"
    }
  ],
  "teaching_focus": ["训练学习者区分护理诊断与医学诊断。"],
  "improvement_suggestions": ["当前报告结构完整，下一步可结合真实学习者反馈和人工评分继续校准。"],
  "learner_feedback": "本例教学评分为100分（优秀）。",
  "source": "deterministic_teaching_evaluation_rule"
}
```

默认5个维度：证据完整性、首优判断、干预可执行性、复评闭环、安全复核意识。该评分是离线确定性结构评分，后续可接入教师人工评分或学习者表现数据校准。

### learner_answer

学习者作答对比模式的输入示例：

```json
{
  "learner_id": "demo-learner-001",
  "case_id": "demo-pediatric-pneumonia",
  "answer_source": "simulated_learner_answer",
  "answers": [
    {
      "diagnosis": "气体交换受损",
      "priority_rank": 1,
      "evidence": ["SpO2 92%", "气促"],
      "related_or_risk_factors": ["肺部感染"],
      "goals": ["患儿氧饱和度维持在95%以上"],
      "interventions": ["持续监测SpO2和呼吸频率"],
      "evaluation": ["观察SpO2是否改善"]
    }
  ]
}
```

### learner_feedback

学习者反馈由 `compare_learner_answer.py` 生成：

```json
{
  "case_id": "demo-pediatric-pneumonia",
  "learner_id": "demo-learner-001",
  "total_score": 65.3,
  "grade": "需强化",
  "primary_match": true,
  "standard_primary_diagnosis": "气体交换受损",
  "learner_primary_diagnosis": "气体交换受损",
  "matched_diagnoses": ["气体交换受损", "体温过高"],
  "missing_diagnoses": ["活动耐受性降低"],
  "extra_diagnoses": [],
  "dimensions": [],
  "actionable_feedback": ["补充遗漏的标准护理诊断。"],
  "feedback_summary": "学习者得分65.3分（需强化），命中2/3个标准护理诊断。",
  "source": "deterministic_learner_answer_comparison"
}
```

反馈评分维度包括诊断覆盖、首优与排序、证据支持、目标与措施、评价与安全。

### learner_batch_summary

批量学习者评分由 `run_learner_answer_batch.py` 生成：

```json
{
  "case_id": "demo-pediatric-pneumonia",
  "learner_count": 3,
  "average_score": 57.9,
  "max_score": 93.3,
  "min_score": 15.1,
  "grade_counts": {"优秀": 1, "需强化": 2},
  "dimension_averages": {
    "diagnosis_coverage": 14.4,
    "priority_reasoning": 12.7,
    "evidence_support": 6.4,
    "intervention_plan": 11.6,
    "evaluation_safety": 6.8
  },
  "common_missing_diagnoses": [{"diagnosis": "活动耐受性降低", "count": 2}],
  "common_feedback": [{"feedback": "补充遗漏的标准护理诊断。", "count": 2}],
  "rankings": [],
  "source": "deterministic_learner_answer_batch"
}
```

CSV 排名表字段包括排名、学习者ID、总分、等级、首优是否一致、命中数量、遗漏诊断、额外诊断和五个维度得分，可直接用 Excel 打开。

### teacher_scores

教师评分校准模式的输入为 CSV。必需字段：

- `learner_id`：与批量评分汇总中的学习者ID一致。
- `total_score`：教师总分，0到100。
- `diagnosis_coverage`：诊断覆盖维度分。
- `priority_reasoning`：首优与排序维度分。
- `evidence_support`：证据支持维度分。
- `intervention_plan`：目标与措施维度分。
- `evaluation_safety`：评价与安全维度分。
- `teacher_comment`：教师评语，可为空但建议填写。

### teacher_calibration

教师评分校准由 `calibrate_teacher_scores.py` 生成：

```json
{
  "case_id": "demo-pediatric-pneumonia",
  "paired_count": 3,
  "mean_absolute_error": 3.83,
  "mean_bias": -1.1,
  "within_5_count": 3,
  "within_5_rate": 1.0,
  "dimension_biases": {
    "diagnosis_coverage": {
      "label": "诊断覆盖",
      "max_score": 25,
      "ai_average": 16.67,
      "teacher_average": 17.0,
      "mean_bias": -0.33,
      "mean_absolute_error": 1.0
    }
  },
  "learner_calibrations": [
    {
      "learner_id": "learner-001-partial",
      "ai_total_score": 65.3,
      "teacher_total_score": 68,
      "difference": -2.7,
      "absolute_error": 2.7,
      "bias_direction": "teacher_higher",
      "dimension_differences": {}
    }
  ],
  "calibration_recommendations": ["AI总分与教师评分总体接近，可优先校准偏差较大的单项维度。"],
  "source": "deterministic_teacher_score_calibration"
}
```

`mean_bias` 使用 `AI分数 - 教师分数`。正值表示 AI 偏高，负值表示教师评分更高。校准报告用于教学评分规则调试，不代表对学习者能力的最终人工评价。

### teacher_calibration_docx

教师评分校准 Word 报告由 `calibrate_teacher_scores.py --docx-out` 生成，默认章节：

1. 校准概况：病例编号、配对人数、平均绝对误差、AI-教师平均偏差、5分和10分以内一致率。
2. 维度偏差：五个评分维度的 AI 均分、教师均分、平均偏差和平均绝对误差。
3. 逐学习者差异：学习者ID、排名、AI总分、教师总分、差值、偏差方向和教师评语。
4. 校准建议：自动生成的评分规则修正建议。
5. 使用边界：说明报告仅用于教学、科研和平台测试，不替代教师最终评价。

## 评分字段

质量评分使用四个基本维度：

- `completeness`：完整性。
- `logical_consistency`：逻辑一致性。
- `knowledge_match`：知识匹配度。
- `confidence`：置信度。

综合质量分数：

```text
quality_score = completeness * 0.35 + logical_consistency * 0.25 + knowledge_match * 0.25 + confidence * 0.15
```

## Word报告章节

生成 `.docx` 护理诊断报告时，默认包含十四个章节：

1. 病例基本资料。
2. 入院评估与关键风险。
3. 多AI护士初步诊断。
4. 专科Agent独立输出。
5. 诊断标准化与质量评分。
6. 一致性分析与自适应策略。
7. 首优护理诊断。
8. 最终护理诊断与完整护理计划。
9. 多专科护士视角。
10. 护士长仲裁意见。
11. 护士长/人工复核提示。
12. S1-S11流程追踪。
13. 迭代质量审查记录。
14. 教学评分与反馈。

Word 文件必须同时保留“仅用于教学、科研和平台测试，不作为真实临床决策依据”的说明。

## 病例套件汇总

`run_case_suite.py` 输出 `suite_summary.json`，用于持续迭代和回归测试：

```json
{
  "suite_name": "ai_hospital_nursing_case_suite",
  "case_count": 2,
  "passed_count": 2,
  "failed_count": 0,
  "cases": [
    {
      "case_id": "demo-pediatric-pneumonia",
      "input_path": "examples/pediatric_pneumonia_input.json",
      "json_out": "examples/suite_outputs/demo-pediatric-pneumonia_report.json",
      "docx_out": "examples/suite_outputs/demo-pediatric-pneumonia_report.docx",
      "case_passed": true,
      "validation_passed": true,
      "primary_nursing_diagnosis": "气体交换受损",
      "complexity_tier": "moderate",
      "complexity_score": 0.565,
      "arbitration_intensity": "standard",
      "arbitration_intensity_label": "标准仲裁",
      "teaching_score": 100,
      "teaching_grade": "优秀",
      "dominant_case_type": "respiratory_oxygenation_risk",
      "detected_case_types": ["respiratory_oxygenation_risk", "infection_fever"],
      "detected_case_type_count": 2,
      "selected_strategy": "加权融合",
      "final_diagnosis_count": 3,
      "care_plan_count": 3,
      "specialty_agent_count": 3,
      "head_nurse_arbitration": true,
      "applied_change_count": 4,
      "iteration_count": 3,
      "expectations_met": true,
      "expectation_errors": []
    }
  ],
  "aggregate": {
    "min_specialty_agent_count": 3,
    "all_cases_have_arbitration": true,
    "all_cases_have_applied_changes": true,
    "all_expectations_met": true,
    "complexity_tiers": ["moderate"],
    "arbitration_intensities": ["standard"],
    "teaching_grades": ["优秀"],
    "min_teaching_score": 100,
    "dominant_case_types": ["respiratory_oxygenation_risk"],
    "case_type_coverage": [
      {
        "case_id": "demo-pediatric-pneumonia",
        "dominant_case_type": "respiratory_oxygenation_risk",
        "detected_case_types": ["respiratory_oxygenation_risk", "infection_fever"]
      }
    ]
  }
}
```

套件校验通过的最低要求：所有病例通过护理计划校验、每例至少3个专科Agent、有护士长仲裁、有已应用修正、有迭代记录、有主导病例类型和病例类型明细，且所有带 `expected_suite_checks` 的病例均满足首优诊断、必需专科Agent、预期类型、主导类型和禁忌类型检查。
