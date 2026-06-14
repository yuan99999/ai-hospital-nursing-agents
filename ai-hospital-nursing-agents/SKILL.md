---
name: ai-hospital-nursing-agents
description: 面向 AI医院平台的多模型、多 Agent 护理诊断工作流，并与“基于多模型协作的护理信息处理系统和方法”专利技术方案保持一致。用户提到 AI医院、Agent_Hospital-main、多模型、多Agent、护理诊断、NANDA-I、护士智能体、护士长智能体、虚拟护理会诊、患者模拟、平台调试、提示词优化、病例生成、运行结果整理、专利到平台转化、权利要求、技术交底书、六层架构、S1-S11流程时使用本 skill。公开版本不内置 NANDA-I 全量目录，需通过已授权本地文件接入。
---

# AI医院护理多Agent

## 使用范围

这个 skill 用于 **AI医院平台**，不是普通论文写作助手。平台的核心是：模拟患者、医生智能体、护士智能体、护士长评价、多模型引擎，以及专利中提出的“多模型协作、诊断质量评估、自适应决策、知识库闭环更新和干预措施优先级排序”。

默认路径约定：

- 平台根目录：优先使用用户提供的路径，其次检查环境变量 `AI_HOSPITAL_ROOT`。
- 代码目录：`<平台根目录>/Agent_Hospital-main`
- 护理提示词：`<代码目录>/src/prompts/nursing_prompts.py`
- 护士智能体：`<代码目录>/src/agent/nurse.py`
- 护士长智能体：`<代码目录>/src/agent/head_nurse.py`
- 护理会诊流程：`<代码目录>/src/hospital/nursing_consultation.py`
- 专利材料：`<平台根目录>/专利`
- NANDA-I 标准护理诊断目录：公开 skill 不内置目录内容；使用用户已授权的本地 docx，通过 `--docx` 参数或 `AI_HOSPITAL_NANDA_DOCX` 环境变量接入。

## 第一反应

先判断用户想做哪类任务：

1. 了解、整理或说明 AI医院平台：读取 `references/platform-map.md`。
2. 根据专利修改平台、代码、说明书、论文或PPT：读取 `references/patent-alignment.md`。
3. 设计多模型、多 Agent 工作流或优化提示词：读取 `references/multi-agent-workflow.md`。
4. 生成护理诊断、护理病例或核对标准诊断名称：读取 `references/nursing-diagnosis-standard.md`。
5. 运行、调试或修改当前代码：读取 `references/code-status.md`，再检查真实代码文件。
6. 不确定任务具体怎么做：读取 `references/task-recipes.md`。
7. 需要结构化输入/输出：读取 `references/output-schema.md`。

本地文件是事实来源。如果参考文件和当前代码不一致，优先检查当前代码，并在修改前说明差异。

## 护理诊断边界

- 将 NANDA-I 作为标准护理诊断词表。
- 不凭空创造“官方 NANDA-I 诊断名称”。不确定时，先标记为“候选护理问题”，再用本地 NANDA-I 文档核对。
- 不把完整 NANDA-I 目录复制进公开输出、公开仓库或 skill 文件。只检索当前任务需要的少量诊断条目。
- 区分护理诊断和医学诊断。医学诊断只能作为护理评估背景，不能直接等同于护理诊断。
- 所有护理建议默认用于教学、科研或模拟训练，不替代真实临床决策。
- 处理真实患者资料时必须去标识化；模拟病例、模拟输出和假设数据必须明确标注。

NANDA-I 检索工具：

```bash
python3 ai-hospital-nursing-agents/scripts/search_nanda_docx.py "关键词"
```

如未设置 `AI_HOSPITAL_NANDA_DOCX`，需要显式传入已授权 docx：

```bash
python3 ai-hospital-nursing-agents/scripts/search_nanda_docx.py "关键词" --docx "/path/to/NANDA-I.docx"
```

私人本地使用时，可以把已授权 docx 打包成私有 JSON：

```bash
python3 ai-hospital-nursing-agents/scripts/package_nanda_docx.py --docx "/path/to/NANDA-I.docx" --out "/path/to/assets/private/nanda_i_catalog.json"
```

打包后用本地 JSON 检索：

