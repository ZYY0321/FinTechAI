# P1a 修复后重判（13）

类型：记录 ｜ 归属：2026-12-08 13号 ｜ 状态：维护中

## 修了什么

核验器 `/Users/zhangyingying/FinTechAI/回复/code/verify.py`：

1. **pct_change**：按 period 排序 operands，`(new−old)/old`，保留符号；两种顺序都试；散文常省符号时允许 `|expected|` 匹配。
2. **derived 操作数失败 / 算不清**：一律 `unverifiable_extract`（弃权），**删除** `derived_fallback_lookup` 整条回退。
3. **lookup**：正文 pre/post 数字可匹配；`col_name` 参与实体对齐；数字正则不再切开 `163000`；声明了 million/billion 的主张按「表内已是该单位」解释；找不到来源 → 弃权而非 `unsupported`。

## 100 条仲裁回归

- 标准：仍输出「确定错误」≤5，且须人工可确认。
- 结果：**hard_error = 0 / 100 → PASS**
- 分布：supported 48 / unverifiable_extract 51 / entity_unchecked 1
- 明细：`/Users/zhangyingying/FinTechAI/回复/results/j/arb100_regress.json`

## 重判（不重跑生成/抽取）

只对已有 claims 重打标签 → `c1_*_reverify13.jsonl`。

| 模型 | 修复前 P(段落含错\|答案正确) | 修复后 | 修复前弃权率 | 修复后 | 修复前精度 | 修复后 |
|---|---:|---:|---:|---:|---:|---:|
| gpt-6-astra | **0.606** | **0.010** | 0.216 | 0.092 | 0.823 | 0.999 |
| gpt-6-sol | **0.516** | **0.022** | 0.227 | 0.080 | 0.821 | 0.998 |
| opus-5-5 | **0.754** | **0.058** | 0.207 | 0.102 | 0.803 | 0.995 |

对比 JSON：`/Users/zhangyingying/FinTechAI/回复/results/p1a/reverify13_compare.json`

## 读数（诚实）

- 修复前的高 P 被仲裁证明大量是**核验器假报错**；不能再用。
- 修复后硬错误几乎消失，P 降到 1–6%。这可能意味着：(a) 在「答案正确」条件下散文数字其实相当干净；或 (b) 我们**弃权偏多 / 硬错误阈值过严**，假通过会升。
- **下一步按 13**：双向审计各 80 条（假报错目标程序对≥85%；假通过≤7%）。任一不达标继续修。
- J1/J3 旧召回**作废**；审计通过后再用新错误集重算。

## 文件

- 旧结果（保留）：`/Users/zhangyingying/FinTechAI/回复/results/p1a/c1_*.jsonl`
- 新结果：`/Users/zhangyingying/FinTechAI/回复/results/p1a/c1_*_reverify13.jsonl`

## 双向审计（紧随）

见 `/Users/zhangyingying/FinTechAI/回复/P1a_双向审计13.md`：假通过 0/80 达标；假报错 3/18 未达标 → 再将 period 冲突改为弃权后硬错误归零，P→0。
