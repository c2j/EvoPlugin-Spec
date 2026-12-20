# EvoPlugin-Spec

EvoBuddy **外部插件（进程外插件）** 的协议规范、清单 JSON Schema、主流语言参考实现与一致性测试。

外部插件与宿主之间只有两个契约：`plugin.json` 清单，以及 stdin/stdout 上的 NDJSON +
JSON-RPC 2.0。契约与语言无关——任何能作为子进程启动、按行读写 JSON 的运行时都可以写插件，
不依赖任何 EvoBuddy 库或 SDK。

## 目录

```
spec/plugin-protocol.md     协议规范（v1）：清单、进程协议、页面协议、安全模型
spec/plugin.schema.json     plugin.json 的 JSON Schema（draft 2020-12）
conformance/run.py          一致性测试 harness（扮演宿主侧协议，仅用 Python 标准库）
web/                        共享工作台前端（React + Tailwind v3，Chrome 86 安全）
registry/                   #76 host.invoke 方法登记表（mutation=true 首批候选 + 机器可读 JSON/schema/校验器）
scripts/build-all.sh        构建 Rust / TypeScript / Java 后端
scripts/sync-web-dist.sh    把 web/dist 同步到各示例的 web-dist/
examples/
  rust/                     Rust（serde_json），原生二进制
  javascript/               JavaScript（Node.js ≥ 18，零依赖，免构建）
  typescript/               TypeScript（Node.js ≥ 18，tsc 构建）
  java/                     Java 17+（零依赖，自带最小 JSON 解析器，Maven 构建）
  python/                   Python 3.9+（stdlib，零依赖，免构建）
```

## 参考实现

五个后端实现同一组演示命令（`job.start` / `blob.echo` / `blob.generate` / `action.jump` /
`action.unknown`），覆盖协议最易出错的部分：握手与能力声明、`event.emit` 异步推送、
未知命令 `-32601`、双向 file-ref（`$eb_file`：4 MiB 参数认领、2 MiB 结果溢写）、
`host.action`、`system.shutdown` 与 stdin EOF 时的进度刷新。

| 目录 | 运行时 | 依赖 | 构建 | `backend.command` |
| :-- | :-- | :-- | :-- | :-- |
| [examples/rust](examples/rust) | Rust（edition 2021） | `serde_json` | `./build.sh` | `bin/evobuddy-ext-workbench-example` |
| [examples/javascript](examples/javascript) | Node.js ≥ 18 | 无 | 无 | `backend/plugin.mjs` |
| [examples/typescript](examples/typescript) | Node.js ≥ 18 | dev: `typescript`、`@types/node` | `npm ci && npm run build` | `dist/plugin.js` |
| [examples/java](examples/java) | Java 17+ | 无 | `mvn -q package` | `bin/plugin.sh`（Windows：`bin/plugin.cmd`） |
| [examples/python](examples/python) | Python 3.9+ | 无 | 无 | `backend/plugin.py` |

## 快速开始

```bash
# 1. 构建需要编译的后端（Rust / TypeScript / Java；JS 与 Python 免构建）
bash scripts/build-all.sh

# 2. 跑一致性测试（全部示例，或指定某个示例目录）
python3 conformance/run.py --all
python3 conformance/run.py examples/python
```

不用任何 Web 层、直接调试某个后端：

```bash
( printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"system.init","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"rpc.invoke","params":{"cmd":"job.start","args":{"name":"TTY"}}}'; \
  sleep 2 ) | (cd examples/python && ./backend/plugin.py --stdio)
```

纯浏览器调试（Vite dev 下的宿主模拟器，不需要 EvoBuddy / GUI）：

```bash
(cd web && npm ci)
EB_PLUGIN_ROOT=../examples/python npm --prefix web run dev    # http://127.0.0.1:5173
```

## 在 EvoBuddy 中使用

把任一示例目录（含 `plugin.json` 与其构建产物）复制到 `~/.evobuddy/plugins/<id>/`，在侧边栏
「插件」页点击「重新扫描」，再点开「Hello台」即可看到工作台页面并触发后端命令。

