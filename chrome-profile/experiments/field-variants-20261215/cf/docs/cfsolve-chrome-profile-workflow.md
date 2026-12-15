# Chrome-profile cfsolve 无浏览器路线

## 当前结果（2026-12-15）

- 使用**本机 Chrome 158.0.8127.108**作为唯一浏览器，在 solve 阶段不启动浏览器；调用官方最新 cfsolve（源码 commit `044267b64ebf52c35fd0e8d1779e701b4d8a45cc`）的 Chromium 引擎。
- 通过 capture-proxy 录制当前挑战会话，生成当前 reference build 的 Chrome answers：
  - profile `engine=chromium`，`transport.profile=chrome_149`，`transport.platform=linux`
  - answers `reference=f60d35ea941bf6cb`（125,669B）
  - 本机 Chrome 捕获的 UA 为 Windows Chrome/158.0.0.0，`navigator.webdriver=false`
- 无浏览器 cfsolve 结果：
  - `Cleared the challenge: https://nopecha.com/demo answered HTTP 200 OK with the page (143241 bytes)`
  - `cf_clearance` 已取得（长度 1396；不记录值）
  - `passed_by=auto`；没有人工点击，也没有命令行鼠标坐标点击
- 独立 follow-up：使用同 cookie、同 UA/headers，`curl_cffi` 的 `chrome150` 指纹直连 `https://nopecha.com/demo/cloudflare`，最终 **HTTP 200**、`https://nopecha.com/demo`、143,241B、标题 `NopeCHA - CAPTCHA Demo`。

## 产物位置

所有会话/answers 都在私有 runtime 目录，不要提交 cookie 或原始求解日志：

- 当前可用 profile：
  - `cf/runtime/cfsolve-chrome/current/chrome-149-linux.json`
  - `cf/runtime/cfsolve-chrome/current/answers/answers.json`
  - `cf/runtime/cfsolve-chrome/current/answers/challenge-page-answers.json`
- 本轮证据：
  - `cf/runtime/cfsolve-chrome/20261215-120803/summary.json`
  - `cf/runtime/cfsolve-chrome/20261215-120803/capture-out/`（traffic.json、bodies、sessions/session-0000）
  - `cf/runtime/cfsolve-chrome/20261215-120803/solve-sanitized.txt`
  - `cf/runtime/cfsolve-chrome/20261215-120803/solve-log.raw.utf16.txt`（私有，含 cf_clearance，不要外传）
  - `cf/runtime/cfsolve-chrome/20261215-120803/answers-f60d35ea941bf6cb.json`
  - `cf/runtime/cfsolve-chrome/20261215-120803/challenge-page.png`
  - `cf/runtime/cfsolve-chrome/followup-verify-20261215.json`

## 原理与边界

- cfsolve 的 Chrome profile 之前不能直接用，是因为旧 fork 的 profile：
  1. 缺少最新版要求的字段：`resource_timing.navigation.load_ms`、`resource_timing.request_lead_ms`、`second.durations.websocket_echo`、`transport.requests.headers.script_redirect`；
  2. `answers` 的 reference build 是旧 build `4909f9e650d082e7`，当前内嵌 build 是 `f60d35ea941bf6cb`。
- 当前 route 用旧 Chrome 149 profile 作为静态 base（transport/引擎/未测量字段），用本机 Chrome 录制当前测量字段和 answers；solve 时使用 `current/` 中的组合 profile。
- **不要直接用旧 base 的 answers 求解**；它会被 cfsolve 以 reference build 不匹配拒绝。

### base profile 的来源

- base 取自 `cfsolve-python` fork 的 `profiles/chrome-149-linux.json`，复制后补入上面 4 个新字段，存放在：
  `cf/runtime/cfsolve-chrome/chrome-149-linux.json`。
- 原始文件保留为 `cf/runtime/cfsolve-chrome/chrome-149-linux.source.json`。
- `fill_profile` 会保留它无法从抓包测量的字段，例如 engine、transport、页面布局、部分 navigator facts；这些静态字段仍来自旧 base。

## 复现/重录命令

以下路径基于本次实测；执行前确保 Docker 镜像 `cfsolve-latest` 和本机 Chrome 可用。

