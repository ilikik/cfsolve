# 自动上游备份

本 fork 的上游是 <https://github.com/chris124567/cfsolve>。同步采用**全自动镜像/备份**：不需要手动开 PR、审核或合并。

## 行为

工作流：`.github/workflows/upstream-sync.yml`，每 4 小时的第 17 分钟运行一次；同步 workflow 文件、本文档或 `chrome-profile/` 在 master 上变更时也会运行一次自检；也可手动 `Run workflow`。

每次运行：

1. `git fetch` 上游 `master`；
2. 为上游 commit 创建并推送不可变 tag：`upstream-snapshot/<完整 SHA>`；
3. 如果 `master` 还没有这个上游 commit，则自动合并到 `master` 并推送；
4. 合并成功后创建 `mirror-snapshot/<上游完整 SHA>`，指向包含本 fork 自定义文件的完整状态；
5. 没有上游更新时不产生 commit。

### 工作流与自定义文件安全边界

同步会自动接受上游**源码**，但**不会自动采纳上游 `.github/workflows`、`chrome-profile/`、`UPSTREAM_SYNC.md` 的变更**：

- 合并前保存这三个 fork 自有路径，合并后恢复并提交（只有上游碰过这些路径时才会多一个恢复 commit）。
- 如果上游恰好新增同名文件/冲突，只在上述 fork 自有路径内自动取我方版本；其它文件的冲突会中止同步并保留 snapshot tag，不会静默丢代码。
- 完整的上游树（包括上游的 workflow 文件）仍保存在 `upstream-snapshot/<SHA>` tag 与合并提交历史中。
- 这样即使上游被投毒加入 `schedule` 之类的 workflow，也不会自动在 fork 的默认分支上生效。
- 工作流只做 git 元数据操作，不 build、不 test、不执行上游源码。
- 不保存任何 PAT/secret；使用 `GITHUB_TOKEN` 推送。

## Chrome profile

`chrome-profile/current/` 保存了本轮用本机 Chrome 158 录制、适配最新 cfsolve 的 Chrome profile 和 answers。它属于 fork 自有文件，会被上面的 trusted paths 保护，不会被上游覆盖。

- 用于参考 build `f60d35ea941bf6cb`（cfsolve commit `044267b6...`）、Chrome149/Linux transport + 本机 Chrome158 捕获数据。
- 如果上游更新后 cfsolve 内嵌的 reference build 改变，旧 answers 会被拒绝；需要用本机 Chrome 重新录制，更新 `chrome-profile/current/`。详见 `chrome-profile/CAPTURE.md`。
- 该目录不包含 cookie、原始抓包 session 或 solve 日志。

## 一次性启用

Actions 已经在仓库中启用；本次也已实际运行并通过。若之后 GitHub 因长期无活动停用 schedule：

1. 打开 **Actions** 页，点击 **Enable workflows**（如果出现）；
2. **Settings → Actions → General → Workflow permissions**：启用 **Read and write permissions**（工作流用 `GITHUB_TOKEN` push）；
3. 不要给 master 设置“必须走 PR”的分支保护，否则自动 push 会被阻止；如必须保护，要给 Actions 提供 bypass；
4. 可选：保护 tag `upstream-snapshot/*` 和 `mirror-snapshot/*`。

> `GITHUB_TOKEN` 推送不会触发 `push` 触发的上游 CI；本方案是备份/镜像，不是自动跑 CI 的构建系统。

## 回退

有两类不可变 tag：

- `upstream-snapshot/<SHA>`：完整上游树（含上游 workflow）；
- `mirror-snapshot/<SHA>`：自动合并后包含本 fork 自定义文件的完整状态。

```bash
git fetch origin --tags
git tag -l 'upstream-snapshot/*'
git tag -l 'mirror-snapshot/*'
```

- 查看完整上游：`git show upstream-snapshot/<SHA>`；
- 回退运行时版本：检出某个 `mirror-snapshot`，或把项目 Dockerfile 的固定 SHA 改回对应 commit；
- 如果 `master` 需要回退，用 revert 提交/新 PR，不要 force-push；tag 保留历史；
- 进一步防 GitHub 层丢失，可在另一台机器保存 bare mirror：

```bash
git clone --mirror https://github.com/ilikik/cfsolve.git cfsolve-mirror.git
git -C cfsolve-mirror.git fetch --all --prune
```

## 当前基线

- 已验证上游版本：`upstream-snapshot/044267b64ebf52c35fd0e8d1779e701b4d8a45cc`
- 当前完整 fork 状态（含 Chrome profile 与自动化）：`tested-20261215`（检视 tag 时按实际 tag 列表为准；本 fork 的 `mirror-snapshot` 会由后续上游同步自动生成）
- 本 fork 的 `master` 只比上游多出自动化文件与 `chrome-profile/`；上游源码会自动合入。
