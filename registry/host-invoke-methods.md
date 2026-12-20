# #76 中央登记表扩充：`host.invoke` mutation=true 首批候选方法

| 项 | 值 |
| :-- | :-- |
| 状态 | **已登记候选，未开放授权**（`registered_candidates_not_open`） |
| 日期 | 2026-12-20（ISO 8601 UTC，`YYYY-MM-DD`；实质变更时更新） |
| 关联 issue | c2j/EvoBuddy#76（中央登记表）· c2j/EvoPlugin-Spec#2（阶段二协议，已关闭）· c2j/EvoBuddy#77（ScheduleService / host.invoke 宿主波次）· c2j/EvoBuddy#109（secrets seam / namespace / audit） |
| 协议锚点 | `spec/plugin-protocol.md` §6.1、§6.2、§6.5、§6.6（含 §6.6.2 复核时机 / §6.6.3 TOCTOU）、§6.7.1、§6.7.2、§6.7.3 |
| 机器可读交接物 | [`registry/host-invoke-methods.json`](host-invoke-methods.json) |
| 顶层 schema | [`registry/host-invoke-methods.schema.json`](host-invoke-methods.schema.json)（closed schema，`additionalProperties:false`） |
| 校验器 | [`registry/validate_registry.py`](validate_registry.py)（纯 Python 标准库；schema + 跨条目不变量） |
| authority（canonical） | `https://github.com/c2j/EvoPlugin-Spec/blob/main/registry/host-invoke-methods.json` |
| 范围 | 纯文档/登记数据：只登记 mutation=true 候选方法、记录授权面前置条件、失败语义阻塞项与宿主接线接口约定；**不改** `spec/plugin.schema.json` / `examples/` / `conformance/`，**不开放任何授权**，不改宿主代码或 UI |
| 基线 | EvoPlugin-Spec `origin/main = 4887b0b`（含 PR#9）；宿主事实参照 EvoBuddy `c2j/mutation-ui = 1325559`（含 PR#111 六步闸门与 step 5b）、`schedule-service = 06244e2`、`secrets-78 = 2022e9b` |

> 术语修正：issue 行文中的 `secrets:own` 按 §6.2 词法应为 **`secrets.own`**（点分小写标识符，
> 冒号不合法）；本表与宿主机现有登记表、能力目录一致使用 `secrets.own`。

---

## 0. 结论摘要

1. 首批登记 **4 条** mutation=true 候选方法，六元组
   `{service, method, capability, mutation, idempotent, Since}` 齐全：
   `schedule.schedule`（`schedule.write`，`idempotent=false`）与
   `secrets.put` / `secrets.delete` / `secrets.clear`（`secrets.own`，`idempotent=true`）。
2. 四条均为**已登记候选、未开放**：宿主侧不得在本文前置条件（§4）满足前把它们加入可执行
   登记表或对外宣称可用；`mutation=true` 不豁免 §6.7.3 任何一步闸门（或 §6.6.2/§6.6.3 的调用
   前即时复核），也不构成免批路径。
3. **`schedule.write` 预声明升级通道（P1-1）**：§6.2 保留词法合法但未入宿主目录的能力名于
   声明集合与批准指纹中。插件现在声明 `schedule.write` 并获批后，宿主日后把 `schedule.write`
   加入能力目录并开放 mutation 方法时，声明集合/execution/content hash 可能都不变，旧批准会
   直接授权新 mutation 方法。本登记表采用 **fail-closed 裁定**：catalog 激活时必须强制重审/
   拒绝所有含 `schedule.write` 指纹的旧批准（不接受自动授权）；该裁定记录在
   `approval_upgrade_policy.schedule.write` 并标注**待 owner 追认**。
4. 关键开放阻塞项（§3 逐条、§4 P5 汇总）：`schedule.schedule` 无 caller/plan ownership 绑定、
   无任务数/状态文件配额；secrets 审计 JSONL 无轮转/保留/大小上限与满盘 fail-closed 契约；
   #109 seam 与 `host.invoke` 的收口未完成（私有 `-321xx` 错误码、`delete` 返回 `{}` 且
   `NotFound` 是错误、`handle_secrets_request` 未拒绝未知成员、`MAX_VALUE_BYTES=1 MiB` 未入表、
   `TooLarge` 归类、namespace folding collisions 全员禁用接线）；`secrets.clear` 部分失败可能
   “已产生副作用却返回 error”；`secrets.own` 同能力新增写方法不改变指纹；`schedule.write`
   预声明升级；`Since=0.7.42` 与 `v0.7.42` tag 的发布回填。
5. **登记表工程口径（待 owner 追认）**：`idempotent=true` 的幂等状态域定义为 **keyring 业务
   状态，排除只增不可变审计日志**（见 §4.5 与 JSON `idempotency_policy`）；并锚定 §6.6.2/§6.6.3
   的调用前复核与 TOCTOU 对抗验证（宿主 step 5b `recheck_before_invoke`）。
6. 建议开放时序：保持本批关闭 → mutation=false 读路径（既有）→ `secrets.put` →
   `secrets.delete` → `schedule.schedule` → 最后 `secrets.clear`；每一批都必须经完整六步闸门、
   step 5b 复核与用户批准，不得临时放行。
7. 机器可读交接物为 `registry/host-invoke-methods.json`：`methods` 数组每条**恰好六个键**
   （`Since` 大写，宿主 Rust 字段映射 `since`），描述/失败策略/对偶关系放在 `annotations`；
   顶层字段、版本演进规则与取值格式由 `registry/host-invoke-methods.schema.json` 定义，并可用
   `python3 -I registry/validate_registry.py` 机器校验。

---

## 1. 依据与事实基线（只读核对）

- **协议口径**：EvoPlugin-Spec `spec/plugin-protocol.md`（当前 main 已含 PR#9 §6.7）。
  §6.1/§6.2 定义 `capabilities`/`execution` 声明与未知能力名保留语义；§6.5 定义批准状态→拒因
  映射与拒绝兜底；§6.6.2/§6.6.3 定义每次调用前强制复核与 TOCTOU；§6.7.1 定义
  “收到 `result` 才算成功 / 收到 `error` 视为未执行 / 超时无响应视为结果未知”的对偶约束；
  §6.7.2 定义六元组与 `idempotent` 必填无缺省；§6.7.3 定义固定顺序六步闸门、多错误优先级
  唯一规则、兜底记录边界与错误分类。