### 0. 准备临时目录

```powershell
New-Item -ItemType Directory -Force "$env:TEMP\cfsolve-chrome-base" | Out-Null
Copy-Item "cf\runtime\cfsolve-chrome\chrome-149-linux.json" "$env:TEMP\cfsolve-chrome-base\chrome-149-linux.json" -Force
Copy-Item "cf\runtime\cfsolve-chrome\answers" "$env:TEMP\cfsolve-chrome-base\answers" -Recurse -Force
```

如果只需要重录，不需要把旧 answers 用于求解；capture-proxy 只读取 base 的 transport。`current/` 是之后用来真正求解的组合 profile，里面有新 answers。

### 1. 构建 capture 工具

镜像当前只内置 challenge；capture-proxy/build_profile/fill_profile 需要额外构建一次：

```powershell
docker run --rm -v "${env:TEMP}\cfsolve-build-out:/out" cfsolve-latest bash -lc "cd /src && cargo build --release --bin capture-proxy --example build_profile --example fill_profile && cp target/release/capture-proxy target/release/examples/build_profile target/release/examples/fill_profile /out/"
```

### 2. 启动 capture-proxy

```powershell
docker rm -f cfcapture 2>$null
docker run -d --name cfcapture -p 127.0.0.1:8890:8888 `
  -v "${env:TEMP}:/work" -v "${env:TEMP}\cfsolve-build-out:/tools" -w /work `
  cfsolve-latest /tools/capture-proxy `
  --fingerprint /work/cfsolve-chrome-base/chrome-149-linux.json `
  --site https://nopecha.com/demo/cloudflare `
  --listen 0.0.0.0:8888 `
  --ca-dir /work/chrome-profile-capture-ca `
  --out /work/chrome-profile-capture-out
```

### 3. 本机 Chrome 连接 proxy 并打开目标

```powershell
Start-Process "C:\Program Files\Google\Chrome\Application\chrome.exe" -ArgumentList @(
  '--remote-debugging-port=9223','--remote-allow-origins=*',
  "--user-data-dir=$env:TEMP\chrome-capture-user",
  '--proxy-server=http://127.0.0.1:8890',
  '--ignore-certificate-errors','--no-first-run','--no-default-browser-check',
  '--window-size=1280,900','about:blank'
)
```

然后通过 CDP/Playwright 连接 9223 端口并打开页面；本次实测：

- 页面先显示 “请稍候…” / Cloudflare 挑战；
- 等待后自动完成，未点击 checkbox，最终落到 `https://nopecha.com/demo`；
- `navigator.webdriver=false`；
- capture-proxy 记录 `session-0000 (complete: true)`。

### 4. 关闭 proxy 并构建 profile/answers

先向 proxy 发 SIGINT，让它完成会话提取并写日志：

```powershell
docker kill --signal=INT cfcapture
```

然后：

```powershell
docker run --rm -v "${env:TEMP}:/work" cfsolve-latest bash -c `
  "/work/cfsolve-build-out/fill_profile /work/cfsolve-chrome-base/chrome-149-linux.json /work/chrome-profile-capture-out > /work/chrome-profile-filled.json 2> /work/chrome-profile-filled.notes.txt && /work/cfsolve-build-out/build_profile /work/chrome-profile-capture-out/sessions/session-0000/capture.json > /work/chrome-answers.json"
```

将 `chrome-profile-filled.json` 作为当前 profile，并把 `chrome-answers.json` 放到 profile 同目录的 `answers/answers.json`；把 profile 的 `answers` 和 `challenge_page_answers` 都指向它（当前实测可用）。旧 base 中的答案路径不要复用。

组装后至少检查：

```powershell
Copy-Item "cf\runtime\cfsolve-chrome\current" "$env:TEMP\cfsolve-chrome-current" -Recurse -Force
```

### 5. 无浏览器求值

```powershell
docker run --rm -v "${env:TEMP}:/work" cfsolve-latest /src/target/release/challenge `
  --page https://nopecha.com/demo/cloudflare /work/<新的空solve目录> --solve `
  --fingerprint /work/cfsolve-chrome-current/chrome-149-linux.json
