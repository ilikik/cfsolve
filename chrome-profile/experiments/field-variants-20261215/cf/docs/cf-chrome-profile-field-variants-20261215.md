# cfsolve Chrome profile 字段级变体实验（2026-12-15）

> 这是首轮 5 组实验记录。后续已扩展到 `hardwareConcurrency`/`deviceMemory` 多取值、HTTP high-entropy 字段和更完整的组合验证；当前可随机字段见 [随机化字段扩展报告](cf-chrome-profile-randomizable-fields-20261215.md)。

## 结论摘要

- 当前 build：cfsolve commit `044267b64ebf52c35fd0e8d1779e701b4d8a45cc`，Docker image `cfsolve-latest`（`sha256:f052146cf240273081ebaaedce64ac9ad960d02b7a6b4e539e4ec71e66eceb3f`），answers reference `f60d35ea941bf6cb`。
- 5 个实验组，每组先跑未修改 profile 的控制组；共执行 **72** 次真实 CF 求解（含 10 次控制组），**65** 成功、**7** 失败。所有控制组均 2/2 通过。
- 完全同步的**单因素**结论：
  - `deviceMemory=8` 通过筛选（2/2）和完整确认（8/8），当前 build 下 **safe**。
  - `hardwareConcurrency=8` 筛选 2/2 通过；确认阶段 exitlag 第 2 次出现发送 challenge POST 的网络超时，3/4 后按协议停止，**unstable**。该失败是网络超时，不是答案被拒，建议单独复测。
  - HTTP 身份版本变体（Chrome 149、Chrome 146）和 `locale=en-US` 变体均在筛选第三响应被拒，**failed**。
- 回放 answers 的直接字段修改（GPU renderer、字体列表与计数、environment permission）单因素均为筛选 2/2、确认 8/8 通过；但涉及答案内派生哈希/度量未重算，按规范标记为 **diagnostic**，不计入完全同步安全字段。
- 组合变体（`deviceMemory=8` + 上述三项回放诊断字段）筛选 2/2、确认 8/8 通过，同样标记为 **diagnostic**。
- canonical profile/answers 和 cfsolve 源码未改；所有实验在临时副本和工作目录进行。canonical 文件 SHA-256 在各次运行前后保持不变。

机器可读矩阵：[cf-chrome-profile-field-variants-20261215-matrix.json](cf-chrome-profile-field-variants-20261215-matrix.json)。

## 基线与协议

- 基线 profile：`cf/runtime/cfsolve-chrome/current/chrome-149-linux.json`
  - `engine=chromium`，`transport.profile=chrome_149`，`transport.platform=linux`；
  - HTTP UA/client hints 来自本机 Chrome 158 Windows 捕获，属于已有基线状态，本实验保持 transport/TLS、engine、平台不变。
- 基线 answers：`answers/answers.json` 和 `answers/challenge-page-answers.json`，两者 reference 均为 `f60d35ea941bf6cb`。
- 基线 SHA-256：
  - profile：`48ba10423d699ecfef398414c94535880f9c6af10559535d418187d9974c8854`
  - 两个 answers 文件：`08b11ed8626aed27c93705543ff92184ad081b4f0f246aa14e26bb484798f8f6`
- 主机时区：中国标准时间（UTC+08:00）。Intl/date 探针跟随主机时区；本实验未改变时区。
- 运行条件：直接出口、无代理、组内严格串行；每个 trial 新 Docker 容器、新 output、新 cookie 状态；同一 `cfsolve-latest` image；每次求解超时 120s；不隐藏重试。
- 验收协议：
  1. 每组先跑控制组：nopecha、exitlag 各 1 次；控制失败则中止该组。
  2. 变体筛选：nopecha、exitlag 各 1 次。
  3. 筛选通过者确认：nopecha、exitlag、esports、rustclash 各 2 次；遇首个失败即停止。
  4. 只有全部确认成功才记为 `safe`，混合结果为 `unstable`，筛选或生成失败为 `failed`。
- 字段映射：`cf/runtime/chrome-profile-field-variants/baseline-mapping.json`；由 `cf/diag/profile_field_variants.py` 生成。
- 控制组筛选结果：HTTP 身份组 2/2（平均 8.28s）、worker navigator 组 2/2（8.10s）、locale/Intl 组 2/2（7.81s）、回放组 2/2（8.62s）、组合组 2/2（9.24s）。

