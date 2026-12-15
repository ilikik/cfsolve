# cfsolve Chrome profile 可随机指纹字段（累积实验，2026-12-15）

本报告汇总首轮与后续扩展实验，给出当前可用于临时 profile 的随机字段、取值、同步方式和组合证据。首轮 5 组、72 trials 的详细过程见 [首轮报告](cf-chrome-profile-field-variants-20261215.md)。

- 构建：cfsolve commit `044267b64ebf52c35fd0e8d1779e701b4d8a45cc`，Docker image `cfsolve-latest`（`sha256:f052146cf240273081ebaaedce64ac9ad960d02b7a6b4e539e4ec71e66eceb3f`），answers reference `f60d35ea941bf6cb`。
- 累积：**20 个实验组/复测条目、490 次真实 CF 求解（含 40 次控制组 trial）**，477 成功、13 失败；20 个控制组均 2/2 通过。
- 所有实验为直接出口、无代理、组内串行、每次新容器/新 cookie/新 output；canonical profile/answers 和 cfsolve 源码未改。
- 标记为 `diagnostic` 的字段是“当前 build 实测能过，但仍有未同步/未重算的答案或派生依赖”；它们不应和完全同步字段混为一谈。

## 当前完全同步、可随机字段

| 字段 | 已验证取值 | 必须同步的位置 | 证据 |
|---|---|---|---|
| worker navigator `hardwareConcurrency` | **8、12、16** | `second.facts.navigator.hardwareConcurrency` + 两份 answers 的 `navigator.hardwareConcurrency` | 扩展组 8 复测、12、16 均 2/2 + 8/8；首轮 8 曾有一次网络超时 |
| worker navigator `deviceMemory` | **4、8**（16 见备注） | `second.facts.navigator.deviceMemory` + 两份 answers 的 `navigator.deviceMemory` | 首轮 8、扩展组 4 均 2/2 + 8/8 |
| 高熵 HTTP `platformVersion` | **10.0.0、15.0.0** | `transport.headers.sec-ch-ua-platform-version` + 高熵 UA `platformVersion` | 两个取值均 2/2 + 8/8 |
| 高熵 HTTP `architecture` / `bitness` | **x86、arm** / **32、64** | HTTP `sec-ch-ua-arch`/`sec-ch-ua-bitness` + 高熵 UA `architecture`/`bitness` | 均通过；使用有语义的配对：`arm+64`、`x86+32` 已验证 |
| Chrome 完整 build 版本 | **158.0.8127.109、158.0.8127.100** | `sec-ch-ua-full-version`、`sec-ch-ua-full-version-list`、高熵 UA `fullVersionList` | major 固定 158；两个取值均 2/2 + 8/8 |
| 连接/网络特征 | **3g、2g** | `second.facts.connection.{downlink,effectiveType,rtt,saveData}` + `second.image.effective_type` | 两个 profile 均 2/2 + 8/8；effectiveType 必须与 image 一致 |
| UA brand/GREASE 排列 | 备选 GREASE/顺序（`Google Chrome`, `Chromium`, `Not)A;Brand`） | `sec-ch-ua`、`sec-ch-ua-full-version-list`、高熵 UA `brands`/`fullVersionList` | 2/2 + 8/8；版本号保持 158/24 |

备注：

- `deviceMemory=16` 的单因素确认在 orchestrator POST 超时（4/5）后按协议记为 `unstable`，但与 `hardwareConcurrency=16` 的组合已 8/8 通过；若要纳入自动随机池，仍建议单独复测一次。
- `User-Agent` 只暴露 Chrome major（`Chrome/158.0.0.0`），build 版本存在于 client hints 与高熵 UA answers；本实验未改 major。
- 语言、locale/Intl 仍不可随机（见下）。

## 已实测通过，但标记为 diagnostic 的字段

| 字段/变体 | 已验证取值 | 未完全同步的点 | 实验结果 |
|---|---|---|---|
| 浏览器视口 | **1366x768、1920x1080** | `browser` 会生成部分运行时 page signals；外部是否存在答案侧依赖尚未完整证明 | 均 2/2 + 8/8 |
| 交互 DPR / touch | **device_pixel_ratio=2、touch=true** | 交互 payload 与 answers 的交叉一致性未逐项重算 | 均 2/2 + 8/8 |
| worker navigator `platform` | **Linux x86_64** | 只改 worker facts，主线程 navigator 仍为 Win32 | 2/2 + 8/8 |
| 高熵/HTTP platform（不改 UA） | **Windows → Linux**，platformVersion 置空，navigator.platform 同步 | Reduced UA 仍是 Windows；字体/GPU 等记录仍为 Windows | 2/2 + 8/8 |
| transport/TLS 层 | **platform=windows、profile=chrome_146** | 网络层未同步 UA/answers 版本信息 | 均 2/2 + 8/8 |
| 首轮回放 answers | GPU renderer 改 RTX 4090、字体移除一项、environment permission denied→default、其组合 | 答案内派生哈希/度量未重算 | 均 2/2 + 8/8 |

