# AGENTS.md — EvoPlugin-Spec

EvoBuddy 外部插件协议规范仓库：`spec/plugin-protocol.md`（协议正文）+ `spec/plugin.schema.json`（JSON Schema）+ `examples/`（Rust/JavaScript/TypeScript/Java/Python 五语言参考实现）+ `conformance/run.py`（一致性测试）。

任何 agent 在本仓库工作时遵守以下规则。

## 规范变更纪律（本仓库的核心风险面）

1. **Schema 变更 = 所有插件作者与五语言参考实现的破坏性事件**：
   - 任何字段增删/语义变更必须：升 schema 处理（新增字段全部 `serde(default)` / 可选语义）、同步更新 `plugin.schema.json`、同步更新**全部五语言** examples、更新 `spec/plugin-protocol.md` 正文、更新 `conformance/run.py`
   - 五语言不同步的规范变更视为**未完成的变更**（实例教训：跨仓库多 worker 并行时"实现与 schema 不一致"是最常见的 P1/P2 来源）
2. **破坏性 vs 非破坏性显式区分**：删除字段/改语义/收紧校验 = 破坏性，必须大版本升级并在 README 声明；新增可选字段 = 非破坏性
3. **规范正文（plugin-protocol.md）是唯一权威来源**：实现/Schema/一致性测试与之矛盾时，先修实现，再核对文档表述（不允许文档与实现长期分叉）
4. **JSON Schema 与反序列化实现的双向一致性**：Schema 允许的必须能被五语言实现解析；实现拒绝的必须在 Schema 中体现（`additionalProperties: false` 等与 `deny_unknown_fields` 语义对齐）

## 安全语义红线

5. **插件是不受信代码**：一切校验按敌意输入设计——manifest 的路径（大小写/NFC 别名/重复/Windows 别名与保留名/`\` 字节）、体积（条数上限/稀疏文件不整读/流式哈希）、反序列化（`deny_unknown_fields`/深度与体积上限）
6. **TOCTOU**：收集/校验与使用之间的替换窗口必须用 fd 级身份比对（O_NOFOLLOW + fstat 对照 dev/ino）封闭；最后不满块的原始字节参与比对（分块重叠比较会漏变短/半截块篡改）
7. **校验失败显式拒绝并说明原因**，不得静默放行或静默丢弃（不留空白）
8. **对象身份 ≠ 内容版本**：不可用 mtime/size 等可伪造元数据充当身份证据

## 测试与验证

9. **一致性测试跑全部五语言实现**；只测部分语言的 conformance 变更视为未完成
10. **对抗探针进仓库**：恶意 manifest（重复 path、未知字段、超大树/深度、路径别名、坏版本号）作为回归测试锚定
11. `cargo test --workspace`（如有多 crate）或等价全量测试全绿后才输出完成

## 执行纪律

12. **完成判定以磁盘为准**：TASK-DONE 前 `git status` 与声明一致
13. 不 commit/push（除非任务明确要求）；提交前自查 git status 无本地配置
14. 报告中的每句声明与 diff 严格一致；引用的评论/文档必须真实存在
15. 跨仓库并行时遵守分工协议（见工作区根 AGENTS.md）：实施 qoder / 审核 CodeBuddy / 编排 opencode
