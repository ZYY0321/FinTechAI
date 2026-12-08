# P1a · 普查确认版主表（21）

日期：2026-12-08。段落含错 **当且仅当** 至少有一条主张属于普查 `program_right` 的 36 条。

材料：

- `/Users/zhangyingying/FinTechAI/回复/results/p1a/p_confirmed21_summary.json`
- `/Users/zhangyingying/FinTechAI/回复/results/j/vtool_hard_census20/summary.json`

## 1. P_confirmed 并排未确认版

| 写手 | P_confirmed | 95% CI | n_ans | 含确认错的段数 | P_未确认（旧） |
|---|---:|---|---:|---:|---:|
| gpt-6-astra | **0.030** | [见 summary] | 99 | 3 | 0.111 |
| gpt-6-sol | **0.022** | [见 summary] | 91 | 2 | 0.033 |
| opus-5-5 | **0.116** | [见 summary] | 69 | 8 | 0.203 |

**这是论文主表。** 每个正例都经独立仲裁（sol）确认。旧表因 arith 假报错虚高。

## 2. 确认错误类型（36 条全库；答案正确段上的子集见 summary）

| 类型 | n（36 中） |
|---|---:|
| period_error | 12 |
| unsupported | 11 |
| arith_error | 9 |
| scale_unit_error | 3 |
| entity_error | 1 |

答案正确段落里实际触发含错的标签（按模型）见 `err_types_on_ans_correct_paras`：astra 几乎只剩 unsupported；opus 仍有 period/arith/unsupported。

## 3. 每百词确认错误数

| 写手 | 确认硬错误 / 100 词 | 确认硬错误条数 | 词数 |
|---|---:|---:|---:|
| astra | 0.016 | （summary） | |
| sol | 0.007 | | |
| opus | 0.114 | | |

精确值见 `p_confirmed21_summary.json`。

## 4. 与 (b)

按 20/21：(b) 不写。