## 结果矩阵

“筛选/确认”格式为通过数/已执行数，括号内为已执行 trial 的平均耗时；变体在确认阶段遇首个失败即停止，因此未完成的确认次数不补跑。

| 组 | 变体 | 实际同步/修改范围 | 筛选 | 确认 | 协议判定 | 备注 |
|---|---|---|---|---|---|---|
| HTTP identity | `http_ua_149` | `transport.headers` UA + `sec-ch-ua*`、`answers.navigator.userAgent`、高熵 UA answers（`probes.12`）统一为 Chrome 149.0.0.0 | 0/2（7.36s） | — | failed | 两次均为 `third_response_failed`；未取得 clearance |
| HTTP identity | `http_ua_146` | 同上，目标 Chrome 146.0.0.0 | 0/2（7.45s） | — | failed | 两次均为 `third_response_failed` |
| worker navigator | `nav_hardwareconcurrency_8` | `second.facts.navigator.hardwareConcurrency` + 两份 answers 的 `navigator.hardwareConcurrency` = 8 | 2/2（9.48s） | 3/4（15.53s） | unstable | exitlag 第 2 次在第二响应后发送 challenge POST 超时；按协议停止 |
| worker navigator | `nav_devicememory_8` | `second.facts.navigator.deviceMemory` + 两份 answers 的 `navigator.deviceMemory` = 8 | 2/2（9.67s） | 8/8（8.46s） | **safe** | 完全同步，全部确认通过 |
| locale/Intl | `locale_en_us` | `second.facts.navigator.languages`、两份 answers 的 `navigator.languages`、Intl probe 14 的已映射字段、keyboard-layout locale 标签改为 en-US/en | 0/2（6.88s） | — | failed | 两次均为 `third_response_failed`；时区保持中国标准时间 |
| replayed answers | `graphics_rtx_4090` | 仅直接把 WebGL renderer 字符串中的 RTX 4060 型号替换为 RTX 4090；GPU vendor/架构字段保持 NVIDIA/Lovelace | 2/2（8.09s） | 8/8（8.27s） | safe（diagnostic） | 派生 WebGL 哈希/像素结果未重算，不按完全同步计数 |
| replayed answers | `fonts_remove_one` | 从字体列表移除最后一个字体 token，字体计数 20→19 | 2/2（8.47s） | 8/8（8.07s） | safe（diagnostic） | 字体度量/派生哈希未重算，不按完全同步计数 |
| replayed answers | `environment_permission_default` | environment audit 中唯一的 `denied` 字符串改为 `default` | 2/2（8.36s） | 8/8（8.01s） | safe（diagnostic） | 其他 environment audit 明细未重算，不按完全同步计数 |
| combination | `combo_passed_fields` | `deviceMemory=8` + 上述三个回放诊断字段 | 2/2（8.30s） | 8/8（8.23s） | safe（diagnostic） | 组合包含诊断字段，仍不按完全同步计数 |

### 失败阶段与诊断细节

- HTTP 版本变体的 4 次筛选失败和 locale 变体的 2 次筛选失败均出现在 `third_response_failed`：求解器已完成前两段响应，但第三段响应程序未完成，未得到有效 clearance。该分类是协议失败；不能从日志断定更细的服务器原因。
- `hardwareConcurrency=8` 的确认失败日志为发送 challenge POST 时的 `operation timed out`（37.188s）；这是网络/基础设施失败，不能当作该字段被服务端拒绝。按事先约定的“全部 8 次确认成功才算 safe”标准仍记为 `unstable`。
- 三个回放变体只修改了直接定位到的字段，GPU 架构扩展、字体度量、environment audit 其他值等均保持基线；它们通过筛选和确认只说明当前 build 接受了这些直接字段变化，不证明其内部所有派生关系已同步。
- 组合变体验证了这些已通过的单因素可以叠加成功；它不是完全同步安全字段。

## 字段安全矩阵（供临时 profile 生成器使用）

