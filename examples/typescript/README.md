# TypeScript reference backend

TypeScript 实现（Node.js ≥ 18，ESM），与 JavaScript 示例同构，运行时零依赖。

## Build

```sh
npm ci
npm run build        # tsc -> dist/plugin.js，并 chmod +x（shebang 由 tsc 保留）
```

`plugin.json` 的 `backend.command` 指向构建产物 `dist/plugin.js`。

```sh
( printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"system.init","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"rpc.invoke","params":{"cmd":"job.start","args":{"name":"TTY"}}}'; \
  sleep 2 ) | ./dist/plugin.js --stdio
```

* 协议帧与业务逻辑见 `src/plugin.ts`；`dist/` 与 `node_modules/` 不入库。
* Windows：用插件根内的 `.cmd` 包装脚本启动 `node dist/plugin.js`，并修改 `backend.command`。
