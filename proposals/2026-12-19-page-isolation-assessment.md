# 插件页面隔离方案评估记录：每插件派生端口（候选方案之一）

* 状态：**评估记录，非立项承诺**。本文件只做候选方案评估，不是隔离问题的"正解"，也不构成实施承诺。
* 任务来源：c2j/EvoPlugin-Spec#4（[P3]，只产出评估记录）
* 日期：2026-12-19
* 基线：`origin/main` = `032d374`（派发规格撰写时为 `80af263`，本次 `git fetch` 后已前进到 `032d374`，分支基于后者创建）
* 分支：`w0-3-isolation-assessment`（本地提交，未推送远端）
* 缺口 G6：协议 §4 已承认"所有插件共享一个 origin 与同一份连接/流预算（未做每插件独立端口）"
* 边界：纯评估——未写实现代码，未改动 `spec/` 与 `conformance/`

---

## 0. 评估对象与定位

评估对象是**"每插件派生一个端口"**这一候选方案（记作 *候选 P*）：把当前
`http://127.0.0.1:{port}/t/{token}/plugins/{id}/{entry_html}`（§3）里的 `{port}` 从"宿主一个"
改成"每插件一个"，让每个插件页面落在不同的 origin 上。

定位说明：候选 P 只是若干隔离路线中的一条。它与"按插件 id 记账预算"、"收紧 Origin/Sec-Fetch-Site"、
"每插件独立 WebView session"、"自定义 scheme + 非网络页面协议"等路线**不是互斥**的，其中后两条的
公开参照见 §6。本记录逐维给出结论，最后给出暂缓建议与触发条件（§8）。

本记录所有关于宿主行为的陈述均以本仓库的规范正文为准；宿主（EvoBuddy）实现未核验，见 §9 披露。

---

## 1. token / capability URL 语义是否随端口改变

### 现状

* URL 形状：`http://127.0.0.1:{port}/t/{token}/plugins/{id}/{entry_html}`（§3）。
* token 是**每插件一个**的 32 位十六进制（16 字节）：服务启动时随机取 16 字节 `server_secret`，
  某插件 token = `SHA-256(server_secret ‖ plugin_id)` 的前 16 字节（`derive_token`），按常量时间比较（§3）。
* token 在**路径前缀**里，所以 Vite 多文件产物的 `./assets/*` 子资源天然带鉴权（前端构建要求
  `base: "./"`，见 `web/vite.config.ts`）。
* 身份编码在 token 里，校验必须先解析路径中的 `{id}` 再比对 token：拿 A 的 token 把路径改成
  `/plugins/B/…` 与改成一个乱码 token 得到同一个 404，因此**既越不过去，也枚举不出装了哪些插件**（§3）。
* 桥接脚本注入用的是该 `{id}` 自己的 token（§3.3）；页面内一律相对路径 `./rpc`、`./events`、`./action`（§3.3）。
* 本次检索确认：五语言示例的 backend、`plugin.json` 与 `web/src`、`web/eb-bridge.js` 中**没有硬编码的
  `127.0.0.1` / `localhost` / `http://`**，页面与后端对端口无感知。

### 风险

* **把端口当能力（去掉 token）是大幅退化**：端口空间 16 bit（65535），token 是 128 bit；本机任意进程
  都能 connect 扫描回环端口，"不可探测 / 不可枚举"这一性质会直接消失。
* 若实现把 port 折进 `derive_token`，token 语义与 §3 正文、`__eb_bridge.js` 注入逻辑就分叉了；
  按 AGENTS.md 规则 1，规范正文、Schema、五语言示例、一致性测试必须同步，否则算未完成的变更。
  （注：`server_secret` 本来就是每次服务启动随机，所以"端口变化导致 token 变化"不会新增链接失效问题，
  风险点只在**分叉**本身。）

### 成本

