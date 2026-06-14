# 任务操作手册

本文件给出常见任务的执行流程，避免每次从零判断。

## 1. 根据专利优化平台代码

1. 读取 `patent-alignment.md`，确认六层架构和 S1-S11 流程。
2. 读取 `code-status.md`，确认当前代码差距。
3. 检查真实代码文件，尤其是 `src/run.py`、`src/utils/options.py`、`src/agent/nurse.py`、`src/hospital/nursing_consultation.py`。
4. 优先补齐标准化诊断对象、质量评分、一致性分析、策略选择、结果融合。
5. 用小样本运行或用 `scripts/ai_hospital_patent_pipeline.py` 离线验证输出结构。

## 2. 生成护理诊断病例

1. 明确病例场景：儿科、重症、呼吸、心胸外科或其他科室。
2. 构造 `case` 对象，包含年龄、主诉、症状、体征、检查、医学诊断和风险标记。
3. 生成至少两个 AI 护士的独立输出。
4. 每个输出必须包含诊断名称、因素、依据、目标、措施和置信度。
5. 调用专利对齐管线生成质量评分、一致性分析和最终共识。

## 3. 核对 NANDA-I 护理诊断

1. 优先使用已授权的本地 NANDA docx 或私有 JSON。
2. 需要从 docx 打包时，使用 `scripts/package_nanda_docx.py`。
3. 已有私有 JSON 时，使用 `scripts/lookup_nanda_catalog.py`。
4. 未查到标准名称时，不要声称其为官方 NANDA-I 表述。

## 4. 写专利、说明书或汇报材料

1. 先从 `patent-alignment.md` 抽取专利主线。
2. 避免只写“多模型回答”，必须写清标准化、质量评分、一致性指数和自适应策略。
3. 未经真实验证的数据不要写成确定效果。
4. NANDA-I 只写“对接标准护理诊断知识库”或“兼容标准护理诊断分类体系”，不要公开嵌入完整目录。

## 5. 整理平台运行结果

1. 使用 `scripts/summarize_jsonl_history.py` 先查看 jsonl 结构。
2. 将多 Agent 输出整理为 `output-schema.md` 的 `agent_outputs` 格式。
3. 使用 `scripts/ai_hospital_patent_pipeline.py` 生成专利对齐的结果报告。
4. 再根据用途转为论文表格、专利实施例或教学反馈报告。

## 6. 生成Word护理诊断报告

1. 准备病例输入 JSON，结构遵循 `output-schema.md`。
2. 公开示例可不接入私有 NANDA-I JSON；若需要标准名称检索，再确认私有 NANDA-I JSON 可用，或先用 `package_nanda_docx.py` 打包。
3. 运行 `scripts/run_nursing_case_workflow.py`，同时输出 JSON、DOCX 和迭代日志。
4. 开启 `--show-progress`，让控制台显示阶段性过场提示。
5. 运行 `scripts/validate_care_plan_output.py`，确认 JSON 中存在首优护理诊断、完整护理计划、多专科Agent输出、护士长仲裁和已应用迭代修正。
6. 使用 documents skill 渲染 DOCX 并检查版式。
7. 若一致性低或进入仲裁策略，Word 中必须保留护士长/人工复核提示。

推荐命令：

```bash
python3 ai-hospital-nursing-agents/scripts/run_nursing_case_workflow.py \
  --input examples/ccu_pediatric_fulminant_myocarditis_input.json \
  --json-out examples/ccu_pediatric_fulminant_myocarditis_report.json \
  --docx-out examples/ccu_pediatric_fulminant_myocarditis_report.docx \
  --max-iterations 3 \
  --show-progress
```

需要接入个人授权的 NANDA-I JSON 时，在命令中追加：

```bash
--nanda-json ai-hospital-nursing-agents/assets/private/nanda_i_catalog.json
```

检查完整护理计划：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_care_plan_output.py \
  examples/ccu_pediatric_fulminant_myocarditis_report.json
