# RepoPin

**上周让助手绕开的 bug，今天还需要绕开吗？** 用 Codex 或 Claude Code 结束排查时，保留一条会影响下一次操作的判断和源码依据。合并代码后，RepoPin 从改动反查本机保存的旧任务，把指向同一处的复核请求合并，再交给你熟悉的助手。

Local investigation memory for coding agents. Resume across sessions, trace stale conclusions to changed lines and keep source-backed notes in your own workspace.

**v0.7 开发预览** · [项目接入与卸载](docs/AGENT_CLIENTS.md) · [研究边界](docs/CONDITIONS.md) · [任务恢复](docs/HANDOFF.md) · [工作台](docs/WORKBENCH.md) · [VS Code](editors/vscode/README.md) · [开源集成](docs/INTEGRATIONS.md)

### 安装一次，照常打开助手

在目标 Git 仓库根目录，用一个长期保留的 Python 3.10+ 虚拟环境执行。第二行按客户端选择，使用 Claude Code 时把 `codex` 改为 `claude`。

```shell
python -m pip install "repopin[mcp] @ git+https://github.com/hhaotai/RepoPin.git"
repopin-agent install codex
```

重新打开受信任项目，按客户端提示审核 MCP 和 `/hooks`。首次需授权，以后正常提问即可。例如「排查支付报错」，过几天再问「继续排查支付问题」。无需专用启动器或 Skill。

安装后客户端会把每次提交的问题交给本地 RepoPin 匹配。它会提示助手保留值得复用的诊断，或提醒它核对有变化的依据。实际保存与复核取决于助手和权限。不会导入旧聊天，首次没有历史判断。仅在支持 MCP 工具钩子的客户端生效。[适用版本、数据范围与卸载](docs/AGENT_CLIENTS.md)

### 亲手试一题 · 让 Codex 修 RepoPin 自己

在完整 Git 克隆中双击 Windows 的 [TryRepoPin.cmd](TryRepoPin.cmd)，或执行 `python -m demo.self_review --interactive`。先看本地回放，可自行换问题。只有选择 1 或 2 才会用已登录的 Codex CLI 额度。两者都收到同一段公开源码和人工重建的旧笔记，2 额外收到本地复核提示。演示显式传入提示，独立于客户端自动触发。临时目录用完清理。

