# D0 决策记录：协议未知键拒绝与版本边界

| 项 | 值 |
| :-- | :-- |
| 状态 | **已裁决**（问题三）/ **已给出推荐**（问题一、问题二） |
| 日期 | 2026-12-19 |
| 关联 issue | c2j/EvoPlugin-Spec#1（[P1] decision(protocol)） |
| 裁决来源 | owner，2026-12-19（问题三：升级路径） |
| 范围 | 仅决策记录 + 差异稿 + 测试策略定义；**不修改** `spec/plugin-protocol.md`、`spec/plugin.schema.json` 本体，**不触碰** `conformance/`，**不改**任何宿主代码 |
| 分支 | `w0-1-d0-decision`（基于 `origin/main` = `032d374`） |

## 决策摘要

1. **谁拒绝**：**宿主解析层强制拒绝**，同时把 `spec/plugin.schema.json` 收紧到 `additionalProperties: false` 作为作者侧早反馈。权威拒绝点在宿主，schema 是同一份键集合的镜像（双向一致）。
2. **何时拒绝**：**发现即拒**（扫描 / parse 阶段整份清单拒载，不登记 id），但拒绝原因**必须可见**（插件页「被拒清单」分区 + 一行结构化日志），不得静默消失。
3. **升级路径**：按 owner 裁决执行 —— **字段级 `Since` + v1 内未知键即拒**，每个新键经 EvoBuddy#76 中央登记表归属 `Since`，宿主拒绝消息按「requires EvoBuddy ≥ X」口径给出下限提示；`schema_version` 整版本机制保持不变（仍硬拒 `!= 1`）。

---

## 0. 依据范围与诚实披露

**上游文档不可及。** 《EvoBuddy 插件机制与挂载点梳理、对比及优化建议》在本仓与 EvoBuddy 仓的本地与远端均不可及（派发前已核实）。本文**不引用**该文档的任何结论，只依据下列来源：

* **本工作区内已核对的事实**（可直接引用，附行号）：
  * `spec/plugin.schema.json` 四个对象层级（root / `nav` / `workbench` / `backend`）**均未设** `additionalProperties: false`（全文 81 行，`properties` 见 :12、:30、:39、:63）。
  * `spec/plugin-protocol.md` §1 字段表（:45–:52）未声明未知键的处理方式；`schema_version` 行（:47）只写「目前只接受整数 `1`」。
  * 五份 `examples/*/plugin.json` 键集合**完全一致**且全部落在 schema 已知键内（root 6 键 + `nav` 3 + `workbench` 4 + `backend` 3）——本仓库自身无迁移负担。
  * CI（`.github/workflows/ci.yml`）用 `jsonschema` Draft202012 校验 `examples/*/plugin.json`；schema 收紧会立即在 CI 生效（示例当前干净，不会变红）。
  * `conformance/run.py` 只读 `backend.command` / `backend.args`（:40–:43），不做清单键校验。
  * 现行相关语义：同 id 只取第一个发现者（spec :48）；路径逃逸在**清单校验阶段**即被拒绝（spec :75）；能力集求交时未知能力名丢弃（spec :213）；重新扫描语义（spec :248）。
* **派发简报给出的宿主侧事实**（**本 worker 未在本工作区复核**，按边界要求未访问其它检出/仓库）：
  * 宿主 `manifest.rs::parse` 无未知字段拒绝逻辑；
  * 宿主已硬拒 `schema_version != 1`（EvoBuddy `crates/plugins/eb-plugin-ext-loader/src/manifest.rs:55-59`，测试见同文件 :443）；
  * EvoBuddy#76 贡献点中央登记表三元组含 `Since` 字段。
* **orca 对照**：仅按派发简报口径引用（见附录 A），未复核 orca 实现，不作为独立事实来源。

**本文不做**：不改 spec 本体与 schema 本体（差异稿见附录 B/C，未应用）；不写 `capabilities` / `contributes` 区块定义（归 Spec#2/#3，本文只把它们当"未知键名"举例）；不实现宿主改动与 conformance 探针（归后续波次，见附录 E）。

---

## 1. 术语与边界

