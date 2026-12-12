# 在常用的编码助手中接入 RepoPin

适用于同一目录下反复排查、合并变更或切换助手的开发者。只需要 Git 查看一次差异时可直接用原来的工具。新安装不会自动导入任何聊天、原生记忆或历史判断。

## 第一次接入

在 RepoPin 源码目录用自己的 Python 环境安装。Windows PowerShell 示例包含可选工作台。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[mcp,ui,languages,reasoning]"
.\.venv\Scripts\repopin-agent.exe codex "D:\work\shop"
```

也可双击 `StartCodex.cmd` 或 `StartClaude.cmd` 选取项目，或把目录拖到启动器上。Windows 启动器需要对应的原生 CLI 可执行文件在 PATH 中。只有 npm 批处理入口时请用下方配置导出。macOS 和 Linux 可在虚拟环境激活后，在自己的仓库执行 `repopin-agent codex` 或 `repopin-agent claude`。

|你用的客户端|入口|实际行为|
|---|---|---|
|Codex CLI|`repopin-agent codex .`|用本次进程的 `-c mcp_servers.repopin=…` 和 `-C` 启动|
|Claude Code CLI|`repopin-agent claude .`|工作目录设为项目根，通过 `--mcp-config` 传入会话级 JSON|
|Codex 桌面或手动配置|`repopin-agent codex . --config`|仅打印 TOML。按客户端的项目范围设置合并对应条目，保留原有服务|
|Claude Code 或其他兼容客户端|`repopin-agent claude . --config`|打印带 `mcpServers` 的 JSON|
|Cursor、VS Code|`repopin-agent cursor .` 或 `repopin-agent vscode .`|分别输出适合 .cursor/mcp.json、.vscode/mcp.json 的配置片段|
|普通终端|`repopin-agent impact .`|只看最近 100 个任务的复核摘要，加 `--json` 看结构化结果|

配置中包含本机绝对路径，请勿将个人路径提交到共享仓库。启动器没有修改全局配置，也不会给已打开的聊天自动增加工具。只绑定一个可信项目。换目录请重新启动，使用同一用户和同一 REPOPIN_HOME。未指定时使用[默认本机目录](HANDOFF.md)。

## 两次会话

**周一，在 Codex 排查完后**，让助手代为记录一次高价值判断。调用者和被调用者都应引用，稳定的问题名方便识别。

> 请用 watch_claim 保存一条判断。标题为“固定券超过商品金额时如何结算”。把实际读过的定价、结账和支付位置作为 locations。不保存聊天。请告诉我有哪些未确认的调用方。

**周五，切到 Claude Code**，在原目录执行 `repopin-agent claude`，然后发出请求。

> 用 review_impact 找出旧判断的变化。按位置合并补查。先读当前源码，再告诉我哪些仍成立、哪些要修订、哪些信息不足。不要直接覆写。

也可以显式使用 `repopin-agent claude . --review` 或 `repopin-agent codex . --review`，启动时发送固定的复核请求，会使用对应客户端的模型额度。默认启动不提交请求。助手能否自动选择工具取决于模型及客户端设置。

完全不用模型也可以在终端保存。勿在命令行输入密钥或敏感文字，命令可能留在终端历史中。

```shell
repopin-agent watch . --claim "运费按用券前金额计算" --at checkout.py:5-8 --at pricing.py:11-12
repopin-agent impact .
```

## 切换分支和调用方线索

- 同一路径切分支，共享一套最新版与历史版本。查看 `saved_branch` 与当前分支，必要时按 `revision` 恢复。两份独立目录、克隆或 worktree 互相隔离。没有跨机器同步。
- `watch_claim` 选中定义行时，工具利用已有静态关系，在未引用的其他文件里寻找至多 8 个同名调用位置，保存行指纹。变化时 `P-` 提示潜在关联，`resume_task` 给出补查动作。它可能误中注释、同名调用，漏掉动态分派、别名、未索引文件、只引用函数体未覆盖定义、保存后才新增的调用。原文一致也不能证明判断正确。
- 经阅读确认后，在 `revise_task` 中替换 `P-` 会将新位置作为明确证据保存。排除误关联或重建依赖图时用 `save_checkpoint`。自动标题在局部修订时更新，用户自定义标题保留。旧版本已保存的错误标题不会批量重写。
- 首次使用可通过官方 [Codex MCP 指南](https://developers.openai.com/codex/mcp/) 与 [Claude Code CLI 参数](https://code.claude.com/docs/en/cli-reference) 检查客户端要求。此仓库实际接入过 Codex CLI 0.174.0 的 App Server 工具调用，以及 Claude Code 2.1.346 的连接与工具发现。Cursor 和 VS Code 这里只提供配置导出。