* **保留 token 不变**：页面、桥接、示例零改动（相对路径 + `base: "./"` 与端口无关）。
* **改 token 推导**：需同步 §3 正文、桥接注入与全部示例，改动面大而收益为零。

### 结论

**token 语义不应随端口改变。** 端口只能是附加的弱因子，token 必须保留在路径里，且"token 是唯一能力凭证"
这条不变。若将来走候选 P，规范需要显式写死"端口不参与能力判定"，避免实现漂移。

---

## 2. 端口可预测性与扫描面

### 现状

* 单端口；Host 头白名单仅 `127.0.0.1:{port}` 与 `[::1]:{port}`（§4），否则 `400 bad host`（§3.1）。
* 能力靠 token（128 bit），不靠端口。

### 风险

* **确定性派生端口**（如 `base + f(id)`）等于没有秘密：插件 id 是清单里的公开字段，字符集
  `[A-Za-z0-9][A-Za-z0-9_-]*`、长度 1–64（§1、Schema），可枚举；知道 id 就能算出端口。
* **随机临时端口**（`bind(0)`）也挡不住本机对手：回环全端口扫描是毫秒级的，connect 成功即知"有监听"。
  浏览器里的恶意页面同样可能用时序/连接结果探测本机端口面——宿主对 `Sec-Fetch-Site: cross-site`
  直接 403（§3.1、§4），拿不到内容，但"是否监听"这一比特仍可能泄漏。
* 监听面从 1 个变成 N 个：每个监听器都要独立的 accept 循环、连接池、读超时与 503 语义（§3.2）。
* **多实例冲突**：同一台机器同时跑 debug 与 release 宿主时，确定性派生端口会互撞；随机端口则要求宿主
  在启动期就确定端口（当前 URL 由宿主拼装，可行）。
* **生命周期联动**：§2.7 的禁用/启用/重新扫描/卸载要求"禁用后页面 404、`rpc.invoke` 回 `-32000`"。
  端口化后要额外决定：插件被禁用或卸载时端口是否关闭？重新扫描（§2.7）后端口是否保持？
  若每次重扫换端口，页面 URL 变化会强制重载。

### 成本

端口分配与冲突回退、生命周期与禁用/卸载/重扫联动、Host/Origin 白名单参数化（见 §4），
以及为这些新增行为补的回归测试（Web 层目前没有自动化覆盖，见 §4 成本）。

### 结论

**端口不是秘密，也不应被当作秘密。** 它的价值不在"防扫描"，而在"给浏览器一个不同的 origin"（§3、§4）。
确定性派生端口是纯成本、零收益；随机端口也只对"浏览器跨源"有意义，对本机对手无实质增益。

---

## 3. 跨插件请求是否需要授权

### 现状

* 跨插件**读**已被 token 拦死：A 的 token 打 B 的静态文件 / 桥接 / 深链 / `rpc` / `action` / `events`
  全部 404，反向亦然（§4）。
* 跨插件的**合法**交互全部经宿主中转，不走页面直连：`eb-action://workbench/<id>` → 页面 `POST /action`
  或后端 `host.action` 帧 → 同一个 `PENDING_NAV` 队列 → 宿主校验目标 id 已注册 → 切路由 → 向**目标插件**
  的 SSE 流发 `host.context_open`（§2.6、§3.4）。页面用 `bridge.onContextOpen` 接收。
* 但所有插件页面**同源**（同一个 `127.0.0.1:{port}`）：浏览器同源策略在插件之间不提供任何隔离，
  Web 存储（localStorage / sessionStorage / IndexedDB / cookie）按 origin 共享。`Cache-Control: no-store`
  （§3.1）只影响 HTTP 缓存，挡不住 Web 存储共享。
* §4 已声明：token 不区分插件后端；持有该插件 token 的页面可读 `web_dir` **整棵子树**（含 dotfile）。

### 风险