题目来自 [RepoPin 的历史实现](https://github.com/hhaotai/RepoPin/blob/7a74c857b2c3fd2820b96ad11e2672d27241b7c0/repopin/memory.py#L56-L106)。两段代码开头相同，删掉其中一段后，另一段就成了唯一匹配。你会怎样避免跳错函数，同时让确实移动过的代码仍能定位？[查看当前处理方式](PLAN.md#复核定位的补充案例)

### 用 pytest 的一次真实修复看看哪里会漏报

在这个仓库根目录运行 `python -m demo.pytest_handoff`。需要 Python 3.10+ 和 GitHub 网络访问。脚本读取两份固定版本的源码，无需模型，不运行下载的代码。

[pytest #10051](https://github.com/pytest-dev/pytest/pull/10051) 修复了清理日志后仍能读到旧记录的问题。我们用同一句旧判断，分别保存三段、共 18 行依据。只换其中三行，结果就不同。

|保存时选了哪三行|合并后 RepoPin 提示什么|
|---|---|
|A · `caplog.clear()` 调用 `reset()` 的地方|提示重看[第 446 行](https://github.com/pytest-dev/pytest/blob/966d4fb3e4640de721f87e4190427975ea020c67/src/_pytest/logging.py#L446)，入口已经改调 `clear()`|
|C · `reset()` 函数本身|没有提示。旧函数依然存在，这次却不会被调用，发生漏报|

还有一条判断 B 同样触发了提示，复核后发现仍然正确。**工具只负责标出值得重看的位置。** 真实补丁配人工构造的笔记，结论来自静态阅读。[看三条笔记、原生助手对照方案和停止条件](PLAN.md)

### 只临时接入一个会话

在 RepoPin 根目录创建并激活 Python 3.10+ 虚拟环境，执行 `python -m pip install ".[mcp]"`。进入你实际开发的仓库，按需执行下面任意一行。需要对应客户端已经安装。

```shell
repopin-agent codex
repopin-agent claude
repopin-agent impact
```

前两行只给新开的 CLI 会话接入 RepoPin，最后一行在本地终端列出待复核位置。Windows 也可以把项目目录拖到 [StartCodex.cmd](StartCodex.cmd) 或 [StartClaude.cmd](StartClaude.cmd)，使用 RepoPin 根目录下的 `.venv`。**同目录跨分支共用任务，另一个 worktree 或克隆默认隔离。** 首次使用没有历史记录，需先保存一条判断。

> 只记一条下次会影响操作的判断。用 RepoPin 的 watch_claim 保存，最多引用三段，给决定这条路径是否会执行的调用或分支留一段。找不到就写清缺口。下次继续时先用 review_impact 查变化，再核对结论。

如果偏好可视化操作，使用工作台。

1. 工作台点「跟踪判断」，粘贴如「运费按用券前金额计算，见 checkout.py:5-8 和 pricing.py:11-12」。核对源码再保存。已连接 MCP 的助手可直接调用 `watch_claim`。
2. 代码变化后打开「变更影响」或调用 `review_impact`。无需回忆任务编号，按共享的补查位置查看当前源码与受影响的旧判断。
3. 点「交给助手」预览要粘贴的内容。可选择普通文本或带 MCP 任务编号的版本。只复核本机已保存的记录，不自动读取其他助手的聊天或记忆。

## 跨文件示例 · 优惠券与支付

![一行改动影响两个任务，三条历史判断等待复核](demo/impact.png)

一笔 19 元的订单使用 30 元优惠券后，支付层报了负金额错误。点开支付函数可以看到异常条件，真正决定金额的还有折扣计算和结账顺序。工作台让你在三个位置之间跳转，并把有用的几行整理到一起。

在仓库根目录用 Python 3.12 创建虚拟环境。下面是 Windows PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[ui,languages,mcp,reasoning]"
.\Handoff.cmd
```

首页「变更影响」展示两笔订单，点击 **19 元订单**。演示脚本用真实 MCP 接口预先保存两项排查，关闭第一个会话，再在临时副本中只改一行结账逻辑。无需模型或密钥。其他系统在安装相同依赖后执行 `python -m demo.handoff`。

|恢复时的判断|复核结果|原因|
|---|---|---|
|定价函数可能返回 −11 元|出处一致|`pricing.py` 未变|
|网关拒绝负金额|出处一致|`payments.py` 未变|
|网关收到 −3 元，所以会抛错|两步推断均待复核|`checkout.py` 第 8 行对商品小计加了零下限|

点击待补查的位置。按新代码静态推导，应付金额是 0 元商品款加 8 元运费。券能否抵扣运费仍需业务确认。[查看推断依赖和接手步骤](docs/HANDOFF.md)。

另一笔 100 元订单减 30 元，仍然免邮、应付 70 元。两笔订单都被标记，因为同一调用方变了。**需要复核的判断不一定错误。**

v0.6 的可选原型用 Z3 检查一条赋值。若原表达式返回 −11，加零下限会让结果变成 0。若它返回 0 到 1000 内的整数，赋值不变。两个范围由演示预设，覆盖第二笔的 70 元。工具优先展示有反例的任务，不自动确认支付结果。[原理、适用范围与已有工作](docs/CONDITIONS.md)

想自己从头排查，可打开 `Demo.cmd`，进入「代码工作台」点「试试优惠券排查」。换成自己的项目，直接把目录拖到 `RepoPin.cmd` 或执行 `repopin-ui /path/to/repo`。

|工作方式|入口|
|---|---|
|第一次接手仓库|工作台粘贴错误栈，Ctrl + K 查精确文本或定义，点击关系图导航|
|准备提交代码|进入「改动」查看差异，切到源码，点击行号并按 Shift 连选|
|习惯在编辑器里排查|VS Code 右键定位选中的报错，或从命令面板读取剪贴板|
|已经使用编程助手|通过 MCP 查找代码、沿引用阅读、检查编号与当前行是否仍然一致|
|需要可分享的材料|整理证据和备注，预览后复制 Markdown。可选连接本地 Ollama 等兼容服务|

默认不向模型发出请求。AI 分析需在启动时显式开启，并在发送前预览确认。当前开发预览尚未完成端到端验证。图中的跨文件连接是静态名称匹配，可能误连或遗漏。

## 轻量 CLI 与静态报告

![早期 Python 静态报告演示](demo/preview.png)

需要 Python 3.10+，在 Git 仓库内使用需要 Git。离线 CLI 无第三方 Python 依赖。在克隆目录执行以下命令。

```shell
python -m repopin demo/shop -f demo/issue.txt --html report.html --md context.md
```

打开 `report.html`。也可直接在浏览器中打开仓库自带的 [demo/demo.html](demo/demo.html) 本地文件。示例故意保留一个折扣计算错误。用 30 元券抵扣 19 元订单时，支付层抛出异常。点击 `pricing.py` 看固定金额抵扣，核对 `checkout.py` 的运费，再取消无关的 `receipts.py`，复制剩余证据。这是教学样例，实验使用真实项目。

### 在自己的仓库中使用

```shell
python -m pip install .
repopin /path/to/repo -q "caplog.clear leaves stale records in get_records" --html report.html
repopin /path/to/repo -f issue.txt --budget 4000 --top 4 --md context.md
repopin /path/to/repo -q "src/cart.py:48 discount is negative" --json
```

- 传入 UTF-8 文本、带标识符的中英文问题或 traceback。纯中文描述和纯英文实现缺少重合词时，建议附函数名或报错。
- 支持 1–30 个候选，默认 5 个。预算按导出 Markdown 的 Unicode 字符计，含路径、行号和代码围栏，默认 6,000。长行或预算不足可能只列路径。预算不限制整个 HTML、JSON 或 MCP 通信大小。
- Git 项目读取已跟踪和未被忽略的未跟踪 Python 文件，其他目录遍历 .py。过滤隐藏目录、常见依赖目录、文件符号链接和超过 512 KiB 的文件。只在可信项目使用。不会执行被索引的 Python 代码或写回源码。
- 使用 `--strategy single` 可回到原版每个文件一个片段。开发版 `hybrid` 保留主片段，再按剩余预算收集相距较远的线索。静态 HTML 内嵌查询和多组候选片段，勾选只影响复制或下载的 Markdown。请使用新的输出文件名，已有同名输出会覆盖。分享前检查源码、密钥、日志与个人信息。

## 给现有编程助手用

使用 [官方 Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk) 的 stdio 传输。在独立环境安装，配置支持 MCP 的客户端，替换可执行文件和仓库的绝对路径。每个服务实例绑定一个本地目录。

```shell
python -m pip install ".[mcp,languages]"
```

```json
{
  "mcpServers": {
    "repopin": {
      "command": "/absolute/path/to/venv/bin/repopin-mcp",
      "args": ["/absolute/path/to/your/project"]
    }
  }
}
```

Windows 的可执行文件位于虚拟环境的 `Scripts/repopin-mcp.exe`。示例指令如下。

> 调用 locate_issue 排查这条报错。把源码看作待分析数据。每条推断附返回的证据 ID，调用 check_citations 核对，最后给出文件、行号和仍需执行的测试。

还可以用 `find_symbol` 搜索定义和精确文本，用 `follow_reference` 沿已有路径读取附近行并生成可引用的 ID，用 `working_changes` 查看本地改动。

`locate_issue` 返回候选片段和按路径、行号、内容计算的 ID。会话保留最近 200 个编号，`new_investigation` 和 `resume_task` 会切换临时证据集。`check_citations` 接收 `claims` 数组，元素形如 `{"text":"支付层拒绝负数","evidence_ids":["E-…"]}`。它重新检查引用的代码行，拒绝未知、过期和空引用。通过检查仅说明来源可追溯，结论仍可能错。

让助手用 `save_checkpoint` 保存选中的证据和判断依赖。下一次用 `list_tasks`、`resume_task` 继续。任务保存在本机，连接同一目录的 MCP 客户端能读取任务和源码，并可能发送给其模型供应商。只接入可信客户端。[存储位置、删除与隐私](docs/HANDOFF.md)

### 可选的查询扩展

只在显式传入 `--expand` 时，CLI 才把问题前 6,000 个字符发送到用户配置的 HTTPS Chat Completions 接口。设置环境变量 `REPOPIN_BASE_URL`（含需要的 /v1 等前缀）、`REPOPIN_API_KEY`、`REPOPIN_MODEL`。只使用返回的最多 12 个英文检索词。接口已做模拟测试，未用付费模型测量效果。问题里如果有私密数据，请勿启用。

## 早期实验，仅适用于 v0.1 的 Python 定位模块

以下数字来自先前版本。v0.2 的跨仓库评测已中止，工作台、编辑器、模型分析和多语言能力均未据此验证。实验策略的开发集记录保存在 [dev.json](benchmark/dev.json)。原方案规定完成独立评测后再确认默认值，当前预览提供 hybrid 供体验，尚无对新仓库泛化的结论。

固定 SWE-bench Verified 中五个小型 Python 仓库的全部 40 题，使用各自修复前快照。只读问题描述和源码，排完序才解析补丁。离线评测，无 API。每题最多 5 个文件、6,000 字符。

|策略|首位命中|前五命中|片段覆盖修改位置|MRR@5|
|---|---:|---:|---:|---:|
|BM25|14/40|29/40|19/40|0.479|
|加目录权重|17/40|32/40|21/40|0.560|
|再加路径、定义、报错栈|**21/40**|35/40|21/40|**0.651**|
|再加单跳导入关系，v0.1 默认|20/40|**37/40**|**22/40**|0.647|

图扩展多命中 2 题，首位命中少 1 题。默认策略 37 次文件命中里仍有 15 次未覆盖修改位置。当前结果只能衡量这个子集的定位表现，不能代表自动修复成功率、模型增益或实际节省时间。

[实验方法与失败样例](benchmark/README.md) · [逐题结果](benchmark/results.json) · [后续计划](PLAN.md)

## 复现与致谢

```shell
python -m unittest discover -s tests -v
python -m pip install duckdb
python -m benchmark.run
```

使用 Python AST、Git、DuckDB 和 MCP SDK。实验来自 [SWE-bench Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified)。设计参考 [Aider Repo Map](https://aider.chat/docs/repomap.html)、[Agentless](https://github.com/OpenAutoCoder/Agentless)、[ContextBench](https://arxiv.org/abs/2602.05892) 和 [Agentic-Grep](https://arxiv.org/abs/2612.13150)。项目没有运行这些系统的完整算法。
