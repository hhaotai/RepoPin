# 集成与工程取舍

## 哪些组件可以直接复用

|上游项目|接入位置|用途与降级|
|---|---|---|
|[Git](https://github.com/git/git)|project.py、search.py|遵循版本控制与忽略规则，读取状态和差异。非 Git 目录用本地遍历|
|[ripgrep](https://github.com/BurntSushi/ripgrep)|Project.literal|按固定文本、已索引路径查行号，消费 JSON 流。缺失时用 Python|
|[Tree-sitter](https://github.com/tree-sitter/py-tree-sitter)|symbols.py|加载各语言语法包找定义。Python 用标准库 AST|
|[Starlette](https://github.com/Kludex/starlette)、[Uvicorn](https://github.com/Kludex/uvicorn)|workbench.py|回环 HTTP 接口、静态资源与本机交互|
|[Cytoscape.js](https://github.com/cytoscape/cytoscape.js)|static/app.js|绘制可点击的文件关系图，保留文字导航|
|[Highlight.js](https://github.com/highlightjs/highlight.js)|static/app.js|本地给源码着色，不将仓库内容发往 CDN|
|[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)|server.py|工具定义、入参解析与 stdio 协议|
|[SQLite](https://sqlite.org/)、Python graphlib|memory.py|本地版本记录、并发写入检查、依赖排序和循环检测|
|[VS Code API](https://github.com/microsoft/vscode)|editors/vscode|原生 QuickPick、命令面板、编辑器选择与位置跳转|
|[HTTPX](https://github.com/encode/httpx)、[Ollama](https://github.com/ollama/ollama)|assistant.py|用户确认后向本地或指定服务的兼容端点提交选中资料。Ollama 需另行运行|
|[DuckDB](https://github.com/duckdb/duckdb)、[scikit-learn](https://github.com/scikit-learn/scikit-learn)|benchmark/|历史数据与排序原型使用的可选依赖，工作台运行时不需要|

## 工作流

```mermaid
flowchart LR
    G[Git 文件列表] --> S[只读快照]
    S --> D[AST 和 Tree-sitter]
    S --> R[ripgrep 精确查找]
    D --> Q[问题定位与片段分配]
    D --> F[符号关系]
    Q --> W[本地工作台]
    F --> W
    R --> W
    W --> P[用户选择、排序和备注]
    P --> E[Markdown]
    P -->|显式确认| A[兼容模型接口]
    Q --> M[MCP 工具]
    Q --> V[VS Code 位置跳转]
    M --> C[引用与当前行复核]
    P --> T[SQLite 任务版本]
    M --> T
    T --> H[重新定位与判断复核]
    S --> H
    H --> W
    H --> V
    H --> M
```

工作台持有项目快照，搜索与跳转只接受当前索引内的相对路径。Git 子进程接收参数数组。模型输出不能触发命令执行。VS Code 走一次性标准输入进程，MCP 和工作台各自维护进程内索引。三个入口通过同一用户目录共享已保存的任务。临时查询和未保存清单仍按会话隔离。超大仓库与连续重复查询的延迟尚未测量。

## 前端依赖许可

两个浏览器依赖随源码提供以便断网使用，取自 npm 发布包，下载时依据 registry 的 SHA-512 integrity 校验。保留原始许可。

- cytoscape 3.33.1，MIT，[许可](../repopin/static/vendor/cytoscape.LICENSE.txt)。
- @highlightjs/cdn-assets 11.11.1，BSD-3-Clause，[许可](../repopin/static/vendor/highlight.LICENSE.txt)。

其余依赖由用户环境、系统工具或包管理器提供，保留各自的许可。项目没有将 Aider、Agentless 或 SWE-bench 的整套代理封装进应用。
