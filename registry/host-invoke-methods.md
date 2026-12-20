# #76 中央登记表扩充：`host.invoke` mutation=true 首批候选方法

| 项 | 值 |
| :-- | :-- |
| 状态 | **已登记候选，未开放授权**（`registered_candidates_not_open`） |
| 日期 | 2026-12-20 |
| 关联 issue | c2j/EvoBuddy#76（中央登记表）· c2j/EvoPlugin-Spec#2（阶段二协议，已关闭）· c2j/EvoBuddy#77（ScheduleService / host.invoke 宿主波次） |
| 协议锚点 | `spec/plugin-protocol.md` §6.7（§6.7.1 帧语义、§6.7.2 六元组、§6.7.3 六步闸门）· §6.2 能力声明 · §6.5 批准矩阵 · §6.6 内容完整性 |
| 机器可读交接物 | [`registry/host-invoke-methods.json`](host-invoke-methods.json) |
| 范围 | 纯文档：只登记 mutation=true 候选方法、记录授权面前置条件与宿主接线接口约定；**不改** `spec/plugin.schema.json` / `examples/` / `conformance/`，**不开放任何授权**，不改宿主代码或 UI |
| 基线 | EvoPlugin-Spec `origin/main = 4887b0b`（含 PR#9）；宿主事实参照 EvoBuddy `c2j/mutation-ui = 1325559`（含 PR#111 六步闸门）与 `schedule-service = 06244e2`、`secrets-78 = 2022e9b` |

> 术语修正：issue 行文中的 `secrets:own` 按 §6.2 词法应为 **`secrets.own`**（点分小写标识符，
> 冒号不合法）；本表与宿主机现有登记表、能力目录一致使用 `secrets.own`。

---

## 0. 结论摘要

1. 首批登记 **4 条** mutation=true 候选方法，六元组
   `{service, method, capability, mutation, idempotent, Since}` 齐全：
   `schedule.schedule`（`schedule.write`，`idempotent=false`）与
   `secrets.put` / `secrets.delete` / `secrets.clear`（`secrets.own`，`idempotent=true`）。
2. 四条均为**已登记候选、未开放**：宿主侧不得在本文前置条件（§4）满足前把它们加入可执行
   登记表或对外宣称可用；`mutation=true` 不豁免 §6.7.3 任何一步闸门，也不构成免批路径。
3. 关键前置风险（§4）：`secrets.own` 已覆盖 mutation=false 的读方法，**同一 capability 下新增
   写方法不会改变批准指纹**；`schedule.write` 尚未进入宿主能力目录；`secrets.clear` 现有实现
   在部分失败后可能“已产生副作用却返回 error”，违反 §6.7.1 对偶约束；`secrets.delete` 的
   `not_found` 映射与 `schedule.schedule` 的两项 #77 P3 缺口需在开放前收口。
4. 建议开放时序：先保持本批关闭 → mutation=false 读路径（既有）→ `secrets.put` →
   `secrets.delete` → `schedule.schedule` → 最后 `secrets.clear`；每一批都必须经完整六步闸门
   与用户批准，不得临时放行。
5. 机器可读交接物为 `registry/host-invoke-methods.json`：`methods` 数组每条**恰好六个键**
   （`Since` 大写，宿主 Rust 字段映射 `since`），描述/失败策略/对偶关系放在 `annotations`
   中，宿主 UI/接线波次可直接消费而不污染六元组。

---

## 1. 依据与事实基线（只读核对）

- **协议口径**：EvoPlugin-Spec `spec/plugin-protocol.md`（当前 main 已含 PR#9 §6.7）。
  §6.7.2 定义六元组字段语义与 `idempotent` 必填无缺省；§6.7.3 定义固定顺序六步闸门、
  多错误优先级唯一规则、兜底记录边界与错误分类；§6.7.1 定义
  “收到 `result` 才算成功 / 收到 `error` 视为未执行 / 超时无响应视为结果未知”的对偶约束。