```bash
python3 ai-hospital-nursing-agents/scripts/lookup_nanda_catalog.py "关键词" --catalog "/path/to/assets/private/nanda_i_catalog.json"
```

## 多Agent默认结构

除非用户指定其他结构，默认让多 Agent 工作流服从专利六层架构：

1. 数据输入与预处理层。
2. 多 AI 护士诊断层。
3. 输出标准化与质量评估层。
4. 协作决策与自适应控制层。
5. 知识管理层。
6. 输出处理与报告生成层。

角色层面默认使用以下结构：

1. 患者 Agent：提供症状、病史、家庭照护背景和检查反馈。
2. 护士 Agent A：主动、共情，负责广泛收集线索和识别主要健康问题。
3. 护士 Agent B：谨慎、细致，负责补充风险、并发症和遗漏线索。
4. 可选专科护士 Agent：儿科、重症/CCU、呼吸支持、液体管理、用药安全、内分泌/代谢、神经急症、新生儿、营养/喂养、疼痛、家庭教育等。
5. 护士长 Agent：依据 NANDA-I 规范、证据充分性、优先级、目标质量、干预安全性和教学价值进行评价。
6. 共识层或主持 Agent：比较各 Agent 输出，标记分歧，形成可追溯的最终护理诊断方案。

优先采用“先独立、后标准化评分、再一致性分析、最后自适应融合”的模式，避免后续 Agent 只是复述前一个 Agent 的答案。

## 专利对齐原则

进行平台设计或代码修改时，默认对齐专利中的核心保护点：

- 多个异构 AI 护士模型并行诊断，而不是单模型输出。
- 小型模型输出经过知识库补全、格式规范化和一致性校验。
- 每个初步诊断先映射为统一结构，再进行质量评分。
- 质量评分至少包含完整性、逻辑一致性、领域知识匹配度和置信度。
- 对多个诊断结果计算一致性指数。
- 根据病例复杂度、一致性指数和质量评分选择协作策略。
- 协作策略至少包括多数投票、加权融合、仲裁和快速一致认可。
- 最终输出包含诊断、依据、护理目标、干预措施、优先级、置信度和可追溯说明。
- 高质量结果可进入知识库更新流程，但必须保留验证、版本控制和人工审核环节。

如需更详细的专利结构、S1-S11流程和权利要求强化点，读取 `references/patent-alignment.md`。

## 标准输出结构

生成护理诊断结果时，除非用户另有要求，使用这个结构：

```text
1. 病例摘要
2. 关键护理评估线索
3. 病例类型识别与优先规则
   - 主导病例类型
   - 触发信号
   - 建议首优护理诊断
   - 建议专科Agent
4. 候选 NANDA-I 护理诊断
   - 诊断名称
   - 相关因素或危险因素
   - 诊断依据/定义性特征
   - 病例证据
   - 优先级
5. 首优护理诊断
   - 诊断名称
   - 优先级理由
   - 关键证据
   - 首要措施
   - 评价重点
6. 完整护理计划
   - 护理诊断
   - 护理目标
   - 护理措施及依据
   - 护理评价
7. 多专科Agent独立输出
   - 专科角色
   - 独立诊断
   - 安全提示
   - 优先级建议
8. 护士长仲裁
   - 触发原因
   - 首优诊断决策
   - 采纳/延后建议
   - 应用修正
   - 人工复核要求
9. 多专科护士视角
10. 各 AI 护士原始结果摘要
11. 标准化结果与质量评分
12. 一致性分析与策略选择
13. 融合后的最终共识
14. 护士长/人工复核提示
15. 教学评分与反馈
```

护理计划是当前 skill 的默认最终形态。除非用户只要求“列出诊断”，否则输出应尽量形成“护理诊断-护理目标-护理措施-护理评价”的闭环，并明确首优护理诊断。护理评价默认写成可复评标准和未达标处理，不伪造已经发生的临床结局。

v2 默认使用离线确定性多专科Agent，不调用外部大模型。`case_type_profile` 的 `source` 必须标记为 `deterministic_case_type_profiler`，用于解释专科Agent触发和首优诊断规则；`specialty_agent_outputs` 的 `source` 必须标记为 `deterministic_simulated_agent`。复杂病例、低一致性或进入仲裁策略时必须生成 `head_nurse_arbitration`，并在迭代日志中记录 `revision_actions`、`applied_changes` 和 `remaining_risks`。