* **清单键（本文对象）**：`plugin.json` 里的成员名，四个层级：root、`nav`、`workbench`、`backend`。键名**大小写敏感**。
* **值级语义（不在本文范围）**：键已登记但取值非法或不受支持（如 `layout_mode: "unknown_mode"`）仍按 spec §1 现行规则处理（:51「只认 `split_right`，其余（含缺省）为 `takeover_main`」）。D0 只管**键**，不改值级宽容。
* **协议层能力名（不在本文范围）**：§2.6 的 `capabilities` 求交仍丢弃未知名字（spec :213）；§2.4 错误码、§2.2 `host.action` 未知 type 的 `plugin.action_rejected` 语义均不变。
* **`Since` 语义**：**宿主版本下界**——宿主版本 ≥ `Since` 才认识该键。它不是清单版本、不是协议版本、不是插件 `version`。

---

## 2. 问题一：谁拒绝

### 选项

| | A. 宿主解析层强制拒绝 | B. 仅 JSON Schema 校验 | C. 双层（A + B） |
| :-- | :-- | :-- | :-- |
| 拒绝点 | 宿主 loader parse 清单时 | 作者侧 / CI / 发行前 lint | 宿主强制 + schema 同步收紧 |
| 可靠性 | 运行时强制，第三方插件无法绕过 | **自愿**：宿主不跑 schema 校验器，作者可完全不校验 | 同 A |
| 实现成本 | 宿主需枚举四层已知键并输出键路径（一次性） | 极低（schema 加 4 行） | A 的成本 + schema 同步（4 行） |
| 绕过面 | 需宿主实现漏键才会漏（回归可锚定） | = 全部第三方插件 | 同 A |
| 失败可见性 | 插件页 / 日志可控 | 只在作者自查时可见，终端用户看不到 | 同 A |
| 真值份数 | 宿主 + schema 两份（需一致性锚定） | 一份 | 两份（需一致性锚定） |
| 与 AGENTS.md | 符合规则 7（显式拒绝、说明原因） | **违反**规则 7（宿主侧等于静默丢弃未知键） | 符合规则 4 + 7 |

### 推荐：C（双层），权威拒绝点在宿主

理由：

1. **Schema 不在运行时路径上。** 宿主 loader 手写解析清单、不引入 JSON Schema 校验器；插件作者也可以完全不校验。仅 B 等于"自愿体检"，绕过面是全部第三方插件——这与"插件是不受信代码、按敌意输入设计"（AGENTS.md 安全红线 5）不匹配。
2. **静默忽略未知键就是 AGENTS.md 规则 7 禁止的"静默丢弃"。** 现在宿主对未知键不拒绝也不报告，作者拼错键名（`workbenck`）会得到一个"能装但行为不符预期"的插件，且无人告知。
3. **A 必须配 B。** AGENTS.md 规则 4 要求"实现拒绝的必须在 Schema 中体现"，否则 schema 会变成误导性文档：作者按 schema 写了清单，宿主却拒载。
4. **已有先例。** 整版本 `schema_version != 1` 已是硬拒（`manifest.rs:55-59`），字段级拒绝是同一层次的自然延伸，不引入新的失败模式类别。

### 主要反对意见（steelman）与回应

> **反对（支持 B）**：schema 是唯一机器可读权威，让宿主再实现一份"已知键集合"就多一份会漂移的真值——而"实现与 schema 不一致"正是本仓库历史教训里最常见的 P1/P2 来源（AGENTS.md 规则 1、4）。此外五语言参考实现与宿主各写一份枚举，同步负担 ×N；宿主手写解析器要正确枚举键并给出键路径，容易写错。宽容还有实用价值：作者私有键（`_comment`）不会被误杀，老宿主能加载含新键的清单。

回应：

* **漂移风险用"单一真值 + 回归锚定"消解，而不是用"只留一份真值"消解。** schema 是键集合的唯一来源，宿主实现必须与之一致；后续波次在 conformance 增加**三方一致断言**（schema 允许键集 == #76 登记表键集 == 宿主已知键集）。本波次只定义该断言，不实现（`conformance/` 禁触）。
* **实现成本可控**：建议实现为"解析到结构体 + 收集全部未知键路径后一次性报出"，而不是直接上 `deny_unknown_fields`——后者只报第一个未知键、不给键路径，且与 `Option` / 扁平化组合时行为易错。
* **私有键需求用登记解决，不用宽容解决。** D0 之后作者私有键不再有存活空间；确需保留的键必须经 #76 登记表登记为正式键并带 `Since`（例如约定一个显式前缀），不给"未登记键放行"的口子——这是裁决的直接推论。
* **"老宿主能加载含新键清单"这条优势在本仓库不成立**：它正是被裁决放弃的 v1 容忍方案（见 §4.6）。

