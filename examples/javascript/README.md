# JavaScript reference backend

纯 JavaScript（Node.js ≥ 18，ESM，零依赖，免构建）。入口 `backend/plugin.mjs` 带
`#!/usr/bin/env node`，`plugin.json` 的 `backend.command` 直接指向它。

## 运行

```sh
( printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"system.init","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"rpc.invoke","params":{"cmd":"job.start","args":{"name":"TTY"}}}'; \
  sleep 2 ) | ./backend/plugin.mjs --stdio
```

* 只写 stdout 的 NDJSON 帧（`process.stdout.write`）；不要用会往 stdout 打日志的库。
* 进度任务用 Promise 后台执行，stdin EOF / `system.shutdown` 后 `await` 全部 worker 再退出。
* Windows：shebang 不生效，需在插件根内加 `.cmd` 包装脚本并把 `backend.command` 指向它。