以下组合也全部 8/8 通过，但仍含未完全同步字段，故 `diagnostic`：

- `mega_windows_combo`：worker dm=8/hc=12、build=158.0.8127.109、platformVersion=15.0.0、architecture=arm、brand/GREASE 备选、connection=3g、viewport 1366x768、DPR=2、touch=true。
- `mega_linux_combo`：worker dm=4/hc=16、build=158.0.8127.100、platform partial Linux（不改 UA）、worker platform=Linux x86_64、architecture=arm、brand/GREASE 备选、connection=2g、viewport=1920x1080、DPR=2、touch=true。

## 不要随机 / 已失败

| 字段/变体 | 结果 |
|---|---|
| Chrome 主版本束（UA/client hints/高熵 UA 版本改 Chrome 149、146） | 筛选 0/2，第三响应失败 |
| locale/Intl `en-US` | 筛选 0/2，第三响应失败 |
| worker navigator `languages=en-US` | 筛选 0/2，第三响应失败 |
| 完整 Windows→Linux 平台束（含 User-Agent 改为 Linux） | 筛选 0/2，第三响应失败；仅不改 UA 的 partial 版本通过 |
| 首轮回放 answers 的 graphics/fonts/environment 变体 | 已通过确认，但仍只有 diagnostic 结论 |

## 组合结果

此前已验证通过的组合继续有效：

- `worker_combo_dm8_hc8`、`worker_combo_dm4_hc12`、`worker_combo_dm16_hc16`。
- `safe_combo_x86_32`、`safe_combo_arm_64`。
- 本轮新增的 `mega_windows_combo`、`mega_linux_combo` 也通过完整确认。

建议在实际生成器中优先使用“已验证字段值 + 已验证组合”；如果要使用未测过的笛卡尔组合，仍需先跑筛选/确认，特别是跨 `diagnostic` 字段。

## 本轮（新增）结果

### 实验随机池稳定性专项

- 固定随机种子 `6`，生成 5 个实验字段随机组合，并额外加入 1 个“全部实验字段同时启用”的 `stability_all_experimental`。
- 确认协议提高到四站点各 3 次（每个 profile 12 次确认）；控制组仍先行。
- 结果：
  - `stability_all_experimental`：筛选 2/2、确认 12/12。
  - `stability_random_02` 至 `stability_random_05`：均筛选 2/2、确认 12/12。
  - `stability_random_01`：筛选 2/2，确认执行到 10/11 时，rustclash 第三次确认出现 `third_response_failed`；日志显示第三响应已 complete，随后发送 orchestrator POST 时 `operation timed out`（37.328s），属于基础设施网络超时。
  - 对同一 `stability_random_01` 做定向复测：筛选 2/2、确认 12/12 通过。
- 稳定性结论：当前 build 下，**实验随机池的 6 个采样组合没有出现答案级拒绝**；唯一失败是一次基础设施网络超时，按严格协议原记录保留为 unstable，但同 profile 复测通过。随机覆盖了视口 1280/1366/1920、DPR 1/2、touch false/true、Windows/Linux partial platform、worker-only platform、transport platform/profile、GPU/字体/environment 回放字段；安全字段在本专项固定为基线，以隔离实验池。

### 本轮新增结果表

| 组 | 变体 | 筛选 | 确认 | 判定 |
|---|---|---|---|---|
| build version | `http_build_158_8127_109` | 2/2 | 8/8 | safe |
| build version | `http_build_158_8127_100` | 2/2 | 8/8 | safe |
| connection | `connection_3g` | 2/2 | 8/8 | safe |
| connection | `connection_2g` | 2/2 | 8/8 | safe |
| viewport | `browser_viewport_1366x768` | 2/2 | 8/8 | diagnostic pass |
| viewport | `browser_viewport_1920x1080` | 2/2 | 8/8 | diagnostic pass |
| interaction | `interaction_dpr_2` | 2/2 | 8/8 | diagnostic pass |
| interaction | `interaction_touch_true` | 2/2 | 8/8 | diagnostic pass |
| worker extra | `worker_platform_linux` | 2/2 | 8/8 | diagnostic pass |
| worker extra | `worker_languages_en` | 0/2 | — | failed |
| brand/GREASE | `http_brand_grease_alt` | 2/2 | 8/8 | safe |
| platform | `http_platform_linux` | 0/2 | — | failed |
| platform | `http_platform_linux_no_ua` | 2/2 | 8/8 | diagnostic pass |
| transport | `transport_platform_windows` | 2/2 | 8/8 | diagnostic pass |
| transport | `transport_profile_chrome_146` | 2/2 | 8/8 | diagnostic pass |
| mega combo | `mega_windows_combo` | 2/2 | 8/8 | diagnostic pass |
| mega combo | `mega_linux_combo` | 2/2 | 8/8 | diagnostic pass |

所有组控制组均 2/2。失败原因以 raw summary 中的 `failure_stage`/`failure_tail` 为准；`third_response_failed` 是当前协议下的答案拒绝路径，不能据此推断更细的服务器条件。

## 复现与产物