---

## 3. 问题二：何时拒绝

### 选项

| | A. 发现即拒（扫描 / parse 阶段） | B. 挂载即拒（warm / 首次打开 / 首次 `rpc.invoke`） | C. 降级挂载（登记但标记 invalid） |
| :-- | :-- | :-- | :-- |
| 拒绝时机 | 启动扫描与「重新扫描」时 | 用户点开工作台或首次调用时 | 不拒绝，运行时封锁 |
| 运行时面 | 无效清单**不进运行时**（无 token、无路由、无后端） | 无效清单已登记，token 与路由已派生 | 同 B，且导航槽位被占 |
| 失败可见性 | 需显式补可见性（插件页 + 日志） | 用户点开即见错误，但扫描期"看起来装上了" | 灰显易被误读为"插件坏了" |
| 与既有语义一致性 | 与路径逃逸"清单校验阶段即拒"（spec :75）同一阶段 | 引入第二套校验路径与两态清单 | 与"导航行来自清单本身"哲学表面一致，实则错位 |
| 实现成本 | 最低（复用现有 parse 阶段） | 中（挂载路径要能回退登记） | 最高（新增 invalid 相位与 UI 态） |
| 资源/攻击面 | 最小 | 中（无效清单也占注册表条目） | 中（同 B） |

### 推荐：A（发现即拒）+ 强制可见性

理由：

1. **阶段一致。** 清单的结构与路径校验已经在发现阶段完成（spec :75「`..` 与符号链接逃逸在清单校验阶段即被拒绝」）；未知键拒绝放在同一阶段，不需要第二套校验路径，也不会出现"扫描通过、点开才失败"的两态清单。
2. **诊断更早。** 挂载即拒把错误推迟到用户点开工作台时才暴露；发现即拒在「插件」页一次列出全部被拒清单与原因。
3. **最小运行时面。** 无效清单不派生 token、不生成路由、不拉起后端——不给已知无效的输入任何运行时存在。
4. **降级挂载会误导。** spec §1「导航行来自清单本身，与后端能否启动无关」针对的是**清单有效但后端损坏**的容错；未知键意味着清单契约本身不成立，把它渲染成可点开的工作台会让用户以为插件"坏了"而不是"不兼容"。

### 可见性要求（A 的必要配套，否则 A 会退化成"静默消失"）

* 被拒清单**不登记**进 workbench 注册表：不派生 token、不生成路由、不拉起后端、不写 `~/.evobuddy/plugin-state.json`（spec :244）。
* 必须在「插件」页以「被拒清单」分区列出：插件根路径、可解析出的 `id`、**全部**未知键路径、建议动作（升级宿主 / 删键 / 查 #76 登记表）。
* 必须写一行结构化日志（含插件根、键路径列表、宿主版本）。
* **被拒清单不参与同 id 竞争。** 现行规则是「同 id 只取第一个发现者」（spec :48）；被拒条目被跳过后，同 id 的下一个候选可以登记。这是**行为变化**，须显式记录：被拒条目不产生任何运行时效果，因此不构成新的抢注/遮蔽面；反之，键集合与发现顺序无关，一个"本该被拒"的清单不会因为顺序变化而通过。
* **重新扫描必须重新校验**，不得缓存"已拒"：宿主升级后同一份清单可能变为合法（spec :248 的重新扫描语义）。
* 未知键错误**不得掩盖**既有安全类错误：若清单同时含未知键与路径逃逸（如 `backend.command` 逃出插件根），两类原因必须**同时**报出，不得因先命中未知键而吞掉逃逸错误。

### 主要反对意见（steelman）与回应

> **反对（支持 B / C）**：发现即拒会让"用户放进去的未来版本清单"在扫描时就消失，用户以为插件没装；降级挂载至少保留"插件存在"的可见性，与 spec「导航行来自清单本身」的哲学一致，也不必新增一套被拒清单 UI。

回应：可见性由「插件」页的**被拒清单分区**满足，比灰显一个点不开的导航项信息量更大（能给出键路径与建议动作）；降级挂载的额外代价（为一个已知无效的清单派生 token、占导航槽位、扩大 §3 的路由面）与收益不成比例。真正需要保留的只有"用户能看见为什么"，这不需要推迟拒绝时机。

