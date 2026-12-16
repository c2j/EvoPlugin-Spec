# Java reference backend

Java 17+ 实现，零外部依赖（`Json.java` 为自带的最小解析/序列化器，对象保持插入顺序）。

## Build

```sh
mvn -q package       # -> target/evoplugin-java.jar
```

`plugin.json` 的 `backend.command` 是 `bin/plugin.sh`（`exec java -jar target/evoplugin-java.jar`）。
Windows 上改用同目录的 `bin/plugin.cmd`。

```sh
( printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"system.init","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"rpc.invoke","params":{"cmd":"job.start","args":{"name":"TTY"}}}'; \
  sleep 2 ) | ./bin/plugin.sh --stdio
```

* `src/main/java/dev/evoplugin/Plugin.java`：协议循环、file-ref、命令分发；
  `Json.java`：紧凑 JSON 解析/输出（UTF-8 字节数与 Rust / Node / Python 输出一致）。
* 进度任务在非守护线程里执行，主线程在 EOF / `system.shutdown` 后 `join` 全部 worker 再退出。
