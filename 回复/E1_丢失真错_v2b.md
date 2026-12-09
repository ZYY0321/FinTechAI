# v2b 丢掉的 1 条真错（29）

日期：2026-12-09。开发集 92 里 v2b 真错 35/36，丢掉的这一条。

## 身份

- uid：`opus-5-5|BLK/2015/page_124.pdf-2|8`
- 原文：`$560 million is scheduled for 2020 and thereafter`
- 普查标定：`who=program_right`，`error_type=period_error`
- 金标公式（普查）：`2020 and thereafter = 120 + 560 = 680 million`
- 表：`2020 → 120`，`thereafter → 560`（单位 million）

## 各门控标签

| 变体 | 标签 |
|---|---|
| V-tool | `arith_error`（硬报错，对） |
| v1i | `arith_error` |
| **v2b** | **`supported`**（漏） |

## 为什么漏

v2b 把句子读成「thereafter 行的 level = 560」，`focus.row_label=thereafter`，程序取到 560，判支持。

它漏掉了句中的时段合并：「2020 **and** thereafter」应对 2020+thereafter=680，而不是单独 thereafter。读句时把 period 约束收窄成单行 lookup，真错被圆成支持。

材料：`/Users/zhangyingying/FinTechAI/回复/results/e1/e1_ablation_census92.json`；复现见同 uid 的 `v2_verify_claim`（`v2_interpret_support`）。
