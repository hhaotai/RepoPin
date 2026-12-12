# 在常用的编码助手中接入 RepoPin

适用于同一目录下反复排查、合并变更或切换助手的开发者。只需要 Git 查看一次差异时可直接用原来的工具。新安装不会自动导入任何聊天、原生记忆或历史判断。

## 按项目安装

在目标 Git 仓库根目录运行。使用当前版 Codex CLI 或 Claude Code，客户端必须支持 `UserPromptSubmit` 的 `mcp_tool`。在长期保留的虚拟环境中安装，下面两条 install 命令按需选择。

```shell
python -m pip install "repopin[mcp] @ git+https://github.com/hhaotai/RepoPin.git"
repopin-agent install codex
repopin-agent install claude
```

也可以在 RepoPin 源码根目录执行 `python -m pip install ".[mcp]"`，再用 `repopin-agent install codex /path/to/repo` 指定目标。安装后重新打开目标仓库，按客户端要求审核服务和钩子。**Codex 需要信任项目，并在 CLI 的 `/hooks` 审核具体钩子**。信任前不会触发。Claude Code 按提示审核项目 MCP，在 `/mcp` 和 `/hooks` 查看。无需给助手永久写权限。项目路径、Python 环境或 REPOPIN_HOME 改变前，请先在原环境卸载。

|正常提问|会发生什么|
|---|---|
|「排查支付报错」|若没有匹配笔记，提醒助手在确认有复用价值后，用 `watch_claim` 保存一条非敏感诊断，最多三段依据，优先包含调用点。助手可能跳过或请求权限|
|「继续排查支付问题」|按关键词找候选，核对来源。提示相关任务编号和可能的变化行，建议助手用 `resume_task` 读原始依据，确认后再决定是否沿用|
|「把导航栏改成蓝色」|无匹配且无诊断意图时返回空对象，不附加记忆|

### 数据和限制

客户端将当前问题传给本机 MCP 服务。匹配使用前 4096 个字符，对照最近 50 条任务的标题、判断与引用路径，最多核对两条。单说「继续」时可退回最近一条。使用中英文词项，可能漏掉同义表达或命中无关记录。候选命中时会重新检查仓库，钩子超时设为 4 秒，服务未就绪或超时可能没有提示。没有外部模型调用。钩子不保存问题，也不把笔记正文、路径或源码拼到高优先级提示中。助手后续读取的内容可能发给客户端的模型供应商。普通对话、客户端自身的日志和记录策略仍由客户端管理。

安装器写入当前项目的 `.codex/config.toml`，或 Claude 的 `.mcp.json` 和 `.claude/settings.local.json`。它会合并本地配置，已有 TOML 需 Python 3.11+，JSON 将重新格式化。遇到 Git 已跟踪的目标文件、重定向路径或冲突服务时请改用下方临时启动器。机器路径通过本地 Git 排除规则隐藏。不会更改全局设置、自动授信或自动批准写入。不要强制提交这些配置。

卸载对应客户端后重开项目。本地笔记和 Git 排除规则保留。

```shell
repopin-agent uninstall codex
repopin-agent uninstall claude
```

本机用 Codex CLI 0.174.0 的 App Server 识别了项目钩子、连接 MCP 并直接调用了 `prompt_context`。未绕过信任，也未验证模型自动采纳。Claude 的配置已在临时目录生成和卸载，当前未验证其原生钩子触发。桌面端请核实对应版本的钩子支持。[Codex 官方钩子说明](https://learn.chatgpt.com/docs/hooks) · [Claude Code 官方钩子说明](https://code.claude.com/docs/en/hooks#mcp-tool-hook-fields)

## 只临时接入一个会话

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
