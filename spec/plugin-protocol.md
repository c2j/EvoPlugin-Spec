# EvoPlugin 协议规范（进程外插件）v1

EvoBuddy 外部插件与宿主之间**只有两个契约**：`plugin.json` 清单与本文的 stdio NDJSON
协议（JSON-RPC 2.0）。`eb-api` 是宿主内部契约，外部插件不得依赖，也不需要任何 EvoBuddy
的库或 SDK。

本规范与 EvoBuddy 仓库 `docs/plugin-protocol.md` §1–§5 对齐，协议版本为 `1`；§6 为本仓库新增的
能力声明、执行档与宿主批准（阶段一 / 阶段二）协议定义，宿主实现与对齐归后续波次。本仓库提供
多语言参考实现（[`examples/`](../examples)）与可执行的一致性测试
（[`conformance/run.py`](../conformance/run.py)）。

目录：

* [1. `plugin.json` 清单](#1-pluginjson-清单)
* [2. 进程协议：stdio NDJSON + JSON-RPC 2.0](#2-进程协议stdio-ndjson--json-rpc-20)
* [3. 页面协议：capability URL + HTTP + SSE](#3-页面协议capability-url--http--sse)
* [4. 安全模型](#4-安全模型)
* [5. 参考实现与一致性测试](#5-参考实现与一致性测试)
* [6. 能力声明、执行档与宿主批准（阶段一 / 阶段二）](#6-能力声明执行档与宿主批准阶段一--阶段二)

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
| `capabilities` | 否 | 宿主实现波次回填（#76 登记表） | root 层可选字符串数组，声明插件能力集合（如 `schedule.write` / `secrets.own`）；缺省视为空集合（视为无任何能力）。形状/上限/重复项/未知能力名规则见 §6.2；与 §2.6 `system.init` 的能力协商是两套语义 |
| `execution` | 否 | 宿主实现波次回填（#76 登记表） | root 层可选枚举：`declarative` = 无 `backend`，`backend` = 全权后端进程。缺省按清单形状推断（有 `backend` → `backend`，否则 `declarative`）；显式值须与清单形状一致，未知值整份拒载（§6.2） |

> `Since` 的词法格式为**不带 `v` 前缀的三段数字** `X.Y.Z`：`X`/`Y`/`Z` 均为十进制非负整数，
> `Y`、`Z` 不限位数，`X` 不得有前导零（`0` 本身除外）；任何不符合该词法的 `Since` 值视为
> 登记表/文档错误。本规范只按 `X`、`Y`、`Z` 逐段数值比较大小，不定义预发布（prerelease）
> 或构建元数据后缀的比较语义。
>
> `Since` 列是**宿主版本下界**（宿主版本 ≥ `Since` 才认识该键），精确值以 EvoBuddy#76
> 中央登记表为准；本表与 `plugin.schema.json` 只做镜像，冲突以登记表为准。D0 落地时已登记的
> 清单键基线值均为 `0.7.40`（#76 登记表 §3/§4：清单四层 16 键随 M1.2 外部插件加载器于 `v0.7.40`
> 首次发布）；`0.4.0` 是内置贡献点（`nav` 等）的 `Since`，不是清单键的下界。`engines`、
> `capabilities`、`execution` 的 `Since` 是占位，待宿主实现波次回填 #76 登记表，本文不编造版本号。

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
* 新增登记键 `capabilities` / `execution` 按同一规则进入 v1（可选，缺省语义见 §6.2），不改变
  `schema_version` 语义；`examples/` 不因新键改动（新键均可选）。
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

**插件 → 宿主方向（`host.invoke`，§6.7）的预算**：宿主侧响应预算 60s（建议值，待 owner 确认，
与 `rpc.invoke` 同级）；插件侧超时窗口**最低 60s**（建议与宿主同值；窗口略大于宿主预算更稳，
同值时的边界竞态由 `idempotent=false` 禁止自动重试兜住，§6.7.2）——插件不得在 60s 内把无响应
判定为失败或据此自动重试。**60s 只约束“能给出确定 result/error”的正常响应时限，不是硬期限**：
结果未知（服务仍在途且无法确认未执行）时，宿主必须继续等待直至完成取消/回滚或得到确定结果，
不得因 60s 到期回任何“未知”类 error（`kind=timeout` 仅在确认未执行时返回，§6.7.1）；插件超时
后同样只是进入“结果未知”等待状态，不构成协议级结果。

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
| `host.invoke` | `{"jsonrpc":"2.0","id":N,"method":"host.invoke","params":{"service","method","params"}}` | 阶段二受控接口调用（请求-响应，宿主以同 id 回 `result`/`error`）；登记表格式、授权闸门与错误分类见 §6.7 |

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
| `-32700 / -32600 / -32601 / -32602 / -32603` | 插件或宿主 | 标准 JSON-RPC；插件自报的错误原样透传（例如未知 cmd 用 `-32601`，坏 file-ref 用 `-32602`）。宿主侧 `host.invoke`（§6.7）也按同一套标准码回错：`-32601` = 未知 `service`/`method`（含版本低于 `Since`），`-32602` = 帧合法但 `params` 形状非法，`-32600` = 帧本身不是合法 JSON-RPC 请求 |
| `-32000` | 宿主 | 启动失败、握手/调用超时、相位为 `Dead`、帧超限或协议破损、file-ref 不可用或未被授予、受控接口授权拒绝（`reason`，§6.5/§6.7.3）与服务执行失败（`kind`，§6.7.3） |
| `-32603` | 宿主 | 兜底内部错误（插件未给 code 时） |

### 2.5 大载荷 file-ref

序列化后超过 `inline_limit`（1 MiB）的成员不再内联进 NDJSON 帧，而是落盘到
`<data_dir>/spool/`，帧里只留引用对象：

```json
{ "$eb_file": { "path": "/…/.evobuddy/plugin-data/<id>/spool/1a2b-….json", "bytes": 12582912 } }
```

| 项 | 规则 |
| :-- | :-- |
| 方向 | 双向对称。宿主 → 插件**只**替换 `rpc.invoke` 的 `params.args`（`cmd` 恒内联，插件不开文件即可路由）；没有 `args` 成员的方法整体替换。插件 → 宿主可把引用放在帧内任意位置（`result`、`event.emit` 的 `payload` 等）。**例外**：插件 → 宿主的 `host.invoke` 帧，其 `params.params` 禁止 `$eb_file` 引用（§6.7.1） |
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
`plugin.unloaded`（`{}`），以及阶段二的受控接口拒绝事件 `plugin.call_rejected`
（`{interface, service, method, capability, reason, code, at}`，见 §6.5）。SSE 通道由宿主提供，因此插件进程结束后
事件仍然送达；但拒绝事件的兜底不依赖 SSE 可达（§6.5）。

### 2.7 插件管理：启用/禁用、热重扫、运行中卸载

宿主侧入口是侧边栏「插件」页，每一行显示 `nav_label · id`、版本、插件根、相位徽标与协商到的
能力集，并给出开关与「卸载」。

| 规则 | 行为 |
| :-- | :-- |
| 状态存储 | `~/.evobuddy/plugin-state.json`：`{"schema_version":1,"disabled":["id"]}`，只记禁用项，写盘用 `tmp` + `rename` 原子替换；集合没变就不写。阶段二的宿主批准状态与拒绝记录扩展语义见 §6.4 / §6.5（宿主实现波次落地，现有禁用状态语义不变） |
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
* **阶段一声明与阶段二批准都不是 OS 沙箱**：`capabilities` / `execution` 阶段一为纯透明度展示
  （不改变后端进程的实际权限），阶段二只对**经宿主的受控接口**强制授权（帧协议见 §6.7），不能
  约束后端绕开受控接口直接访问同用户可及的资源（§6.1）；内容指纹是批准绑定与变更检测，不是
  不可绕过的内容约束（§6.6）。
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

---

## 6. 能力声明、执行档与宿主批准（阶段一 / 阶段二）

本节定义清单新增的两个 root 层键 `capabilities` 与 `execution`，以及围绕它们的**两阶段协议**：
阶段一是纯透明度功能，阶段二是对宿主受控接口的授权协议。宿主 UI（Settings / 插件页）与
`~/.evobuddy/plugin-state.json` 的真实读写实现归 EvoBuddy 后续波次；本节只定义协议与形状。

### 6.1 阶段边界（先读本节）

| 阶段 | 性质 | 授权来源 | 能保证什么 | 不能保证什么 |
| :-- | :-- | :-- | :-- | :-- |
| 阶段一：透明度 | **功能声明展示，不是权限控制** | 无（纯展示） | 用户能看到插件声明了哪些能力、`execution` 是哪一档，以及声明差异提示 | 不改变后端进程的任何实际权限；不阻止插件调用任何接口；不构成沙箱 |
| 阶段二：授权 | **对宿主受控接口强制授权** | 宿主保存的用户批准状态（声明只是申请，批准才是授权） | 未经批准或批准失效时，经宿主的受控接口调用被显式拒绝 | 不是 OS 沙箱；不能约束后端绕开受控接口访问同用户可及的资源、文件系统或网络 |

* **阶段一措辞红线**：不得把 `capabilities` / `execution` 描述为“已限制”“已授予权限”或“沙箱”；
  `execution: "backend"` 是**全权进程**（与宿主同用户权限，可执行任意代码）；`capabilities`
  只是声明，声明为空也不代表插件“没有权限”。阶段一不因声明拦截任何既有调用（包括 `rpc.invoke`
  与 §2.6 的能力协商）。
* **阶段二边界**：只覆盖**经宿主的受控接口**（`host.invoke` 帧协议与登记表格式见 §6.7，及
  后续按同样结构定义的受控通道；具体服务/方法条目由 EvoBuddy#76 中央登记表登记，宿主实现
  波次落地，本节出现的 `schedule.write` / `secrets.own` 仅作能力名示例）。本节不修改
  `host.action` 现有 type 集与 `plugin.action_rejected` 语义（§2.2 / §2.6）。
* **非 OS 沙箱**：后端以宿主同用户权限运行，可绕开受控接口直接访问同用户可及的资源（§4 已
  声明 token 不区分后端）。阶段二的强制点只在宿主的受控接口入口，不在操作系统层；不能替代
  OS 级沙箱。
* **与阶段一的衔接（透明度 → 强制的升级路径）**：阶段一展示语义（§6.3）不因阶段二文本落地
  而改变。升级分三步，全部归宿主实现波次：(1) EvoBuddy#76 登记表登记 `host.invoke` 方法
  条目（六元组格式见 §6.7.2）；(2) 宿主启用 §6.5 的调用前检查点与批准状态存储；(3) 按
  EvoBuddy#77 时序从 `mutation=false` 读路径开始分批开放方法。分批开放只是**登记/开放顺序**，
  不构成免批例外：批准机制落地前任何已登记并开放的方法（含 `mutation=false`）一律走 §6.5
  闸门并被拒（§6.7.1 Bootstrap 窗口）。升级前阶段一展示的声明差异
  提示（§6.3）在升级后成为重审展示依据；任何时刻“强制”只覆盖已登记的受控接口条目，非 OS
  沙箱边界不变。

### 6.2 清单声明：`capabilities` 与 `execution`

**`capabilities`**（root 层，可选；缺省 = 空集合 = 视为无任何能力）：

* **形状**：字符串数组，元素是能力标识符（示例：`schedule.write`、`secrets.own`）。
* **合法值与上限（建议值，待 owner 确认）**：`uniqueItems: true`；条数上限 64；单个字符串长度
  1–64；词法 `^[a-z][a-z0-9-]*(\.[a-z][a-z0-9-]*)+$`（点分小写标识符，至少一个 `.`）。违反形状、
  上限或重复项 → **整份清单在发现阶段拒载**并给出明确原因（与其它清单校验错误同级，须在「被拒
  清单」分区可见；不得静默去重或丢弃）。
* **集合语义**：声明的语义是**集合**，数组顺序不影响集合比较；重复项按上一条拒载。
* **未知能力名**：词法合法但不在宿主能力目录中的名字**不拒载、不静默丢弃**——阶段一原样展示
  （宿主可标注“未识别”），并保留在声明集合与批准指纹中；阶段二它不匹配任何宿主受控接口，
  因此不授予任何权限。这是值级宽容，不改变 D0 的“未知键即拒”。
* **未声明 = 视为无该能力**：清单没有 `capabilities` 键等价于声明空集合。它与 §2.6 `system.init`
  的 `capabilities` 是**两件事**——后者协商 stdio 传输能力（`rpc.invoke` 等），本键声明的是
  插件向用户/宿主申请的能力，两套名字与语义不得混用。省略本键**不**沿用 §2.6 的“协商前的老
  插件按宿主全集处理”。
* **声明变化 = 重审语义**：声明集合增删或 `execution` 档变化，阶段二使上一次批准失效（§6.5）；
  阶段一只做“声明差异提示”（§6.3），不改变任何实际权限。

**`execution`**（root 层，可选）：

* **合法值先两档**：`declarative` = 无 backend；`backend` = 全权后端进程（§1 的
  `backend.command`，与宿主同用户权限）。未知取值**整份清单拒载**（安全相关声明不做值级宽容；
  schema 同步 `enum`）。
* **缺省推断（保持既有清单兼容）**：缺省时按清单形状推断——有 `backend` → `backend`，否则
  `declarative`；宿主展示与指纹绑定的是**生效档**。新清单建议显式声明。
* **与清单形状一致性**：`execution: "declarative"` 同时出现 `backend`，或
  `execution: "backend"` 缺 `backend`，均为无效清单（整份拒载并给出原因）；schema 用条件约束
  镜像该规则。
* **阶段一边界**：`execution` 只是声明、展示与阶段二指纹的一部分，不改变实际启动与权限：
  `declarative` 档不凭空创造沙箱，`backend` 档也不会因声明而被限权到声明能力集内。

### 6.3 阶段一展示语义（Settings / 插件页）

宿主在 Settings 与「插件」页的展示是**纯展示**，不得附带“已限制”文案，也不得据此拦截调用：

* 展示当前清单声明的能力集合（逐项；未声明/空集合显示“未声明能力”，不得显示为“无权限”或
  “全部权限”）与生效的 `execution` 档：`backend` 档须标注“全权进程，声明不限制其实际权限”，
  `declarative` 档标注“无 backend”。未识别能力名原样展示并标注“宿主未识别”。
* **声明差异提示**：宿主把当前声明（能力集合 + 生效 `execution` 档）与此前记录比较并展示差异：
  * 阶段二已有批准记录时，对比**当前声明 vs 已批准指纹中的声明**：列出新增/移除能力与
    execution 档变化，并提示“声明已变化，需重新批准”；
  * 阶段一尚无批准记录时，对比宿主上次观察到的声明（若宿主保存）：仅提示变化，不拦截调用。
  * 若 `execution: "backend"` 但声明能力为空或很少，仍须展示上述全权进程提示——声明差异不等于
    权限差异；宿主不得用“声明了 A”暗示“只会做 A”。
* **数据源**：当前清单 +（阶段二）宿主保存的批准状态；插件页面/后端不能自报覆盖声明。

### 6.4 批准状态、指纹与存储形状（阶段二）

**授权来源**：宿主保存的用户批准状态。清单声明只是申请，用户显式批准才是授权；声明本身永远
不能自动构成授权。批准绑定**指纹**：

```text
fingerprint = { capabilities: 规范化排序后的能力集合,
                execution:    生效档（declarative | backend）,
                content_hash: 内容完整性哈希（§6.6） }
```

* 集合比较与顺序无关；`capabilities` 缺省按空集合规范化；`execution` 缺省按 §6.2 推断后的
  生效档。
* `content_hash` 是宿主计算、带算法前缀的摘要（建议 `sha256:<hex>`；算法与规范化编码为建议值，
  待 owner 确认）；不使用 mtime/size 等可伪造元数据充当内容证据（AGENTS.md 规则 8）。
* **任一变化 → 批准失效**：`capabilities` 集合、`execution` 档或 `content_hash` 任一变化，原批准
  立即失效并进入待重审；用户重新批准前，受控接口调用一律拒绝。
* **整组批准**：批准针对整个当前指纹的完整声明集合与 execution 档，本规范不定义“只批准部分
  能力”的语义（若未来要支持逐项勾选，须另行定义并同步 schema 与文本）。
* **状态枚举**（展示/查询用）：`approved`（已批准）、`pending`（待批准：无批准记录或需重审）、
  `revoked`（用户撤销）、`invalid`（指纹不匹配：批准指纹中的声明集合 / `execution` 档与当前
  声明失配）、`unavailable`（宿主无法评估批准状态或内容完整性不可用：批准存储损坏、无法
  计算/读取哈希等，§6.6）。`unavailable` 映射到拒因 `integrity_unavailable`（§6.5 映射表）。

**宿主侧存储扩展（建议形状，宿主实现波次落地；字段名可微调，语义字段不得缺失）**：扩展
`~/.evobuddy/plugin-state.json`，保留现有 `schema_version` 与 `disabled` 语义不变，新增只增字段：

```json
{
  "schema_version": 1,
  "disabled": ["id"],
  "approvals": {
    "<id>": {
      "capabilities": ["schedule.write", "secrets.own"],
      "execution": "backend",
      "content_hash": "sha256:<hex>",
      "approved_at": "<宿主实现波次定义>",
      "state": "approved"
    }
  },
  "last_rejections": {
    "<id>": {
      "interface": "host.invoke",
      "service": "schedule",
      "method": "schedule",
      "capability": "schedule.write",
      "reason": "not_approved",
      "code": -32000,
      "at": "<宿主实现波次定义>"
    }
  }
}
```

* 批准记录按 `id` 绑定指纹；插件消失后被重新发现时仍按指纹比对，不一致即失效。
* 旧状态文件没有 `approvals` / `last_rejections` 时按空处理；旧批准记录缺少 `content_hash`
  视为 `unavailable`（§6.6.4），不得放行受控接口。写盘沿用 `tmp + rename` 原子替换；状态无变化
  不写盘。

### 6.5 阶段二流程与必须行为

**批准流程**：

1. **发现 / 重扫**：解析清单 → 校验声明 → 计算内容哈希 → 合成指纹；与宿主批准记录比对得出状态。
2. **无记录或指纹不匹配（`pending` / `invalid`）**：宿主在 Settings / 插件页展示当前声明与差异，
   等待用户显式批准；不自动批准，不因声明本身放行受控接口。
3. **用户批准**：宿主保存绑定该指纹的批准记录（`approved`）；批准不包含任何 OS 权限提升，只是
   阶段二受控接口的授权依据。批准后每次调用仍须复核状态与内容（§6.6.2）。
4. **受控接口调用前**：宿主按 §6.7.3 规定的闸门顺序检查——禁用检查 → 批准状态与当前指纹
   （含内容复核）等，全部通过后才执行；失败按本小节拒绝。不得把批准结果缓存到进程生命周期或
   跨调用复用而跳过复核。受控接口当前为 `host.invoke`（§6.7），未来受控通道必须复用同一检查
   顺序。

| 场景 | 必须行为 |
| :-- | :-- |
| 未声明能力（清单省略 `capabilities` 或能力不在声明集合内） | 阶段一展示“未声明能力”；阶段二该能力视为无声明。请求该能力对应受控接口 → 拒绝（`-32000`，reason `undeclared`）；不得按 §2.6 老插件全集兜底。 |
| 已声明能力但从未批准 / 批准状态为 `pending` | 调用被拒（`-32000`，reason `not_approved`）；Settings 展示待批准差异；不自动批准，不得因“声明已在指纹中”或“mutation=false”放行。 |
| 声明变化（能力增删或 `execution` 档变化，或内容哈希变化） | 指纹变化 → 原批准失效（`invalid`）/待重审；Settings 展示差异；下一次受控接口调用被拒（`-32000`，reason `fingerprint_changed`）；用户在展示新指纹后重新批准才恢复。 |
| 撤销批准 | 宿主立即把记录置为 `revoked` 并同步落盘；**下一次**受控接口调用即被拒（`-32000`，reason `revoked`），不等待重启或重扫。已发生的副作用不能追溯撤销。 |
| 重新扫描 / 更新插件 | 重扫必须重算每个插件的声明与内容哈希并与批准记录比对：指纹相同则批准保持；任一变化则失效并重审。§2.7 的“同名同版本不动进程”只免除重启进程，**不能免除**内容复核与批准失效判定。 |
| 禁用后调用 | 沿用 §2.7：返回 `-32000` 且消息为 `插件 '<id>' 已被禁用`（不替换为批准类拒因；禁用检查优先于批准检查）。禁用本身不撤销批准；启用并重新拉起后仍按指纹复核，已失效的批准不会因启用恢复。 |
| 拒绝事件无法送达页面（无 SSE 订阅者 / 页面已关闭 / 队列满被淘汰 / 插件 `Dead` 或未加载） | 宿主仍必须记录拒绝：写入宿主侧有界拒绝记录（至少保留每个插件最近一次 `{interface, service, method, capability, reason, code, at}`；保留条数/时长建议值待 owner 确认），并写一行结构化日志；下次状态查询必须可见。 |

**批准状态 → 拒因确定性映射**（配合 §6.7.3 闸门顺序；多条件同时成立时按闸门顺序取最早触发
步骤的拒因，结果唯一）：

| 前置状态 / 条件 | reason |
| :-- | :-- |
| 插件被禁用（§2.7，禁用检查最优先） | `disabled`（沿用既有 `-32000 插件 '<id>' 已被禁用` 文案，不替换为批准类拒因） |
| 登记表 `capability` 不在插件当前声明集合内 | `undeclared` |
| 无批准记录或批准状态为 `pending` | `not_approved` |
| 批准状态为 `revoked` | `revoked` |
| 批准状态为 `invalid`（批准指纹中的声明集合或 `execution` 档与当前声明失配） | `fingerprint_changed` |
| 批准状态为 `approved` 但当前声明集合 / `execution` 档与批准指纹失配（含声明新增了批准指纹中没有的能力） | `fingerprint_changed` |
| 哈希可计算且与批准 `content_hash` 不一致（内容复核失败） | `fingerprint_changed` |
| 无法计算/读取哈希，或批准存储不可评估（完整性不可用） | `integrity_unavailable` |
| 批准状态为 `approved` 且指纹与内容复核全部通过 | 不拒绝，进入执行 |

第 5 步（自 `not_approved` 行起）各行按**列示行序**为规范评估优先级；`内容复核失败` 与
`完整性不可用` 两行按定义互斥（哈希可计算性二值，不会同时成立），故无论按何种顺序评估结果
均唯一。`state = unavailable`（宿主无法评估批准状态，如批准存储损坏）归
`integrity_unavailable`；`disabled` 与 `undeclared` 的判定不依赖批准状态存在与否，按闸门顺序
先于批准状态检查。

**拒绝响应、事件与兜底**：

* 受控接口拒绝统一用 JSON-RPC error `-32000`（§2.4）；`message` 必须包含明确可读原因，不得只给
  “调用失败”；机器可区分的 `reason` 放在 `plugin.call_rejected` 事件与状态查询记录中。对
  `host.invoke` 帧以外的既有错误对象，本节**不改变**其必填成员；`host.invoke` 的错误响应在
  既有必填成员之外**新增可选 `data` 成员**携带 `reason`（§6.7.3），既有错误对象形状不变。
  禁用场景沿用既有 `-32000 插件 '<id>' 已被禁用` 文案。
* 页面仍在连接时，宿主向该插件 SSE 推送 `plugin.call_rejected`（§2.6）：
  `{ "interface": "host.invoke", "service": "...", "method": "...", "capability": "...", "reason": "undeclared|not_approved|revoked|fingerprint_changed|integrity_unavailable|disabled", "code": -32000, "at": "<时间>" }`
  （`interface` 标识受控通道，`service`/`method` 标识请求目标，与 `error.data` 中的同名成员
  取值一致；`at` 格式与字段微调归宿主实现波次，
  但 `reason` 必须可机器区分）。**`disabled` 场景的字段值**（两节统一，§6.7.3 同）：闸门第 1 步
  先于登记表查找与形状校验，故 `capability` 恒为 `null`；`service`/`method` 取帧 `params`
  中可提取的同名字段（原样字符串），缺失或类型不符时为 `null`；`message` 仍为既有禁用文案。
  授权拒绝类
  `-32000`（含 `disabled`）必须推送事件并写兜底记录；服务执行失败类（`kind`，§6.7.3）
  **不**推送 `plugin.call_rejected`、**不**写兜底记录——它不是授权拒绝，`kind` 只存在于
  `error.data` 中。
* **兜底**：事件投递失败或没有订阅者不算完成通知。拒因记录必须保存在宿主侧（与插件进程和 SSE
  队列解耦），**下一次状态查询**（Settings / 插件页读取的状态快照；传输形式归宿主实现波次）必须
  返回该记录，直至用户批准状态变化或用户确认清除。状态查询至少包含：
  `approval: { state, capabilities, execution, content_hash, approved_at }` 与
  `last_rejection: { interface, service, method, capability, reason, code, at } | null`（可另带近期列表）。

### 6.6 内容完整性（Content Integrity）子设计

`content_hash` 是批准指纹的第三项。它解决的是“批准时看到的内容”与“后续使用的内容”是否同一份，
**不是** OS 沙箱，也不是“不可绕过的内容约束”（见 §6.6.3 末）。

#### 6.6.1 覆盖范围（覆盖什么，逐项论证）

建议首版覆盖下列三项（覆盖集合随生效 `execution` 档变化）：

| 覆盖项 | 覆盖内容 | 为什么覆盖 | 不覆盖的边界 / 已知缺口 |
| :-- | :-- | :-- | :-- |
| 清单 | `plugin.json` 原始字节 | 声明（`capabilities` / `execution`）、`backend.command` / `args`、`web_dir` 都在此；改清单即可改声明或启动目标，必须绑定 | 任何字节变化（含排版/顺序）都会改变哈希并触发重审（保守但安全） |
| `web_dir` 整树 | 递归所有普通文件（含 dotfile、任意深度）的相对路径 + 内容；目录结构与文件类型纳入摘要 | 静态资源由宿主以插件 token 提供并注入桥接脚本；改页面脚本即改用户看到且持有 token 的代码 | 符号链接/特殊文件必须显式处理，不得静默跳过（见下） |
| backend 可执行文件 | `backend.command` 指向的普通文件原始字节（`execution: backend` 时；`declarative` 无此项） | 这是宿主实际 spawn 的程序/脚本入口；改它即改后端代码 | **不覆盖**解释器与运行时（`/usr/bin/env node` / `python3` / `java` 等）、被 import 的模块、classpath/jar、数据文件、插件根内其它不在 `web_dir` 的文件；是否扩展为插件根整树/依赖树为开放决策，待 owner 确认 |

哈希计算与敌意输入要求（对齐 AGENTS.md 安全红线）：

* **流式哈希**：常量内存，不整读大文件/稀疏文件；不依赖 mtime/size 作为内容证据（规则 8）。
* **无歧义编码**：按规范化相对路径排序后编码进摘要（长度前缀或等价分隔），不能只拼接内容；
  路径处理大小写/NFC 别名、Windows 保留名/尾点尾空格、`\` 字节；规范化后出现重复路径 →
  完整性失败（fail closed），不得静默取一。
* **符号链接与文件类型**：不得跟随后逃出覆盖根；用 `O_NOFOLLOW` + `fstat` 确认普通文件
  （`dev/ino`）；任何解析到根外、非普通文件或静态服务会跟随但目标未被覆盖的符号链接 →
  完整性不可用（fail closed）。
* **建议上限（建议值，待 owner 确认）**：覆盖文件数上限（如 10,000）与总字节上限（如 1 GiB）；
  超限或读取失败 → `unavailable`（不得截断后做“部分哈希”）。
* **算法**：建议 SHA-256（`sha256:` 前缀）；算法与规范化编码细节待 owner / 宿主实现波次确认。

#### 6.6.2 复核时机（扫描 / 调用 / 定时）

| 时机 | 是否强制 | 做什么 |
| :-- | :-- | :-- |
| 发现与「重新扫描」 | 强制 | 全量重算清单 + `web_dir` 整树 + backend 命令哈希，合成指纹并与批准记录比对；任何变化 → 批准失效/待重审。不缓存“已算过”，同 id / 同版本也要重算。 |
| 每次受控接口调用前 | 强制 | 重新核对批准状态并复核当前指纹/内容（清单 + 整树 + backend）；不复用跨调用的长 TTL 缓存，因此文件被改或批准被撤销在**下一次调用**即生效。并发调用可合并同一时刻的复核，但结果不得跨时间窗复用。 |
| 定时/后台 | 建议（补 UI 实时性） | 宿主可周期（建议 30 秒，频率待 owner 确认）或在 Settings / 插件页刷新时后台复核，提前把状态更新为 `invalid` 并展示差异；后台结果**不能**作为调用授权的唯一依据（调用仍走上一行强制复核）。 |
| 页面导航 / 静态文件服务 | 建议（orca 参照） | 页面导航时重算整树哈希（同类检查可限频，如每棵树最多每 2 秒一次——建议值，待 owner 确认）；静态资源读取时复用已有摘要，但以读完后的实际字节比对兜底（§6.6.3）。 |

#### 6.6.3 校验与调用之间的替换竞态（TOCTOU）

参照 orca 两段式做法（`proposals/2026-12-19-page-isolation-assessment.md` §6 第 8 条）：

1. **调用前重算 + 读完后再比摘要**：受控接口调用前重新计算整树哈希并比对批准指纹；对后续每次
   文件读取，读完后对**实际读到的字节**重新计算摘要并与期望摘要比对。比对必须包含最后不满块
   的原始字节（不得用重叠分块比较代替——会漏掉变短/半截块篡改），不符即拒绝并置批准失效。
   这关闭“校验通过 → 实际读取/使用”之间的替换窗口；静态文件、清单等读取路径都按此处理。
2. **fd 级身份固定**：打开覆盖文件用 `O_NOFOLLOW`（防符号链接替换）+ `fstat` 记录 `dev/ino`，
   从同一 fd 流式计算哈希；读完/使用前再次 `fstat` 或解析路径比对 `dev/ino`，不一致即失败。
   路径本身只作定位，不作身份证据（AGENTS.md 规则 6 / 8）。
3. **backend 可执行文件的剩余竞态（如实披露）**：宿主当前以路径 `exec` 后端。即使校验时持有
   fd / `dev/ino`，从最后一次路径复核到 OS 真正 exec 之间仍存在不可消除的路径竞态；同类平台
   可通过 exec-by-fd（如 Linux `fexecve` / `/proc/self/fd`）或“先复制到宿主私有只读文件再执行”
   进一步关闭，但拷贝会改变脚本相对路径 / argv0 语义，且各平台能力不同。宿主实现选定并验证
   方案前，该窗口属于**已知限制**。
4. **已运行后端**：正在运行的后端进程不会被回溯校验；批准失效 / 撤销 / 内容变化后，宿主在
   **下一次**受控接口调用拒绝，而不是假定能约束进程已执行的代码。
5. **撤销与副作用**：批准检查必须发生在副作用之前（调用入口）；撤销后下一次调用即拒，不承诺
   追溯已发生的操作。

**结论**：在覆盖范围（尤其 backend 依赖缺口）、复核时机与上述竞态未全部落地并经对抗测试前，
指纹只能表述为“批准绑定与变更检测”，**不得**表述为“不可绕过的内容约束”。

#### 6.6.4 hash 缺席时的降级语义

* 内容哈希由宿主计算，**不需要也不接受**作者在清单中自报；“hash 缺席”指宿主实现不支持内容
  完整性、覆盖文件缺失/不可读/非普通文件、超上限或计算失败。
* **阶段一（透明度）**：不因内容哈希缺席阻止清单登记与声明展示；宿主必须显式展示“内容完整性
  不可用”（不得显示为“已校验”）。
* **阶段二（授权）**：哈希是批准指纹的必要组成；缺席即 `unavailable`——不能建立有效批准，
  已有批准视为失效（含旧批准记录缺少 `content_hash`），受控接口调用一律显式拒绝（`-32000`，
  reason `integrity_unavailable`）并走事件/记录兜底（§6.5）。**不得**退化为“跳过哈希放行”。
* 本仓库当前不实现宿主完整性；因此在本子设计落地前，协议文本与任何 UI 都不得把指纹描述为
  已经生效的不可绕过约束。

### 6.7 受控接口帧协议：`host.invoke`（阶段二）

`host.invoke` 是阶段二受控接口的通用帧：插件后端用它调用宿主登记的服务能力（试点：
ScheduleService，EvoBuddy#77），替代继续膨胀 `host.action` 封闭 type 集（§2.6）。本小节定义
帧形状、登记表条目格式与授权闸门；**具体服务/方法条目归 EvoBuddy#76 中央登记表**（宿主实现
波次登记），本文不登记具体条目，出现的 `schedule` 仅作格式示例。本小节不修改 `host.action`
现有 type 集与 `plugin.action_rejected` 语义（§6.1）。

#### 6.7.1 帧形状（插件 → 宿主，请求-响应）

`host.invoke` 是带 id 的 JSON-RPC 请求帧，宿主必须以同 id 响应（`result` 或 `error`）：

```json
{ "jsonrpc": "2.0", "id": 7, "method": "host.invoke",
  "params": { "service": "schedule", "method": "schedule", "params": { "…": "…" } } }
```

| 项 | 规则 |
| :-- | :-- |
| 请求-响应语义 | `id` 必填；无响应既不能当作已执行，也不能当作未执行——**调用是否生效以宿主响应为准**。#77「不得把‘没报错’当‘已调度’」的协议层对应物：收到 `result` 才算成功，收到 `error` 视为未执行（副作用不发生），超时/无响应视为结果未知，插件不得据此重试出重复副作用（是否幂等由登记表 `idempotent` 字段声明，§6.7.2）。对偶约束：宿主只在服务调用未产生成功副作用时回 `error`，副作用已成功后不得改回 `error` |
| 插件侧超时窗口 | 插件必须为每个 `host.invoke` 请求设置超时窗口，**最低 60s**（§2.1；建议值，待 owner 确认）：不得在窗口内判定失败或自动重试。窗口到期后调用处于“结果未知”状态——插件不得把它当作已执行或未执行；是否可安全重试由登记表 `idempotent` 决定（`false` 时不得自动重试）。插件超时是插件自身的等待策略，不构成协议级结果 |
| `timeout` 错误的确定性规则 | 宿主 `kind=timeout`（§6.7.3）**仅在确认服务调用未执行时返回**——未派发、已取消或已回滚（副作用确定不发生）。结果未知时宿主**不得**以任何 `error` 表达“未知”：必须继续等待直至能给出确定的 `result` 或 `error`。§2.1 的宿主 60s 响应预算只约束“能给出确定结果”的正常时限，**不是硬期限**——预算到期但结果未知时宿主继续等待/完成取消回滚，不得改回 `kind=timeout`。因此“收到 `kind=timeout`”与“收到其它 `error`”同为“未执行”，语义一致，对偶约束不被破坏 |
| 与能力协商的关系 | 不进入 §2.6 传输能力协商：`host.invoke` 不加入 `system.init` 的 `capabilities` 集合；其授权与可用性按 §6.5 闸门与 #76 登记表判定（禁用状态、`Since` 版本下界、capability 声明归属、批准状态与内容完整性均参与判定，§6.7.3），§6.2 的两套语义不得混用 |
| payload 内联 | `params.params` 必须内联，不接受 `$eb_file` 引用（出现即 `-32602`，宿主不为 `host.invoke` 做 spool 认领）；授权检查基于帧本身。帧大小仍受 §2 的 8 MiB 上限约束；建议 `params.params` 保持在 `inline_limit`（1 MiB）内，更大载荷通道由具体服务方法另行定义（建议值，待 owner 确认） |
| 帧校验细节 | `params.params` **必填**（无参方法传 `{}`，省略即 `-32602`——不做“无参可省略”的值级宽容，减少宿主实现分支）；`params` 的未知成员按 `deny_unknown_fields` 语义拒绝（`-32602`）。帧级非法与形状非法的归类边界：`-32600` = 不是合法 JSON-RPC 请求帧（缺 `jsonrpc`/`method`、`jsonrpc` ≠ `"2.0"`、`id` 为 `null` 等）；`-32602` = 帧合法但 `host.invoke` 的 `params` 形状非法。缺 `id` 成员（即 JSON-RPC 通知帧）不满足 `host.invoke` 请求-响应语义：宿主**不回任何帧**（JSON-RPC 规定通知不得响应）、不进入闸门、不置 `Dead`，是否记日志归宿主实现；`id` 为 `null` 归 `-32600`，可提取 id 时以 `-32600` 同 id 回应，否则整帧忽略。所有帧级/形状级错误（`-32600`/`-32602`）不推送 `plugin.call_rejected`、不写兜底记录 |
| Bootstrap 窗口 | 不认识 `host.invoke` 的宿主**不得置 `Dead`**：忽略该帧（是否记日志归宿主实现），插件因收不到响应而视结果未知（同上）。**批准机制落地前不存在免批例外**：宿主实现波次的发布时序（EvoBuddy#77）只决定**先登记/后开放哪些方法**（先 `mutation=false` 读路径后写路径），不改变授权规则——凡已登记并开放的方法，无论 `mutation` 取值，一律走 §6.5 闸门（§6.7.3）；批准机制尚未落地时，不存在任何有效批准，这些调用按闸门被拒（`not_approved` / `integrity_unavailable`，见映射表 §6.5），宿主不得把“分批开放”实现为临时放行或隐式免批旁路 |
| 未来受控通道 | §6.1 所列 `host.invoke` 之外的新受控通道必须按同样结构定义帧与登记表条目，并复用同一授权闸门（§6.5 / §6.7.3），不得引入绕过批准检查的旁路 |

#### 6.7.2 登记表条目格式：`{service, method, capability, mutation, idempotent, Since}`

每个 `(service, method)` 二元组在 EvoBuddy#76 中央登记表登记一条六元组；本文只定义字段语义，
不登记具体条目：

| 字段 | 语义 |
| :-- | :-- |
| `service` | 服务名，1–64 字符小写标识符，词法 `^[a-z][a-z0-9-]*$`（建议值，待 owner 确认）；一个服务聚合一组相关方法（试点：`schedule`），大小写敏感 |
| `method` | 方法名，词法同 `service`；`(service, method)` 二元组唯一 |
| `capability` | 授权该调用所需的能力名，词法与 §6.2 清单 `capabilities` 元素一致，且必须已登记于宿主能力目录；一个方法**恰好映射一个 capability**（授权粒度 = capability），一个 capability 可覆盖多个方法 |
| `mutation` | 布尔。`true` = 副作用方法（写入/变更宿主持久状态）；`false` = 只读。登记为 `false` 的方法不得产生用户可见的持久副作用（由宿主实现波次在登记时保证）；`mutation` **不影响是否需要批准**（§6.7.3），只影响展示与未来审批 UI 的呈现 |
| `idempotent` | 布尔，**必填，无缺省**（缺字段或非布尔即登记表条目无效）。`true` = 重复调用产生与单次调用相同的最终状态，插件在超时/结果未知后可安全重试；`false` = 重复调用可能产生重复副作用，插件在结果未知时**不得**自动重试（§6.7.1 插件侧超时窗口）。该字段是 §6.7.1「是否幂等由各服务方法在登记时声明」的唯一承载，宿主实现波次登记时必须如实评估 |
| `Since` | 宿主版本下界，格式同 §1（不带 `v` 前缀的三段数字）；宿主版本 < `Since` 时不认识该二元组，按未知 service/method 处理（§6.7.3）。登记表是 `Since` 的唯一权威，本表只做镜像，冲突以登记表为准 |

示例（**未登记**，仅示意格式；实际条目随 EvoBuddy#77 宿主波次进入 #76 登记表，`Since` 由
登记表回填，本文不编造版本号）：

| service | method | capability | mutation | idempotent | Since |
| :-- | :-- | :-- | :-- | :-- | :-- |
| `schedule` | `schedule` | `schedule.write` | `true` | `false` | 宿主实现波次回填 |

#### 6.7.3 授权闸门与错误分类

**授权闸门（规范顺序）**：宿主处理 `host.invoke` 必须按以下固定顺序逐步检查，任一步失败即
以该步的 `code`/`reason` 拒绝并**终止评估后续步骤**；全部通过后才执行服务方法。授权拒绝必须
发生在任何副作用之前：

1. **禁用检查**（§2.7）：插件被禁用 → `-32000` + 既有禁用文案，reason `disabled`。
2. **帧形状校验**：帧级非法归 `-32600`，`params` 形状非法归 `-32602`（含 `params.params`
   缺省、未知成员、`$eb_file` 引用；§6.7.1 帧校验细节）。
3. **登记表 / 版本查找**：按 `(service, method)` 查 #76 登记表并核对宿主版本 ≥ `Since`；
   未登记或版本低于 `Since` → `-32601`（按未知 service/method）。
4. **capability 声明归属**：取登记条目的 `capability`，校验它在插件**当前声明集合**中
   （§6.2，缺省空集合），且该名字已登记于宿主能力目录；不在 → `-32000`，reason
   `undeclared`（不得按 §2.6 老插件全集兜底）。**本步只做声明归属校验，不读批准记录**：
   能力已声明但从未批准 / 批准状态 `pending` 属第 5 步，返回 `not_approved`；当前声明新增了
   批准指纹中没有的能力同样归第 5 步的指纹比对，返回 `fingerprint_changed`，均不在此步误报
   `undeclared`。
5. **批准状态与指纹 / 内容复核**（§6.5 / §6.6.2）：按 §6.5 状态→拒因映射表给出唯一
   `not_approved` / `revoked` / `fingerprint_changed` / `integrity_unavailable`。第 5 步内部
   条件两两互斥、按映射表行序评估：`内容复核失败` 定义为“哈希**可计算**且与批准值不一致”
   （→ `fingerprint_changed`）；`完整性不可用` 定义为“无法计算/读取哈希，或批准存储不可评估”
   （→ `integrity_unavailable`）。两个条件不可能同时成立，故第 5 步内结果协议级唯一，不依赖
   宿主实现次序。
6. **执行**：调用服务方法；执行期失败按错误分类（`kind`）返回。

**多错误优先级唯一规则**：多个条件同时成立时，结果（`code` + `reason`/`kind`）由**闸门顺序中
最早触发的一步唯一确定**，后续步骤不再评估。例如：禁用 + 未知方法 → `disabled`；未声明
capability + `not_approved` → `undeclared`；`revoked` + `fingerprint_changed` → `revoked`；
参数形状非法 + 未批准 → `-32602`；`integrity_unavailable` + 内容变化 → **不可能并发**：两项
在第 5 步内按定义互斥（见第 5 步——哈希可算且不一致才是 `fingerprint_changed`，算不出/存储
不可评估才是 `integrity_unavailable`），任一具体调用只满足其一，结果协议级唯一。每次调用独立
走完整闸门，不缓存闸门结果：启用后重扫、并发调用均按同一顺序逐帧判定。

**兜底记录规则**：闸门第 1、4、5 步（授权拒绝，`-32000` + `reason`）必须推送
`plugin.call_rejected` 事件并写宿主侧兜底记录（§6.5）；第 2、3 步（`-32600`/`-32601`/
`-32602`）与第 6 步执行失败（`-32000` + `kind`）**不**推送该事件、**不**写兜底记录——它们
不是授权拒绝，不代表用户需要重审或清理批准状态。`mutation=false` 不豁免任何一步检查。

**错误分类**（响应 `error` 对象；`code`/`message` 语义同 §2.4；`data` 是 `host.invoke` 作为
新增帧的可选成员，不影响既有 error 形状）：

| 场景 | code | error.data | 说明 |
| :-- | :-- | :-- | :-- |
| 未知 `service` / `method`（含宿主版本 < `Since`） | `-32601` | — | 与未知 `cmd` 口径一致（§2.1）；不认识 `host.invoke` 的老宿主按 §6.7.1 Bootstrap 窗口忽略整帧 |
| 形状非法（缺必填成员 / `params.params` 含 `$eb_file` / 类型不符） | `-32602` | — | 不置 `Dead` |
| 授权拒绝（§6.5 矩阵全部场景） | `-32000` | `{service, method, capability, reason}` | `capability` 取自登记条目；`reason` 取值与 `plugin.call_rejected` 事件一致（§6.5）：`undeclared` / `not_approved` / `revoked` / `fingerprint_changed` / `integrity_unavailable` / `disabled`。唯一例外：`disabled` 在闸门第 1 步触发，此时尚未查登记表——`capability` 恒为 `null`，`service`/`method` 取帧 `params` 中可提取的同名字段（缺失或类型不符为 `null`），事件与兜底记录中三字段取同值（§6.5）；同时推送事件并写宿主侧兜底记录 |
| 帧级非法（不是合法 JSON-RPC 请求：缺 `jsonrpc`/`method`、`jsonrpc` ≠ `"2.0"`、`id` 为 `null` 等，§6.7.1 帧校验细节） | `-32600` | — | 可提取 `id` 时以 `-32600` 同 id 回应，否则整帧忽略；不推送 `plugin.call_rejected`、不写兜底记录、不置 `Dead` |
| 服务执行失败（锁竞争 / 持久化失败 / 执行超时等） | `-32000` | `{service, method, kind}` | `kind` 试点至少区分 `contention` / `persistence` / `timeout`（对齐 EvoBuddy#77「区分性错误而非静默丢失」）；`kind=timeout` 仅在确认未执行时返回（§6.7.1）；参数校验失败归 `-32602`；服务失败不置 `Dead`，不推送 `plugin.call_rejected`、不写兜底记录 |

授权拒绝与服务执行失败同用 `-32000`，以 `data.reason` / `data.kind` 机器区分：`data` 含
`reason` 的为授权拒绝（字段契约与 `plugin.call_rejected` 事件、兜底记录一致——`service`/
`method`/`capability` 同名成员取值一致），`data` 含 `kind` 的为服务执行失败（不推送事件、
不写兜底记录，`kind` 只存在于 `error.data`）。`data` 的字段名与取值集合归宿主实现波次细化，
但 `reason` / `kind` 必须可机器区分。