开发期也可以直接挂载（需要 EvoBuddy **debug** 构建；`EVOBUDDY_PLUGIN_DIRS` 在 release 下不读取）：

```bash
EVOBUDDY_PLUGIN_DIRS=/path/to/EvoPlugin-Spec/examples/python \
  cargo run --manifest-path /path/to/EvoBuddy/Cargo.toml
```

> 注意：`backend.command` 必须 canonicalize 后位于插件根内，`web_dir` 也一样；脚本型后端在
> Unix 上需要 shebang 与可执行位，Windows 上需要用插件根内的 `.cmd` 包装脚本并修改
> `plugin.json` 的 `backend.command`。宿主不打包任何语言运行时。

## 规范

完整规范见 [spec/plugin-protocol.md](spec/plugin-protocol.md)，与 EvoBuddy 仓库
`docs/plugin-protocol.md` §1–§5 对齐（协议版本 `1`）。要点：

* **清单**：`schema_version: 1`、`id`、`nav`、`workbench`（静态前端目录）与 `backend`
  （插件根内的可执行文件）至少有一个。
* **破坏性披露**：v1 清单未知键自宿主版本 X 起拒载（X = D0 落地宿主版本，宿主实现波次回填 #76
  登记表）；root 可选 `engines.evobuddy` 声明宿主版本下界，详见
  [spec/plugin-protocol.md](spec/plugin-protocol.md) §1「未知键与版本下限」与「破坏性变更」。
* **进程协议**：一行一帧 UTF-8 JSON，单帧上限 8 MiB；`system.init`（15s）/ `rpc.invoke`（60s）/
  `system.shutdown`（2s 宽限）；超过 1 MiB 的载荷走 `$eb_file` 引用。
* **能力协商**：`system.init` result 里的 `supported_protocol` 与 `capabilities` 决定
  实际生效的能力（`rpc.invoke`、`event.emit`、`host.action`、`file.ref`）；协议版本不匹配时
  降级为基线能力而不是判死。
* **能力声明与执行档（阶段一 / 阶段二）**：清单可选 `capabilities`（如 `schedule.write`）与
  `execution`（`declarative` / `backend`）在阶段一是纯透明度展示，不改变后端进程的实际权限；
  阶段二由宿主保存的用户批准状态按 `{capabilities 集合, execution 档, 内容 hash}` 指纹授权，
  仅约束经宿主的受控接口（非 OS 沙箱）。受控接口帧 `host.invoke`（请求-响应）与
  `{service, method, capability, mutation, idempotent, Since}` 六元组登记表条目格式见
  [spec/plugin-protocol.md](spec/plugin-protocol.md) §6.7；内容完整性覆盖范围、复核时机、
  TOCTOU 与降级语义见 §6.6。mutation=true 首批候选方法（未开放授权）及宿主接线接口约定见
  [registry/host-invoke-methods.md](registry/host-invoke-methods.md) 与
  [registry/host-invoke-methods.json](registry/host-invoke-methods.json)（closed schema 与校验器
  同目录，`python3 -I registry/validate_registry.py`）。
* **页面协议**：前端由宿主以每插件派生的 capability URL 提供静态服务、注入
  `window.__EVOBUDDY_BRIDGE__`，并提供 `POST /rpc`、`GET /events`（SSE）与 `POST /action`。

## 验证状态（2026-12-16，macOS arm64）

* 一致性测试：5/5 后端通过（Node 22.22、javac 17、Python 3.9、rustc 1.100）。
* 真实 EvoBuddy 宿主（debug 构建，`EB_PLUGIN_MOUNT` 9 步挂载腿，`EB_ASSERT=1`）：
  `examples/python` 通过（`stack=workbench:hello-workbench`、`pane_shown=true`、
  `page=200/689B`、退出码 0）。
* 未逐一在宿主 GUI 中点验 Rust / JavaScript / TypeScript / Java 后端（协议层均已通过
  harness）；Windows `.cmd` 包装路径未在本机执行。

## 许可

[MIT](LICENSE)