* 当前的真实缺口不是"token 拦不住"，而是**同源共享**：任一插件页面一旦获知另一插件的 URL（含 token）——
  例如经由共享 Web 存储、referrer、历史、错误上报——同源策略允许它直接 `fetch` 并**读出响应**。
  token 因此从"能力凭证"退化为"一次性泄漏即全量读"。
* 反向的授权面也需收紧：候选 P 引入跨源后，若宿主对插件响应加任何 `Access-Control-Allow-*`，
  浏览器隔离会被自己抵销。

### 成本

* 候选 P 带来的是"浏览器替我们做隔离"：跨插件 `fetch` 变成跨源，宿主不回 CORS 头 → 响应不可读；
  Web 存储也按 origin 分开。
* 需要新增的纪律只有一条：宿主不得对插件响应加任何 CORS 头（写进 §4）。
* 合法跨插件跳转**不需要**跨源直连：现有 `eb-action:` + `host.context_open` 的宿主中转路径原样可用，
  授权语义不变。

### 结论

**跨插件授权语义不变**（token 仍是唯一能力凭证，合法跨插件交互继续宿主中转）；候选 P 改变的是
"浏览器是否替我们强制隔离"。这是候选 P **唯一实质性的安全收益**，且必须靠"不加 CORS 头"兜底。

---

## 4. CORS / Origin 白名单如何随端口参数化

### 现状

* Host 头白名单：仅 `127.0.0.1:{port}` 与 `[::1]:{port}` → 否则 `400 bad host`（§3.1、§4）。
* Origin 白名单"同源" → `403 bad origin`（§3.1、§4）。
* `Sec-Fetch-Site: cross-site` 拒绝 → `403 cross-site`（§3.1、§4）。
* 响应头只有 `Cache-Control: no-store` 与 `X-Content-Type-Options: nosniff`（§3.1）。
  本次对规范正文全文检索确认：**没有任何 CSP / Referrer-Policy / X-Frame-Options / Permissions-Policy
  条款，也没有 CORS 相关条款**。

### 风险（本次评估最重要的发现）

* **端口不同 = 跨源但同站**。站点（site）比较忽略端口，所以插件 A 的页面向插件 B 的端口发起的浏览器请求，
  `Sec-Fetch-Site` 是 `same-site` 而**不是** `cross-site`；而现有规则只拒 `cross-site`，
  这条请求**不会被现有规则拦下**。真正拦住它的是 Origin 精确匹配（`403 bad origin`）与"宿主不回 CORS 头
  → 响应不可读"。
* 因此端口化时，Origin 白名单必须从"同源"改为**逐端口精确匹配** `{scheme}://127.0.0.1:{p_i}` 与
  `{scheme}://[::1]:{p_i}`；一旦写成 `127.0.0.1:*` 之类的通配，整个方案自毁。
* 同时应把 `Sec-Fetch-Site` 判定从"只拒 `cross-site`"收紧为"只接受 `same-origin` / `none`"：
  `POST /rpc` 与 `POST /action` 是有副作用的写操作，`same-site` 请求即使读不到响应也不该走到业务逻辑。
* 规范化细节：IPv6 origin 带方括号（`[::1]`）、`localhost` 当前不在白名单（§4 只列 127.0.0.1 与 `[::1]`），
  端口化后每个端口都要同时覆盖 IPv4/IPv6 两种 Host/Origin 写法。
* 桥接注入 `<script src="/t/{token}/plugins/{id}/__eb_bridge.js">` 与页面内相对路径 `./rpc` / `./events` /
  `./action` 都相对文档 URL（§3.3），**端口变化不需要改页面代码**——这是当前设计的好性质，应保留。

### 成本

* 每个监听器一张独立的 Host/Origin 校验表，外加 IPv4/IPv6 双写。
* 验证成本高：`conformance/run.py` 只扮演宿主侧 **stdio** 协议（全文检索确认无 HTTP / socket / 端口代码），
  `.github/workflows/ci.yml` 也只跑一致性测试 + Schema 校验——**Web 层在本仓库没有任何自动化回归**。
  所以这一维的对抗验证（跨插件 Origin、`same-site` 写请求、IPv6 Host 形式、端口错配）只能落在宿主侧，
  按 AGENTS.md 规则 10 还应把这些探针收进仓库。