- **宿主现状（只读参照，未修改）**：
  - EvoBuddy `crates/eb-api/src/registry.rs` 的 `HOST_INVOKE_METHODS` 当前只登记 4 条
    `mutation=false`：`schedule.list`、`schedule.get`（`schedule.read`）、`secrets.list`、
    `secrets.get`（`secrets.own`），`Since` 均为 `0.7.42`；`HOST_CAPABILITY_CATALOG` 当前为
    `["schedule.read", "secrets.own"]`。
  - EvoBuddy `crates/plugins/eb-plugin-ext-loader/src/host_invoke.rs`（PR#111）实现六步闸门、
    `plugin.call_rejected` 事件与兜底记录；`ServiceFailureKind` 已含
    `contention` / `persistence` / `timeout` / `unavailable`。
  - Schedule 服务契约 `crates/eb-api/src/schedule.rs`：当前只有
    `ScheduleService::schedule(ScheduleIntent::Once { title, prompt, delay_secs, scope })`
    → `Result<PlanId, ScheduleError>`；`ScheduleError = LockContention | InvalidRequest |
    PersistenceFailed`，实现先锁后写、`save_jobs` 成功才 `Ok`。
  - Secrets 服务 `crates/eb-api/src/secrets.rs`（#78）：`SecretsSession` 提供
    `put/get/delete/list/clear`，命名空间由宿主从插件 id 派生；保留 RPC seam
    `handle_secrets_request` 支持 `secrets.put/get/delete/list/clear`；fail-closed 无明文回落，
    审计先落盘（metadata-only）。
- **`Since` 记法**：当前宿主树 `Cargo.toml` 版本 `0.7.42`，与既有 `HOST_INVOKE_METHODS`
  四条的 `Since` 一致，故本表六元组 `Since` 记 `0.7.42`。按 #76 清单核对文档口径，
  `0.7.42` 是**未发版树版本**，首个包含实现的发行 tag 才是真实下界；本地已存在 `v0.7.42`
  tag（2026-12-16，早于 host.invoke 落地），若该版本已对外发布，则本批真实 `Since` 必须回填为
  包含实现的下一发行版本（不得倒填旧版本）。该回填属发布波次前置条件 P6，本文不编造新版本号。

---

## 2. 登记表（mutation=true 首批，4 条）

六元组逐条齐备（与 `registry/host-invoke-methods.json` 的 `methods` 数组一致）：

| service | method | capability | mutation | idempotent | Since |
| :-- | :-- | :-- | :-- | :-- | :-- |
| `schedule` | `schedule` | `schedule.write` | `true` | `false` | `0.7.42` |
| `secrets` | `put` | `secrets.own` | `true` | `true` | `0.7.42` |
| `secrets` | `delete` | `secrets.own` | `true` | `true` | `0.7.42` |
| `secrets` | `clear` | `secrets.own` | `true` | `true` | `0.7.42` |

对偶的既有 mutation=false 读方法（宿主当前登记快照，**非本次新增**）：

| service | method | capability | mutation | idempotent | Since |
| :-- | :-- | :-- | :-- | :-- | :-- |
| `schedule` | `list` | `schedule.read` | `false` | `true` | `0.7.42` |
| `schedule` | `get` | `schedule.read` | `false` | `true` | `0.7.42` |
| `secrets` | `list` | `secrets.own` | `false` | `true` | `0.7.42` |
| `secrets` | `get` | `secrets.own` | `false` | `true` | `0.7.42` |

> 状态统一为 `candidate_not_open`。登记 ≠ 开放：宿主在权限闸门、能力目录、处理接线、UI 披露
> 与下节失败语义阻塞项关闭之前不得激活；激活前任何调用仍按宿主既有表处理（本批未登记于宿主
> 可执行表时，按 §6.7.3 第 3 步返回 `-32601`）。

---

## 3. 逐条登记详情（副作用 / 失败策略 / 与 mutation=false 对偶）

### 3.1 `schedule.schedule`