```

## 7. 生成完整护理计划

1. 先生成或整理至少两个 AI 护士的独立护理诊断输出。
2. 运行专利管线或总控工作流。
3. 查看 `primary_nursing_diagnosis`，确认首优护理诊断是否符合 ABC、循环灌注、恶性心律失常、休克、低氧等急危重优先原则。
4. 查看 `nursing_care_plan`，每个最终诊断必须包含护理诊断、护理目标、护理措施和护理评价。
5. 查看 `specialty_agent_outputs`，复杂病例至少应有3个离线确定性专科Agent输出；儿科CCU场景通常需要儿科、心血管/CCU、呼吸支持、液体管理、用药安全和家庭教育角度。
6. 查看 `head_nurse_arbitration`，确认护士长是否根据复杂度、一致性、专科建议和高危信号确认或覆盖首优诊断。
7. 查看 `iteration_log`，第2轮起应出现 `applied_changes`，表示修正已写入护理计划或报告。
8. 护理评价只能写复评标准、当前“待复评”和未达标处理；没有真实复评数据时不要写“已改善”。

## 8. 批量运行病例套件

1. 将模拟病例输入命名为 `*_input.json`，放入同一个病例目录。
2. 如需锁定预期行为，在输入 JSON 顶层加入 `expected_suite_checks`，写明预期首优护理诊断、必需专科Agent、预期病例类型、预期主导病例类型、预期复杂度分层、预期护士长仲裁强度、最低教学评分、禁忌病例类型和最终诊断最少数量。
3. 运行 `scripts/run_case_suite.py`，批量生成每个病例的 JSON 报告；需要Word时加 `--with-docx`。
4. 查看 `suite_summary.json`，确认病例数、通过数、`case_passed`、首优诊断、复杂度分层、仲裁强度、教学评分、主导病例类型、病例类型明细、专科Agent数、护士长仲裁、已应用修正和 `all_expectations_met`。
5. 运行 `scripts/validate_case_suite_output.py`，将套件汇总作为持续迭代回归测试。
6. 如果某例未通过，优先检查该病例是否缺少证据、目标、措施、评价、专科Agent或护士长仲裁；如果是预期未满足，再检查病例类型识别、首优排序和护士长仲裁目标。

当前推荐回归病例：

- 儿科CCU暴发性心肌炎：验证 `cardiac_ccu_low_output` 和循环灌注/低心排优先。
- 儿科肺炎：验证 `respiratory_oxygenation_risk`、`infection_fever`、低氧和气体交换优先。
- 儿科哮喘急性发作：验证 `asthma_respiratory_distress`、呼吸支持和用药安全Agent。
- 儿科DKA：验证 `dka_metabolic_dehydration`、`体液不足`、内分泌/代谢Agent和液体管理Agent。
- 儿科癫痫持续状态：验证 `neurologic_seizure_emergency`、`有受伤的危险` 和神经急症Agent。
- 新生儿黄疸：验证 `neonatal_jaundice`、`新生儿黄疸`、新生儿Agent和营养/喂养Agent。

推荐命令：

```bash
python3 ai-hospital-nursing-agents/scripts/run_case_suite.py \
  --cases-dir examples \
  --out-dir examples/suite_outputs \
  --max-iterations 3 \
  --show-progress

python3 ai-hospital-nursing-agents/scripts/validate_case_suite_output.py \
  examples/suite_outputs/suite_summary.json
```

需要 Word 报告时追加 `--with-docx`；需要私有 NANDA-I 检索时追加 `--nanda-json ai-hospital-nursing-agents/assets/private/nanda_i_catalog.json`。病例套件输出目录属于运行产物，不提交到公开仓库。

## 9. 修改病例类型识别规则

1. 打开 `assets/case_type_rules.json`，只修改公开病例触发词、生命体征阈值、建议专科Agent和优先规则。
2. 不要把 NANDA-I 全量目录、真实患者资料或医院内部敏感资料写入规则表。
3. 修改后先运行 `scripts/validate_case_type_rules.py assets/case_type_rules.json`。
4. 再运行病例套件，确认 `expected_case_types`、`expected_dominant_case_type`、`expected_complexity_tier`、`expected_arbitration_intensity`、`expected_min_teaching_score`、`forbidden_case_types`、首优护理诊断和必需专科Agent都没有回退。
5. 若只是临时测试另一份规则表，可设置 `AI_HOSPITAL_CASE_TYPE_RULES_JSON=/path/to/case_type_rules.json`，不必覆盖默认规则。

## 10. 学习者作答对比

1. 先用病例工作流或病例套件生成标准护理计划 JSON。
2. 准备学习者答案 JSON，至少包含 `learner_id`、`case_id` 和 `answers`。
3. 每条答案建议包含 `diagnosis`、`priority_rank`、`evidence`、`related_or_risk_factors`、`goals`、`interventions` 和 `evaluation`。
4. 运行 `scripts/compare_learner_answer.py`，输出学习者反馈 JSON；需要Word反馈时加 `--docx-out`。
5. 运行 `scripts/validate_learner_feedback_output.py` 校验反馈结构。
6. 重点查看 `missing_diagnoses`、`primary_match`、五个维度评分和 `actionable_feedback`，用于教学查房或规培反馈。

推荐命令：

先生成标准报告：

```bash
python3 ai-hospital-nursing-agents/scripts/run_case_suite.py \
  --cases-dir examples \
  --out-dir examples/suite_outputs \
  --max-iterations 3