- **宿主现状（只读参照，未修改）**：
  - EvoBuddy `crates/eb-api/src/registry.rs` 的 `HOST_INVOKE_METHODS` 当前只登记 4 条
    `mutation=false`：`schedule.list`、`schedule.get`（`schedule.read`）、`secrets.list`、
    `secrets.get`（`secrets.own`），`Since` 均为 `0.7.42`；`HOST_CAPABILITY_CATALOG` 当前为
    `["schedule.read", "secrets.own"]`。
  - EvoBuddy `crates/plugins/eb-plugin-ext-loader/src/host_invoke.rs`（PR#111）实现六步闸门、
    **step 5b `recheck_before_invoke`**（§6.6.2/§6.6.3 TOCTOU 防护）、`plugin.call_rejected`
    事件与兜底记录；`ServiceFailureKind` 已含 `contention` / `persistence` / `timeout` /
    `unavailable`。
  - Schedule 服务契约 `crates/eb-api/src/schedule.rs`：当前只有
    `ScheduleService::schedule(ScheduleIntent::Once { title, prompt, delay_secs, scope })`
    → `Result<PlanId, ScheduleError>`；`ScheduleError = LockContention | InvalidRequest |
    PersistenceFailed`，实现先锁后写、`save_jobs` 成功才 `Ok`。`ScheduleIntent::Once` 仅带
    `scope: task|cross`，**没有调用插件 ID/plan ownership 绑定**；title/prompt 只受 8 MiB 帧
    上限约束，**没有任务数量或状态文件大小配额**。
  - Secrets 服务 `crates/eb-api/src/secrets.rs`（#78/#109）：`SecretsSession` 提供
    `put/get/delete/list/clear`，命名空间由宿主从插件 id 派生；审计为只增 JSONL，**无轮转/
    保留/大小上限**；`MAX_VALUE_BYTES = 1024 * 1024`（1 MiB）；`SecretsError` 携带私有
    `-321xx` 码（`-32101`..`-32107`）；`delete` 成功返回 `{}`、目标不存在返回 `NotFound`
    错误；预留 RPC seam `handle_secrets_request` 支持 `secrets.put/get/delete/list/clear`，
    当前仅拒绝 `ns` 字段、**不拒绝其它未知成员**；`namespace_collisions` 已能检测折叠后冲突，
    但需宿主对所有已加载插件 id 计算并**全员禁用**冲突插件。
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
> 与下节失败语义/所有权/配额/审计/seam 阻塞项关闭之前不得激活；激活前任何调用仍按宿主既有表
> 处理（本批未登记于宿主可执行表时，按 §6.7.3 第 3 步返回 `-32601`）。
> `capabilities[].methods` 的数组范围是 `this_batch_mutation_candidates_only`（仅本批
> mutation=true 候选），不是该能力的当前全集；`secrets.own` 的读方法见上表快照，完整能力覆盖
> 需合并两处；`schedule.write` 本批只覆盖 `schedule.schedule`。

---

## 3. 逐条登记详情（副作用 / 失败策略 / 与 mutation=false 对偶）

### 3.1 `schedule.schedule`