### 结论

**候选 P 的安全价值完全取决于 Host/Origin 参数化是否精确。** 端口化会让现有 `Sec-Fetch-Site` 规则出现
"同站不被拒"的语义空洞，必须与 Origin 精确匹配同时收紧；这条收紧即使**不**端口化也值得单独做。

---

## 5. 连接 / 流预算是否每端口重置

### 现状

§3.2 的预算：请求头 16 KiB、请求体 8 MiB、读超时 5s、**短连接 32**、**SSE 总流 32**、**每插件 SSE 2**；
SSE 进入流池时主动归还短连接名额，每个连接的名额由一个 `Slot` 独占、恰好归还一次；
流池 64 帧队列上限、`try_send` 淘汰、5s 写超时；超限 `503 too many connections`（带 `Retry-After: 1`）。

### 风险

* G6 的核心：按 §3.2 措辞，短连接 32 与 SSE 总流 32 是宿主级（只有 SSE 明确写了"每插件 2"），
  因此**单个插件就能吃满 32 个短连接名额**，让其它插件拿到 503；SSE 侧已有"每插件 2"的部分保护，
  但总流 32 仍是宿主级上限，插件数增多时"每插件 2 × N"会逼近它。
  （**注**：这是从规范措辞推断，宿主实现未核验，见 §9。）
* 若端口化后预算"自然"变成每监听器一份：DoS 隔离到手，但总量变成 N×32，fd / 内存随插件数线性增长，
  **必须再加一道宿主级总闸**，否则"插件数 × 预算"能打穿 fd 上限。
* `Slot`"恰好归还一次"与"SSE 进流池时归还短连接名额"这类不变量要在每个监听器上重新审计：
  一次泄漏就是永久少一个名额，属于慢性自伤。
* "每插件 SSE 2"与"每监听器流池"会重复约束，需要重新定义谁是权威。

### 成本

* 走端口：两层记账（每插件 + 宿主总量）+ 全部不变量复审 + 对抗探针（打满预算的恶意插件）。
* **不走端口**：把预算按 `plugin id` 记账（每插件短连接/流配额 + 宿主总闸）即可拿到同样的 DoS 隔离，
  改动面小得多，也不引入端口生命周期问题。

### 结论

**预算隔离与 origin 隔离是可分离的两件事。** 这一维的收益**不需要端口**：按插件 id 记账即可。
端口只对 §3/§4 的 origin 隔离是必需的。把维 5 当作端口化的理由是不成立的。

---

## 6. orca 隔离帧（自定义协议 scheme + guest isolation）对照

### 资料范围（先行披露）

* 本机**没有 orca 源码检出**：只有 `/Applications/Orca.app` 与 CLI `orca` 1.4.314。
  未读 `app.asar`，未反编译，未对二进制做任何取证。
* 使用两类可引用材料：
  1. 随本机 CLI 发布的版本匹配文档：`orca skills get orca-plugin-authoring`（含 `references/manifest.md`、
     `host-api.md`、`workflow.md`、`cli.md`）、`orca skills get orca-cli`（`references/browser.md`）、`orca --help`；
  2. 公开仓库 `github.com/stablyai/orca`（MIT），固定在 `main` @
     `a052e48b45cf8acf765ad405d17cacc93ac8cd2e`（2026-12-18），只读了 §9 列出的文件。
* 派发规格中"自定义协议 scheme + guest isolation"这个前提，在公开源码中**可核实**（见下），不是推测。

### 可核实的 orca 事实（逐条带出处）

