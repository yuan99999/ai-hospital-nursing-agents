# AI医院护理多Agent Skill

这是一个面向 AI医院平台的 Codex skill，用于多模型、多 Agent 护理诊断工作流，并与“基于多模型协作的护理信息处理系统和方法”专利技术方案对齐。

## 核心能力

- 按专利六层架构理解和改造 AI医院平台。
- 支持 S1-S11 护理诊断处理流程。
- 支持多 AI 护士输出的标准化、质量评分、一致性分析、自适应策略选择和结果融合。
- 支持生成完整护理计划：护理诊断、护理目标、护理措施、护理评价。
- 支持自动识别首优护理诊断，并给出优先级理由、关键证据、首要措施和评价重点。
- 支持多专科护士视角审查，例如儿科、CCU、呼吸支持、液体管理、用药安全、内分泌/代谢、神经急症、新生儿、营养/喂养和家庭教育。
- 支持病例类型识别，输出主导病例类型、触发信号、建议首优诊断、建议专科Agent和优先规则。
- 支持公开病例类型规则表 `assets/case_type_rules.json`，可配置触发词、生命体征阈值、建议专科Agent和优先规则。
- 支持病例复杂度分层和护士长仲裁强度分级，区分常规复核、标准仲裁和强化仲裁。
- 支持教学评分与学习反馈，从证据完整性、首优判断、干预可执行性、复评闭环和安全复核意识评价报告。
- 支持学习者作答对比，将学生/规培护士答案与标准护理计划比较，输出扣分点、遗漏诊断和Word反馈。
- 支持多学习者批量评分，输出班级排名、维度均分、共性遗漏诊断和CSV表。
- 支持教师评分校准，对比 AI 批量评分和教师人工评分，输出偏差、平均绝对误差、维度校准建议、CSV表和Word报告。
- 支持离线确定性多专科Agent独立输出和护士长仲裁闭环。
- 支持迭代日志记录修正动作、已应用变更和剩余风险。
- 支持病例套件期望校验，锁定首优护理诊断、必需专科Agent、主导病例类型、复杂度分层、仲裁强度、最低教学评分、禁忌病例类型和最终诊断数量。
- 支持本地私有 NANDA-I 护理诊断目录检索。
- 提供可运行 Python 脚本，用于离线验证专利对齐流程。

## 目录结构

```text
ai-hospital-nursing-agents-skill-package/
├── README.md
└── ai-hospital-nursing-agents/
    ├── SKILL.md
    ├── agents/openai.yaml
    ├── references/
    ├── scripts/
    └── assets/case_type_rules.json
```

公开包不随附 NANDA-I 全量目录。需要检索标准护理诊断时，请使用个人已授权的本地 docx 或在本机生成 `ai-hospital-nursing-agents/assets/private/nanda_i_catalog.json`；`assets/private/` 已在 `.gitignore` 中排除。

## 运行环境

- Python 3.10+。
- 公开版脚本仅使用 Python 标准库。
- Word `.docx` 报告由脚本直接生成 OOXML，无需额外安装 Office 或 python-docx。

## 安装到 Codex

将 `ai-hospital-nursing-agents/` 文件夹放入：

```text
~/.codex/skills/
```

本机当前已安装位置：

```text
~/.codex/skills/ai-hospital-nursing-agents
```

## 常用脚本

### 公开版快速验证（无需私有 NANDA-I 目录）

公开仓库默认不包含私有 NANDA-I 目录。clone 后可先运行内置模拟病例套件，确认脚本和规则表可用：

```bash
python3 -m py_compile ai-hospital-nursing-agents/scripts/*.py

python3 ai-hospital-nursing-agents/scripts/validate_case_type_rules.py \
  ai-hospital-nursing-agents/assets/case_type_rules.json

python3 ai-hospital-nursing-agents/scripts/run_case_suite.py \
  --cases-dir examples \
  --out-dir examples/suite_outputs \
  --max-iterations 3 \
  --show-progress

python3 ai-hospital-nursing-agents/scripts/validate_case_suite_output.py \
  examples/suite_outputs/suite_summary.json
```

`examples/suite_outputs/`、Word 报告、评分反馈和校准结果均为运行产物，已由 `.gitignore` 排除，不需要提交到 GitHub。

### 私有 NANDA-I 目录（可选增强）

打包个人授权使用的 NANDA-I docx：

```bash
python3 ai-hospital-nursing-agents/scripts/package_nanda_docx.py \
  --docx "/path/to/NANDA-I.docx" \
  --out ai-hospital-nursing-agents/assets/private/nanda_i_catalog.json
```

检索本地私有 NANDA-I JSON：

```bash
python3 ai-hospital-nursing-agents/scripts/lookup_nanda_catalog.py \
  "疼痛" \
  --catalog ai-hospital-nursing-agents/assets/private/nanda_i_catalog.json
```

运行专利对齐护理诊断融合管线：

```bash
python3 ai-hospital-nursing-agents/scripts/ai_hospital_patent_pipeline.py \
  --input examples/pediatric_pneumonia_input.json \
  --out examples/pediatric_pneumonia_report.json
```

如本机已有私有 NANDA-I JSON，可在管线、工作流或病例套件命令中追加：

```bash
--nanda-json ai-hospital-nursing-agents/assets/private/nanda_i_catalog.json
```

一键生成 JSON + Word + 迭代日志：

```bash
python3 ai-hospital-nursing-agents/scripts/run_nursing_case_workflow.py \
  --input examples/ccu_pediatric_fulminant_myocarditis_input.json \
  --json-out examples/ccu_pediatric_fulminant_myocarditis_report.json \
  --docx-out examples/ccu_pediatric_fulminant_myocarditis_report.docx \
  --max-iterations 3 \
  --show-progress
```