```

```bash
python3 ai-hospital-nursing-agents/scripts/compare_learner_answer.py \
  --standard-report examples/suite_outputs/demo-pediatric-pneumonia_report.json \
  --learner-answer examples/pediatric_pneumonia_learner_answer.json \
  --json-out examples/pediatric_pneumonia_learner_feedback.json \
  --docx-out examples/pediatric_pneumonia_learner_feedback.docx

python3 ai-hospital-nursing-agents/scripts/validate_learner_feedback_output.py \
  examples/pediatric_pneumonia_learner_feedback.json
```

## 11. 多学习者批量评分

1. 将多个学习者答案 JSON 放入同一目录。
2. 先运行病例套件或病例工作流，准备标准护理计划报告，例如 `examples/suite_outputs/demo-pediatric-pneumonia_report.json`。
3. 运行 `scripts/run_learner_answer_batch.py`，输出批量汇总 JSON 和 CSV 排名表。
4. 可用 `--feedback-dir` 同时保存每名学习者的个人反馈 JSON。
5. 运行 `scripts/validate_learner_batch_output.py` 校验批量汇总。
6. 重点查看 `dimension_averages`、`common_missing_diagnoses` 和 `common_feedback`，用于整理班级共性短板。

推荐命令：

```bash
python3 ai-hospital-nursing-agents/scripts/run_learner_answer_batch.py \
  --standard-report examples/suite_outputs/demo-pediatric-pneumonia_report.json \
  --answers-dir examples/learner_answers_pneumonia \
  --json-out examples/pediatric_pneumonia_learner_batch_summary.json \
  --csv-out examples/pediatric_pneumonia_learner_batch_ranking.csv \
  --feedback-dir examples/learner_feedback_pneumonia

python3 ai-hospital-nursing-agents/scripts/validate_learner_batch_output.py \
  examples/pediatric_pneumonia_learner_batch_summary.json
```

## 12. 教师评分校准

1. 先运行多学习者批量评分，得到 `learner_batch_summary.json` 和排名 CSV。
2. 准备教师评分 CSV，至少包含 `learner_id`、`total_score`、五个维度分和 `teacher_comment`。
3. 运行 `scripts/calibrate_teacher_scores.py`，输出校准 JSON、逐学习者差异 CSV 和可选 Word 报告。
4. 运行 `scripts/validate_teacher_calibration_output.py` 校验校准结构。
5. 重点查看 `mean_bias`、`mean_absolute_error`、`within_5_rate`、`dimension_biases` 和 `calibration_recommendations`，判断 AI 评分是偏严、偏松，还是某个维度需要调权。
6. 真实教学使用时，不用一次性修改自动评分规则；先累计多批教师评分，再根据稳定偏差调整 `compare_learner_answer.py` 的维度权重或扣分阈值。

推荐命令：

```bash
python3 ai-hospital-nursing-agents/scripts/calibrate_teacher_scores.py \
  --batch-summary examples/pediatric_pneumonia_learner_batch_summary.json \
  --teacher-scores examples/pediatric_pneumonia_teacher_scores.csv \
  --json-out examples/pediatric_pneumonia_teacher_calibration.json \
  --csv-out examples/pediatric_pneumonia_teacher_calibration.csv \
  --docx-out examples/pediatric_pneumonia_teacher_calibration.docx

python3 ai-hospital-nursing-agents/scripts/validate_teacher_calibration_output.py \
  examples/pediatric_pneumonia_teacher_calibration.json
```