1. **每插件一个 partition**：`persist:orca-plugin-<key>`，`<key>` = `sha256(<publisher>.<id>)` 的前 16 个
   十六进制字符；"One session, one renderer process and one storage area per plugin"
   （`docs/reference/plugin-isolated-frames.md`；`src/shared/plugins/frames/plugin-frame-guest.ts:29-39`）。
2. **自定义 scheme 作 origin**：`orca-plugin-frame://<key>/<path>`，注册为 privileged
   （`standard` / `secure` / `supportFetchAPI` / `stream`），在**该 partition 的 session** 上 handle；
   路径在插件根内解析，containment 与内容完整性校验同 `readPanelEntry`，其余一律 404；
   `orca-plugin-frame://<key>/__orca/*` 保留给 Orca 自带文件
   （docs 同上；`src/main/plugins/panels/plugin-frame-protocol.ts:118-126`；
   `src/main/startup/chromium-policy/privileged-custom-schemes.ts:25-32`）。
3. **协议 handler 绑定 session**：`if (!target || target.frameKey !== sessionFrameKey) return null`
   → 一个 session 只服务自己的插件；且只接受 `GET`/`HEAD`，其它 405
   （`plugin-frame-protocol.ts:133-141`、`:250-253`）。
4. **网络在 session 层被拒，不靠 CSP**：`webRequest.onBeforeRequest` 取消一切非
   `orca-plugin-frame://<key>/`（及 `data:` / `blob:` / `devtools:`）的 URL；`setProxy` 指向一个
   "全部丢包"的 loopback 代理并加 `<-loopback>`（否则 Chromium 默认绕过回环，TURN-over-TCP 可直连本机监听）；
   DNS 预取用 renderer 的 `--blink-settings=dnsPrefetchingEnabled=false` 关掉
   （docs 同上；`guest-isolation/plugin-frame-session-policies.ts:10-37`；
   `guest-isolation/plugin-frame-guest-sessions.ts:104-132`）。
5. **权限 / 下载 / 导航全拒**：permission request/check handler 一律 false、device handler false、
   HID/serial/USB chooser 取消、`will-download` 取消、spellcheck 关闭（`plugin-frame-session-policies.ts:18-36`）。
6. **准入在 `will-attach-webview`**：partition 必须是 `orca-plugin-` 且 src origin 与 key 匹配、插件已安装/启用/已授权、
   session 已由主进程配置好（代理先钉住再返回 guest URL）；强制 preload / `sandbox` / `contextIsolation` /
   `nodeIntegration: false` / `webSecurity` / 无弹窗 / 禁用对话框；**setup 失败 fail closed，不回退 iframe**
   （docs；`plugin-frame-guest-sessions.ts:174-226`）。
7. **预算按 guest session 计**：每 session 32 个 in-flight、1024 排队、最长等 10 s、32 条 stream，超限 503
   （`frame-serving/plugin-frame-admission.ts:4-10`）；guest→host 的字节/速率预算放在 preload 的
   isolated world（页面脚本改不了）：shared lane 64 KiB + 1 KiB、`saveAs` / `applyEdit` 64 MiB + 4096、
   render lane 640 KiB 且带 maxNodes/maxDepth，速率 600 条 / 160 MiB / 10 s
   （`src/preload/plugins/frames/plugin-frame-guest-send-budget.ts:7-27`）。
8. **完整性**：导航重算整棵树哈希（每棵树最多每 2 s 一次），其它请求复用 10 s 内的检查；读完文件后再逐文件
   比对摘要（"these must be the bytes it covered"），关闭校验与读取之间的替换窗口
   （`plugin-frame-protocol.ts:180-213`）。
9. **吊销可达副作用**：每次 `shell.openExternal` / `files.saveAs` 在真正执行前重新检查插件仍安装 / 启用 /
   已授权 / 未被 kill-list（docs "Revocation reaches the side effect"）。