- 当前累积矩阵（18 组、SSOT 机器可读）：[cf-chrome-profile-randomizable-fields-20261215-matrix.json](cf-chrome-profile-randomizable-fields-20261215-matrix.json)
- 首轮报告：[cf-chrome-profile-field-variants-20261215.md](cf-chrome-profile-field-variants-20261215.md)
- 生成/映射库：`cf/diag/profile_field_variants.py`；串行 runner：`cf/diag/profile_variant_experiment.py`
- 本轮新结果：
  - `cf/runtime/chrome-profile-field-variants/http_build_version_expansion-20261215-1640.json`
  - `cf/runtime/chrome-profile-field-variants/connection_facts_expansion-20261215-1640.json`
  - `cf/runtime/chrome-profile-field-variants/viewport_layout_expansion-20261215-1655.json`
  - `cf/runtime/chrome-profile-field-variants/interaction_display_expansion-20261215-1655.json`
  - `cf/runtime/chrome-profile-field-variants/worker_navigator_extra_expansion-20261215-1655.json`
  - `cf/runtime/chrome-profile-field-variants/http_brand_grease_expansion-20261215-1655.json`
  - `cf/runtime/chrome-profile-field-variants/http_platform_expansion-20261215-1655.json`
  - `cf/runtime/chrome-profile-field-variants/transport_expansion-20261215-1710.json`
  - `cf/runtime/chrome-profile-field-variants/mega_combination-20261215-1725.json`
  - `cf/runtime/chrome-profile-field-variants/experimental_random_stability-20261215-1740.json`
  - `cf/runtime/chrome-profile-field-variants/experimental_random_stability_retry01-20261215-1835.json`

可用组名：`http_identity`、`http_high_entropy_expansion`、`http_build_version_expansion`、`http_brand_grease_expansion`、`http_platform_expansion`、`worker_navigator`、`worker_navigator_expansion`、`worker_navigator_combination`、`worker_navigator_extra_expansion`、`safe_fields_combination`、`viewport_layout_expansion`、`interaction_display_expansion`、`connection_facts_expansion`、`transport_expansion`、`mega_combination`、`experimental_random_stability`、`locale_intl`、`replayed_device_answers`、`combination`。

```powershell
python cf/diag/profile_variant_experiment.py --group transport_expansion --dry-run
python cf/diag/profile_variant_experiment.py --group mega_combination --dry-run
python cf/diag/profile_variant_experiment.py --group experimental_random_stability --confirmation-trials 3 --dry-run
python cf/diag/profile_variant_experiment.py --group experimental_random_stability --variants stability_random_01 --confirmation-trials 3 --dry-run
python -m unittest tests.test_profile_field_variants tests.test_profile_variant_experiment
```

实际运行时每组使用新的空 work root；每次一个新容器，组内串行，不使用代理。

## 运行时随机组合脚本

- 脚本：[`cf/diag/profile_randomizer.py`](../diag/profile_randomizer.py)；字段列表、可能组合数、成功率和用法见 [随机组合脚本文档](cf-chrome-profile-randomizer-20261215.md)。
- 三档模式：`safe` 972 种（只随机完全同步安全字段）、`diagnostic` 1,152 种（安全字段固定基线、只随机实验字段）、`full` 870,912 种（安全+实验字段，已应用 platform 兼容约束）。
- 成功率（排除网络超时）：随机池合格 variant trials 为 **421/421 = 100%**（safe 185/185、diagnostic 206/206、mixed 30/30）；稳定性专项 primary 82/82 + 复测 14/14；全部数据中若只剔除网络超时则为 477/487 = 97.95%，损失的 10 次来自故意验证失败的排除字段。3 次网络超时不计入。
- 这些数字是当前 build 已观测样本的经验率，不是对 870,912 个组合的穷举保证。

## 局限与下一步

- 结果只适用于当前 cfsolve commit、Docker image 和 answers reference build；build 更新后必须重跑控制组和受影响字段。
- transport/TLS 只测了 `platform=windows` 和 `profile=chrome_146` 两个取值，且与当前 Chrome 158 UA 的版本同步关系未解决。
- 平台变更只在不改 UA 的 partial 形式下通过；完整 Linux UA 平台束被拒，说明 OS 相关字段不能仅按 profile 字段单独随机。
- 语言/locale 被拒；worker languages 被拒，说明语言不是可独立随机的字段。
- `diagnostic` 字段虽通过当前确认，但仍缺答案内部派生依赖的完整证明；若用于长期生成器，建议补依赖分析或重录。
- 稳定性专项中 `stability_random_01` 出现过一次 orchestrator POST 网络超时；原记录按协议保留 unstable，同 profile 复测 12/12 通过。因此“稳定随机”结论是“无答案级不稳定，但基础设施超时仍会影响单轮 strict 结果”，不是 100% 无失败保证。
- 下一步可继续测试：更多 transport profile/platform 值、其他 OS 平台（如 macOS）在 partial/完整形式下的边界、更多 build 版本/connection 类型、更多 viewport/DPR 组合，以及 `deviceMemory=16` 的单独复测。
