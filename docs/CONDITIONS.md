# 同一行改动，哪些历史判断值得先查？

RepoPin v0.6 为已有的证据复核增加一个可选问题。**如果原来的表达式在某个整数范围内产生结果，新赋值还能保持这条历史判断依赖的局部性质吗？** 当前只处理很窄的 Python 赋值变化，所有证据变更仍保留人工复核标记。

## 一个补丁，两份判断

[演示](../demo/handoff.py) 先通过 MCP 记录两笔订单，再只修改临时副本中的一行。

```diff
- total = apply_coupon(total, coupon)
+ total = max(0, apply_coupon(total, coupon))
```

把原表达式正常返回的整数记为 x。新赋值等于 max(0, x)。两个任务都关心赋值结果能否保持原值。

|任务|保存判断时给定的范围|局部推导|仍要核实|
|---|---|---|---|
|19 元商品减 30 元券|x = −11|出现反例，旧值 −11，新值 0|按示例另有 8 元运费，网关参数应从 −3 变为 8，不能据此声称实际支付成功|
|100 元商品减 30 元券|0 ≤ x ≤ 1000，涵盖示例中的 70|该范围中的每个整数都满足 max(0, x) = x|原价免邮规则、输入和支付行为仍需单独核对|

第二个区间是演示者指定的考察范围，1000 并非该项目的业务限制。两条假设都没有通过程序分析自动证明。即使局部性质保持，外层判断也可能由于别处的变化而失效。

## 如何使用

安装 `python -m pip install ".[mcp,ui,reasoning]"`。打开 `Handoff.cmd` 或从源码根目录执行 `python -m demo.handoff`。也可让装有 RepoPin MCP 的助手在**代码变更前**调用 `watch_claim`。以下请求以尚未加下限的演示仓库为准。

```json
{
  "title": "固定券结算时是否保留原折后小计",
  "claim": "若定价函数返回 0 到 1000 的整数，结账函数保留这个值。",
  "locations": ["checkout.py:5-9", "pricing.py:5-8"],
  "condition": {
    "path": "checkout.py",
    "line": 8,
    "low": 0,
    "high": 1000,
    "op": "==",
    "value": "old"
  }
}
```

- `low` 和 `high` 约束的是**原赋值右侧表达式的结果**。上下界均包含。它们不是商品价格、行号或概率。无法给出可靠界限时请省略 condition。
- `op` 支持 ==、!=、<、<=、>、>=。`value` 为一个整数或 `"old"`。例如原结果范围为 −20 到 −1 时，`op="<", value=0` 表达“结果仍为负数”。原性质需覆盖整个给定范围，否则拒绝保存。
- `save_checkpoint` 也可在一条直接引用该行的判断中附带 condition。当前每个任务版本至多一条。条件通过 MCP 录入，工作台负责显示。普通工作台完整重存不会继承条件，`revise_task` 改写对应判断时需重新提供条件，否则会在 `cleared_conditions` 列出被移除的条件。
- 修改代码后调用 `review_impact` 或 `resume_task`。助手应将 `local_check` 和原来的 `status` 分开读取。旧记录缺少条件时仍走原有的证据复核流程。

## 实现和逻辑

1. [memory.py](../repopin/memory.py) 用片段指纹和显式判断依赖找出受影响的任务。保存条件时额外记录变量名、旧表达式 AST 摘要、赋值行之外的文件摘要和结构化条件。数据库不增加原始源码缓存。
2. [conditions.py](../repopin/conditions.py) 检查当前位置和周围代码。只有新表达式中旧表达式的 AST 恰好出现一次，外层由允许的整数常量、正负运算和二元 min/max 组成时，才将旧表达式抽象为整数 x 并构造新表达式 f(x)。不导入、不执行目标项目。
3. 令 D 为给定整数区间，P 为保存的比较关系。利用 [Z3](https://github.com/Z3Prover/z3) 查找满足 **x ∈ D 且 ¬P(f(x), x)** 的 x。若有解则返回 `counterexample` 和旧值、新值，另查是否还存在满足性质的输入。若无解，返回 `preserved`。如果文件上下文改变、无法翻译、求解超时或没有安装求解器，返回 `unknown`。每次求解超时设为 150 ms。
4. 工作台和 MCP 在当前页优先列出有局部反例的任务。所有依赖变化和下游推断仍保留 `review`。求解器不会把假设升级成运行证据。

**可信边界**。假设执行能到达这一行，旧表达式正常返回普通整数，min 和 max 采用标准内置含义。单行赋值所在文件若有其他改动会保守放弃。其余文件、运行环境、别名、动态分派、浮点数、重载和自然语言结论的翻译正确性均不在证明范围内。数值范围由调用者负责确认，可能本身就是错的。反例不保证存在一笔真实交易能触发它。

## 和已有工作的关系

|可核对的工作|可以直接借鉴的能力|RepoPin 选择继续追问的内容|
|---|---|---|
|[MemTrace §3.3 与附录 A.3](https://arxiv.org/html/2610.04838v3) · [实现](https://github.com/Homy-Xu/MemTrace)|检查历史证据的来源条件、实体关联和替换关系，按预算恢复。作者区分了策略触发的失效与经独立验证的语义错误|当已经触发复核时，同一处改动对不同条件下的局部性质是否有不同影响|
|[PACMI](https://arxiv.org/abs/2610.05732) · [Planfence](https://arxiv.org/abs/2609.03340)|依赖传播、派生输入版本、交接后的重新规划|为具体判断附上可核对的数值反例，区分“依据变化”和“性质被违反”|
|[SourceTether](https://github.com/abheeshtroy/sourcetether) · [Verified Repo Memory](https://github.com/cognitivemyriad/mcp-verified-repo-memory)|声明级 AST 指纹、引用核验及 MCP 记忆服务|语法变化后，继续检查选定性质，无法分析时仍提示补读|
|[SymDiff](https://www.microsoft.com/en-us/research/publication/symdiff-a-language-agnostic-semantic-diff-tool-for-imperative-programs/) · [CrossHair diffbehavior](https://crosshair.readthedocs.io/en/latest/diff_behavior.html)|语义差异、等价性检查和反例搜索本身已有成熟先例|将历史判断里的适用范围作为查询约束，结果回到跨任务复核排序和交接|

这是一个工程原型与待检验的研究假设。尚未证明优于人工规则、模型直接读 diff 或现有记忆系统。最重要的比较是保持模型、改动和补读预算一致，观察有无条件信息时，助手是否更少沿用错误结论，同时仍能保留正确判断。
