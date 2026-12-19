# EvoPlugin 协议规范（进程外插件）v1

EvoBuddy 外部插件与宿主之间**只有两个契约**：`plugin.json` 清单与本文的 stdio NDJSON
协议（JSON-RPC 2.0）。`eb-api` 是宿主内部契约，外部插件不得依赖，也不需要任何 EvoBuddy
的库或 SDK。

本规范与 EvoBuddy 仓库 `docs/plugin-protocol.md` §1–§5 对齐，协议版本为 `1`。本仓库提供
多语言参考实现（[`examples/`](../examples)）与可执行的一致性测试
（[`conformance/run.py`](../conformance/run.py)）。

目录：

* [1. `plugin.json` 清单](#1-pluginjson-清单)
* [2. 进程协议：stdio NDJSON + JSON-RPC 2.0](#2-进程协议stdio-ndjson--json-rpc-20)
* [3. 页面协议：capability URL + HTTP + SSE](#3-页面协议capability-url--http--sse)
* [4. 安全模型](#4-安全模型)
* [5. 参考实现与一致性测试](#5-参考实现与一致性测试)

---

## 1. `plugin.json` 清单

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
    "entry_html": "index.html"
  },
  "backend": {
    "command": "bin/evobuddy-ext-workbench-example",
    "args": ["--stdio"],
    "activation": "on_open"
  }
}
```

机器可读的 JSON Schema 见 [`spec/plugin.schema.json`](plugin.schema.json)。

| 字段 | 必填 | Since | 规则 |
| :-- | :-- | :-- | :-- |
| `schema_version` | 是 | `0.7.40` | 目前只接受整数 `1`；未知键不改变 `schema_version` 语义 |
| `id` | 是 | `0.7.40` | 1–64 字符，`[A-Za-z0-9_-]`，首字符必须字母数字；不得等于内置路由名（`Assistant` / `Scheduled` / `Library` / `Plugins`，大小写不敏感）；同 id 只取第一个发现者；**被拒清单不参与 id 竞争** |
| `version` | 否 | `0.7.40` | 缺省 `0.0.0`，仅展示用，宿主不做版本协商 |
| `nav.glyph` / `nav.label` / `nav.badge` | 否 | `0.7.40` | 导航行三字段，缺省空串 |
| `workbench` | 二选一 | `0.7.40` | 有则必须是对象；`web_dir` 必填，canonicalize 后必须仍位于插件根内且是目录；`entry_html` 缺省 `index.html`，不得含 `/`、`\`、`..`；`layout_mode` 只认 `split_right`，其余（含缺省）为 `takeover_main`；`allow_chat_drawer` 缺省 `false` |
| `backend` | 二选一 | `0.7.40` | 有则必须是对象；`command` 必填，canonicalize 后必须位于插件根内且是文件；`args` 为字符串数组；`activation` 目前只有 `on_open`（缺省同） |
| `engines` | 否 | D0 落地宿主版本（宿主实现波次回填 #76 登记表） | root 层对象 `{ "evobuddy": ">=X.Y.Z" }`：`evobuddy` 为 semver 区间字符串，声明宿主版本下界；`engines` 只登记 `evobuddy` 键。读取先于未知键判定；宿主认识 `engines` 时用于未知键错误消息的精确下界提示；不改变 `schema_version` 协商与键的默认语义 |

> `Since` 列是**宿主版本下界**（宿主版本 ≥ `Since` 才认识该键），精确值以 EvoBuddy#76
> 中央登记表为准；本表与 `plugin.schema.json` 只做镜像，冲突以登记表为准。现存 16 个清单键的
> 基线值均为 `0.7.40`（#76 登记表 §3/§4：清单四层 16 键随 M1.2 外部插件加载器于 `v0.7.40`
> 首次发布）；`0.4.0` 是内置贡献点（`nav` 等）的 `Since`，不是清单键的下界。`engines` 的
> `Since` 是占位，待宿主实现波次回填 #76 登记表。

`workbench` 与 `backend` 至少要有一个，否则清单无效。**导航行来自清单本身**，与后端进程
能否启动无关：后端损坏时导航项仍在、前端仍可渲染，只有 `rpc.invoke` 才会报错。

### 未知键与版本下限

* 清单键集合是**封闭**的：root / `nav` / `workbench` / `backend` 四层的未知键一律**整份清单
  拒载**——不丢键后继续，不提供"忽略未知键"的开关或环境变量。
* 键名大小写敏感：`Nav` 不是 `nav`，按未知键拒（防大小写别名混淆）。
* 拒绝报告一次性给出**全部**未知键路径（`$.workbench.foo` 形式），不"改一个报一个"；并同时
  给出清单的其它校验错误（未知键错误不得掩盖路径逃逸等安全类错误）。
* 拒绝发生在**发现阶段**（启动扫描与「重新扫描」）：被拒清单不登记 id、不派生 token、不生成
  路由、不拉起后端、不写 `plugin-state.json`；但必须在「插件」页「被拒清单」分区与一行结构化
  日志中可见（含插件根、键路径列表、宿主版本、建议动作）。**被拒清单不参与同 id 竞争**（同 id
  的下一个合法候选可以登记）。重新扫描必须**重新校验**，不缓存"已拒"。
* **`engines` 读取规则**：root 层可选键 `engines`（见 §1 字段表，形状
  `{ "engines": { "evobuddy": ">=X.Y.Z" } }`）必须在未知键判定**之前**读取；`engines` 对象
  也只认 `evobuddy` 键，未知子键按未知键路径（`$.engines.<key>`）报告。宿主认识 `engines` 且
  清单声明了 `engines.evobuddy` 时，未知键错误消息按「requires EvoBuddy ≥ X」口径给出**精确
  下界**；清单未声明下界、宿主不认识 `engines` 或声明形状非法时，只给 EvoBuddy#76 登记表 /
  本文 §1 字段表指针，**不编造版本号**；声明下界 ≤ 本宿主却仍出现未知键时，按"键未登记"的
  作者侧错误报告（指向登记表而不是"升级宿主"）。
* **Bootstrap 窗口**：`engines` 本身是 v1 内新增键，同样受未知键即拒约束——早于 D0 的宿主连它
  一起拒，只能给出未声明下界的泛化提示；精确下限提示只在认识 `engines` 的宿主上生效。
* 本节只约束**清单键**；§2.6 能力名求交仍丢弃未知名字，§2.2 `host.action` 未知 type 仍回
  `plugin.action_rejected`，值级宽容（如 `layout_mode` 非 `split_right` 视为 `takeover_main`）
  不变。

### 破坏性变更

* **未知键即拒是 `schema_version = 1` 内的宿主行为级破坏性变更。** 按本仓 AGENTS.md 规则 2，
  破坏性变更本应大版本升级并在 README 声明；owner 已批准以**显式例外**承载披露：不改变
  `schema_version` 语义（宿主继续硬拒 `!= 1`），改由三处共同披露——**宿主版本下界**
  （`Since` 列与 `engines`）、[README](../README.md)「规范」节的声明、以及本节。
* 影响面：作者私有键（如 `_comment`）、拼错键名、提前试用未登记键的清单在 D0 之后的宿主上
  一律整份拒载；确需保留的键必须经 EvoBuddy#76 中央登记表登记为正式键并带 `Since`。
* 老宿主（D0 之前）不认识 `engines` 且仍忽略未知键——这是 D0 §4.4 已写明的 bootstrap 窗口。
* 本仓库 `examples/*/plugin.json` 键集合全部在已知键内，无需迁移。
* 时序：本仓先落协议文本与 schema；宿主 parse 实现与 #76 登记表的 `engines` 条目在后续波次
  跟进，期间 schema / 宿主 / 登记表三方会短暂不同步，最终由后续 conformance 三方一致断言收口。

### 发现与安装位置

* `~/.evobuddy/plugins`（release 与 debug 构建都生效）；每个条目既可以是插件根本身（含
  `plugin.json`），也可以是若干插件根的容器目录。
* `EVOBUDDY_PLUGIN_DIRS`（`std::env::split_paths` 语义）**仅 debug 构建启用**：release 下
  环境变量可控的插件目录会成为提权面，因此完全不读取。
* 启动挂载时扫描一次；此后由侧边栏「插件」页的「重新扫描」再扫。
* 禁用状态持久在 `~/.evobuddy/plugin-state.json`：`{"schema_version":1,"disabled":["id"]}`，
  只记禁用项；写盘用 `tmp + rename` 原子替换；集合没变就不写。

### `backend.command` 如何被拉起

宿主以子进程方式直接 exec `backend.command`（**不经过 shell**），并传入 `args`：

* Unix：`command` 可以是带 shebang 的可执行脚本（如 `#!/usr/bin/env node`、`#!/usr/bin/env python3`），
  需要可执行位；也可以是原生二进制。
* Windows：CreateProcess 不识别 shebang。脚本型后端需要插件根内的 `.cmd` 包装脚本，并把
  `backend.command` 指向它（例如 `bin/plugin.cmd`）。
* `command` 必须是插件根内的**普通文件**；`..` 与符号链接逃逸在清单校验阶段即被拒绝。
* 宿主**不打包**任何语言运行时；后端依赖的 `node` / `python3` / `java` 必须由目标机器提供
  （可从 `PATH` 找到，或在插件根内的包装脚本里探测/写绝对路径）。

---

## 2. 进程协议：stdio NDJSON + JSON-RPC 2.0

宿主以子进程方式拉起 `backend.command`，stdin/stdout 各承载一个 NDJSON 流：**一行一帧，
UTF-8，单帧上限 8 MiB**（`MAX_FRAME`；换行符是分隔符，不计入帧长，因此恰好 8 MiB 的帧
合法、8 MiB + 1 非法）。上限约束的是**读取**而非读完之后的检查：宿主每帧最多保留
`MAX_FRAME + 1` 字节，无换行的畸形流不会把宿主堆吃穿，随即判定协议破损并置 `Dead`
（stdout 上的非 JSON 噪声行被忽略，不致命；末尾没有换行的残帧按一条普通帧交给 JSON 解析）。
大载荷不内联，走 [§2.5](#25-大载荷-file-ref) 的 file-ref，因此帧本身远小于上限。

* **stdout 纪律**：一行一帧 JSON，UTF-8，写完刷新。调试日志、告警一律写 stderr，不要写 stdout
  （非 JSON 行虽被忽略，但一帧内混入多余文本就是协议破损）。
* **stderr**：由独立线程异步排空并追加到 `~/.evobuddy/logs/plugin-<id>.log`。排空按字节进行，
  无效 UTF-8 以 lossy 形式入日志后继续读。
* **工作目录**：插件根。后端用相对路径定位自身资源。
* **环境变量**：继承宿主（`env` 为空，即不额外注入）。
* **数据落盘**：需要写入的数据放 `system.init` 给的 `data_dir`，不要写插件根（升级会被覆盖）。
* **写入队列**：写端由专职写线程（`evobuddy-plugin-write-<id>`）串行化，调用方把帧放进
  有界队列（8 帧）并最多等 500 ms，队列满即返回 `plugin stdin is backed up`，不会阻塞在管道上。
* **进程组与回收**：独立进程组（`setpgid`）；Linux 额外 `PR_SET_PDEATHSIG`（宿主侧
  `setpgid(pid,pid)` 兜住 fork↔prctl 竞态，fork 统一发生在一条长命 `evobuddy-spawner` 线程上，
  因为 `PR_SET_PDEATHSIG` 绑定的是**调用 clone 的线程**而非进程）；Windows 用 Job Object；
  宿主退出时整组回收（`system.shutdown` 2s 宽限，超时 `killpg(SIGKILL)`）。

### 2.1 宿主 → 插件

| 方法 | params | 预算 | 语义 |
| :-- | :-- | :-- | :-- |
| `system.init` | `{data_dir, spool_dir, inline_limit, host_version, protocol_version, capabilities}` | 15s | 握手。`data_dir` = `~/.evobuddy/plugin-data/<id>`（已创建）；`spool_dir` = `<data_dir>/spool`（已创建）；`inline_limit` = `1048576`；`capabilities` = `["rpc.invoke","event.emit","host.action","file.ref"]`（页面 SSE 由宿主无条件提供，不作为协商项，见 §2.6） |
| `rpc.invoke` | `{cmd, args}` | 60s | 页面经 `POST /rpc` 触发的业务调用；`args` 超过 `inline_limit` 时改走 file-ref（§2.5） |
| `system.shutdown` | — | 2s 宽限 | 礼貌关闭；超时则 `killpg(SIGKILL)` |

`system.init` 的 result 与能力协商规则见 §2.6。`rpc.invoke` 的 `cmd` 由插件自定义；约定：

* `job.start` `{name}` → 立即回 `{jobId}`，随后异步发 4 条 `job.progress` 事件
  （`pct` 依次 25/50/75/100，间隔约 400 ms）。
* `blob.echo` → 回 `{bytes, spilled}`：`bytes` 是解析（认领 file-ref）后 `args` 的紧凑 JSON
  字节数；`spilled` 表示 `args` 中是否出现过 `$eb_file` 引用。
* `blob.generate` `{bytes?}`（缺省 12 MiB）→ 生成 `{"blob":"a"×bytes}`；序列化大小不超过
  `inline_limit` 时内联返回，否则溢写到自己的 `spool_dir` 并返回 `$eb_file` 引用。
* `action.jump` → 发一条 `host.action`（`type: open_eb_action`），回 `{ok:true}`。
* `action.unknown` → 发一条未声明的 `host.action`（`type: toast`），回 `{ok:true}`。
* 未知 `cmd` → JSON-RPC error `-32601`（`message` 含 `unknown cmd: <cmd>`）。

参考实现可在此基础上扩展业务命令；一致性测试只依赖上面的演示命令。

### 2.2 插件 → 宿主

| 帧 | 形状 | 语义 |
| :-- | :-- | :-- |
| 响应 | `{"jsonrpc":"2.0","id":N,"result":{…}}` 或 `{"…","error":{"code","message"}}` | 与请求 id 对应；`error.code/message` 原样透传给页面 |
| `event.emit` | `{"jsonrpc":"2.0","method":"event.emit","params":{"topic","payload"}}` | 通知（无 id），宿主转发为该插件的 SSE 事件 |
| `host.action` | `{"jsonrpc":"2.0","method":"host.action","params":{"type", …}}` | 宿主只认 §2.6 列出的两个 `type`；未知或形状不对的会回一条 `plugin.action_rejected` 事件（不静默丢弃），降级时整条动作被拒 |

请求 id 由宿主自增、**多路复用**：并发 RPC 各持独立 id 与等待者，慢请求不会阻塞其他请求。
插件可以并发处理请求，也可以按顺序处理后在后台线程/协程里发 `event.emit`；无论哪种，
写 stdout 必须按帧原子（各语言的参考实现都用锁或事件循环串行化写入）。

### 2.3 生命周期

`Stopped → Starting → Ready | Degraded(原因) → Dead(原因)`。

* `activation: "on_open"`：选中工作台路由时宿主调用 `warm()` 异步拉起并握手；即便没有 warm，
  第一次 `rpc.invoke` 也会 `ensure_started()` 兜底自启。
* `Ready` 与 `Degraded` 都可正常调用，只是能力集不同（§2.6）。
* 进程退出后相位转 `Dead`，后续 invoke 立即失败。宿主退出时对所有运行时 `shutdown_all()`。

“进程退出”有两条独立的检测路径：

* **快路径**：`read_loop` 读到 stdout EOF → `die("plugin closed stdout")`。
* **慢路径**：每个在册插件一条 500 ms 的存活轮询（`ProcessSupervisor::poll_managed`），问的是
  进程而不是管道。它覆盖「后端 fork 出一个继承了自己 stdout 的子进程，随后自身退出」这种
  EOF 永不到达的情形。轮询到退出时顺手 `waitpid` 回收并从在册表摘除条目。

**EOF / shutdown 时的刷新约定**：后端在 stdin EOF 或 `system.shutdown` 后，应当等待已启动的
后台进度工作完成（把已排队的 `event.emit` 帧刷出去）再以退出码 0 结束；参考实现均如此。
宿主对 `system.shutdown` 给出 2s 宽限期；命令行参数（如 `--stdio`）由插件自行约定，参考实现
将其忽略（通道恒为 stdin/stdout）。

### 2.4 错误码

| code | 来源 | 含义 |
| :-- | :-- | :-- |
| `-32700 / -32600 / -32601 / -32602 / -32603` | 插件 | 标准 JSON-RPC；插件自报的错误原样透传（例如未知 cmd 用 `-32601`，坏 file-ref 用 `-32602`） |
| `-32000` | 宿主 | 启动失败、握手/调用超时、相位为 `Dead`、帧超限或协议破损、file-ref 不可用或未被授予 |
| `-32603` | 宿主 | 兜底内部错误（插件未给 code 时） |

### 2.5 大载荷 file-ref

序列化后超过 `inline_limit`（1 MiB）的成员不再内联进 NDJSON 帧，而是落盘到
`<data_dir>/spool/`，帧里只留引用对象：

```json
{ "$eb_file": { "path": "/…/.evobuddy/plugin-data/<id>/spool/1a2b-….json", "bytes": 12582912 } }
```

| 项 | 规则 |
| :-- | :-- |
| 方向 | 双向对称。宿主 → 插件**只**替换 `rpc.invoke` 的 `params.args`（`cmd` 恒内联，插件不开文件即可路由）；没有 `args` 成员的方法整体替换。插件 → 宿主可把引用放在帧内任意位置（`result`、`event.emit` 的 `payload` 等） |
| 读方校验 | 路径 canonicalize 后必须仍位于**本插件自己的** `spool_dir` 内（符号链接逃逸即拒，别的插件的 spool 不可达）；必须是普通文件；实际长度必须等于 `bytes`（半写文件直接拒绝，不解析）；单文件上限 64 MiB |
| 读一次 | 读方成功解析后立即删除该文件；校验失败的文件保留，交给 TTL 清扫 |
| 清理 | 宿主每次启动（`warm` / `ensure_started`）清扫 `spool_dir` 中 mtime 超过 10 分钟的文件；宿主自己写了却没能发出去的引用，在写帧失败时立即丢弃 |
| 失败语义 | 响应帧的引用不可用 → 该 id 的等待者收到 `-32000`（带原因）；通知帧的引用不可用 → 该通知丢弃。**两种情况都不置 `Dead`**，通道继续可用 |
| 能力位 | `capabilities` 含 `file.ref`；插件若不实现读侧，遇到引用必须回 `-32602`，不能崩溃 |
| 非安全边界 | 这是“读一次、读方删除”的传输通道：不带校验和，也不防同 uid 的其他进程往 spool 里写 |

帧因此远小于 8 MiB，**超过帧上限的载荷也能过管道**（例：12 MiB 的 `result`）。宿主内联后
原样交给页面——`POST /rpc` 的响应体不受 8 MiB 请求体上限约束；但页面发起的 `args` 仍受
请求体上限约束（§3.2），所以页面侧参数最大约 8 MiB。

**插件侧实现要点**（五份参考实现行为一致）：

1. 入口先探测 `args` 中是否含 `$eb_file`（记住 `spilled`，`blob.echo` 要回它），再递归认领所有
   引用，失败则对该请求回 `-32602` 且不崩溃。
2. 校验顺序：`$eb_file` 是对象 → 有字符串 `path` → 有非负整数 `bytes` → `spool_dir` 可
   canonicalize → 引用路径可 canonicalize 且位于 spool 根之下 → 是普通文件且长度等于 `bytes`
   → 能解析为 JSON → 删除文件。
3. 溢写文件名建议 `plugin-<pid>-<nanos>.json`，写入紧凑 JSON 文本（UTF-8 字节数即 `bytes`）。
4. 若 `system.init` 的 result **没有** `capabilities` 字段，宿主按“协商前的老插件”授予全集
   （含 `file.ref`），因此不实现读侧的插件必须**显式**声明能力集来撤掉它（§2.6）。

### 2.6 能力协商、协议降级与 `host.action` 类型集

`system.init` 的 result 里插件可以声明两件事，宿主据此把“advertised 能力”变成**真实生效**的
能力：

```json
{ "supported_protocol": 1, "capabilities": ["rpc.invoke", "event.emit", "file.ref", "host.action"] }
```

| 项 | 规则 |
| :-- | :-- |
| 版本 | 宿主只懂 `PROTOCOL_VERSION = 1`。相等 → 全集求交；不等 → **降级**（见下），不再直接判死 |
| 求交 | 结果 = 宿主声明顺序 ∩ 插件声明，未知名字丢弃。插件**省略** `capabilities` 视为“能力协商之前的老插件”，按宿主全集处理 |
| 生效 | 交集不是装饰：`file.ref` 决定是否落盘/解析引用（§2.5），`host.action` 决定是否受理动作。宿主发出的每一帧都按当前能力集裁剪 |
| 不在表内 | 页面侧的 SSE 通道（§3）由宿主无条件提供，属于宿主行为而非插件能力，因此 `sse.events` 不在能力表里；降级后 SSE 照常工作 |
| 降级 | 相位 `Degraded(原因)`，能力裁剪为基线 `["rpc.invoke","event.emit"]`。页面照常打开、`rpc.invoke`/`event.emit` 照常工作；file-ref 与 host.action 停用 |
| 降级可见 | 宿主发一条 `plugin.degraded` 事件：`{reason, host_protocol, plugin_protocol, capabilities}`，`reason` 同时是状态徽章的文案 |
| 越界处理 | 降级插件仍发引用 → 该请求 `-32000`（含原因），不置 `Dead`；宿主给降级插件的 `args` 若超过帧上限，同样只失败这一条请求 |
| 重连 | 进程被杀/崩溃后 `kill_transport` 清空协商结果，下一次拉起重新握手——新进程不受旧能力集约束 |

`host.action` 的 `type` 集合（宿主侧 `HOST_ACTION_TYPES`）：

| type | 必填成员 | 宿主行为 |
| :-- | :-- | :-- |
| `draft_chat_prompt` | `prompt`（非空字符串） | 入队 `PENDING_DRAFTS`，与页面 `/action` 同一个队列，GTK 主线程排空后预填对话助手（只预填、不发送） |
| `open_eb_action` | `uri`（以 `eb-action:` 开头） | 入队 `PENDING_NAV`，shell 解析 `eb-action://workbench/<id>?…` 并路由（§3.4） |

其余形状要求逐条对齐 §3.3 的桥接层：**后端动作与页面动作共用一条路由路径**，shell 无法（也
无需）区分来源。未知 `type` 或缺少必填成员时，宿主回一条 `plugin.action_rejected` 事件
`{type, reason}`，插件页面订阅它即可把自己的错误显示出来。

除插件自身 `event.emit` 外，宿主还会向该插件的 SSE 流推送这些生命周期事件：
`plugin.degraded`、`plugin.crashed`（`{reason}`）、`plugin.action_rejected`（`{type, reason}`）、
`plugin.enabled` / `plugin.disabled`（`{enabled}`）、`plugin.rescan`（`{changes}`）、
`plugin.unloaded`（`{}`）。SSE 通道由宿主提供，因此插件进程结束后事件仍然送达。

### 2.7 插件管理：启用/禁用、热重扫、运行中卸载

宿主侧入口是侧边栏「插件」页，每一行显示 `nav_label · id`、版本、插件根、相位徽标与协商到的
能力集，并给出开关与「卸载」。

| 规则 | 行为 |
| :-- | :-- |
| 状态存储 | `~/.evobuddy/plugin-state.json`：`{"schema_version":1,"disabled":["id"]}`，只记禁用项，写盘用 `tmp` + `rename` 原子替换；集合没变就不写 |
| 读不到状态文件 | 视为全部启用，并把原因显示在页面上；状态文件的问题绝不隐藏用户的插件 |
| 禁用 | 先 `system.shutdown`（2s 宽限后 `killpg`）再落盘；导航项隐藏、页面 404、`rpc.invoke` 回 `-32000 插件 'id' 已被禁用`，后端不再被拉起 |
| 启用 | 撤销以上封锁，进程仍是惰性的：下一次 `warm`/`invoke` 才起，并重新走 `system.init` 握手 |
| 重新扫描 | 新 id 登记；`root` 或 `version` 变了的插件先关旧进程再换新运行时；磁盘上消失的 id 直接卸载。同名同版本的插件不动，静态资源改动由页面刷新自然生效 |
| 卸载 | 从登记表移除并回收子进程，**磁盘目录保留**；之后的重新扫描会重新登记它。被卸载插件的禁用记录一并清掉 |
| 相位徽标 | `未运行 / 启动中 / 就绪 / 降级 / 已退出`，降级与退出把 `Phase` 里的原因挂在 tooltip 上；页面可见时每秒比对一次运行时快照，相位真的变了才重绘 |

管理是运行时的：新装插件经一次「重新扫描」即得到侧边栏行与工作台面板；禁用后再启用同理，
不需要重启宿主。导航行的槽位只增不移（隐藏而非删除），重新挂载回到它原来的位置。

---

## 3. 页面协议：capability URL + HTTP + SSE

工作台 WebView 加载
`http://127.0.0.1:{port}/t/{token}/plugins/{id}/{entry_html}`，`token` 为**每插件一个**的
32 位十六进制（16 字节）：服务启动时随机取一个 16 字节 `server_secret`，某插件的 token =
`SHA-256(server_secret ‖ plugin_id)` 的前 16 字节（`derive_token`），按常量时间比较。
**token 在路径前缀里**，因此 Vite 多文件产物的 `./assets/*` 子资源天然带鉴权（前端构建侧
要求 `base: "./"`）。

身份编码在 token 里意味着校验必须**先解析路径中的 `{id}` 再比对 token**：拿 A 的 token 把路径
改成 `/plugins/B/…` 与改成一个乱码 token 得到同一个 404，因此探测既越不过去，也枚举不出装了
哪些插件。

### 3.1 路由

| 方法 + 尾路径 | 行为 |
| :-- | :-- |
| `GET events` | SSE：`Content-Type: text/event-stream`，先写 `: ok\n\n`，之后每帧 `event: {topic}\ndata: {payload}\n\n`，15s 无帧写 `: ping\n\n` |
| `POST rpc` | 需 `Content-Type: application/json`，body `{cmd,args}`；**成功与失败都是 HTTP 200**，失败体为 `{"error":{"code","message"}}` |
| `POST action` | body `{type,…}`：`draft_chat_prompt` 入队草稿、`open_eb_action` 入队 `eb-action:` URI（宿主校验 workbench id 后切路由并发 `host.context_open`）；返回 204 |
| `GET __eb_bridge.js` | 桥接脚本（见 §3.3） |
| `GET …` | 静态资源或 SPA fallback |

状态码：`400 bad host` / `403 bad origin`、`403 cross-site`（`Sec-Fetch-Site`）、
`403 forbidden`（两种：百分号解码后含 `..`、以 `/` 开头或含 `\` 的**形状**检查，以及命中文件后
canonicalize 发现逃出 `web_dir`）、`404 not found`、`405 method not allowed`、
`413 body too large`（请求体超过 8 MiB）、`415 expected application/json`、`400 bad json` /
`missing cmd`、`500 read failed`、`503 too many connections`（带 `Retry-After: 1`）。
所有响应带 `Cache-Control: no-store` 与 `X-Content-Type-Options: nosniff`。token 段先按**字节**
校验（须为 32 个 ASCII 十六进制字符），随后才做常量时间比较；插件 id 段字符集不合法与 token
不匹配一样是 404。

静态路径先百分号解码，含 `..`、以 `/` 开头或含 `\` 一律 403；命中文件后仍要 canonicalize
校验，逃逸同样返回 403。目录形式（含裸 entry URL 与结尾 `/`）先尝试该目录下的 `index.html`：
存在即按普通文件服务，**不是** SPA fallback；只有该文件不存在时才继续走 fallback。缺失资源按
扩展名区分：已知静态扩展名（js/mjs/css/map/json/图片/字体/wasm/媒体/txt/xml）返回 404，其余
（无扩展名、`.html`）走 SPA fallback 返回 `entry_html`。

### 3.2 预算

请求头 16 KiB、请求体 8 MiB、读超时 5s、**短连接 32**、**SSE 总流 32**、**每插件 SSE 2 条**。
SSE 连接进入流池时主动归还短连接名额，每个连接的名额由一个 `Slot` 独占、恰好归还一次。
流池侧有 64 帧队列上限、`try_send` 淘汰与 5s 写超时，慢客户端会被结束而不是积压。

### 3.3 桥接层 `window.__EVOBUDDY_BRIDGE__`

宿主对任何 `text/html` 的 200 响应注入
`<script src="/t/{token}/plugins/{id}/__eb_bridge.js"></script>`：插在 `<head>` 开标签之后
（无 `<head>` 时退到 `<html>` 之后，再无则置于最前），且文档已引用 `__eb_bridge.js` 时不重复
注入。注入用的 token 就是该 `{id}` 自己的 token。脚本/样式响应保持字节级原样。

| 方法 | 语义 |
| :-- | :-- |
| `invoke(cmd, args)` | `POST ./rpc`，返回 `result`；`error` 成员抛成带 `code` 的 `Error` |
| `subscribe(topic, cb)` | 在同一条 `EventSource("./events")` 上按 topic 复用监听，返回退订函数 |
| `onContextOpen(cb)` | `subscribe("host.context_open", cb)` 的语法糖 |
| `draftChatPrompt(prompt)` | `POST ./action {type:"draft_chat_prompt"}` |
| `openWorkbench(id, params)` | `POST ./action {type:"open_eb_action", uri:"eb-action://workbench/<id>?…"}` |

脚本还全局拦截 `eb-action:` 链接点击并转为 `open_eb_action`，页面自身不会跳到外部 scheme。
`./rpc`、`./events`、`./action` 用相对路径，因为文档 URL 恒为
`/t/{token}/plugins/{id}/{entry_html}`。

### 3.4 跨面板跳转与草稿注入（`eb-action:`）

| 项 | 规则 |
| :-- | :-- |
| URI 语法 | `eb-action://workbench/<id>?k=v&…`（`parse_eb_action_uri`）：`<id>` 非空且不含 `/`、`?`；query 逐对百分号解码（`+` 当空格）成字符串 map，无值的键取空串；其他 scheme 或形状不路由 |
| 目标必须已注册 | 只有当前 workbench 集合里的 id 会被切换；未注册目标直接忽略，不改路由 |
| 落地 | 切到该工作台后，宿主向**目标插件**的 SSE 流发 `host.context_open`，payload 就是解码后的 query map；页面用 `bridge.onContextOpen` 接收 |
| 来源等价 | 页面 `/action`（`openWorkbench`、被拦截的 `eb-action:` 链接）与后端 `host.action` 帧入同一个 `PENDING_NAV` 队列；非 `eb-action:` 前缀在 loader 侧即拒，空串或超过 4096 字节不入队 |
| 线程边界 | Web/插件线程只负责入队并唤醒主循环；路由切换与 `host.context_open` 的 emit 都发生在 GTK 主线程 |
| 反方向 | 对话回答里的 `eb-action:` URI 由 shell 交给同一个 `route_eb_action_uri` |
| 草稿队列 | `draft_chat_prompt` 入 `PENDING_DRAFTS`，主线程排空后拼接填入对话输入框——**只预填、不发送**，同时请求刷新以展开抽屉 |

### 3.5 导出落点：`web_dir/exports`（仅作试点约定，不建议通用照抄）

协议里**没有**“页面下载插件产出的文件”这条通道：静态服务只解析 `workbench.web_dir`，`data_dir`
与 `spool_dir` 没有任何 HTTP 路由。EvoQA 迁移试点约定把导出批次写进
`<插件根>/web-dist/exports/export-<ts>-<asset>/`，RPC 结果返回相对 URL，页面按相对路径下载。
代价：

* 违反“数据放 `data_dir`”的写入纪律，升级/重装会覆盖历史批次；
* 扩大读取面：`web_dir` 整棵子树（含点文件）对任何持有该插件 token 的页面可读；
* 安装包里的 `web_dir/exports` 必须是空的，否则上一轮的批次会跟着版本走。

---

## 4. 安全模型

* Host 头白名单（仅 `127.0.0.1:{port}` 与 `[::1]:{port}`）、Origin 白名单同源、
  `Sec-Fetch-Site: cross-site` 拒绝。
* 清单侧 `backend.command` 与 `workbench.web_dir` 必须 canonicalize 后位于插件根内；
  静态服务再校验一次，符号链接逃逸返回 403。
* file-ref 的路径必须 canonicalize 后位于本插件的 `spool_dir` 内，符号链接逃逸与跨插件
  引用都被拒绝（§2.5）。
* `host.action` 的能力面刻意收窄为 §2.6 的两个 type（预填草稿、跳转工作台），不允许插件静默
  触发高权限本地工具；跳转目标还要经 shell 的 workbench 注册表校验。
* 开发挂载 `EVOBUDDY_PLUGIN_DIRS` 仅 debug 构建读取。
* 插件 token 是 `SHA-256(server_secret ‖ plugin_id)` 的前 16 字节；A 的 token 打 B 的静态
  文件 / 桥接 / 深链 / `rpc` / `action` / `events` 全部 404，反向亦然。仍没有的隔离：所有插件
  共享一个 origin 与同一份连接/流预算（未做每插件独立端口）。
* **token 不区分插件后端。** 后端进程能以宿主权限执行任意代码（§1 的 `backend.command`），
  本节能挡的是“页面越权读别家 `web_dir`”，挡不住“后端读别家目录”——那需要 OS 级沙箱，超出本
  协议范围。另外**不要把敏感数据放进插件的 `web_dir`**：静态服务对持有该插件 token 的页面开放
  整个根，dotfile 也会服务。
* SSE 的槽位与队列都有上限：每个订阅者一把 64 帧队列，`emit()` 用 `try_send`，满/断即淘汰，
  另有 5s 写超时。
* 回收有两条路：stdout EOF 快路径与 500 ms 进程存活轮询慢路径（§2.3）。
* 已知平台边界：macOS 没有 `PR_SET_PDEATHSIG`，宿主被 `SIGKILL` 时无法级联回收；正常退出、
  SIGTERM、Ctrl+C 都经 `killpg` 回收。

---

## 5. 参考实现与一致性测试

五个后端实现同一组演示命令（`job.start` / `blob.echo` / `blob.generate` / `action.jump` /
`action.unknown`），能力声明相同（`rpc.invoke`、`event.emit`、`host.action`、`file.ref`），
共用同一份前端构建产物。

| 目录 | 运行时 | 依赖 | 构建 | `backend.command` |
| :-- | :-- | :-- | :-- | :-- |
| [`examples/rust/`](../examples/rust) | Rust（edition 2021） | `serde_json` | `./build.sh`（cargo release，复制到 `bin/`） | `bin/evobuddy-ext-workbench-example` |
| [`examples/javascript/`](../examples/javascript) | Node.js ≥ 18 | 无 | 无 | `backend/plugin.mjs`（shebang） |
| [`examples/typescript/`](../examples/typescript) | Node.js ≥ 18 | dev: `typescript`、`@types/node` | `npm ci && npm run build` | `dist/plugin.js`（tsc 保留 shebang） |
| [`examples/java/`](../examples/java) | Java 17+ | 无（自带最小 JSON 解析器） | `mvn -q package` | `bin/plugin.sh`（Windows 改 `bin/plugin.cmd`） |
| [`examples/python/`](../examples/python) | Python 3.9+ | 无（stdlib） | 无 | `backend/plugin.py`（shebang） |

共享前端在 [`web/`](../web)：React + Tailwind v3（Chrome 86 安全，无 `oklch(`），`base: "./"`。
`web/eb-bridge.js` 是宿主桥接脚本的镜像；`web/dev-bridge.js` 是 `vite dev` 下的宿主模拟器
（`apply: 'serve'`，不进生产产物），用 `EB_PLUGIN_ROOT=../examples/<lang> npm run dev` 挂任一
示例后端调试；`scripts/sync-web-dist.sh` 把 `web/dist` 同步到各示例的 `web-dist/`。

### 一致性测试

```bash
bash scripts/build-all.sh          # Rust / TypeScript / Java；JS 与 Python 免构建
python3 conformance/run.py --all   # 或: python3 conformance/run.py examples/python
```

[`conformance/run.py`](../conformance/run.py) 扮演宿主侧协议，对每个 `plugin.json` 所在目录：

1. `system.init` 握手：`supported_protocol == 1`，能力集恰为 4 项；
2. `job.start`：立即响应 `jobId`，随后按序收到 4 条 `job.progress`（25/50/75/100）；
3. 未知 `cmd` → `-32601`；
4. `blob.echo`：小参数内联（`spilled=false` 且字节数精确）；4 MiB 参数以 `$eb_file` 送达
   （`spilled=true`，spool 文件被读后删除）；
5. 坏引用（越出 spool / 声明字节数不符 / 缺字段）→ `-32602` 且通道保持存活；
6. `blob.generate`：小结果内联；2 MiB 结果返回 `$eb_file` 引用，引用位于 spool 内、字节数与
   内容精确匹配；
7. `action.jump` 发 `open_eb_action`、`action.unknown` 发未声明 type，响应均为 `{ok:true}`；
8. `system.shutdown`：响应 `{ok:true}` 后以退出码 0 结束；
9. stdin EOF：已启动的 `job.start` 仍把 4 条进度事件刷完，退出码 0。

在真实宿主中的挂载（EvoBuddy debug 构建）：

```bash
EVOBUDDY_PLUGIN_DIRS=/path/to/EvoPlugin-Spec/examples/python \
  EB_PLUGIN_MOUNT=/path/to/EvoPlugin-Spec/examples/python \
  EB_PLUGIN_TARGET=<临时目录> EB_PLUGIN_SHOTS=<截图目录> EB_ASSERT=1 \
  /path/to/EvoBuddy/target/debug/evobuddy
```

或把某个示例目录（`plugin.json` + 构建产物）复制进 `~/.evobuddy/plugins/<id>/`，在「插件」页
重新扫描后点开侧边栏的「Hello台」。

### 本仓库的验证状态（2026-12-16，macOS arm64）

* `python3 conformance/run.py --all`：**5/5 后端通过**（Rust、JavaScript、TypeScript、Java、
  Python；Node 22.22、javac 17、Python 3.9、rustc 1.100）。
* 真实 EvoBuddy 宿主（debug 构建，`EB_PLUGIN_MOUNT` 挂载腿 9 步，`EB_ASSERT=1`）：以
  `examples/python` 为插件根运行通过——`stack=workbench:hello-workbench`、`pane_shown=true`、
  `page=200/689B`、退出码 0；其余四个后端只经过一致性测试，未逐个在宿主 GUI 里点验。
* 未验证：Windows（`.cmd` 包装路径未在本机执行）；Java/TypeScript/Rust 端在 Linux 真机宿主中
  的挂载（协议层已由 harness 覆盖）。
