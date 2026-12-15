# Upstream 同步策略

本 fork 的上游是 <https://github.com/chris124567/cfsolve>。同步采用“自动开 PR、人工审核合并”的方式；不会自动合并，也不会自动执行上游提交中的代码。

## 自动行为

- 工作流：`.github/workflows/upstream-sync.yml`
- 触发：每天 03:17 UTC，或 Actions 页面手动 `Run workflow`。
- 当上游 `master` 有新 commit 时：
  1. 在 fork 中创建不可变 snapshot tag：`upstream-snapshot/<完整 SHA>`；
  2. 创建分支 `upstream-sync/<short SHA>`，指向上游 commit；
  3. 向 `master` 开一个 review PR；
  4. 已存在打开的 `upstream-sync/*` PR 时不再重复开。
- 分支创建后，PR 通过 GitHub 的正常比较/合并流程合并；本工作流不执行 `merge` 或 `approve`。
- 工作流本身只执行 git / gh 元数据操作，不 build、不 test、不运行上游源码。

## 首次启用

1. 打开 fork 的 **Actions** 标签页，如提示则点击 **Enable workflows**。
2. 打开 **Settings → Actions → General → Workflow permissions**：
   - 选择 **Read and write permissions**；
   - 勾选 **Allow GitHub Actions to create and approve pull requests**。
   - 没有这一步，`gh pr create` 会因权限失败；branch/tag 可能已经创建，但 PR 不会出现。
3. 建议保护 `master`：
   - 禁止 force push / 删除；
   - 要求通过 Pull Request 合并；
   - 如果要求“必须通过 CI”，请先配置下方可选的 `SYNC_TOKEN`，否则本工作流用 `GITHUB_TOKEN` 创建的 PR 不会触发仓库现有 `CI` 工作流。
4. 可选：在 Settings → Tags 中保护 `upstream-snapshot/*`，避免这些回退点被删除。
5. 可选：配置自动跑 CI。GitHub 的 `GITHUB_TOKEN` 创建的 PR 不会触发现有 `pull_request` CI。可以创建一个仅限本仓库的 fine-grained PAT：
   - Contents: read；
   - Pull requests: read/write；
   - 保存为 Actions secret `SYNC_TOKEN`。
   - 工作流的 `GH_TOKEN` 已支持 `secrets.SYNC_TOKEN || github.token` 回退。PAT 只是让 PR 以用户身份创建并触发 CI；不要给不需要的权限。

## 手工运行

Actions → **Upstream sync PR** → **Run workflow**。

不需要手动点击“同步”按钮；它会在下一次计划或手动触发时读取上游。

## 回退

每个上游快照都有 tag：

```bash
git fetch origin --tags
git tag -l 'upstream-snapshot/*'
```

- 选择上一个已验证的 `upstream-snapshot/<sha>` 作为构建/部署版本；
- 不要把回退做成对 `master` 的 force push；用 revert/新 PR 或把项目的 Dockerfile/pin 改回旧 SHA；
- 如果已经合并了有问题的上游更新，使用 revert 提交，并保留 snapshot tag；
- 如果上游删除仓库或 force-push，fork 中已经 fetch/tag 的 commit 仍在；为进一步防丢失，可另建本地 bare mirror：

```bash
git clone --mirror https://github.com/ilikik/cfsolve.git cfsolve-mirror.git
git -C cfsolve-mirror.git fetch --all --prune
```

## 审查重点（防投毒）

自动 PR 只是提示，不是安全结论。合并前至少检查：

- `build.rs`、proc-macro、`Cargo.toml`、vendored 代码和依赖变更；
- `.github/workflows` 和任何会执行脚本的构建步骤；
- 仓库外链、下载/安装步骤；
- 实际编译和目标站点 smoke test。

当前工作流刻意不自动 build/test 上游 commit：上游源码会被当成**未审核输入**；需要自动 CI 时再通过 PAT 和现有 CI 流程处理。
