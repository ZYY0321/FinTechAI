# V-tool：12 条硬错误全审 + supported 80（15）

日期：2026-12-08。独立仲裁：`gpt-6-sol`。材料：`/Users/zhangyingying/FinTechAI/回复/results/j/vtool_census15/summary.json`

## 硬错误全量普查（n=12）

| who | n |
|---|---:|
| program_right（V-tool 报错正确） | 2 |
| judge_right（假报错，主张其实对） | 10 |
| **程序对比例** | **2/12 = 16.7%** |

## 假通过臂（supported 80）

| | |
|---|---|
| both_wrong（真假通过） | **0 / 80 = 0%**（≤7% 达标） |
| who 分布 | judge_right 79，program_right 1 |

注：仲裁提示词在 false_pass 臂里仍偶发 `judge_right`；按 15 口径只计 `both_wrong` 为假通过 → 0%。

## 与探针 A 合读

- A：已知真错上召回 1.2%，假通过（supported）80.9%
- 普查：稀有硬错误里多数是假报错（10/12）
- 假通过臂 0%：在「V-tool 已判 supported」的样本上，sol 也几乎不翻案——与 A 的「真错被标 supported」并不矛盾，只说明 **两侧都偏「放行」**

**仍不重判全量。** 等探针 B 与远端换方案。