| 字段组 / 字段 | 当前 build 结论 | 使用建议 |
|---|---|---|
| worker `navigator.deviceMemory`（facts + answers 同步） | **safe**（2/2 筛选 + 8/8 确认） | 可优先用于临时 profile；仍应固定当前 reference build 并保留控制组复测 |
| worker `navigator.hardwareConcurrency`（facts + answers 同步） | **unstable**（1 次网络超时） | 暂不标记安全；建议单独再做一轮可见复测后决定 |
| HTTP identity 版本束：HTTP UA/client hints/navigator UA/高熵 UA answers | **failed**（Chrome 149、146 均被拒） | 不要在未改变其他版本相关答案前使用单纯的版本替换 |
| locale/Intl（navigator languages + Intl + keyboard locale） | **failed**（en-US） | 单改语言/Intl 不可用；时区未被本实验改变 |
| 回放 graphics renderer 型号 | diagnostic pass | 可作为临时 profile 的候选扰动量，但需标注派生哈希/像素字段未重算；上线前补依赖验证或重录 |
| 回放 fonts 列表/计数 | diagnostic pass | 同上；字体度量/哈希依赖未验证 |
| 回放 environment permission | diagnostic pass | 同上；其他 environment audit 依赖未验证 |
| 组合：`deviceMemory=8` + 三项回放诊断 | diagnostic pass | 可作进一步实验候选；组合含未重算依赖，不能当作完全同步安全字段 |
| transport/TLS、engine、页面布局、时区、代理/地区联动 | 未测试 | 属于后续实验或运行时编排范围 |

本矩阵只适用于上述 cfsolve commit、Docker image 和 answers reference build。上游更新内嵌 reference build、挑战程序或 probe 字段结构后，旧结果必须视为过期，重新建立映射并复测。

## 复现与产物

### 生成映射和测试

```powershell
python cf/diag/profile_field_variants.py map `
  --output cf/runtime/chrome-profile-field-variants/baseline-mapping.json

python -m unittest tests.test_profile_field_variants tests.test_profile_variant_experiment
```

### 生成并运行单个组

每个组必须使用新的空 work root；不要同时运行多个组，也不要使用代理。

```powershell
python cf/diag/profile_variant_experiment.py --group http_identity --dry-run

python cf/diag/profile_variant_experiment.py --group http_identity `
  --work-root (Join-Path $env:TEMP 'cfsolve-variant-exp-http-new') `
  --summary-out cf/runtime/chrome-profile-field-variants/http_identity-new.json
```

组名：`http_identity`、`worker_navigator`、`locale_intl`、`replayed_device_answers`、`combination`。实际脚本默认使用 `cfsolve-latest`，每组先跑控制组，再按筛选/确认协议执行。

### 本次原始结果（私有 runtime，可能含 challenge 响应片段）

- `cf/runtime/chrome-profile-field-variants/baseline-mapping.json`
- `cf/runtime/chrome-profile-field-variants/http_identity-20261215-1427.json`
- `cf/runtime/chrome-profile-field-variants/worker_navigator-20261215-1435.json`
- `cf/runtime/chrome-profile-field-variants/locale_intl-20261215-1505.json`
- `cf/runtime/chrome-profile-field-variants/replayed_device_answers-20261215-1510.json`
- `cf/runtime/chrome-profile-field-variants/combination-20261215-1525.json`

`cf/runtime` 下的原始结果不提交；公开矩阵只保留字段路径、计数、耗时、失败阶段和构建元数据，不包含 cookie、clearance 或失败日志尾部。`cf/docs` 中的矩阵 JSON 由上述原始 summary 汇总生成。

## 局限与下一步

- 结果与单一 profile、单一直接出口、固定 transport/TLS 和主机时区绑定；不代表其他设备或地区。
- 每个确认变体只有四站点各 2 次，样本有限；控制组健康只能约束当前运行窗口。
- `hardwareConcurrency` 的网络超时需要独立复测，不能把这次 `unstable` 直接当作字段不安全的证据。
- 回放 answers 的派生哈希/度量未重算；若后续 generator 要采用这些字段，应优先补依赖分析或重录对应 answers，并在更新后重新跑完整协议。
- locale 的 date/Month 字符串受当月时间影响，Intl 变体还需补充不同日期和时区的测试。
- 未测试：transport/TLS profile 变更、设备/引擎切换、更多 Chrome 版本或 locale、代理与地区联动、失败字段的组合。