---

## 4. 问题三：升级路径（owner 已裁决）

### 4.1 裁决内容

> **owner，2026-12-19**：升级路径采用**字段级 `Since` + 未知键即拒**方案 —— v1 内未知键整体拒载并提示宿主版本下限（"requires EvoBuddy ≥ X" 口径），每个新字段经 #76 中央登记表归属 `Since`；schema 设 `additionalProperties: false` + 宿主 parse 拒绝。

### 4.2 字段级 `Since`

* `spec/plugin-protocol.md` §1 字段表新增 `Since` 列：每个键一个宿主版本下界。v1 现存键统一记为 D0 之前的基线宿主版本，**精确值由 #76 登记表回填**（本文不编造版本号）。
* **#76 登记表是字段级归属的唯一权威**；本仓库正文表格与 schema 的 `description` 只做镜像，冲突以登记表为准。
* `Since` 只约束"宿主是否认识该键"，不改变键的默认值与语义，也不参与 `schema_version` 协商。

### 4.3 未知键即拒

* **层级**：root / `nav` / `workbench` / `backend` 四层全部拒绝；键名大小写敏感，`Nav` ≠ `nav`，按未知键拒（防大小写别名混淆，对齐 AGENTS.md 安全红线 5）。
* **粒度**：**整份清单拒载**，不丢键后继续（AGENTS.md 规则 7）。
* **报告**：一次性收集**全部**未知键路径（`$.workbench.foo` 形式），不"改一个报一个"。
* **不改变** §2.6 能力名求交（未知能力名仍丢弃）、§2.4 错误码、§2.2 `host.action` 未知 type 的 `plugin.action_rejected`；D0 只作用于**清单键**。
* **不提供**"忽略未知键"的开关或环境变量——那等于静默放行，违反规则 7 与裁决。

### 4.4 版本下限提示口径（含可计算性边界）

老宿主遇到新键时**无法从键名推断版本**（未知就是未知）。因此消息分三档，**不得编造版本号**：

| 档 | 触发条件 | 消息口径 |
| :-- | :-- | :-- |
| 1 | 清单声明了宿主版本下界，且宿主认识该声明键 | `unknown key "capabilities" at $.capabilities; this plugin declares <下界>, this host is <宿主版本> — requires EvoBuddy ≥ <下界>` |
| 2 | 清单未声明下界（或宿主不认识声明键） | `unknown key "capabilities" at $.capabilities; not in the v1 manifest key set — this plugin may require a newer EvoBuddy (requires EvoBuddy ≥ <引入该键的宿主版本>, see EvoBuddy#76 登记表 / spec §1 字段表)`；**版本位只能写指针，不得填猜测值** |
| 3 | 清单声明的下界 ≤ 本宿主，却仍出现未知键 | 判定为**作者侧错误**（键未登记），消息指向登记表而不是"升级宿主" |

**Bootstrap 限制（不可消除的一次性窗口，须在发行说明中写明）：** 下界声明键本身是 v1 内新增键，同样受未知键即拒约束——早于 D0 的宿主连它一起拒，只能给出档 2 的泛化提示。也就是说"D0 之前的宿主"无法给出精确下限，只能靠文档与发行说明覆盖。

**下界声明键的名字与形状本波次不定稿。** 本文只给约束：它必须是四层之一上的**登记键**（带 `Since`），读取时机在未知键判定**之前**，且不得与 Spec#2/#3 的区块定义冲突（区块定义归 Spec#2/#3）。建议名 `engines`（如 `engines.evobuddy: ">=X.Y.Z"`）仅作占位示例，**待 owner / 后续波次确认**。

### 4.5 与 #76 登记表 `Since` 的衔接

* 登记表三元组（贡献点 / 键 / `Since`）是唯一权威；spec 表格与 schema `description` 镜像。
* **作者侧校验（后续波次的清单 lint）**：用登记表算出"清单实际用到的键的 `max(Since)`"，与作者声明的下界比对，不一致即报错。这是**工具侧**检查，宿主不做（宿主不能为未知键查表）。
* **回归锚定（后续 conformance 波次）**：三方一致断言 —— schema 允许键集 == 登记表键集 == 宿主已知键集。
* **宿主错误消息不内嵌版本号表**：只引用登记表条目 / 文档锚点，避免宿主再持有一份会漂移的真值。

