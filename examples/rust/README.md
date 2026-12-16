# Rust reference backend

原始参考实现（仅依赖 `serde_json`），移植自 EvoBuddy 的 `evobuddy-ext-workbench-example`。

## Build

```sh
./build.sh
```

产出 `bin/evobuddy-ext-workbench-example`（`build.sh` = `cargo build --release` + 复制到 `bin/`；
`bin/` 与 `target/` 不入库，每次改 `src/main.rs` 后要重新运行）。

## 说明

* `--stdio` 参数仅作示意，`main()` 忽略 argv；stdin EOF 或 `system.shutdown` 后 join 进度线程，
  把已启动的 `job.progress` 帧刷完再退出 0。
* 命令：`job.start`、`blob.echo`、`blob.generate`、`action.jump`、`action.unknown`（语义见
  [../../spec/plugin-protocol.md](../../spec/plugin-protocol.md) §2）。
* Linux 页面嵌入需要宿主侧 `GDK_BACKEND=x11`（X11/XWayland）；纯 Wayland 与 Win10 的宿主侧
  限制见 EvoBuddy 文档，与本后端无关。