- **六元组**：`{service: "schedule", method: "schedule", capability: "schedule.write",
  mutation: true, idempotent: false, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状（建议，归宿主接线波次定稿）**：`params.params` 内联
  `{ "title": string, "prompt": string, "delay_secs": integer>0, "scope": "task"|"cross" }`；
  结果 `{ "plan_id": "<PlanId>" }`。`params.params` 必须内联，出现 `$eb_file` 即 `-32602`。
- **副作用**：取得宿主调度文件排他锁，向宿主调度状态（`~/.evobuddy/scheduled.json`）追加一条
  one-shot 任务并原子落盘；**只有持久化成功才返回 `PlanId`**；任务到期后由宿主产生用户可见的
  定时提示词派发。不改动其它任务、插件文件或网络状态。重复调用会生成**新的独立任务**
  （每次新 `PlanId`），因此 `idempotent=false`。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）→ `-32000` + `reason`，推 `plugin.call_rejected` 并写兜底记录；
    发生在副作用之前。
  - 参数非法（title/prompt 空、`delay_secs=0`、类型不符/未知成员）→ `-32602`；无副作用、
    不推拒绝事件、不写兜底记录。
  - 锁竞争 `LockContention` → `-32000` + `data.kind="contention"`；未写入，确认未执行。
  - 持久化失败 `PersistenceFailed`（加锁/读状态/写盘失败）→ `-32000` +
    `data.kind="persistence"`；未新增任务，既有状态尽量保留，确认未执行。
  - 超时/结果未知：`kind="timeout"` 仅限确认未执行（§6.7.1）；插件自身超时或无响应是“结果
    未知”，**因 `idempotent=false` 不得自动重试**，应把“结果未知”告知用户；事后可用
    `schedule.list` 辅助核对，但列表不是幂等键，不能据此盲目重放。
  - 对偶约束：收到 `result` = 已持久化成功；收到 `error` = 未执行。宿主不得在任务落盘后改回
    `error`。
- **与 mutation=false 对偶关系**：`schedule.list` / `schedule.get` 是同一服务的只读对偶
  （`mutation=false`、`idempotent=true`），分别用于枚举与按 `plan_id` 读取。成功调用后，
  `plan_id` 可被 `schedule.get` 读回、任务出现在 `schedule.list`；调用失败或结果未知时列表
  不能证明未执行。读路径属 `schedule.read`，本方法属 `schedule.write`：**既有 `schedule.read`
  批准不覆盖本方法**，需要声明集合加入 `schedule.write` 并重新批准（指纹变化）。
- **开放阻塞项**：`schedule.write` 尚未进入宿主能力目录；`schedule.write` 的
  `ScheduleService` 适配器与结果形状需接线；#77 阶段一记录的 P3（同毫秒跨进程 `fresh_id`
  碰撞、`delay_secs` 无上界）需先加固或明确接受；审批 UI 必须区分 mutation 方法并展示
  `schedule.write` 申请。

### 3.2 `secrets.put`

- **六元组**：`{service: "secrets", method: "put", capability: "secrets.own",
  mutation: true, idempotent: true, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状**：`params.params = { "name": string, "value": string }`（name 为规范条目名，
  不得携带 namespace 或保留名）；结果 `{}`（宿主可扩展元数据，但不得回显密钥值）。
- **副作用**：命名空间由宿主从插件 id 派生、拒绝请求自报 `ns`；先持久化一行元数据审计意图
  （不记录密钥值或派生值），再向 OS keyring 写入带信封的条目；同名覆盖旧值。审计为只增留痕，
  幂等判定以受管密钥域（keyring 条目）的最终状态为准：重复调用同 name/value 的最终密钥状态
  与单次调用相同，故 `idempotent=true`。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）→ `-32000` + `reason` + 事件/兜底记录；闸门前无密钥写入。
  - 参数非法（缺/错类型、非法 name、值超限 `TooLarge`）→ `-32602`；密钥未写入（审计可记拒绝）。
  - 审计意图落盘失败 → fail-closed，**在密钥后端写入之前**失败；错误确认未存储。
  - keyring 不可用/锁定/后端失败 → 显式 `-32000` 服务错误（`data.kind` 取
    `persistence`/`unavailable`，归宿主映射细化）；**不得明文回落**，且只有确认条目未成功更新
    时才可返回 `error`。不推 `plugin.call_rejected`、不写兜底记录。
  - 超时/结果未知：`idempotent=true`，可安全重试同 name/value，最终状态一致。
  - 对偶约束：`result` 才表示已存储；已成功后不得改回 `error`。
- **与 mutation=false 对偶关系**：`secrets.get` 读回刚写入的值；`secrets.list` 反映 name 可见；
  `secrets.delete` 删除该条目、`secrets.clear` 清空命名空间，四者同属 `secrets.own`。读方法
  `mutation=false/idempotent=true`，不改变密钥域；写方法改变密钥域并被读方法观测。注意读与写
  共享同一 capability：**已有 `secrets.own` 批准会在指纹不变的情况下覆盖新写方法**，见 §4。
- **开放阻塞项**：`secrets.own` 的 mutation 授权范围需 owner 裁定与 UI 明确披露/重审语义；
  secrets handler 需在能力闸门后接线且不得接受 namespace 覆盖；后端失败契约须保证仅在未成功
  更新时回错。

### 3.3 `secrets.delete`

- **六元组**：`{service: "secrets", method: "delete", capability: "secrets.own",
  mutation: true, idempotent: true, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状**：`params.params = { "name": string }`；结果建议
  `{ "deleted": true|false }`（最终形状归宿主接线定稿，不得回显密钥值）。
- **副作用**：先落元数据审计意图，再删除本插件命名空间内的单个 keyring 条目；密钥值不可恢复。
  目标不存在时密钥域不变；审计仍只增。重复删除的最终状态同为“条目不存在”，故
  `idempotent=true`（即使第二次得到 `not_found` 语义，也不会产生重复业务副作用）。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）→ `-32000` + `reason` + 事件/兜底记录；不删除。
  - 参数非法（缺/错类型、非法 name）→ `-32602`；不删除。
  - `NotFound`（目标已不存在）→ **不得归入授权拒绝**。推荐宿主适配层规范化为确定成功结果
    （如 `{"deleted": false}`），使幂等重试结果一致；若宿主选择显式服务错误，必须用文档化
    `-32000` + `kind` 表达且无任何副作用（需宿主接线波次定稿并写入本文档镜像）。
  - keyring 不可用/锁定/后端失败 → 显式 `-32000` 服务错误，仅在条目未被删除时返回；不推
    `plugin.call_rejected`、不写兜底记录。
  - 超时/结果未知：`idempotent=true`，安全重试——仍在则删除，已不存在则得到 absent 结果；
    不可能产生重复副作用。
  - 对偶约束：删除已成功后不得改回 `error`；审计失败在删除前 fail-closed，条目保持。
- **与 mutation=false 对偶关系**：`secrets.put` 的逆向操作；成功删除后 `secrets.list` 不再
  包含 name、`secrets.get` 报 `not_found`。与读方法同属 `secrets.own`，共享 §4 的批准范围前置
  条件。
- **开放阻塞项**：`not_found` 映射需宿主适配层定稿并文档化；`secrets.own` 授权范围裁定；
  secrets handler 经闸门接线。

### 3.4 `secrets.clear`

- **六元组**：`{service: "secrets", method: "clear", capability: "secrets.own",
  mutation: true, idempotent: true, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状**：`params.params = {}`（无参方法也必须传空对象，省略即 `-32602`）；
  结果 `{ "count": integer }`（删除条目数）。
- **副作用**：先落一行带条目数的元数据审计 `secrets.clear`，再删除本插件命名空间内全部条目；
  不可恢复；不触碰其它插件命名空间与保留名；空命名空间下最终状态不变（`count=0`），审计只增。
  重复调用最终状态同为空命名空间，故 `idempotent=true`。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）→ `-32000` + `reason` + 事件/兜底记录；不删除。
  - 参数非法（非空对象含未知成员或 `$eb_file`）→ `-32602`；不删除。
  - **部分失败破坏项（当前实现，开放前必须修复）**：现有
    `SecretsSession::clear` 逐条删除，若中途某条 `backend.delete` 失败会**已删除前面若干条后
    返回 `error`**，违反 §6.7.1「宿主只在服务调用未产生成功副作用时回 `error`」的对偶约束。
    开放前宿主必须改为以下之一：全有或全无（失败不产生任何删除）、或返回携带部分/剩余信息的
    成功结果（让插件明确知道已删除部分并可安全重试）、或以其他方式保证回错前零副作用。
  - keyring 不可用/锁定/后端失败：按上述修复后的部分失败语义处理，不得静默部分成功，不得
    明文回落。
  - 超时/结果未知：`idempotent=true`，安全重试 `clear`，最终收敛为空命名空间（重试可能
    `count=0`）。
  - 对偶约束：任何条目删除成功后不得仅以 `error` 回应（除非上述显式部分失败契约被定义）。
- **与 mutation=false 对偶关系**：清空 `secrets.list` 枚举的全部条目，并使此前所有
  `secrets.get` 转为 `not_found`；是 `secrets.put` 在整个命名空间上的逆操作。与读方法同属
  `secrets.own`，共享 §4 批准范围前置条件。
- **开放阻塞项**：部分失败/错误契约必须先按 §6.7.1 收口；`secrets.own` 授权范围裁定；
  secrets handler 经闸门接线。

### 3.5 明确未登记（避免被误当作候选）

- `schedule.pause` / `schedule.resume` / `schedule.cancel` / `schedule.update`：当前
  `ScheduleService` 契约没有这些方法（只有 `schedule`），本批不登记、不编造。
- secrets 的宿主侧 `clear_namespace` 与 `.evobuddy` 管理 UI 动作是宿主/用户路径，不登记为
  插件可调用的 `host.invoke` 方法。

---

## 4. 授权面开放前置条件（EvoPlugin-Spec#2 与 mutation=true 的关系）

### 4.1 Spec#2 阶段二与 `mutation` 的关系

- **协议已闭合，但注册不等于开放**：EvoPlugin-Spec#2 已关闭，阶段二批准模型与 `host.invoke`
  六步闸门是协议规范；`mutation` 字段**不影响授权是否需要批准**（§6.7.2），只影响展示与审批
  UI 呈现。`mutation=true` 与 `mutation=false` 走完全相同的第 1–6 步检查，`mutation=false`
  不豁免任何一步（§6.7.3）。
- **不存在免批例外**：宿主 Bootstrap 窗口（§6.7.1）规定，批准机制尚未落地/未批准时，任何
  已登记并开放的方法（含只读）一律被拒（`not_approved` / `integrity_unavailable`）；分批开放
  只是登记顺序，不得实现为临时放行或隐式免批旁路。
- **能力声明不是授权**：清单 `capabilities` 只是申请；必须是宿主保存的用户批准记录绑定
  `{capabilities 集合, execution 档, content_hash}` 指纹才生效（§6.4/§6.5）。整组批准，本规范
  不定义“只批准部分能力”。

### 4.2 capability 类与 mutation 的交叉点（关键风险）

| capability | 现有 mutation=false 方法 | 本批 mutation=true 候选 | 能力目录/指纹状态 | 开放前置 |
| :-- | :-- | :-- | :-- | :-- |
| `schedule.read` | `schedule.list`、`schedule.get` | —（不同 capability） | 已在宿主能力目录 | 既有只读面 |
| `schedule.write` | — | `schedule.schedule` | **未在宿主能力目录**；新增能力会进入声明集合与指纹 | 加入能力目录；插件声明 `schedule.write` → 指纹变化 → 需批准 |
| `secrets.own` | `secrets.list`、`secrets.get` | `secrets.put`、`secrets.delete`、`secrets.clear` | 已在宿主能力目录，且被读方法共用 | **同一能力新增写方法不改变能力集合/指纹**：已批准读的插件在宿主升级后会自动获得写/删权限，需 owner 裁定与 UI 披露/重审 |

对 `secrets.own` 的两条可选路径（**需 owner 裁定，本文不擅自改协议/宿主**）：

- **A. 保持 `secrets.own` 单一能力**（与 issue #78“申请 `secrets.own` 读写自己条目”口径一致）：
  必须同时落地显式披露与重审策略，例如 Settings/审批 UI 在能力明细中列出该能力当前覆盖的
  全部方法并标注含 mutation 方法；评估是否在宿主升级发现写方法时强制重审，或明确告知用户
  “批准 `secrets.own` 即覆盖后续同能力方法”。不得静默扩展已批准用户的权限。
- **B. 拆分 mutation 能力**（如另设 `secrets.write`）：新方法映射到新能力，插件需声明并单独
  批准，指纹随能力集变化；但需修改 §6.2 示例/capability 目录与宿主实现，且与业务期望的“一次
  批准自己的 secrets”可能冲突，须 owner 决策。

与 `schedule.write` 的关系相反：新增能力会改变批准指纹，**不能**沿用 `schedule.read` 的批准；
`mutation=true` 本身不会让调用绕过 `undeclared`（未声明）或 `not_approved`（未批准）。

### 4.3 前置条件清单（P1–P6，与 JSON `preconditions` 对应）

- **P1 阶段二强制与内容完整性已落地**：EvoPlugin-Spec#2 已关闭；宿主 #75/#110/#111 已接线
  真实批准状态、内容 hash 复核与六步闸门（当前 `c2j/mutation-ui` 基线含此实现）。开放前仍需
  宿主测试证明每条 mutation 候选逐条走完六步且无旁路；发布验证归宿主波次。
- **P2 owner 对 capability 映射裁定**：`secrets.own` 是否覆盖 mutation（A/B 路径）必须明确；
  `schedule.write` 加入宿主能力目录。声明能力永远不等于授权（§6.1）。
- **P3 宿主登记表/处理接线与能力目录**：EvoBuddy `crates/eb-api/src/registry.rs` 增加四条
  六元组与目录项；`DefaultInvokeExecutor`/能力处理器必须在同一闸门之后实现各方法；服务未接线
  时 `unavailable` 不得伪装成成功；运行时不得用未登记方法兜底。
- **P4 mutation 感知的审批 UI 与披露**：Settings/插件页展示 mutation 差异、能力覆盖方法与
  重新批准流程（并行 EvoBuddy UI 接线波次消费本登记表；措辞红线沿用 §6.1：不是 OS 沙箱、
  不是“已限制”）。
- **P5 关闭失败语义阻塞项**：`secrets.clear` 部分失败错误契约（§3.4）；`secrets.delete`
  `not_found` 映射（§3.3）；`secrets.put/delete` 错误仅在无副作用时返回；`schedule.schedule`
  的 `delay_secs` 上界与 `fresh_id` 跨进程同毫秒碰撞（#77 阶段一 P3）。
- **P6 发布/版本与登记对账**：确认真实 `Since`（`v0.7.42` tag 是否已含本实现；若已发布则回填
  下一发行版本）；宿主 Rust 登记表与本 JSON 必须逐字段一致（两侧漂移以单一权威对账，禁止
  静默分叉）；本文件变更本身不 push、不开放授权。

### 4.4 开放时序建议

1. **当前**：本批保持 `registered_candidates_not_open`；本仓库不开放任何授权，宿主不激活。
2. **先读路径**：维持既有 `mutation=false` 读方法分批开放；它们同样必须经完整批准闸门。
3. **`secrets.put`**：幂等、fail-closed、命名空间受限、可覆盖；先落地 P2（secrets 能力范围
   裁定）+ P3/P4 后开放。
4. **`secrets.delete`**：幂等、作用域受限但不可逆；在 `not_found` 映射定稿后开放。
5. **`schedule.schedule`**：非幂等、产生未来用户可见派发；在输入/ID 加固与结果形状接线后开放。
6. **最后 `secrets.clear`**：作用域最广且完全不可逆，仅在部分失败错误契约按 §6.7.1 修复且
   测试覆盖后开放。

每一批开放均需宿主版本/`Since` 真实回填、完整闸门回归与 UI 审批披露同步；禁止跳过
`not_approved` / `undeclared` / `integrity_unavailable` 任何一项，也不得把本批登记当作放行。

---

## 5. 与 §6.7.3 六步闸门语义一致性自查

| 闸门步骤 | 本批 mutation=true 条目的行为 | 自查结论 |
| :-- | :-- | :-- |
| 1. 禁用检查 | 插件禁用 → `-32000` + 既有禁用文案，`reason=disabled`；因先于登记表查找，`capability=null`，`service`/`method` 取帧可提取值/null；推事件 + 兜底记录；无副作用 | 一致（§6.7.3/§6.5） |
| 2. 帧形状校验 | 帧级非法 `-32600`；`params` 形状非法（缺 `params.params`、未知成员、`$eb_file`、类型不符）`-32602`；不推事件、不写兜底、不置 `Dead`、无副作用 | 一致（§6.7.1 帧校验细节） |
| 3. 登记表 / 版本查找 | 按 `(service, method)` 查表并核对宿主版本 ≥ `Since`；未登记或低于 `Since` → `-32601`（按未知 service/method）；本机 `Since=0.7.42` 版本语义待 P6 回填确认 | 一致（激活前宿主表未含本批时按未知处理，符合） |
| 4. capability 声明归属 | 取条目 `capability`（`schedule.write` / `secrets.own`），须在插件当前声明集合且已登记于宿主能力目录；否则 `-32000`，`reason=undeclared`；**不读批准记录**；`schedule.write` 尚未在目录，故激活前必修；`secrets.own` 已在目录但声明仍必需 | 一致；已识别 `schedule.write` 目录缺口为 P2/P3 |
| 5. 批准状态与指纹 / 内容复核 | 按 §6.5 映射表给出唯一 `not_approved` / `revoked` / `fingerprint_changed` / `integrity_unavailable`；第 5 步内条件互斥；`mutation=true` 无任何豁免；拒绝推事件 + 兜底记录 | 一致；另暴露 `secrets.own` 指纹不变（§4.2）为业务前置风险，非闸门语义冲突 |
| 6. 执行 | 全部通过才执行；服务失败 `-32000` + `data.kind`（`contention`/`persistence`/`timeout` 及宿主细化 `unavailable`），不推事件、不写兜底；参数校验失败归 `-32602`；`kind=timeout` 仅确认未执行；`result`=成功、`error`=未执行、超时/无响应=结果未知 | 一致；`secrets.clear` 现有部分失败会破坏“error=未执行”对偶，已列为 P5 阻塞项，未修复前不得激活 |

附加自查：

- **多错误优先级唯一**：任一步失败即终止后续；本批没有新增错误码、错误形状或绕过顺序。
- **兜底记录规则**：仅第 1/4/5 步授权拒绝推 `plugin.call_rejected` 并写兜底；第 2/3 步与第 6 步
  执行失败不写；`mutation=true` 不改变归属。
- **请求-响应与幂等**：`schedule.schedule` `idempotent=false` → 超时/结果未知不得自动重试；
  `secrets.put/delete/clear` `idempotent=true` → 结果未知可安全重试，且各条已注明审计只增与
  域状态幂等的判定口径。
- **payload 内联**：所有候选 `params.params` 必须内联对象，`$eb_file` 引用 `-32602`；帧总大小
  受 8 MiB 上限约束，大载荷通道不由本批定义。
- **与 §6.7.1 Bootstrap 窗口**：本批登记不改变“未批准一律拒绝”的规则，不引入任何免批例外。

---

## 6. 与 EvoBuddy 宿主接线波次的接口约定（机器可读交接）

交接物：[`registry/host-invoke-methods.json`](host-invoke-methods.json)（`format_version: 1`）。

### 6.1 数据格式

```json
{
  "format_version": 1,
  "kind": "evobuddy-host-invoke-method-registry",
  "status": "registered_candidates_not_open",
  "entries_count": 4,
  "capabilities": [ ... ],
  "methods": [
    { "service": "schedule", "method": "schedule", "capability": "schedule.write",
      "mutation": true, "idempotent": false, "Since": "0.7.42" }
  ],
  "read_only_counterparts_snapshot": [ ... ],
  "annotations": {
    "schedule.schedule": {
      "status": "candidate_not_open",
      "summary": "...",
      "params_shape": { ... },
      "result_shape": { ... },
      "side_effects": [ ... ],
      "failure_strategy": { ... },
      "dual_methods": [ ... ],
      "dual_relation": "...",
      "open_blockers": [ ... ]
    }
  },
  "preconditions": [ ... ],
  "suggested_opening_sequence": [ ... ],
  "handoff_contract": { ... }
}
```

消费约定：

1. **`methods` 数组 = 六元组登记表**：每条对象**恰好六个键**
   `service` / `method` / `capability` / `mutation` / `idempotent` / `Since`；`mutation` 与
   `idempotent` 为布尔（`idempotent` 必填、无缺省），`Since` 为三段数字字符串（宿主 Rust
   字段名映射 `since`）。`annotations` 是展示/测试元数据，不得混入六元组或改变其语义。
2. **严格校验**：`(service, method)` 唯一；`service`/`method` 符合 `^[a-z][a-z0-9-]*$`；
   `capability` 符合 §6.2 词法并在能力目录中（`schedule.write` 激活前需补登记）；任何字段
   缺失/类型不符/未知六元组外字段按无效条目处理，不静默补默认值。
3. **状态门槛**：顶层 `status` 与本批全部 `annotations[*].status` 当前均为
   `registered_candidates_not_open`；宿主不得把 `methods` 直接并入可执行表并开放，必须等对应
   `open_blockers` 与 P1–P6 关闭；开放时宿主 `HOST_INVOKE_METHODS` 条目与本 JSON 逐字段一致。
4. **能力目录检查表**：`capabilities` 列出每个能力的 `catalog_status` 与覆盖方法；
   `schedule.write` 标记 `candidate_not_in_host_catalog`，`secrets.own` 标记 `in_host_catalog`
   但附带批准指纹/范围披露说明；UI 接线波次可据此渲染 mutation 标记与能力覆盖说明。
5. **只读对偶快照**：`read_only_counterparts_snapshot` 仅作对偶展示与 UAT 对照，不是读方法的
   权威登记；读方法以宿主既有 `HOST_INVOKE_METHODS` 为准，若快照漂移由后续变更同步本 JSON。
6. **运行时不读表**：授权判定必须使用宿主编译/固定版本的登记表与批准存储，**不得**在调用时
   读取或下载本 JSON；本 JSON 是设计/接线交接物与文档权威镜像。
7. **变更流程**：新增/修改 mutation 条目须同时更新本 Markdown、本 JSON、宿主
   `crates/eb-api/src/registry.rs` 与测试（六元组一致、闸门无豁免），并在 `Since` 发布回填后
   同步镜像；本文本波次不修改协议 schema / examples / conformance，也不改动任何宿主仓库文件。

---

## 7. 待 owner / 后续波次确认与已知限制

- `secrets.own` 是否继续同时覆盖读与写（§4.2 路径 A/B）——**开放阻塞项**；
- `v0.7.42` 已存在发行 tag 与当前树 `Since=0.7.42` 的衔接（P6）——发布前必须确认真实下界；
- `secrets.clear` 部分失败语义、`secrets.delete` 的 `not_found` 表示形态、`secrets.put` 后端
  失败保证——宿主实现波次收口后需更新本表镜像；
- `schedule.schedule` 的 `delay_secs` 上界与 `fresh_id` 跨进程碰撞（#77 阶段一 P3）——
  可在开放前修复或由 owner 明确接受；
- 审批 UI 的 mutation 呈现与“同一能力新增方法不改变指纹”的披露方式由并行宿主 UI 波次落地，
  以本登记表 JSON 为锚；
- 本文不定义新的受控通道、不改 `host.action`、不改变任何既有 `mutation=false` 条目。
