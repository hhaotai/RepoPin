# RepoPin · 合并代码后，旧的排查结论还靠得住吗？

**目标用户**是在同一个仓库并行处理几个问题，合并上游改动后会回到旧任务的开发者。最值得保护的一句话往往是「这个接口有问题，暂时绕开」。几周后问题已修复，助手仍可能照着旧建议写代码。

**最小交互**是在排查结束时让现有助手保存一条有代价的判断。按项目安装并授权后，提交问题时由 `prompt_context` 在本地筛查相关记录，提示助手核对变化。也可用 `review_impact` 手动跨任务复核。助手是否采纳取决于模型和权限，没保存的判断不会自动出现。[接入现有助手](docs/AGENT_CLIENTS.md)

## 一次真实改动

[pytest #9877](https://github.com/pytest-dev/pytest/issues/9877) 记录了日志清理后两个接口读到不同内容的问题。[PR #10051](https://github.com/pytest-dev/pytest/pull/10051/files) 于 2022 年 7 月合并。下面复用该 PR 的真实代码，三条笔记是为讲清机制人工重建的。它们不来自用户的聊天记录。

在 RepoPin 源码根目录执行 `python -m demo.pytest_handoff`，Python 3.10+ 即可。[脚本](demo/pytest_handoff.py) 从 GitHub 下载修复前后同一个文件，校验 SHA-256，在临时目录中保存笔记、换文件并重新打开本地数据库。只读源码，结束后清理临时目录。无需 API Key。离线时可加 `--offline DIR`，目录放两份原始文件，命名为 `pytest-logging-<完整提交哈希>.py`。

设在 call 阶段刚写入一条日志，调用 `caplog.clear()`，尚未写入下一条。

|旧笔记|RepoPin 的实际输出|根据上游代码人工复核|
|---|---|---|
|A · `get_records("call")` 仍读到清理前的日志|待复核，提示第 446 行|应修订。现在能观察到清空，旧的绕行建议已失去这一依据|
|B · 此时 `caplog.records` 为空|待复核，同一位置|可保留。换一张空列表和原地清空都满足这个观察|
|C · 与 A 逐字相同，把旧 441–443 行的调用换成旧 344–346 行的实现|没有提醒|**漏报**。旧函数仍存在，访问它的路径已变|

**为什么会这样？** 旧版[入口](https://github.com/pytest-dev/pytest/blob/aa55975c7d3f6c9f6d7f68accc41bb7cadf0eb9a/src/_pytest/logging.py#L441-L443)调用 [reset](https://github.com/pytest-dev/pytest/blob/aa55975c7d3f6c9f6d7f68accc41bb7cadf0eb9a/src/_pytest/logging.py#L344-L346) 换了列表。[阶段开始时保存的引用](https://github.com/pytest-dev/pytest/blob/966d4fb3e4640de721f87e4190427975ea020c67/src/_pytest/logging.py#L700-L703) 仍指向旧列表。[两个读入口](https://github.com/pytest-dev/pytest/blob/966d4fb3e4640de721f87e4190427975ea020c67/src/_pytest/logging.py#L391-L412) 分别读阶段记录与当前 handler。新版[第 446 行](https://github.com/pytest-dev/pytest/blob/966d4fb3e4640de721f87e4190427975ea020c67/src/_pytest/logging.py#L444-L446) 改成调用[原地清空](https://github.com/pytest-dev/pytest/blob/966d4fb3e4640de721f87e4190427975ea020c67/src/_pytest/logging.py#L343-L349)，两个入口又能看到相同的变化。PR 中也有维护者合入的相应断言。此处没有运行 pytest。

**改进和边界**。初次回放跳到旧第 441 行，展示了无关代码。现在完整片段匹配失败时，若至少三行的片段在新文件中仍有唯一的前两行组合，就从那里寻找首个差异。它只提供导航提示，可能指错位置。C 的漏报仍存在。这个单文件案例不证明跨文件理解，也不适用于[整数表达式求解](docs/CONDITIONS.md)。

## 只验证一个改进

**在同样的引用预算下，保存时给关键调用留一个位置，能否减少接手时照搬错误建议？** A 和 C 都引用三段共 18 行，共享读取处和阶段初始化处，只替换一段三行的引用。两组根据已知补丁构造，未验证助手能否在看到未来改动前选对位置。行数相同也不代表模型 token 数相同。

- 已有工作包括 [MemTrace](https://arxiv.org/html/2610.04838v3) 的仓库状态复核、[SourceTether](https://github.com/abheeshtroy/sourcetether) 的代码结构核验和 [Verified Repo Memory](https://github.com/cognitivemyriad/mcp-verified-repo-memory) 的引用复查。现有实现复用 Git、SQLite、[MCP SDK](https://github.com/modelcontextprotocol/python-sdk) 和本地行指纹。前面三项是研究参照。没有证据表明这个思路是首创。
- 先试一句交接指令。「只记一条下次会影响操作的判断。最多引用三段代码，留一段给决定这条路径是否仍会执行的调用或分支。找不到时写清缺口。」现有 `watch_claim` 就能保存。它会建议部分外部调用位置，无法穷举依赖。此指令依赖助手选择，效果尚未验证。
- 最强的简单替代是让原生助手读历史笔记和 Git diff。单个已知问题直接这样做即可。RepoPin 值得验证的场景是已经忘记哪些旧任务涉及本次改动，或换了助手。不要把人工解读补丁算成程序自动判断。

## 何时继续，何时停

1. 先请 5 位经常切任务的开发者回忆最近一次真实返工。在演示前问清旧建议、后续改动、现有办法和多花的时间。只收经同意的匿名信息。
2. 在有实际改动的后续任务中，给原生助手和接入 RepoPin 的助手同样的笔记、diff、模型与阅读预算。再单独比较普通取证和保留调用点的取证。记录误用旧判断、误弃有效判断、没法判断，以及保存加复核的总时间。让人依据实际补丁和行为独立核对结果。
3. 建议至少 3 人能举出近一个月的具体经历，且至少 2 人在第二次真实改动后未经提醒主动复用，才继续投入。若原生助手同样可靠且总耗时更短，或无人愿意保存，停止扩展产品。样本只用于取舍，尚未开展真人访谈。

当前冻结新前端、训练、批量评测与更多客户端。若有真实复用且漏报集中在调用路径上，再考虑接入已有的语义引用工具。
