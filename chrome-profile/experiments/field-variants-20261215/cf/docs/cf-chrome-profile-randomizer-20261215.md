# cfsolve Chrome profile 运行时随机组合脚本（2026-12-15）

脚本：[`cf/diag/profile_randomizer.py`](../diag/profile_randomizer.py)

它从已验证取值列表中随机生成一份 profile/answers 临时副本，不修改 canonical profile，不改变 cfsolve 源码或代理逻辑。默认 tier 是 `full`（安全 + 实验字段）；需要保守方案可以用 `--tier safe`。

## 字段与真实取值列表

所有值都来自当前 build 已做过的实验，不加入未验证的任意数值。

### 安全字段（fully synchronized）

| 字段 | 取值列表 |
|---|---|
| worker `navigator.hardwareConcurrency` | `8`、`12`、`16` |
| worker `navigator.deviceMemory` | `4`、`8` |
| 高熵 `platformVersion` | `10.0.0`、`15.0.0`、`19.0.0`（Windows；Linux partial 时为 `""`） |
| 高熵 `architecture` / `bitness` 配对 | `(x86,64)`、`(arm,64)`、`(x86,32)` |
| Chrome build 版本 | `158.0.8127.108`、`158.0.8127.109`、`158.0.8127.100` |
| connection | `4g`（downlink 1.5/rtt 100）、`3g`（0.6/350）、`2g`（0.05/1500），saveData 均 false |
| UA brand/GREASE | baseline、alternate（`Google Chrome`, `Chromium`, `Not)A;Brand`） |

说明：

- `platformVersion` 只能和 Windows 平台共存；使用 Linux partial 时固定为空。
- `architecture`/`bitness` 不取任意笛卡尔组合，只取上述三个已验证配对。
- `deviceMemory=16` 单因素曾遇到一次网络超时，虽组合通过，但当前列表默认不包含；需要时可单独复测后加入。

### 实验字段（diagnostic）

| 字段 | 取值列表 |
|---|---|
| 浏览器视口 | `1280x720`、`1366x768`、`1920x1080` |
| interaction DPR | `1`、`2` |
| interaction touch | `false`、`true` |
| platform / worker platform 状态 | `windows`（worker Win32）、`windows_worker_linux`、`linux_partial` |
| transport platform | `linux`、`windows` |
| transport profile | `chrome_149`、`chrome_146` |
| GPU renderer | baseline（RTX 4060）、`rtx_4090` |
| 字体列表 | baseline、移除最后一项并同步字体计数 |
| environment permission | `denied`、`default` |

`platform / worker platform` 状态含义：

- `windows`：主线程和 worker 都保持 Windows/Win32；
- `windows_worker_linux`：主线程保持 Windows，仅 worker navigator platform 为 `Linux x86_64`；
- `linux_partial`：高熵/HTTP platform、navigator.platform、worker platform 改为 Linux，但不改 User-Agent。

## 可能性数量

| tier | 含义 | profile 可能性数量 |
|---|---|---:|
| `safe` | 只随机完全同步安全字段 | **972** |
| `diagnostic` | 安全字段固定基线，只随机实验字段 | **1,152** |
| `full` | 安全 + 实验字段，带 platform 兼容约束 | **870,912** |

计算：

- 安全核心字段：`3(hc) × 2(dm) × 3(arch/bitness pairs) × 3(build) × 3(connection) × 2(brand) = 324`。
- safe：`324 × 3(platformVersion) = 972`。
- diagnostic：`3(viewport) × 2(DPR) × 2(touch) × 3(platform states) × 2(transport platform) × 2(transport profile) × 2(GPU) × 2(fonts) × 2(env) = 1,152`。
- full：`324 × 7(platform 组合：Windows 两种 worker 状态 × 3 个 platformVersion，或 Linux partial 固定 1 个) × 384(其余实验字段) = 870,912`。

直接相乘 `972 × 1,152 = 1,119,744` 会把 Linux partial 与 Windows platformVersion 非法组合也算进去；脚本按兼容规则降到 **870,912**。`diagnostic` 的 1,152 中包含“全部取基线”的那一种 draw。

## 成功率（排除网络超时）

基于 20 个实验/复测条目（490 次求解）：

- **随机池合格 variant trial：421 / 421 = 100%**。
  - safe-only 185/185（100%）。
  - diagnostic-only 206/206（100%）。
  - safe + diagnostic 混合 30/30（100%）。
- 稳定性专项：primary variant trials 82/82，定向复测 14/14，合计 96/96；其中 primary 原始记录有 1 次 orchestrator POST 网络超时，已按你的要求从成功率计算中剔除。
- 控制组：40/40 通过。
- 如果把全部数据都放进分母，但只剔除网络超时：477/487 = **97.95%**。差掉的 10 次是故意做失败验证的字段（Chrome major 149/146、locale en-US、worker languages en-US、完整 Linux UA 平台束），这些字段不在随机池里。
- 3 次网络超时已排除；如果把它们也算入，总体是 477/490 = 97.35%。

**重要限制：** 100% 是“已测合格 variant trial 的 observed rate”，不等于对 870,912 个可能组合做了穷举，也不保证未来 CF build 仍成立。生成的 profile 仍带 diagnostic 标记；当前 build 的结果不能跨 build 直接沿用。

## 使用方式

查看字段、取值、可能数量与历史成功率：

```powershell
python cf/diag/profile_randomizer.py spec
python cf/diag/profile_randomizer.py spec --tier full
```

生成一份临时 profile：

```powershell
python cf/diag/profile_randomizer.py generate --tier full --seed 42 --out "$env:TEMP\cfsolve-random-profile"
```

- `--tier safe`：只随机完全同步安全字段，可能数 972。
- `--tier diagnostic`：安全字段固定基线，只随机实验字段，可能数 1,152。
- 不传 `--seed` 时使用安全随机种子，并把实际 seed 写入 manifest。
- 输出目录必须为空或不存在；会生成 profile JSON、两个 answers 文件和 `randomizer-manifest.json`。
- Manifest 记录 tier、seed、可能数、选中字段值、实际 operations、mutation changes、baseline reference/hashes 与 cfsolve commit。脚本本身不发起网络请求。

生成的 profile 以普通 cfsolve profile 方式使用即可；例如后续调用 cfsolve 时把 `--fingerprint` 指向该目录下的 `chrome-149-linux.json`。当前 canonical profile 保持不动。

## 排除项

不加入随机池：

- Chrome 主版本束 Chrome 149/146；
- locale/Intl en-US；
- worker navigator languages en-US；
- 包含 User-Agent 修改的完整 Windows→Linux 平台束；
- `deviceMemory=16`（默认不纳入，需复测）；
- 任何本次未验证的新 GPU 型号、字体数量或 transport 版本。

当前验证：45 项测试通过；canonical profile/answers 哈希未变；cfsolve 源码 commit 未变且工作区干净。