病例类型识别规则默认读取公开配置：

```bash
ai-hospital-nursing-agents/assets/case_type_rules.json
```

需要临时测试另一份规则表时，可设置 `AI_HOSPITAL_CASE_TYPE_RULES_JSON`。规则表只存病例触发词、建议首优诊断、建议专科Agent和优先规则，不存 NANDA-I 全量目录。修改规则后先运行：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_case_type_rules.py \
  ai-hospital-nursing-agents/assets/case_type_rules.json
```

## 处理代码时的规则

- 修改前先查看相关文件，不凭记忆改代码。
- 改动尽量限制在本次任务相关的平台模块内。
- 保护 API Key 和隐私信息；不要把真实密钥写进新文件或最终输出。
- 当前护理流程代码可能存在命令行参数、场景选择和护理 Agent 注册不完全一致的问题。运行或修改前先看 `references/code-status.md`。
- 修改代码后，优先做最小范围测试。查看 jsonl 输出时可用：

```bash
python3 ai-hospital-nursing-agents/scripts/summarize_jsonl_history.py /path/to/file.jsonl
```

需要离线验证多 Agent 护理诊断是否符合专利 S1-S11 流程时，使用：

```bash
python3 ai-hospital-nursing-agents/scripts/ai_hospital_patent_pipeline.py --input input.json --out report.json
```

该脚本会生成病例复杂度、质量评分、一致性分析、自适应策略、融合诊断、干预措施排序和人工复核提示。若用户提供已授权的本地私有 NANDA-I JSON，可追加 `--nanda-json assets/private/nanda_i_catalog.json` 进行标准名称检索；公开仓库示例默认不依赖该参数。

## Word报告输出与迭代工作流

需要完整输出 Word 护理诊断报告时，优先使用总控脚本：

```bash
python3 ai-hospital-nursing-agents/scripts/run_nursing_case_workflow.py \
  --input input.json \
  --json-out report.json \
  --docx-out report.docx \
  --max-iterations 3 \
  --show-progress
```

该脚本会一次性生成：

- 结构化 JSON 报告；
- Word `.docx` 护理诊断报告；
- 迭代质量审查日志；
- 控制台阶段性进度提示。

需要接入个人授权的 NANDA-I JSON 时，再追加 `--nanda-json assets/private/nanda_i_catalog.json`。不要把 `assets/private/` 或生成的 Word/JSON 报告提交到公开仓库。

Word 报告应包含病例基本资料、入院评估、多 AI 护士初步诊断、专科Agent独立输出、质量评分、一致性分析、自适应策略、首优护理诊断、完整护理计划、护理目标、护理措施、护理评价、多专科护士视角、护士长仲裁意见、人工复核提示、S1-S11追踪、迭代审查记录和教学评分反馈。

需要检查报告是否满足完整护理计划结构时，使用：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_care_plan_output.py report.json
```

## 学习者作答对比

需要将学生、规培护士或测试用户写出的护理诊断答案与标准报告对比时，使用：

先运行病例工作流或病例套件生成标准护理计划 JSON，例如 `examples/suite_outputs/demo-pediatric-pneumonia_report.json`。

```bash
python3 ai-hospital-nursing-agents/scripts/compare_learner_answer.py \
  --standard-report examples/suite_outputs/demo-pediatric-pneumonia_report.json \
  --learner-answer examples/pediatric_pneumonia_learner_answer.json \
  --json-out examples/pediatric_pneumonia_learner_feedback.json \
  --docx-out examples/pediatric_pneumonia_learner_feedback.docx
```

学习者答案应至少包含 `learner_id`、`case_id` 和 `answers`。每条答案可包含 `diagnosis`、`priority_rank`、`evidence`、`related_or_risk_factors`、`goals`、`interventions` 和 `evaluation`。对比结果会输出总分、等级、命中诊断、遗漏诊断、额外诊断、首优是否一致、维度扣分点和可执行改进建议。