### 4.6 被否决方案记录：v1 容忍 + 新区块进 `schema_version = 2`

* **内容**：v1 保持宽容（未知键忽略），需要新语义时开 `schema_version: 2` 区块，宿主按 `schema_version` 分派。
* **Steelman**：真正的强前向兼容（老宿主至少不会因为新键而拒载）；破坏性变更与版本号天然绑定，迁移路径清晰；宿主无需维护未知键集合，也无需逐键 `Since`。
* **按裁决否决的理由**：字段级能力在 v1 内演进时，v2 区块无法表达"同一份清单里新旧键混用"；整版本切换粒度太粗，一次升版要宿主同时实现全部新键，实际会拖成"大爆炸"发布；且 v1 容忍意味着未知键静默丢弃，与 AGENTS.md 规则 7 冲突。
* **保留的合理内核**：整版本机制**不废除**——宿主继续硬拒 `schema_version != 1`（`manifest.rs:55-59`），`schema_version = 2` 仍可用于**真正语义不兼容**的变更。

### 4.7 迁移说明：旧插件清单含多余键

* **风险面**：作者私有键、注释键（`_comment` / `//`）、拼错键名、提前试用未登记键的清单，在 D0 之后一律拒载。
* **本仓库现状（已核对）**：五份 `examples/*/plugin.json` 键集合一致且全部在 schema 已知键内 → **本仓库无需迁移**；CI 的 schema 校验收紧后不会变红。
* **宿主侧迁移动作（属 D0 落地波次，本波次不做）**：
  1. **先普查**：扫描 `~/.evobuddy/plugins` 与发行渠道清单，统计未知键出现率与键名分布，结果写进发行说明；普查数据缺失前不应发布。
  2. **不开宽限窗口**：不引入"已知历史多余键白名单"——那等于第二份真值，且会变成长期逃生门，与裁决相悖。
  3. **提供作者侧 lint**（`scripts/`，后续波次），让作者在发布前自查清单与 schema/登记表的一致性。
* **破坏性披露（与 AGENTS.md 规则 2 的张力，如实记录）**：这是**宿主行为级破坏性变更**，但发生在 `schema_version: 1` 之内，而规则 2 要求"破坏性必须大版本升级并在 README 声明"。裁决要求不改 `schema_version`，因此建议以**宿主版本下界 + README / 发行说明显式声明**承载披露（例：README「规范」节加一句「v1 清单未知键自宿主版本 X 起拒载」）。是否需要在 spec 正文另加「破坏性变更」小节，标记为**待复核确认**。

---

## 附录 A：orca 对照（简报口径，未复核）

派发简报把 orca 做法描述为「字段级 `Since` + 未知键即拒 + 作者侧 engines 下限」三件套。本记录**只借用该结构**，不照抄具体键名与消息文案：本 worker 在 child worktree 内未复核 orca 实现（按边界未访问其它检出/仓库），因此本附录**不作为独立事实来源**，仅记录对照关系与待核实项：

* 可借鉴：字段级版本归属 + 未知键硬拒 + 作者侧声明下限，三者组合能同时给出"拒绝"与"可诊断的下限"。
* 待核实（若后续要正式引用）：orca 的下界声明键名与形状、其拒绝消息的实际文案、以及 orca 是否为未知键提供任何逃生门。

---

## 附录 B：`spec/plugin-protocol.md` 建议修改差异稿（**未应用**）