校验是否生成完整护理计划：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_care_plan_output.py \
  examples/ccu_pediatric_fulminant_myocarditis_report.json
```

校验内容包括首优护理诊断、完整护理计划、多专科Agent输出、护士长仲裁和已应用迭代修正。

批量运行病例套件：

```bash
python3 ai-hospital-nursing-agents/scripts/run_case_suite.py \
  --cases-dir examples \
  --out-dir examples/suite_outputs \
  --max-iterations 3 \
  --show-progress
```

校验病例套件汇总：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_case_suite_output.py \
  examples/suite_outputs/suite_summary.json
```

病例套件中的 `case_passed` 同时要求护理计划结构校验和 `expected_suite_checks` 全部通过；`passed_count` 也按这个整体口径计算。

需要同时生成 Word 报告时，在病例套件命令中追加 `--with-docx`。

校验病例类型规则表：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_case_type_rules.py \
  ai-hospital-nursing-agents/assets/case_type_rules.json
```

临时测试另一份病例类型规则表时，可设置 `AI_HOSPITAL_CASE_TYPE_RULES_JSON=/path/to/case_type_rules.json`。公开规则表不应写入 NANDA-I 全量目录、真实患者资料或医院内部敏感资料。

当前建议随包保留的回归病例包括：儿科CCU暴发性心肌炎、儿科肺炎、哮喘急性发作、DKA、癫痫持续状态和新生儿黄疸。带 `expected_suite_checks` 的病例会校验预期首优护理诊断、必需专科Agent、预期病例类型、主导病例类型、复杂度分层、仲裁强度、最低教学评分和禁忌病例类型，例如 DKA 对应 `体液不足`、`dka_metabolic_dehydration`、`high`、`enhanced` 与教学评分不低于95分，新生儿黄疸对应 `新生儿黄疸`、`neonatal_jaundice`、`moderate` 与 `standard`。`forbidden_case_types` 用来防止通用信号误触发不相干类型。

生成学习者作答对比反馈：

先运行病例套件生成标准护理计划报告，例如 `examples/suite_outputs/demo-pediatric-pneumonia_report.json`，再执行学习者作答对比：

```bash
python3 ai-hospital-nursing-agents/scripts/compare_learner_answer.py \
  --standard-report examples/suite_outputs/demo-pediatric-pneumonia_report.json \
  --learner-answer examples/pediatric_pneumonia_learner_answer.json \
  --json-out examples/pediatric_pneumonia_learner_feedback.json \
  --docx-out examples/pediatric_pneumonia_learner_feedback.docx
```

校验学习者反馈：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_learner_feedback_output.py \
  examples/pediatric_pneumonia_learner_feedback.json
```

批量评分多个学习者答案：

该命令同样依赖前一步生成的标准护理计划报告；输出的汇总 JSON、排名 CSV 和个人反馈目录均为运行产物，不提交到公开仓库。

```bash
python3 ai-hospital-nursing-agents/scripts/run_learner_answer_batch.py \
  --standard-report examples/suite_outputs/demo-pediatric-pneumonia_report.json \
  --answers-dir examples/learner_answers_pneumonia \
  --json-out examples/pediatric_pneumonia_learner_batch_summary.json \
  --csv-out examples/pediatric_pneumonia_learner_batch_ranking.csv \
  --feedback-dir examples/learner_feedback_pneumonia
```

校验批量评分汇总：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_learner_batch_output.py \
  examples/pediatric_pneumonia_learner_batch_summary.json
```

校准 AI 评分与教师人工评分：

先完成多学习者批量评分，得到 `examples/pediatric_pneumonia_learner_batch_summary.json` 后再校准教师评分。

```bash
python3 ai-hospital-nursing-agents/scripts/calibrate_teacher_scores.py \
  --batch-summary examples/pediatric_pneumonia_learner_batch_summary.json \
  --teacher-scores examples/pediatric_pneumonia_teacher_scores.csv \
  --json-out examples/pediatric_pneumonia_teacher_calibration.json \
  --csv-out examples/pediatric_pneumonia_teacher_calibration.csv \
  --docx-out examples/pediatric_pneumonia_teacher_calibration.docx
```

校验教师评分校准报告：

```bash
python3 ai-hospital-nursing-agents/scripts/validate_teacher_calibration_output.py \
  examples/pediatric_pneumonia_teacher_calibration.json
```

运行内置示例：

```bash
python3 ai-hospital-nursing-agents/scripts/ai_hospital_patent_pipeline.py \
  --input examples/pediatric_pneumonia_input.json \
  --out examples/pediatric_pneumonia_report.json
```

## 公开与私有边界

本仓库适合整理为 GitHub 项目。需要注意：

- `assets/private/` 中可能包含个人授权使用的 NANDA-I 目录资产。
- 若上传公开 GitHub，不应上传 NANDA-I 全量目录。
- 若仅作为个人私有仓库使用，可保留 `assets/private/`。
- 真实患者资料、API Key、医院内部资料不应上传公开仓库。

## 专利对齐主线

本 skill 默认围绕以下链路工作：

```text
多个异构 AI 护士模型并行诊断
→ 输出标准化
→ 病例类型识别与优先规则解释
→ 多维度质量评估
→ 一致性分析
→ 自适应策略选择
→ 结果融合
→ 首优护理诊断识别
→ 完整护理计划生成
→ 多专科Agent独立输出
→ 护士长仲裁与迭代修正
→ 多专科护士视角审查
→ 病例套件批量回归测试与预期校验
→ 学习者作答评分与教师评分校准
→ 干预措施优先级排序
→ 知识库闭环更新
```
