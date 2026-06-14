# 护理诊断标准

## 标准来源与公开边界

NANDA-I 护理诊断目录是外部标准资料。公开版 skill 不内置 NANDA-I 全量目录，也不把用户本地文件路径写死进仓库。

使用时应由用户提供已授权的本地 docx 文件，或通过环境变量指定：

```bash
export AI_HOSPITAL_NANDA_DOCX="/path/to/NANDA-I.docx"
```

这个文件是标准参考，不应整本复制。只检索当前任务需要的诊断条目。

## 检索流程

当需要核对护理诊断名称时：

1. 先提取中文关键词、英文关键词、症状词或护理问题概念。
2. 使用 `scripts/search_nanda_docx.py` 检索已授权的本地 NANDA-I 文档。
3. 找到结果后，使用文档中的标准表述。
4. 如果没有找到，不要声称这是 NANDA-I 官方诊断名称，只能写成“候选护理问题”。
5. 证据不足时，继续查看病例材料或要求补充信息。

示例：

```bash
python3 ai-hospital-nursing-agents/scripts/search_nanda_docx.py "气体交换"
```

也可以显式传入文件：

```bash
python3 ai-hospital-nursing-agents/scripts/search_nanda_docx.py "气体交换" --docx "/path/to/NANDA-I.docx"
```

## 护理诊断输出要求

每个诊断至少包括：

- NANDA-I 护理诊断名称；
- 问题型诊断的相关因素；
- 风险型诊断的危险因素；
- 问题型诊断的定义性特征或诊断依据；
- 对应病例证据；
- 优先级；
- 置信度或多 Agent 一致性；
- 证据不足时的人工复核提示。

## 边界

- 不要把医学疾病名称直接改写成护理诊断。
- 不要在诊断逻辑不清楚时先罗列护理措施。
- 不要依据薄弱证据过度诊断。
- 不确定标准名称时，不要声称其为官方 NANDA-I 表述。
- 儿科病例要额外关注发育阶段、照护者角色、安全风险和家庭教育。