```diff
--- a/spec/plugin-protocol.md
+++ b/spec/plugin-protocol.md
@@ §1 字段表（:45-52）
-| 字段 | 必填 | 规则 |
+| 字段 | 必填 | Since | 规则 |
 | :-- | :-- | :-- |
-| `schema_version` | 是 | 目前只接受整数 `1` |
+| `schema_version` | 是 | 1 | 目前只接受整数 `1`；未知键不改变 `schema_version` 语义 |
-| `id` | 是 | 1–64 字符，……；同 id 只取第一个发现者 |
+| `id` | 是 | 1 | 1–64 字符，……；同 id 只取第一个发现者；**被拒清单不参与 id 竞争** |
-| `version` | 否 | 缺省 `0.0.0`，仅展示用，宿主不做版本协商 |
+| `version` | 否 | 1 | 缺省 `0.0.0`，仅展示用，宿主不做版本协商 |
-| `nav.glyph` / `nav.label` / `nav.badge` | 否 | 导航行三字段，缺省空串 |
+| `nav.glyph` / `nav.label` / `nav.badge` | 否 | 1 | 导航行三字段，缺省空串 |
-| `workbench` | 二选一 | …… |
+| `workbench` | 二选一 | 1 | …… |
-| `backend` | 二选一 | …… |
+| `backend` | 二选一 | 1 | …… |
+
+> `Since` 列是**宿主版本下界**（宿主版本 ≥ `Since` 才认识该键），精确值以 EvoBuddy#76
+> 中央登记表为准；本表与 `plugin.schema.json` 只做镜像，冲突以登记表为准。

@@ §1 新增小节（建议置于「发现与安装位置」之前）
+### 未知键与版本下限
+
+* 清单键集合是**封闭**的：root / `nav` / `workbench` / `backend` 四层的未知键一律**整份清单
+  拒载**——不丢键后继续，不提供"忽略未知键"开关。
+* 键名大小写敏感：`Nav` 不是 `nav`，按未知键拒。
+* 拒绝报告一次性给出**全部**未知键路径（`$.workbench.foo` 形式），并同时给出清单的其它
+  校验错误（未知键错误不得掩盖路径逃逸等安全类错误）。
+* 拒绝发生在**发现阶段**（启动扫描与「重新扫描」）：被拒清单不登记 id、不派生 token、不生成
+  路由、不拉起后端、不写 `plugin-state.json`；但必须在「插件」页「被拒清单」分区与日志中
+  可见（含插件根、键路径列表、宿主版本、建议动作）。重新扫描必须**重新校验**，不缓存"已拒"。
+* 消息按「requires EvoBuddy ≥ X」口径给出下限：清单声明了下界且宿主认识该声明键时给精确值；
+  否则只给登记表/文档指针，**不编造版本号**；声明下界 ≤ 本宿主却仍未知键时按"键未登记"的
+  作者侧错误报告。
+* 本节只约束**清单键**；§2.6 能力名求交仍丢弃未知名字，§2.2 `host.action` 未知 type 仍回
+  `plugin.action_rejected`，值级宽容（如 `layout_mode` 非 `split_right` 视为 `takeover_main`）
+  不变。
```

> 说明：本差异稿**未应用**；表格中以 `……` 省略的「规则」列原文未改动，仅新增 `Since` 列与标注；
> `Since` 列的精确版本值留待 #76 登记表回填，本稿不填猜测值。

---

## 附录 C：`spec/plugin.schema.json` 建议修改差异稿（**未应用**）

```diff
--- a/spec/plugin.schema.json
+++ b/spec/plugin.schema.json
@@ root（:2-12）
   "type": "object",
+  "additionalProperties": false,
   "required": ["schema_version", "id"],
@@ nav（:28-35）
     "nav": {
       "type": "object",
+      "additionalProperties": false,
       "properties": {
@@ workbench（:36-59）
     "workbench": {
       "type": "object",
+      "additionalProperties": false,
       "required": ["web_dir"],
@@ backend（:60-79）
     "backend": {
       "type": "object",
+      "additionalProperties": false,
       "required": ["command"],
@@ description（:5）
-  "description": "Contract for an out-of-process EvoBuddy plugin. backend.command and workbench.web_dir must resolve inside the plugin root; that filesystem rule is enforced by the host loader, not by this schema.",
+  "description": "Contract for an out-of-process EvoBuddy plugin. backend.command and workbench.web_dir must resolve inside the plugin root; that filesystem rule is enforced by the host loader, not by this schema. The key set is closed: unknown keys at any level make the whole manifest invalid, and the host refuses to load it (per-key host-version lower bounds live in the EvoBuddy#76 registry).",
```

要点与影响：

* 四层各加 `"additionalProperties": false`，与宿主 parse 的未知键拒绝语义**双向对齐**（AGENTS.md 规则 4）。
* draft 2020-12 下与既有 `anyOf`（:8–:11）无冲突；`nav` 无 `required`，加 `additionalProperties: false` 不影响空对象。
* **这是破坏性 schema 收紧**：已含多余键的清单会从"通过"变为"不通过"。CI 会立即对 `examples/*/plugin.json` 生效——本工作区已核对五份清单键集合全部在已知键内，**不会变红**。
* schema 收紧不改变值级规则（`layout_mode` 仍由 `enum` 约束，见下"既有分叉"）。

