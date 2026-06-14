# 当前代码状态说明

以下内容是创建 skill 时观察到的平台状态。每次真正修改前，仍需重新查看当前文件。

## 已有护理相关文件

- `src/agent/nurse.py`：定义了 `Agent.Nurse.A`，并部分定义了 `Agent.Nurse.B`。护士 A 已有 `speak` 和 `make_diagnosis` 方法；护士 B 当前看起来尚未完整实现。
- `src/agent/head_nurse.py`：定义了 `Agent.HeadNurse.GPT`，用于比较评价两个护士输出。
- `src/prompts/nursing_prompts.py`：定义了护理评估提示词和护士长评价提示词。
- `src/hospital/nursing_consultation.py`：定义了 `Hospital.NursingConsultation`，描述了护士 A、护士 B 和护士长评价流程。
- `scripts/run_nursing.sh`：尝试运行护理诊断场景，并传入护士和护士长模型参数。

## 可能存在的集成问题

运行护理模式前，先检查这些点：

- 当前观察到的 `src/run.py` 直接创建 `Hospital.Consultation`，可能没有真正读取 `--scenario` 参数。
- 当前观察到的 `src/utils/options.py` 可能没有定义 `scripts/run_nursing.sh` 里使用的护理参数，例如 `--scenario`、`--medical_diagnosis_history`、`--nurse_openai_api_key`、`--head_nurse_openai_api_key` 和相关模型名称字段。
- `src/hospital/nursing_consultation.py` 可能需要补齐 `datetime`、`json`、`jsonlines`、`registry` 等导入。
- 护士 B 的 `speak` 和 `make_diagnosis` 方法可能需要完整实现。
- 脚本中的 API Key 应改为环境变量，不要复制进新文件或最终输出。

## 推荐修复顺序

1. 在命令行参数和 `run.py` 中增加或确认场景选择机制。
2. 增加或确认护理相关命令行参数。
3. 完成护士 B 的 `speak` 和 `make_diagnosis` 方法。
4. 检查 `Hospital.NursingConsultation` 的导入、保存和输出逻辑。
5. 增加标准化诊断对象结构，至少包含诊断名称、因素、依据、目标、措施和证据。
6. 增加诊断质量评分、结果一致性分析和自适应策略选择。
7. 在提示词或后处理流程中加入 NANDA-I 校验。
8. 增加干预措施优先级排序和报告生成结构。
9. 用很小的患者样本试跑，并检查 jsonl 输出。

## 与专利方案的当前差距

当前代码已有护士、护士长和护理会诊雏形，但距离专利方案还缺少这些关键模块：

- 数据输入与预处理层的显式模块化实现。
- 小型模型输出优化器。
- 护理诊断标准化结构。
- 多维度质量评估引擎。
- 病例复杂度评估器。
- 诊断一致性分析器。
- 自适应协作策略控制器。
- 诊断结果融合器。
- 知识库自动更新流程。
- 干预措施优先级排序器。

修改平台时，应优先补这些模块，因为它们对应专利的主要保护点。

## 可复用脚本

- `scripts/ai_hospital_patent_pipeline.py`：已经提供专利 S1-S11 的离线参考实现，可作为后续平台模块化改造的原型。
- `scripts/package_nanda_docx.py`：将个人授权的 NANDA-I docx 打包为本地私有 JSON。
- `scripts/lookup_nanda_catalog.py`：检索本地私有 NANDA-I JSON。

当正式改造 AI医院代码时，优先把 `ai_hospital_patent_pipeline.py` 中的函数拆入平台模块，而不是直接把全部逻辑塞进一个脚本。
