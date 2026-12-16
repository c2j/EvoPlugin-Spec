# Python reference backend

Python 3.9+ 实现，仅用标准库，免构建。入口 `backend/plugin.py` 带
`#!/usr/bin/env python3`，`plugin.json` 的 `backend.command` 直接指向它。

## 运行

```sh
( printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"system.init","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"rpc.invoke","params":{"cmd":"job.start","args":{"name":"TTY"}}}'; \
  sleep 2 ) | ./backend/plugin.py --stdio
```

* 紧凑 JSON 用 `separators=(",", ":")` + `ensure_ascii=False`，与其它实现字节数一致。
* 进度任务在后台线程执行，写 stdout 由锁串行化；stdin EOF / `system.shutdown` 后 join 全部
  worker 再退出。
* Windows：shebang 不生效，需在插件根内加 `.cmd` 包装脚本并把 `backend.command` 指向它。