**既有分叉（本波次不修，记录在案）**：schema 对 `layout_mode` 用 `enum: ["takeover_main","split_right"]`（:50–:53）会**拒绝**未知取值，而 spec §1（:51）说宿主对非 `split_right` 一律按 `takeover_main` 处理（值级宽容）。两者已不一致；D0 只收紧键、不动值级，这条分叉留给后续波次裁决。

---

## 附录 D：测试策略（**只定义，不实现**；实现归后续波次）

### D.1 统一预期行为

* **拒绝** = 整份清单不登记（无 id、无 token、无路由、后端不拉起、不写 `plugin-state.json`）+ 插件页「被拒清单」分区可见 + 一行结构化日志 + 报告列出**全部**未知键路径 + 不掩盖其它校验错误 + 不参与同 id 竞争。
* **接受** = 行为与 D0 之前**逐项等价**：无新增字段、无默认值变化、无新增握手参数、无能力集变化。
* 两条方向都必须在**五语言参考实现**上跑通（AGENTS.md 规则 9），且对抗探针进仓库（规则 10）。

### D.2 方向一：新键 + 旧宿主（前向）

| 场景 | 输入 | 预期 |
| :-- | :-- | :-- |
| F1 | v1 合法清单 + root 层一个未登记新键 | 整份拒载；报告 `$.<key>`；不登记 id |
| F2 | 新键位于 `workbench` 内 | 拒载；键路径为 `$.workbench.<key>`（不是 `$.<key>`） |
| F3 | 多个未知键，含大小写变体 `Nav` | **一次性**报出全部路径；`Nav` 按未知键计 |
| F4 | 新键 + 清单声明宿主下界 | 档 1 消息（含声明下界与本宿主版本）；若声明下界 ≤ 本宿主 → 档 3（作者侧错误）；宿主不认识声明键 → 档 2（只给指针，不给版本号） |
| F5 | 未知键 + `backend.command` 逃出插件根 | **两类原因同时报出**；不得因未知键吞掉逃逸错误 |
| F6 | 目录内同 id 存在"含未知键清单"与"合法清单" | 被拒者不参与 id 竞争；合法清单正常登记并可用 |
| F7 | 宿主升级后重新扫描同一份清单 | **重新校验**（不缓存"已拒"）；升级后该清单变为合法则正常登记 |
| F8 | 未知键出现在 `nav` / `backend` 内 | 拒载；路径分别为 `$.nav.<key>` / `$.backend.<key>` |

输入样例（F1 + F3 组合；`capabilities` 仅为**未知键名示例**，其区块定义归 Spec#2/#3）：

```json
{
  "schema_version": 1,
  "id": "hello-workbench",
  "version": "0.1.0",
  "nav": { "glyph": "◈", "label": "Hello台", "badge": "EXT" },
  "workbench": {
    "layout_mode": "takeover_main",
    "allow_chat_drawer": true,
    "web_dir": "web-dist",
    "entry_html": "index.html",
    "unknown_wb_key": true
  },
  "backend": { "command": "backend/plugin.py", "args": ["--stdio"], "activation": "on_open" },
  "capabilities": ["rpc.invoke"],
  "Nav": { "glyph": "x" }
}
```

预期报告（键路径集合，顺序不敏感）：

```text
$.Nav
$.capabilities
$.workbench.unknown_wb_key
```

### D.3 方向二：老键 + 新宿主（后向 / 回归）

| 场景 | 输入 | 预期 |
| :-- | :-- | :-- |
| B1 | D0 之前的 baseline 清单（即当前 `examples/*/plugin.json`） | 行为与 D0 前完全一致：登记、导航行、后端拉起、握手全集能力、演示命令（`job.start` / `blob.echo` / `blob.generate` / `action.jump` / `action.unknown`）不变 |
| B2 | 只有 `workbench` 的清单 / 只有 `backend` 的清单 | `anyOf` 二选一语义不变 |
| B3 | 最小清单（`schema_version` + `id` + `backend.command`） | 默认值全部不变：`version` `0.0.0`、`entry_html` `index.html`、`layout_mode` `takeover_main`、`allow_chat_drawer` `false`、`args` `[]`、`activation` `on_open` |
| B4 | 值级宽容 | `layout_mode: "unknown_mode"` 仍按 `takeover_main` 处理（spec :51）；D0 不改值级语义 |
| B5 | 老清单 + 大小写变体键（`NAV`） | **拒载**（不是宽容忽略）；与 F3 一致 |
| B6 | 五语言 examples 全量回归 | `python3 conformance/run.py --all` 5/5 通过；CI 的 schema 校验对五份清单全绿 |
| B7 | 协议层未受影响 | §2.6 未知能力名仍丢弃；未知 `host.action` type 仍回 `plugin.action_rejected`；未知 `cmd` 仍 `-32601` |