校验学习者反馈结构：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_learner_feedback_output.py feedback.json
```

需要批量评分多个学习者答案时，使用：

```bash
python3 ai-hospital-nursing-agents/scripts/run_learner_answer_batch.py \
  --standard-report examples/suite_outputs/demo-pediatric-pneumonia_report.json \
  --answers-dir examples/learner_answers_pneumonia \
  --json-out examples/pediatric_pneumonia_learner_batch_summary.json \
  --csv-out examples/pediatric_pneumonia_learner_batch_ranking.csv
```

批量汇总会输出排名、平均分、最高/最低分、等级分布、五个维度均分、共性遗漏诊断和共性改进建议。CSV 文件可直接用 Excel 打开。

校验批量汇总：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_learner_batch_output.py batch_summary.json
```

需要将 AI 批量评分与教师人工评分进行校准时，使用：

```bash
python3 ai-hospital-nursing-agents/scripts/calibrate_teacher_scores.py \
  --batch-summary examples/pediatric_pneumonia_learner_batch_summary.json \
  --teacher-scores examples/pediatric_pneumonia_teacher_scores.csv \
  --json-out examples/pediatric_pneumonia_teacher_calibration.json \
  --csv-out examples/pediatric_pneumonia_teacher_calibration.csv \
  --docx-out examples/pediatric_pneumonia_teacher_calibration.docx
```

教师评分 CSV 至少包含 `learner_id`、`total_score`、`diagnosis_coverage`、`priority_reasoning`、`evidence_support`、`intervention_plan`、`evaluation_safety` 和 `teacher_comment`。校准结果会输出 AI 与教师总分偏差、平均绝对误差、5分以内一致率、五个维度偏差、逐学习者差异和评分规则修正建议；可选 Word 报告用于教学汇报、规培反馈和平台测试记录。

校验教师评分校准报告：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_teacher_calibration_output.py teacher_calibration.json
```

## 病例套件持续迭代

需要批量验证多个模拟病例时，使用病例套件 runner：

```bash
python3 ai-hospital-nursing-agents/scripts/run_case_suite.py \
  --cases-dir examples \
  --out-dir examples/suite_outputs \
  --max-iterations 3 \
  --show-progress
```

该脚本会扫描 `*_input.json`，逐个生成 JSON 报告，可选生成 Word 报告，并输出 `suite_summary.json`。需要 Word 报告时追加 `--with-docx`；需要本地私有 NANDA-I 检索时追加 `--nanda-json assets/private/nanda_i_catalog.json`。套件汇总至少记录病例数、通过数、首优护理诊断、病例复杂度分层、护士长仲裁强度、主导病例类型、病例类型明细、护理计划数、专科Agent数、护士长仲裁、已应用修正和迭代轮数。

病例输入可选写入 `expected_suite_checks`，用于持续迭代时锁定关键行为：

- `primary_nursing_diagnosis`：预期首优护理诊断。
- `required_specialties`：该病例必须触发的专科Agent。
- `expected_case_types`：预期识别出的病例类型，例如 `dka_metabolic_dehydration`。
- `expected_dominant_case_type`：预期主导病例类型，用于锁定首优排序规则。
- `expected_complexity_tier`：预期复杂度分层，可为 `low`、`moderate`、`high` 或 `critical`。
- `expected_arbitration_intensity`：预期护士长仲裁强度，可为 `routine`、`standard` 或 `enhanced`。
- `expected_min_teaching_score`：预期最低教学评分，用于锁定报告教学完整性。
- `forbidden_case_types`：该病例不应命中的病例类型，用于发现误触发。
- `min_final_diagnosis_count`：最终护理诊断最少数量。

当前回归病例覆盖儿科CCU暴发性心肌炎、儿科肺炎、哮喘急性发作、DKA、癫痫持续状态和新生儿黄疸。若新增病例未通过，优先检查病例证据、专科Agent触发、护士长仲裁目标和首优排序规则。

检查套件汇总：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_case_suite_output.py examples/suite_outputs/suite_summary.json
```

## 可配合使用的其他 skill

- 从平台结果写论文时，配合 `nature-writing` 或 `nature-polishing`。
- 生成 Word 文件时，配合 `documents`，并进行渲染检查。
- 处理真实研究数据或表格时，配合 `spreadsheets`。