- **六元组**：`{service: "schedule", method: "schedule", capability: "schedule.write",
  mutation: true, idempotent: false, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状（建议，归宿主接线波次定稿）**：`params.params` 内联
  `{ "title": string, "prompt": string, "delay_secs": integer>0, "scope": "task"|"cross" }`；
  结果 `{ "plan_id": "<PlanId>" }`。`params.params` 必须内联，出现 `$eb_file` 即 `-32602`。
  `title`/`prompt` 目前除 8 MiB 内联帧上限外**无字段配额**；`delay_secs` **无上界**。
- **副作用**：取得宿主调度文件排他锁，向宿主调度状态（`~/.evobuddy/scheduled.json`）追加一条
  one-shot 任务并原子落盘；**只有持久化成功才返回 `PlanId`**；任务到期后由宿主产生用户可见的
  定时提示词派发。现状是 `ScheduleIntent::Once` 只存 `scope: task|cross`，**不绑定调用插件 ID、
  无 plan ownership 模型，也无每插件待执行任务数/状态文件大小配额**：反复调用可持续扩大宿主
  状态并排队未来用户可见派发，直到所有权/配额阻塞项关闭。不改动其它任务、插件文件或网络
  状态。重复调用会生成**新的独立任务**（每次新 `PlanId`），因此 `idempotent=false`。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）或 §6.6.2/§6.6.3 的调用前即时复核（宿主 step 5b
    `recheck_before_invoke`）→ `-32000` + `reason`，按授权拒绝推 `plugin.call_rejected` 并写
    兜底记录；发生在副作用之前。
  - 参数非法（title/prompt 空、`delay_secs=0`、类型不符/未知成员）→ `-32602`；无副作用、
    不推拒绝事件、不写兜底记录。
  - **所有权/配额（待实现，开放阻塞）**：现有实现没有调用方插件绑定或任务数/状态文件上限；
    激活前宿主必须把新建任务绑定到调用插件 ID / plan ownership 模型，并执行每插件配额，超限
    时返回明确分类且无副作用的服务失败（`-32000` + `kind`）；在此之前本条目保持关闭。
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
  批准不覆盖本方法**；且因 §6.2 预声明保留，预声明的 `schedule.write` 旧批准也不得在宿主
  catalog 激活时被自动授权（见 §4.2 与 P1-1 裁定）。
- **开放阻塞项**：
  1. `schedule.write` 尚未进入宿主能力目录；加入目录时必须执行 fail-closed 重审：所有指纹
     声明集合含 `schedule.write` 的旧批准强制拒绝/重审，不得自动授权
     （`approval_upgrade_policy.schedule.write`，待 owner 追认）。
  2. 调用方/plan ownership 契约缺口：无调用插件 ID 绑定、无 plan 归属模型；宿主需记录归属
     并与 `schedule.list/get` 一致暴露。
  3. 配额缺口：title/prompt 仅受 8 MiB 帧上限，无每插件待执行任务数/状态文件大小上限；需定义
     配额与无副作用超限拒绝路径。
  4. `schedule.write` 的 `ScheduleService` 适配器与结果形状需接线；能力闸门 + step 5b
     `recheck_before_invoke` 必须位于执行前；需为本条补方法级对抗回归（§6.6.2/§6.6.3）。
  5. #77 阶段一记录的 P3：同毫秒跨进程 `fresh_id` 碰撞、`delay_secs` 无上界，需先加固或由
     owner 明确接受。
  6. 审批 UI 必须区分 mutation 方法并展示 `schedule.write` 申请；catalog 激活时把旧预声明批准
     强制进入重审/拒绝流程，不得静默放行。

### 3.2 `secrets.put`

- **六元组**：`{service: "secrets", method: "put", capability: "secrets.own",
  mutation: true, idempotent: true, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状**：`params.params = { "name": string, "value": string }`（name 为规范条目名，
  不得携带 namespace 或保留名；`value` 为内联载荷，**UTF-8 字节长度 ≤ 1048576 bytes（#109
  `MAX_VALUE_BYTES = 1 MiB`）**，超出产生 `TooLarge`）；结果 `{}`（宿主可扩展元数据，但不得
  回显密钥值）。请求含 `ns` 或任何未知成员必须拒绝。
- **副作用**：命名空间由宿主从插件 id 派生、拒绝请求自报 `ns`；先持久化一行元数据审计意图
  （不记录密钥值或派生值），再向 OS keyring 写入带信封的条目；同名覆盖旧值。审计为只增留痕，
  幂等判定域为受管 keyring 业务状态（见 §4.5 / `idempotency_policy`），重复调用同 name/value
  的最终密钥业务状态与单次调用相同，故 `idempotent=true`（重试新增审计行不违反幂等定义）。
  **审计 JSONL 目前无轮转/保留/大小上限**：被反复 put/delete 驱动会无界增长；满盘时必须
  fail-closed 且不得在审计落盘前写入密钥（开放阻塞）。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）或 step 5b 即时复核 → `-32000` + `reason`，推事件 + 兜底记录；
    闸门/审计前无密钥写入。
  - 参数非法（缺/错类型、非法 name、未知成员）或值超限 `TooLarge` → 建议归 `-32602`；
    **当前 #109 seam 输出私有 `-321xx`（含 `TooLarge` 的 `-32106`）**，激活前宿主适配层必须
    完成协议映射，不得在 `host.invoke` 泄漏私有码。密钥未写入（审计可记拒绝/结果行）。
  - 审计意图落盘失败 → fail-closed，**在密钥后端写入之前**失败；错误确认未存储（满盘/不可写
    行为须在开放前显式定义）。
  - keyring 不可用/锁定/后端失败 → 显式 `-32000` 服务错误（`data.kind` 取
    `persistence`/`unavailable`，归宿主映射细化）；**不得明文回落**，且只有确认条目未成功更新
    时才可返回 `error`。不推 `plugin.call_rejected`、不写兜底记录。
  - 超时/结果未知：`idempotent=true`，可安全重试同 name/value，最终 keyring 业务状态一致
    （审计行只增且不属于幂等状态域，见 §4.5）。
  - 对偶约束：`result` 才表示已存储；已成功后不得改回 `error`。
- **与 mutation=false 对偶关系**：`secrets.get` 读回刚写入的值；`secrets.list` 反映 name 可见；
  `secrets.delete` 删除该条目、`secrets.clear` 清空命名空间，四者同属 `secrets.own`。读方法
  `mutation=false/idempotent=true`，不改变密钥域；写方法改变密钥域并被读方法观测。注意读与写
  共享同一 capability：**已有 `secrets.own` 批准会在指纹不变的情况下覆盖新写方法**，见 §4.2。
- **开放阻塞项**：
  1. `secrets.own` 的 mutation 授权范围需 owner 裁定与 UI 明确披露/重审语义（§4.2 / `approval_upgrade_policy.secrets.own`）。
  2. 幂等状态域工程口径（keyring 业务状态，排除 immutable audit log）待 owner 追认（§4.5 / `idempotency_policy`）。
  3. #109 seam 收口：私有 `-321xx` → 协议码映射；`TooLarge` 建议 `-32602`；`handle_secrets_request`
     当前只拒 `ns`、不拒绝其它未知成员，需按 `deny_unknown_fields` 拒绝未知成员（`-32602`）；
     `MAX_VALUE_BYTES=1 MiB` 入表并文档化。
  4. namespace folding collisions：宿主必须对所有已加载插件 id 计算折叠碰撞并**全员禁用**冲突
     插件的 secrets 接线（fail-closed），否则 caller→namespace 身份面不完整。
  5. 审计轮转/保留/上限缺失：JSONL 无界增长风险；需定义 retention/rotation/大小上限与满盘
     fail-closed 行为（不得在审计未落盘时写密钥）。
  6. secrets handler 需在能力闸门（含 step 5b）后接线，且不得接受 namespace 覆盖参数。
  7. 后端失败契约须保证仅在未成功更新时回错。

### 3.3 `secrets.delete`

- **六元组**：`{service: "secrets", method: "delete", capability: "secrets.own",
  mutation: true, idempotent: true, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状**：`params.params = { "name": string }`（未知成员拒绝）；结果建议
  `{ "deleted": true|false }`（最终形状归宿主接线定稿，不得回显密钥值）。**当前 #109 seam
  成功时返回 `{}`，且目标不存在时把 `NotFound` 映射为私有错误码 `-32103`**；宿主适配层必须
  在激活前统一并文档化该形状/语义。
- **副作用**：先落元数据审计意图，再删除本插件命名空间内的单个 keyring 条目；密钥值不可恢复。
  目标不存在时密钥域不变；审计仍只增（不属于幂等状态域，见 §4.5）。重复删除的最终 keyring
  业务状态同为“条目不存在”，故 `idempotent=true`（即使第二次得到 absent 语义，也不会产生
  重复业务副作用）。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）或 step 5b 即时复核 → `-32000` + `reason`，推事件 + 兜底记录；
    不删除。
  - 参数非法（缺/错类型、非法 name、未知成员）→ `-32602`；不删除。
  - `NotFound`（目标已不存在）→ **不得归入授权拒绝，也不得泄漏私有 `-32103`**。推荐宿主
    适配层规范化为确定成功结果（如 `{"deleted": false}`），使幂等重试结果一致；若宿主选择
    显式服务错误，必须用文档化 `-32000` + `kind` 表达且无任何副作用。当前 seam 成功返回
    `{}` 且 `NotFound` 报错，需先调和并写入本表镜像。
  - 审计 JSONL 无轮转/上限：反复 delete 可驱动无界增长；满盘须在删除前 fail-closed（条目
    保留）。
  - keyring 不可用/锁定/后端失败 → 显式 `-32000` 服务错误，仅在条目未被删除时返回；不推
    `plugin.call_rejected`、不写兜底记录。
  - 超时/结果未知：`idempotent=true`，安全重试——仍在则删除，已不存在则得到 absent 结果；
    不可能产生重复业务副作用。
  - 对偶约束：删除已成功后不得改回 `error`；审计失败在删除前 fail-closed，条目保持。
- **与 mutation=false 对偶关系**：`secrets.put` 的逆向操作；成功删除后 `secrets.list` 不再
  包含 name、`secrets.get` 报 `not_found`。与读方法同属 `secrets.own`，共享 §4.2 的批准范围
  前置条件。
- **开放阻塞项**：
  1. `not_found` 映射与 `delete` 结果形状需宿主适配层定稿（当前 seam 成功 `{}`、`NotFound`
     为错误/私有 `-32103`）。
  2. #109 seam 收口：私有 `-321xx` → 协议码、未知成员拒绝（`-32602`）、结果形状统一。
  3. `secrets.own` 授权范围裁定；幂等状态域口径待 owner 追认（§4.5）。
  4. 审计轮转/保留/上限与满盘 fail-closed 契约。
  5. namespace folding collisions 全员禁用接线。
  6. secrets handler 经闸门（含 step 5b）接线。

### 3.4 `secrets.clear`

- **六元组**：`{service: "secrets", method: "clear", capability: "secrets.own",
  mutation: true, idempotent: true, Since: "0.7.42"}`；状态 `candidate_not_open`。
- **请求/响应形状**：`params.params = {}`（无参方法也必须传空对象，省略或含未知成员/`$eb_file`
  即 `-32602`）；结果 `{ "count": integer }`（删除条目数）。
- **副作用**：先落一行带条目数的元数据审计 `secrets.clear`，再删除本插件命名空间内全部条目；
  不可恢复；不触碰其它插件命名空间与保留名；空命名空间下最终状态不变（`count=0`），审计只增
  （不属于幂等状态域，见 §4.5）。重复调用最终 keyring 业务状态同为空命名空间，故
  `idempotent=true`。
- **失败策略**：
  - 闸门拒绝（第 1/4/5 步）或 step 5b 即时复核 → `-32000` + `reason`，推事件 + 兜底记录；
    不删除。
  - 参数非法（非空对象含未知成员或 `$eb_file`）→ `-32602`；不删除。**当前
    `handle_secrets_request` 不拒绝未知成员**，激活前必须修复。
  - **部分失败破坏项（当前实现，开放前必须修复）**：现有
    `SecretsSession::clear` 逐条删除，若中途某条 `backend.delete` 失败会**已删除前面若干条后
    返回 `error`**，违反 §6.7.1「宿主只在服务调用未产生成功副作用时回 `error`」的对偶约束。
    开放前宿主必须改为以下之一：全有或全无（失败不产生任何删除）、或返回携带部分/剩余信息的
    成功结果（让插件明确知道已删除部分并可安全重试）、或以其他方式保证回错前零副作用。
  - #109 seam 收口：当前返回私有 `-321xx` 错误码、成功 `{count}`；宿主适配层须映射到协议码并
    拒绝未知成员（`-32602`）。
  - 审计 JSONL 无轮转/保留/上限：`put`/`clear` 循环可无界增长；满盘必须按修复后的部分失败
    语义 fail-closed，不得静默部分成功、不得明文回落。
  - 超时/结果未知：`idempotent=true`，安全重试 `clear`，最终收敛为空命名空间（重试可能
    `count=0`）。
  - 对偶约束：任何条目删除成功后不得仅以 `error` 回应（除非上述显式部分失败契约被定义）。
- **与 mutation=false 对偶关系**：清空 `secrets.list` 枚举的全部条目，并使此前所有
  `secrets.get` 转为 `not_found`；是 `secrets.put` 在整个命名空间上的逆操作。与读方法同属
  `secrets.own`，共享 §4.2 批准范围前置条件。
- **开放阻塞项**：
  1. 部分失败/错误契约必须先按 §6.7.1 收口。
  2. `secrets.own` 授权范围裁定；幂等状态域口径待 owner 追认（§4.5）。
  3. #109 seam 收口：私有 `-321xx` 映射、未知成员拒绝（`-32602`）、严格空对象参数。
  4. 审计轮转/保留/上限与满盘 fail-closed 契约。
  5. namespace folding collisions 全员禁用接线。
  6. secrets handler 经闸门（含 step 5b）接线。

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
  UI 呈现。`mutation=true` 与 `mutation=false` 走完全相同的第 1–6 步检查，外加 §6.6.2/§6.6.3
  的调用前即时复核（宿主 step 5b）；`mutation=false` 不豁免任何一步（§6.7.3）。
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
| `schedule.write` | — | `schedule.schedule` | **未在宿主能力目录**；§6.2 保留未知能力名于声明集合与批准指纹中 | 加入能力目录；**catalog 激活时 fail-closed 强制重审/拒绝所有含 `schedule.write` 指纹的旧批准**（不接受自动授权） |
| `secrets.own` | `secrets.list`、`secrets.get` | `secrets.put`、`secrets.delete`、`secrets.clear` | 已在宿主能力目录，且被读方法共用 | **同一能力新增写方法不改变能力集合/指纹**：已批准读的插件在宿主升级后会自动获得写/删权限，需 owner 裁定与 UI 披露/重审 |

**`schedule.write` 预声明升级裁定（P1-1）**：§6.2 明确“词法合法但不在宿主能力目录中的名字
不拒载、不静默丢弃，并保留在声明集合与批准指纹中”。因此插件可以**现在**就声明
`schedule.write`（阶段一显示“未识别”），在内容/execution 不变的情况下获得批准；此后宿主把
`schedule.write` 加入能力目录并登记 `schedule.schedule` 时，声明集合、execution、content_hash
都可能不变，按指纹比对旧批准会直接授权新的 mutation 方法。此前“插件声明 `schedule.write`
→ 指纹变化 → 需批准”只覆盖从未声明者，不覆盖预声明者。**本登记表采用 fail-closed 方向**：
catalog 激活时必须强制重审/拒绝所有含 `schedule.write` 指纹的旧批准（不得自动授权），并在
`approval_upgrade_policy.schedule.write` 记录，标注**待 owner 追认**；JSON 的
`schedule.schedule` blockers、P2/P3/P4/P6 同步写入。

对 `secrets.own` 的既有读批准（与 `schedule.write` 同类问题，已在库内且已对读方法开放）仍需
owner 在两条路径中裁定（**本文不擅自改协议/宿主**）：

- **A. 保持 `secrets.own` 单一能力**（与 issue #78“申请 `secrets.own` 读写自己条目”口径一致）：
  必须同时落地显式披露与重审策略，例如 Settings/审批 UI 在能力明细中列出该能力当前覆盖的
  全部方法并标注含 mutation 方法；评估是否在宿主升级发现写方法时强制重审，或明确告知用户
  “批准 `secrets.own` 即覆盖后续同能力方法”。不得静默扩展已批准用户的权限。
- **B. 拆分 mutation 能力**（如另设 `secrets.write`）：新方法映射到新能力，插件需声明并单独
  批准，指纹随能力集变化；但需修改 §6.2 示例/capability 目录与宿主实现，且与业务期望的“一次
  批准自己的 secrets”可能冲突，须 owner 决策。

`mutation=true` 本身不会让调用绕过 `undeclared`（未声明）或 `not_approved`（未批准）；上述
升级通道是“批准沿用/指纹不变”的语义风险，不是闸门顺序豁免。

### 4.3 前置条件清单（P1–P6，与 JSON `preconditions` 对应）

- **P1（仅基础设施）阶段二强制与内容完整性基础设施已在宿主 main 落地**：
  `status = met_for_approval_infrastructure_only`。EvoPlugin-Spec#2 已关闭；宿主 #75/#110/#111
  已接线真实批准状态、内容 hash 复核、六步闸门与 step 5b `recheck_before_invoke`。**该状态
  只覆盖批准/完整性基础设施，不表示四条 mutation 方法的 handler 已验证或通过回归**；方法级
  接线与对抗回归归入 P3/P5，开放验证按 P3 执行。
- **P2 owner 追认/裁定**：`schedule.write` 的 fail-closed catalog 激活重审裁定待 owner 追认；
  `schedule.write` 必须加入宿主能力目录；owner 裁定 `secrets.own` 的 mutation 范围（A/B 路径）。
  声明能力永远不等于授权（§6.1）。
- **P3 宿主登记表/处理接线与能力目录 + step 5b 回归**：EvoBuddy
  `crates/eb-api/src/registry.rs` 增加四条六元组与目录项（`schedule.write` 激活强制拒绝旧批准）；
  `DefaultInvokeExecutor`/能力处理器必须在同一闸门之后实现各方法，执行前经过 step 5b
  `recheck_before_invoke`（§6.6.2/§6.6.3 TOCTOU）；每条 mutation 候选需方法级对抗回归证明；
  服务未接线时 `unavailable` 不得伪装成成功；运行时不得用未登记方法兜底。
- **P4 mutation 感知的审批 UI、披露与旧批准重审**：Settings/插件页展示 mutation 差异、能力
  覆盖方法与重新批准流程（并行 EvoBuddy UI 接线波次消费本登记表）；`schedule.write` catalog
  激活时必须把旧预声明批准呈现为强制重审/拒绝；措辞红线沿用 §6.1：不是 OS 沙箱、不是“已限制”。
- **P5 关闭全部开放阻塞项**：`schedule.schedule` caller/plan ownership 绑定与每插件任务数/
  状态文件配额；secrets 审计轮转/保留/大小上限与满盘 fail-closed；#109 seam 收口（私有
  `-321xx` → 协议码、`delete` 返回 `{}` 与 `NotFound` 语义/结果形状、`handle_secrets_request`
  未知成员拒绝、`MAX_VALUE_BYTES=1 MiB` 入表、`TooLarge` → `-32602` 建议、namespace folding
  collisions 全员禁用接线）；`secrets.clear` 部分失败错误契约；`secrets.put/delete` 仅无副作用
  时回错；`schedule.schedule` 的 `delay_secs` 上界与 `fresh_id` 跨进程同毫秒碰撞；owner 追认
  幂等状态域工程口径（§4.5）。
- **P6 发布/版本、schema 校验与登记对账**：确认真实 `Since`（`v0.7.42` tag 是否已含本实现；
  若已发布则回填下一发行版本）；以 `registry/host-invoke-methods.schema.json` +
  `registry/validate_registry.py` 校验通过；宿主 Rust 登记表与本 JSON 逐字段一致（两侧漂移
  以单一权威对账，禁止静默分叉）；本文件变更本身不 push、不开放授权。

### 4.4 开放时序建议

1. **当前**：本批保持 `registered_candidates_not_open`；本仓库不开放任何授权，宿主不激活。
2. **先读路径**：维持既有 `mutation=false` 读方法分批开放；它们同样必须经完整批准闸门与
   step 5b 即时复核。
3. **`secrets.put`**：仅在 owner 对 `secrets.own` 做出裁定、审计轮转/保留/满盘契约落地、
   #109 seam 收口（错误码、未知成员拒绝、`MAX_VALUE_BYTES`/`TooLarge` → `-32602`、folding
   collisions 全员禁用）、后端错误保证与幂等口径追认后开放。
4. **`secrets.delete`**：幂等、作用域受限但不可逆；在 `not_found` 规范化/`delete` 结果形状
   定稿且满足上述 secrets 前置后开放。
5. **`schedule.schedule`**：非幂等、产生未来用户可见派发；在 caller/plan ownership 绑定、
   任务数/状态文件配额、输入/ID 加固与结果形状接线、旧 `schedule.write` 批准 fail-closed 重审
   后开放。
6. **最后 `secrets.clear`**：作用域最广且完全不可逆，仅在部分失败错误契约按 §6.7.1 修复、
   全部 secrets 前置条件满足后开放。

每一批开放均需宿主版本/`Since` 真实回填、完整闸门 + step 5b 回归与 UI 审批披露同步；禁止跳过
`not_approved` / `undeclared` / `integrity_unavailable` 任何一项，也不得把本批登记当作放行。

### 4.5 登记表工程口径（待 owner 追认）

- **幂等状态域（`idempotency_policy`）**：`secrets.put/delete/clear` 标 `idempotent=true` 时，
  幂等域定义为 **keyring 业务状态（受管密钥条目）**，**不包含只增不可变审计日志**；重试多写
  的审计行属可观测性溯源，不改变业务最终状态，因此不违反 §6.7.2 的“重复调用产生与单次调用
  相同的最终状态”。§6.7.2 文本未显式排除 immutable audit log，此为**登记表工程解释**，标注
  `registry_engineering_interpretation_pending_owner_ratification`，供 owner 追认为协议口径
  或修订协议措辞。
- **`schedule.write` 预声明激活（`approval_upgrade_policy.schedule.write`）**：catalog 激活
  时强制重审/拒绝所有含 `schedule.write` 指纹的旧批准，绝不自动授权；标注
  `pending_owner_ratification`。
- **`secrets.own` 同能力升级（`approval_upgrade_policy.secrets.own`）**：不静默自动授权写/
  删；owner 必须在“保持单能力 + 披露/重审”与“拆分能力”间裁定；标注
  `pending_owner_ratification`。

---

## 5. 与 §6.7.3 六步闸门及 §6.6.2/§6.6.3 调用前复核一致性自查

| 闸门步骤 | 本批 mutation=true 条目的行为 | 自查结论 |
| :-- | :-- | :-- |
| 1. 禁用检查 | 插件禁用 → `-32000` + 既有禁用文案，`reason=disabled`；因先于登记表查找，`capability=null`，`service`/`method` 取帧可提取值/null；推事件 + 兜底记录；无副作用 | 一致（§6.7.3/§6.5） |
| 2. 帧形状校验 | 帧级非法 `-32600`；`params` 形状非法（缺 `params.params`、未知成员、`$eb_file`、类型不符）`-32602`；不推事件、不写兜底、不置 `Dead`、无副作用 | 一致（§6.7.1 帧校验细节） |
| 3. 登记表 / 版本查找 | 按 `(service, method)` 查表并核对宿主版本 ≥ `Since`；未登记或低于 `Since` → `-32601`（按未知 service/method）；本机 `Since=0.7.42` 版本语义待 P6 回填确认 | 一致（激活前宿主表未含本批时按未知处理，符合） |
| 4. capability 声明归属 | 取条目 `capability`（`schedule.write` / `secrets.own`），须在插件当前声明集合且已登记于宿主能力目录；否则 `-32000`，`reason=undeclared`；**不读批准记录**；`schedule.write` 尚未在目录，故激活前必修；`secrets.own` 已在目录但声明仍必需 | 一致；`schedule.write` 目录缺口 + 预声明升级已列为 P1-1/P2/P3/P5 |
| 5. 批准状态与指纹 / 内容复核 | 按 §6.5 映射表给出唯一 `not_approved` / `revoked` / `fingerprint_changed` / `integrity_unavailable`；第 5 步内条件互斥；`mutation=true` 无任何豁免；拒绝推事件 + 兜底记录 | 一致；`secrets.own` 指纹不变与 `schedule.write` 预声明升级已显式列为开放阻塞/owner 裁定 |
| **5b. 调用前即时复核（§6.6.2/§6.6.3 TOCTOU）** | 宿主 PR#111 在 step 5 与执行之间执行 `recheck_before_invoke(plugin_id)`：立即重算当前批准状态/指纹/内容；失败按授权拒绝返回 `-32000` + `reason` 并推事件 + 兜底，不进入执行、无副作用。**每条 mutation 候选激活前**必须用对抗测试证明该窗口生效：EvoBuddy 已有 `protocol_gate_rechecks_content_before_execution_toctou`、`toctou_tamper_between_hash_verification_and_call_is_rejected`、`in_flight_handler_holds_approval_gate_against_concurrent_revocation`、`protocol_gate_wires_real_approval_revocation_and_fingerprint_enforcement`，须扩到本批四条 mutation 方法 | 一致并锚定；P3 要求方法级对抗回归 |
| 6. 执行 | 全部通过才执行；服务失败 `-32000` + `data.kind`（`contention`/`persistence`/`timeout` 及宿主细化 `unavailable`），不推事件、不写兜底；参数校验失败归 `-32602`；`kind=timeout` 仅确认未执行；`result`=成功、`error`=未执行、超时/无响应=结果未知 | 一致；`secrets.clear` 现有部分失败会破坏“error=未执行”对偶，已列为 P5 阻塞项，未修复前不得激活 |

附加自查：

- **多错误优先级唯一**：任一步失败即终止后续；本批没有新增错误码、错误形状或绕过顺序。
  第 5b 步失败属于授权拒绝路径（推事件/写兜底），发生在任何副作用之前。
- **兜底记录规则**：仅第 1/4/5 步（及 step 5b 即时复核）授权拒绝推 `plugin.call_rejected` 并写
  兜底；第 2/3 步与第 6 步执行失败不写；`mutation=true` 不改变归属。
- **请求-响应与幂等**：`schedule.schedule` `idempotent=false` → 超时/结果未知不得自动重试；
  `secrets.put/delete/clear` `idempotent=true` → 结果未知可安全重试，幂等状态域为 keyring
  业务状态、不含只增审计日志（§4.5，待 owner 追认）。
- **payload 内联与上限**：所有候选 `params.params` 必须内联对象，`$eb_file` 引用 `-32602`；
  帧总大小受 8 MiB 上限约束；secrets `value` ≤ `MAX_VALUE_BYTES = 1 MiB`（`TooLarge` 建议
  `-32602`）；大载荷通道不由本批定义。
- **与 §6.7.1 Bootstrap 窗口**：本批登记不改变“未批准一律拒绝”的规则，不引入任何免批例外。
- **机器校验**：`python3 -I registry/validate_registry.py` 必须通过 schema（closed top-level、
  六元组精确键、词法、`Since`、annotation 结构）与跨条目不变量（`entries_count`、唯一
  `(service, method)`、annotations 覆盖、capabilities 范围、P1–P6、`applies_to`）。

---

## 6. 与 EvoBuddy 宿主接线波次的接口约定（机器可读交接）

交接物：[`registry/host-invoke-methods.json`](host-invoke-methods.json)（`format_version: 1`）；
配套 [`schema`](host-invoke-methods.schema.json) 与 [`validator`](validate_registry.py)。

### 6.1 头部字段规范（可机器校验）

| 字段 | 规范 |
| :-- | :-- |
| `format_version` | 整数 `1`（closed schema）。消费者**必须拒绝**任何非 `1` 值（fail-closed）；任何破坏性改动（必需顶层键、六元组键/类型、既有字段语义）递增版本；`additionalProperties:false`，v1 内不得新增顶层字段（新注释放入既有 `annotations`/`preconditions`/策略对象）；消费者不得猜测未知版本 |
| `kind` | 常量 `evobuddy-host-invoke-method-registry` |
| `format_contract` | 记录 `current_version`、兼容/演进规则、`schema`/`validator` 相对路径、`updated_format` |
| `authority` | canonical URL：`https://github.com/c2j/EvoPlugin-Spec/blob/main/registry/host-invoke-methods.json`（不再是自由文本） |
| `spec_anchor` | 固定字符串列出 `spec/plugin-protocol.md` §6.1、§6.2、§6.5、§6.6（含 §6.6.2、§6.6.3）、§6.7.1、§6.7.2、§6.7.3 |
| `updated` | ISO 8601 UTC 日历日期 `YYYY-MM-DD`（schema `pattern` 校验）；实质修改 methods/annotations/preconditions/policies 时更新 |
| `status` | 常量 `registered_candidates_not_open` |
| `entries_count` | 必须等于 `methods` 数组长度（校验器跨字段断言） |
| `since_basis` | `Since` 推导与回填说明 |
| `idempotency_policy` | 幂等状态域工程口径（`definition_domain=keyring_business_state`、`excludes` 只增审计日志、`applies_to`、`provenance=...pending_owner_ratification`、`protocol_note`） |
| `approval_upgrade_policy` | `schedule.write`（`rule=fail_closed_force_reapproval`，待 owner 追认）与 `secrets.own`（`rule=owner_adjudication_required_before_activation`，待 owner 追认） |
| `capabilities` | 能力目录核对表；`methods_scope=this_batch_mutation_candidates_only` 明确 `methods` 只列本批 mutation 候选，不是能力全集 |
| `methods` | 六元组数组，每条恰好 `service`/`method`/`capability`/`mutation`/`idempotent`/`Since`，`mutation=true` |
| `read_only_counterparts_snapshot` | 只读对偶快照，六元组精确键，`mutation=false` |
| `annotations` | 以 `service.method` 为键；每项含 `status=candidate_not_open`、`summary`、`params_shape`、`result_shape`、`side_effects`、`failure_strategy`、`dual_methods`、`dual_relation`、`open_blockers` |
| `preconditions` | P1–P6；`status` 枚举 `open` / `open_parallel_worker` / `met_for_approval_infrastructure_only` |
| `suggested_opening_sequence` | 开放时序建议 |
| `handoff_contract` | canonical/human/schema/validator 路径、精确六键、宿主字段映射、头部规范与消费规则 |

`registry/host-invoke-methods.schema.json` 是 JSON Schema draft 2020-12 closed schema；
`registry/validate_registry.py` 用纯 Python 标准库校验 schema 关键字并断言 `entries_count`、
唯一 `(service, method)`、annotations 覆盖与 `dual`/capability 引用、P1–P6 存在、
`idempotency_policy.applies_to`、handoff 路径存在。消费前两者必须通过。

### 6.2 数据格式摘录

```json
{
  "format_version": 1,
  "kind": "evobuddy-host-invoke-method-registry",
  "format_contract": {
    "current_version": 1,
    "compatibility": "... MUST reject any value other than 1 ...",
    "additive_changes": "... additionalProperties:false ...",
    "schema": "registry/host-invoke-methods.schema.json",
    "validator": "registry/validate_registry.py",
    "updated_format": "ISO 8601 calendar date in UTC, YYYY-MM-DD ..."
  },
  "authority": "https://github.com/c2j/EvoPlugin-Spec/blob/main/registry/host-invoke-methods.json",
  "spec_anchor": "spec/plugin-protocol.md §6.1, §6.2, §6.5, §6.6 (incl. §6.6.2, §6.6.3), §6.7.1, §6.7.2, §6.7.3",
  "updated": "2026-12-20",
  "status": "registered_candidates_not_open",
  "entries_count": 4,
  "idempotency_policy": { "definition_domain": "keyring_business_state", "..." : "..." },
  "approval_upgrade_policy": {
    "schedule.write": { "rule": "fail_closed_force_reapproval", "..." : "..." },
    "secrets.own": { "rule": "owner_adjudication_required_before_activation", "..." : "..." }
  },
  "capabilities": [ { "name": "schedule.write", "methods_scope": "this_batch_mutation_candidates_only", "..." : "..." } ],
  "methods": [
    { "service": "schedule", "method": "schedule", "capability": "schedule.write",
      "mutation": true, "idempotent": false, "Since": "0.7.42" }
  ],
  "read_only_counterparts_snapshot": [ "..." ],
  "annotations": {
    "schedule.schedule": {
      "status": "candidate_not_open",
      "summary": "...",
      "params_shape": { "..." : "..." },
      "result_shape": { "..." : "..." },
      "side_effects": [ "..." ],
      "failure_strategy": { "..." : "..." },
      "dual_methods": [ "..." ],
      "dual_relation": "...",
      "open_blockers": [ "..." ]
    }
  },
  "preconditions": [ "..." ],
  "suggested_opening_sequence": [ "..." ],
  "handoff_contract": { "schema_path": "registry/host-invoke-methods.schema.json", "validator_path": "registry/validate_registry.py", "..." : "..." }
}
```

消费约定：

1. **`methods` 数组 = 六元组登记表**：每条对象**恰好六个键**
   `service` / `method` / `capability` / `mutation` / `idempotent` / `Since`；`mutation` 与
   `idempotent` 为布尔（`idempotent` 必填、无缺省），`Since` 为三段数字字符串（宿主 Rust
   字段名映射 `since`）。`annotations` 是展示/测试元数据，不得混入六元组或改变其语义。
2. **严格校验与版本拒绝**：消费前必须通过 schema + `registry/validate_registry.py`；拒绝
   `format_version != 1`；不静态跳过顶层/条目的未知成员拒绝。`(service, method)` 唯一；
   `service`/`method` 符合 `^[a-z][a-z0-9-]*$`；`capability` 符合 §6.2 词法并在能力目录中
   （`schedule.write` 激活前需补登记）；任何字段缺失/类型不符/未知成员按无效条目处理，不
   静默补默认值。
3. **状态门槛**：顶层 `status` 与本批全部 `annotations[*].status` 当前均为
   `registered_candidates_not_open`；宿主不得把 `methods` 直接并入可执行表并开放，必须等对应
   `open_blockers` 与 P1–P6 关闭；开放时宿主 `HOST_INVOKE_METHODS` 条目与本 JSON 逐字段一致。
4. **能力目录检查表**：`capabilities[].methods` 的范围明确为
   `this_batch_mutation_candidates_only`（仅本批 mutation 候选，不是能力全集：
   `secrets.own` 的读方法在 snapshot 中）；`schedule.write` 标记
   `candidate_not_in_host_catalog`，`secrets.own` 标记 `in_host_catalog` 但附带批准指纹/范围
   披露说明；UI 接线波次据此渲染 mutation 标记与能力覆盖说明。
5. **只读对偶快照**：`read_only_counterparts_snapshot` 仅作对偶展示与 UAT 对照，不是读方法的
   权威登记；读方法以宿主既有 `HOST_INVOKE_METHODS` 为准，若快照漂移由后续变更同步本 JSON。
6. **运行时不读表**：授权判定必须使用宿主编译/固定版本的登记表与批准存储，**不得**在调用时
   读取或下载本 JSON；本 JSON 是设计/接线交接物与文档权威镜像。
7. **策略字段必须执行**：`approval_upgrade_policy.schedule.write` 的 fail-closed 重审、`secrets.own`
   的 owner 裁定、`idempotency_policy` 的幂等状态域口径（待追认）属于消费前置；每条 mutation
   条目激活前需证明 step 5b `recheck_before_invoke`/TOCTOU 对抗测试覆盖；状态门控不得低估
   `open_blockers` 与 P5。
8. **变更流程**：新增/修改 mutation 条目须同时更新本 Markdown、本 JSON、schema/validator（如
   结构变化并递增 `format_version`）、宿主 `crates/eb-api/src/registry.rs` 与测试（六元组一致、
   闸门无豁免、step 5b 对抗回归），并在 `Since` 发布回填后同步镜像；本文本波次不修改协议
   schema / examples / conformance，也不改动任何宿主仓库文件。

---

## 7. 待 owner / 后续波次确认与已知限制

- `schedule.write` fail-closed catalog 激活重审裁定（拒绝所有含 `schedule.write` 指纹的旧
  批准，而非自动授权）——待 owner 追认；
- `secrets.own` 是否继续同时覆盖读与写（§4.2 路径 A/B）——**开放阻塞项**；
- 幂等状态域 = keyring 业务状态、排除 immutable audit log 的工程口径——待 owner 追认为协议
  口径（§4.5 / `idempotency_policy`）；
- `v0.7.42` 已存在发行 tag 与当前树 `Since=0.7.42` 的衔接（P6）——发布前必须确认真实下界；
- `schedule.schedule` caller/plan ownership 绑定与每插件任务数/状态文件配额（P1-2/P5）；
- secrets 审计 JSONL 轮转/保留/大小上限与满盘 fail-closed 行为（P1-2/P5）；
- #109 seam 收口：私有 `-321xx` → 协议码、`delete` 返回 `{}` 与 `NotFound` 语义/结果形状、
  `handle_secrets_request` 未知成员拒绝、`MAX_VALUE_BYTES=1 MiB`、`TooLarge` → `-32602` 建议、
  namespace folding collisions 全员禁用接线（P1-2/P5）；
- `secrets.clear` 部分失败语义、`secrets.put/delete` 仅无副作用时回错保证（P5）；
- `schedule.schedule` 的 `delay_secs` 上界与 `fresh_id` 跨进程碰撞（#77 阶段一 P3）；
- 审批 UI 的 mutation 呈现、`schedule.write` 旧批准强制重审与“同一能力新增方法不改变指纹”
  的披露方式由并行宿主 UI 波次落地，以本登记表 JSON 为锚；
- 本文不定义新的受控通道、不改 `host.action`、不改变任何既有 `mutation=false` 条目。
