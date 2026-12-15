# 自动上游备份

本 fork 的上游是 <https://github.com/chris124567/cfsolve>。现在采用**全自动镜像/备份**：不需要手动开 PR、审核或合并。

## 行为

工作流：`.github/workflows/upstream-sync.yml`，每 4 小时的第 17 分钟运行一次；同步 workflow 文件或本文档在 master 上变更时也会运行一次自检；也可手动 `Run workflow`。

每次运行：

1. `git fetch` 上游 `master`；
2. 为上游 commit 创建并推送不可变 tag：`upstream-snapshot/<完整 SHA>`；
3. 如果 `master` 还没有这个上游 commit，则自动合并到 `master` 并推送；
4. 没有上游更新时不产生 commit。

### 工作流安全边界

同步会自动接受上游**源码**，但**不会自动采纳上游 `.github/workflows` 的变更**：

- 合并前保存本 fork 的 `.github/workflows/`，合并后恢复并提交（只有上游改过 workflow 文件时才会多一个恢复 commit）。
- 完整的上游树（包括上游的 workflow 文件）仍保存在 `upstream-snapshot/<SHA>` tag 与合并提交历史中。
- 这样即使上游被投毒加入 `schedule` 之类的 workflow，也不会自动在 fork 的默认分支上生效。
- 工作流只做 git 元数据操作，不 build、不 test、不执行上游源码。
- 不保存任何 PAT/secret；使用 `GITHUB_TOKEN` 推送。

## 一次性启用

1. 打开 fork 的 **Actions** 页；若 GitHub 提示 fork 的 workflow 未启用，点击 **Enable workflows**。
2. **Settings → Actions → General → Workflow permissions**：启用 **Read and write permissions**，让工作流可以 push。
   - 不需要勾选 “Allow GitHub Actions to create and approve pull requests”；本方案不创建 PR。
3. **不要给 master 设置“必须走 PR”的分支保护**，否则自动 push 会被阻止；如果必须保护，要给 Actions 提供 bypass，否则同步会停。
4. 可选：保护 tag `upstream-snapshot/*` 不被删除。
5. 可选：在 Actions 页手动运行一次 **Mirror upstream** 验证。

> GitHub 的定时工作流需要在默认分支、且 fork 的 Actions 被启用后才会运行。`GITHUB_TOKEN` 推送不会触发 `push` 触发的上游 CI；本方案是备份/镜像，不是自动跑 CI。

## 回退

每个上游状态都有不可变 tag；上游被删除或 force-push 后，已经 fetch 过的 commit/tag 仍留在 fork 中：

```bash
git fetch origin --tags
git tag -l 'upstream-snapshot/*'
```

- 用 `git show upstream-snapshot/<SHA>` 查看完整的上游内容（包括当时的 workflow 文件）；
- 恢复时把项目 Dockerfile 的固定 SHA 改回某个 snapshot tag 对应的 commit，或直接构建/检出该 tag；
- 如果 `master` 需要回退，用 revert 新提交/新 PR，不要 force-push；tag 保留历史；
- 进一步防 GitHub 层丢失，可在另一台机器保存 bare mirror：

```bash
git clone --mirror https://github.com/ilikik/cfsolve.git cfsolve-mirror.git
git -C cfsolve-mirror.git fetch --all --prune
```

## 当前基线

- 已保存上游验证版本：`upstream-snapshot/044267b64ebf52c35fd0e8d1779e701b4d8a45cc`
- 本 fork 当前 `master` 只比上游多出自动同步文件（`UPSTREAM_SYNC.md` 与本 workflow）；后续上游源码会自动合入。
