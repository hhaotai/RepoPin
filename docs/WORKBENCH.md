# RepoPin 工作台

## 从一个真实的排查动作开始

碰到陌生项目里的负金额报错，第一步是判断异常发生在哪里。第二步是找出哪个调用者提供了这个金额。第三步是把支持判断的代码交给同事或编程助手。

Windows 用户可以双击仓库根目录的 `Demo.cmd`。工作台打开演示仓库后，点「试试优惠券排查」。也可以在输入框里粘贴下面的内容，按 Ctrl + Enter。

```text
19 元订单用了 30 元的固定金额券，checkout 调用 apply_coupon 后出错。
File "payments.py", line 4, in charge
ValueError: negative payable amount
```

1. 在支付层确认负数检查。不要直接把负数检查删掉。
2. 按 Ctrl + K 输入 `checkout`，查看运费在优惠前还是优惠后计算。
3. 打开关系图，沿导入名称跳到 `pricing.py`。固定金额券直接减去券面值，折后小计可以低于零。还需要向业务方确认券是否能抵扣运费、最低应付是多少。
4. 点击行号，按住 Shift 选择连续几行，加入证据。切换问题搜 `shipping` 时，已有证据仍然保留。在每段旁边写下待确认的问题。
5. 调整排序，选择排查、审查或接手项目，先预览再复制。按字符计的选择上限涵盖代码、路径、行号和备注，外层问题与任务说明另计。

## 在自己的仓库启动

需要 Git 和 Python，建议 Python 3.12。先在 RepoPin 源码根目录执行。Windows 下不必修改 PowerShell 执行策略。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[ui,languages,mcp]"
.\.venv\Scripts\repopin-ui.exe .\demo\shop
```

Windows 下把项目文件夹拖到 `RepoPin.cmd`。双击会用 Tkinter 弹出目录选择框。若 Python 缺少 Tk，可直接在命令中给出绝对路径。Linux / macOS 运行 `.venv/bin/repopin-ui /path/to/repo`。指定 `--no-browser` 只打印本机地址。终端 Ctrl + C 关闭服务。

工作台对一个目录建立进程内快照。修改磁盘上的文件以后点击「刷新索引」，没有改动的文件复用之前的解析结果。为避免同一份材料引用不同版本，刷新会清空旧的证据栏，请先导出。查询历史只在当前标签页内保留。

### 具体入口

|动作|建议入口|能拿到什么|
|---|---|---|
|只有一个函数名|Ctrl + K|名字相符的文件、符号定义、精确出现位置|
|有现成报错|问题框，Ctrl + Enter|候选文件、匹配原因、相关代码段|
|想了解一个陌生模块|源码 → 跳转符号 → 关系图|定义行及可能关联的文件|
|提交改动前自查|改动 → 差异，或只搜索有改动的文件|已跟踪文件相对 HEAD 的差异、未跟踪文件的新内容|
|不同问题的材料需要放在一起|证据清单|片段、行号、备注、顺序、Markdown 下载|
|在编辑器里操作|[VS Code](../editors/vscode/README.md)|右键定位、命令面板查找和跳转|
|让 Agent 读取|[MCP 配置](../README.md#给现有编程助手用)|检索、导航、改动和引用校验工具|

## 可选的模型分析

默认关闭。离线使用无需任何密钥。已有 Ollama 本地实例并安装了可用模型时，可配置其兼容接口。以下模型名仅作示例，命令不下载模型。

```powershell
$env:REPOPIN_BASE_URL = "http://127.0.0.1:11434/v1"
$env:REPOPIN_MODEL = "qwen2.5-coder:7b"
.\.venv\Scripts\repopin-ui.exe .\demo\shop --enable-ai
```

其他兼容 Chat Completions 的服务填写 HTTPS 基址和模型名，令牌通过进程环境变量 `REPOPIN_API_KEY` 提供。服务端不把密钥返回给网页。选择证据，点「AI 分析 · 先预览」。确认后，模型才会收到预览中的问题、任务、选中代码或差异、备注以及固定的结构化输出指令。这个操作可能产生费用。模型回答必须为每个判断提供本次材料的非空编号，点击编号可回到对应位置。编号有效并不保证推断正确。

## 边界

- 本机单用户、可信目录。只绑定 IPv4 回环地址，随机端口，同源请求使用会话随机值。不要通过反向代理对外开放。
- 默认最多 6,000 个文件、48 MiB 源文件总量、每文件 512 KiB。超过上限请打开更小的目录。目录、文件类型与排除规则见 [project.py](../repopin/project.py)。排除规则不能识别全部秘密。分享内容前请自行复核。
- Python 用 AST，JavaScript、TypeScript、TSX、Go、Java、Rust、C、C++ 用可选 Tree-sitter 语法包。Markdown、RST、SQL、CSS、HTML、Vue 以文本方式搜。未安装语法包时保留词法搜索。首版异常栈行号识别主要面向 Python。
- 图的边来自导入名或函数样式的同名引用与仓库内唯一名称定义的匹配，可能出现误连或遗漏。动态分派、重载、别名、作用域、多个同名符号都需要人工确认。
- Git 面板只展示索引内当前仍存在的文件。删除项、完整重命名历史、尚无 HEAD 的仓库不在首版范围内。精确搜索优先使用已安装的 rg，缺少 rg 时扫描内存中的文本。刷新前，工作区差异与实时搜索可能和旧快照不一致。
- 离线的单文件 HTML 报告包含完整查询和各组候选。工作台按选中范围导出 Markdown。两个入口分享的数据范围不同。