输入样例（B3 最小清单）：

```json
{
  "schema_version": 1,
  "id": "minimal-backend",
  "backend": { "command": "backend/plugin.py" }
}
```

预期：接受；默认值按上表；不因 D0 产生任何新增字段或新增握手参数。

### D.4 回归锚定要求（后续波次实现）

* 对抗探针进仓库：未知键（各层级）、大小写变体、未知键 + 路径逃逸组合、未知键 + 坏 `schema_version`、重复键（JSON 重复成员）。
* 三方一致断言：schema 允许键集 == #76 登记表键集 == 宿主已知键集。
* 探针必须覆盖"拒绝后不产生任何副作用"：无 token、无路由、无子进程、无 `plugin-state.json` 写入、无导航槽位。

---

## 附录 E：未决项与交接

| # | 未决项 | 归属 |
| :-- | :-- | :-- |
| 1 | 宿主版本下界声明键的名字与形状（本文只给约束与占位示例 `engines`） | 后续波次 + #76 登记表；不得与 Spec#2/#3 区块冲突 |
| 2 | 现网清单未知键普查数据（D0 落地发布前必须完成） | D0 落地波次 |
| 3 | 破坏性披露是否需要在 spec 正文新增「破坏性变更」小节 / README 语句（与 AGENTS.md 规则 2 的张力） | 复核 + owner 确认 |
| 4 | 三方一致断言（schema / 登记表 / 宿主）落在 conformance 的哪个波次 | 后续 conformance 波次（`conformance/` 本波次禁触） |
| 5 | 附录 B/C 差异稿的实际应用、宿主 parse 实现、探针实现 | 后续波次（本波次只交付决策记录） |
| 6 | `layout_mode` 的 schema `enum` 与宿主值级宽容的既有分叉 | 后续波次裁决 |

---

## 附录 F：Owner 裁决记录（2026-12-19）

owner 于 2026-12-19 审阅本记录后表示「同意推荐」，并将细项裁决委托 Coordinator 执行（要求做好审核、谨慎决策）。裁决如下：

| 项 | 裁决 |
| :-- | :-- |
| 问题一（谁拒绝） | **采纳推荐 C**：双层——宿主 parse 层权威拒绝 + schema `additionalProperties: false` 镜像 |
| 问题二（何时拒绝） | **采纳推荐 A**：发现即拒 + 被拒清单分区可见（含全部键路径、不参与同 id 竞争、重扫重校验、不掩盖其它校验错误） |
| 未决 1（下界声明键） | 定名 **`engines`**，形状 `engines.evobuddy: ">=X.Y.Z"`（root 层登记键，读取先于未知键判定）；登记进 EvoBuddy#76 中央登记表；若与 Spec#2/#3 区块冲突，落地波次可再议 |
| 未决 2（普查） | 归 D0 落地波次（c2j/EvoPlugin-Spec#7），作为**发布前 gate** |
| 未决 3（破坏性披露） | README 语句 + spec 正文新增「破坏性变更」小节双承载；AGENTS.md 规则 2 张力按**显式例外**记录（owner 批准） |
| 未决 4（三方一致断言） | 归 D0 落地后的 conformance 波次（c2j/EvoPlugin-Spec#7 范围内排期） |
| 未决 5（差异稿应用） | 协议文本 + schema 差异稿应用归 **c2j/EvoPlugin-Spec#7**；宿主 parse 实现、普查、探针随后续波次跨仓协调 |
| 未决 6（layout_mode 分叉） | **采 spec 现行值级宽容**：schema 撤下硬 `enum`、以 `description` 记录两个已识别值与宽容语义（镜像宿主行为，不构成新的行为变更） |