```

### 6. follow-up 验证

读取本次 cfsolve 输出的 `cf_clearance`（只在私有脚本内使用），用 profile 的 UA/client hints，通过 `curl_cffi` 的 `chrome150` 发出普通 GET；本次结果：200、`https://nopecha.com/demo`、143,241B、`NopeCHA - CAPTCHA Demo`。

## 已知限制与后续

- **TLS 版本不完全等于本机 Chrome**：wreq-util 0.2.0 最高提供 Chrome 149 emulation，而本机 Chrome 是 158；当前网络层使用 `chrome_149`/Linux，JS/facts/answers 来自本机 Chrome 158 捕获。此次目标接受该组合，但若需要严格的 Chrome 158 网络指纹，需要另做自定义 transport 或使用 Chrome 149 浏览器抓取。
- **静态 base 尚未完全本地化**：capture/fill 只更新可测量部分；engine/transport、页面布局、部分 navigator facts 等仍来自旧 Chrome 149 base。
- **CSSOM 测量步骤未做**：本轮 `build_profile` 未传 CSSOM 文件；当前 build 求解通过，但未来 build 若需要样式摘要，需补 `scripts/capture_cssom.mjs` / `serve_cssom.py` 的测量流程。
- **运行依赖**：profile/answers 可以本地重录，但 cfsolve 二进制仍是官方版本。若 CF 改了 solver/VM 本身而不是 reference build 的 answers，仍需要本地 fork cfsolve 代码修复，不能只靠重录 profile。
- **捕获目标自动通过**：本次本机 Chrome 未点击也自动通过。若未来目标形态需要点击，需按项目既有点击优先级和用户规则处理；不要引入鼠标像素坐标兜底。

## 与上一轮 AST/Reqable 工具的关系

- 本轮新增的 Chrome 抓包包含当前 build 的 raw `orchestrate.js`、`api.js` 和 challenge HTML，可继续用于 AST/Reqable 分析。
- 之前的 Chrome/base profile 与 reference build 不匹配问题已由本地 capture + `build_profile` 解决；这正是后续 CF build 更新时需要重复的步骤。

## 字段级变体实验（2026-12-15）

- 当前可随机字段指南与累积矩阵：`cf/docs/cf-chrome-profile-randomizable-fields-20261215.md`、`cf/docs/cf-chrome-profile-randomizable-fields-20261215-matrix.json`。
- 运行时随机组合脚本与字段/可能性/成功率说明：`cf/diag/profile_randomizer.py`、`cf/docs/cf-chrome-profile-randomizer-20261215.md`。
- 首轮实验记录：`cf/docs/cf-chrome-profile-field-variants-20261215.md`、`cf/docs/cf-chrome-profile-field-variants-20261215-matrix.json`。
- 生成/映射库：`cf/diag/profile_field_variants.py`；串行控制组 runner：`cf/diag/profile_variant_experiment.py`；测试：`tests/test_profile_field_variants.py`、`tests/test_profile_variant_experiment.py`。
- 累积 20 个组/复测条目、490 trials：完全同步可用字段包括 worker `hardwareConcurrency`（8/12/16）、worker `deviceMemory`（4/8；16 单因素网络超时但组合通过）、HTTP high-entropy `platformVersion`（10.0.0/15.0.0）、`architecture`/`bitness`、Chrome build 版本（158.0.8127.109/.100）、connection 3g/2g 及 brand/GREASE 备选排列。viewport、DPR、touch、worker platform、platform partial、transport 与 mega 组合均通过但标为 diagnostic；Chrome 主版本、locale、worker languages 和完整 Linux UA 平台束仍失败。
- 稳定性专项（seed=6，5 个随机组合 + 全实验字段组合，确认 4 站点×3）：5/6 个 profile 完整 12/12 通过；`stability_random_01` 出现一次 orchestrator POST 网络超时，定向复测 12/12 通过；未出现答案级拒绝。仍应区分基础设施超时与字段失败。
- 上述实验不改 cfsolve 源码、不改代理逻辑、不改 canonical profile/answers；每次试验都在临时副本上运行。