10. **开关可回滚**：单常量 `PLUGIN_ISOLATED_FRAMES_DEFAULT` + 环境变量 `ORCA_PLUGIN_ISOLATED_FRAMES=0/1`
    + `experimentalPluginIsolatedFrames` 设置；浏览器客户端没有 `<webview>`，保持 srcdoc iframe
    （`guest-isolation/plugin-frame-isolation.ts:8-24`；docs "Compatibility"）。
11. **路径别名处理**：darwin/win32 大小写不敏感、macOS NFC 归一；解码后再查分隔符（`%2F` / `%5C` 不得把分隔符
    塞进一个 segment）；拒绝以点或空格结尾的 segment（Windows 会剥离）
    （`plugin-frame-guest.ts:79-118`；`plugin-frame-protocol.ts:76-87`）。
12. **它为什么要做隔离**：srcdoc iframe 共享主窗口 session，CSP 是唯一网络屏障，DNS 预取与 WebRTC 仍能出网
    （docs "Why"）。

### 对照结论

* orca 的隔离**不是**"每插件一个端口"，而是"**每插件一个 session / 进程 / 存储 + 一个非网络的自定义 scheme
  origin + 在 session 层把网络整体掐掉**"。插件页面根本没有可攻击的 HTTP origin。
* EvoBuddy 若照抄"自定义 scheme"，要面对的是：§3 的 `POST /rpc`、`POST /action`、`GET /events`(SSE) 全部是
  HTTP 语义；而 `EventSource` 只支持 http(s) scheme（浏览器平台约束），SSE 这条腿要么换成 IPC 事件桥，
  要么保留 HTTP。也就是说 scheme 化**不是**"换个 URL 前缀"，而是重写页面协议。
* orca 做法里便宜且与端口无关、可借鉴的三件事：(i) 每插件独立存储（EvoBuddy 侧同样只能靠"不同 origin"拿到）；
  (ii) 预算按插件 session 记账（对应 §5）；(iii) 开关 + fail-closed + 吊销可达副作用。
* 诚实边界：orca 的隔离强度依赖 Electron `<webview>` / partition / 自定义 scheme 能力；EvoBuddy 宿主是
  GTK + WebView（§3.4 提到 GTK 主线程），能否提供等价的"每插件独立 session / 进程"能力**本次未核验**，
  不能假定可获得。

---

## 7. 汇总

| 维度 | 候选 P（每插件派生端口）买到了什么 | 不靠端口的更便宜替代 |
| :-- | :-- | :-- |
| 1 token/capability URL | 无收益；去掉 token 反而大幅退化 | 保留现状即可 |
| 2 端口可预测性 | 无安全收益（本机可扫、id 公开） | 不适用（端口本来就不是秘密） |
| 3 跨插件授权 | **有实质收益**：浏览器强制跨源隔离 + Web 存储分离 | 无（这是端口化的核心理由） |
| 4 CORS/Origin | 收益完全取决于精确匹配；会暴露"同站不被拒"的空洞 | 单独收紧 Origin + `Sec-Fetch-Site` 即可补洞 |
| 5 连接/流预算 | 可附带收益，但总量变成 N×32，需宿主总闸 | **按 plugin id 记账 + 宿主总闸**（改动小得多） |
| 6 orca 对照 | orca 走的是 session/scheme/断网路线，不是端口 | 借鉴 (i)(ii)(iii) 三件事 |

---

## 8. 建议

### 结论：**暂缓立项**（候选 P 不作为当前实施项），并按下列触发条件重新评估

理由：候选 P 的唯一实质收益是 §3 的"浏览器强制跨源隔离"，而它同时要求 §4 的精确 Origin/Host 参数化、
§1 的 token 不变、§5 的两层预算与宿主总闸、端口生命周期与禁用/卸载/重扫联动；而 G6 的另一半（共享预算
DoS）用"按 plugin id 记账"就能解决，不需要端口。§2 还表明端口对"本机对手"没有实质增益。在插件生态仍以
自建示例为主的当前形态下，收益/成本比不足以立项。

### 触发条件（任一满足即重新评估立项）

1. **生态规模**：出现非第一方来源的插件，且同时启用的第三方插件 **≥ 3 个**（用"第三方来源数量"而非"插件总数"
   作为阈值，更贴近风险来源）。
2. **分发渠道**：出现插件商店 / 一键安装等分发渠道，即插件不再由用户自行编译。
3. **共享预算事故**：出现实际事故——某插件吃满 32 个短连接名额，或"每插件 2 条 SSE × N 个插件"逼近
   SSE 总流 32，导致其它插件拿到 `503 too many connections`。
4. **同源共享冲突**：出现插件间 Web 存储互相覆盖，或任一插件需要在 `web_dir` 内承载敏感数据
   （§4 目前明确劝阻）。
5. **宿主能力**：宿主侧确认能提供"每插件独立 WebView session / 进程"能力（对应 §6 的 orca 路线）——
   若能，**优先评估 orca 式方案**而不是端口。

### 建议先做的前置小步（与端口无关，覆盖本评估的大部分收益）

a. **预算按 plugin id 记账** + 宿主级总闸（§5），并复审 `Slot`"恰好归还一次"不变量；
b. **收紧 Origin 与 `Sec-Fetch-Site`**：Origin 精确匹配、`Sec-Fetch-Site` 只接受 `same-origin` / `none`
   （§4）——即使不端口化也应做；
c. 在 §4 明确写死"**宿主不得对插件响应加任何 CORS 头**"；
d. **评估给插件页面加 CSP**：规范正文目前没有任何 CSP 条款，插件页面可自由出网；注意 §6 的 orca 参照是
   "只靠 CSP 不够、要在 session 层掐网络"，本仓库连 CSP 都还没有；
e. 按 AGENTS.md 规则 10 把对抗探针收进仓库：跨插件 Origin、`same-site` 写请求、IPv6 Host 形式、
   端口错配、打满预算的恶意插件。

### 若将来立项，候选 P 的设计红线（由本评估导出）

1. token 必须保留在路径里，端口不参与能力判定；
2. 不承诺端口"防扫描"；随机分配而非确定性派生（避免多实例冲突与"id 已知即端口已知"）；
3. Host / Origin 逐端口精确匹配，禁止任何通配；`Sec-Fetch-Site` 只接受 `same-origin` / `none`；
4. 预算两层：每插件配额 + 宿主总闸；
5. 失败 fail closed（不静默回退到共享端口）；提供单常量 / 环境变量回滚开关（对应 orca 的
   `PLUGIN_ISOLATED_FRAMES_DEFAULT`）；
6. 禁用 / 卸载 / 重新扫描时的端口生命周期必须显式定义（§2.7 要求禁用后页面 404）。

### 明确不承诺

本记录是**候选方案评估**，不是隔离问题的正解，也不构成实施承诺；未写实现代码，未改动 `spec/` 与
`conformance/`。

---

## 9. 资料来源与不可及项

### 本仓库（基线 `032d374`）

* `spec/plugin-protocol.md`：§1（清单与发现）、§2.5（file-ref）、§2.6（能力协商与 `host.action` 类型集）、
  §2.7（启用/禁用/热重扫/卸载）、§3（capability URL）、§3.1（路由与状态码）、§3.2（预算）、§3.3（桥接层）、
  §3.4（`eb-action:` 与 `host.context_open`）、§4（安全模型，含 G6 原文）
* `spec/plugin.schema.json`（`id` 字符集与长度）
* `README.md`（目录结构、验证状态）
* `web/eb-bridge.js`、`web/vite.config.ts`（相对路径与 `base: "./"`）
* `conformance/run.py`（只覆盖 stdio 协议）、`.github/workflows/ci.yml`（只跑 conformance + Schema 校验）
* `AGENTS.md`（规范变更纪律与安全语义红线，本记录的验证要求据此提出）

### orca（公开资料，固定 commit）

仓库 `github.com/stablyai/orca`（MIT），`main` @ `a052e48b45cf8acf765ad405d17cacc93ac8cd2e`（2026-12-18）：

* `docs/reference/plugin-isolated-frames.md`
* `src/shared/plugins/frames/plugin-frame-guest.ts`
* `src/main/plugins/panels/plugin-frame-protocol.ts`
* `src/main/plugins/panels/guest-isolation/plugin-frame-isolation.ts`
* `src/main/plugins/panels/guest-isolation/plugin-frame-guest-sessions.ts`
* `src/main/plugins/panels/guest-isolation/plugin-frame-session-policies.ts`
* `src/main/plugins/panels/frame-serving/plugin-frame-admission.ts`
* `src/preload/plugins/frames/plugin-frame-guest-send-budget.ts`
* `src/main/startup/chromium-policy/privileged-custom-schemes.ts`

随本机 CLI 发布的版本匹配文档（Orca CLI 1.4.314）：

* `orca skills get orca-plugin-authoring`（SKILL.md 及 `references/manifest.md`、`host-api.md`、
  `workflow.md`、`cli.md`）
* `orca skills get orca-cli`（含 `references/browser.md`）
* `orca --help`

### 不可及 / 未核验（如实披露）

* **orca 源码本机不可及**：本机只有 `/Applications/Orca.app` 与 CLI；未读 `app.asar`，未反编译二进制。
  本记录中所有 orca 实现细节均来自上列公开仓库文件与随附文档，未做任何推测性补全。
* **orca 公开仓库只读了 §9 列出的文件**，未通读 `src/`；因此"每 guest session 是否另有宿主级总闸"
  未核验（我读到的 `createPluginFrameAdmission()` 是在每个 session 的 request handler 内实例化的，
  即按 session 计）。
* `src/main/plugins/panels/guest-isolation/plugin-frame-scheme.ts`（scheme 特权位定义本身）**未读**：
  §6 第 2 条里的 `standard` / `secure` / `supportFetchAPI` / `stream` 特权位清单取自
  `docs/reference/plugin-isolated-frames.md`，不是从源码逐字核对。
* **随附文档与固定 commit 可能有版本差**：CLI 文档对应 1.4.314，源码取自 2026-12-18 的 `main`，
  两者未逐条交叉验证；引用实现细节时以源码文件为准。
* **EvoBuddy 宿主实现未核验**：本仓库只有规范、Schema、参考实现与一致性测试；按派发要求未进入其它工作区。
  因此 §3.2 的"短连接 32 / SSE 总流 32 是否确为宿主级"是**从规范措辞推断**，未经宿主代码确认。
* **未做任何实测**：本记录是规范文本 + 公开源码的静态分析，没有可运行的宿主环境做验证。
* **未核验**"EvoBuddy 宿主（GTK + WebView）能否提供每插件独立 session / 进程"，故 §6 的 orca 路线
  只能作为待评估方向。

---

## 10. Owner 裁决记录（2026-12-19）

owner 表示「同意推荐」，细项裁决委托 Coordinator 执行：

1. **采纳「暂缓立项」**；§8 五条触发条件认可为重新评估条件。
2. 前置小步（与端口无关，先行）转为 backlog issue：
   - (a) 预算按 plugin id 记账 + 宿主级总闸 → c2j/EvoPlugin-Spec#5；
   - (b)(c)(d)(e) Origin 精确匹配 / Sec-Fetch-Site 收紧 / 禁 CORS 头条款 / CSP 评估 / 对抗探针入库 → c2j/EvoPlugin-Spec#6。
3. §8「若将来立项」的六条设计红线随本记录保留，立项时直接引用，不另行重复评审。
4. D0 落地波次单列 c2j/EvoPlugin-Spec#7（与本评估无关，此处仅备查）。
