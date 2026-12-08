# P1a · V-tool 全量重判（16/17 交付）

日期：2026-12-08。只重判主张、不重生成。V-tool=`gpt-6-astra` + 程序判等。规则对照=`reverify13`。

材料：

- `/Users/zhangyingying/FinTechAI/回复/results/p1a/c1_gpt-6-astra_vtool16.jsonl`
- `/Users/zhangyingying/FinTechAI/回复/results/p1a/c1_gpt-6-sol_vtool16.jsonl`
- `/Users/zhangyingying/FinTechAI/回复/results/p1a/c1_opus-5-5_vtool16.jsonl`
- `/Users/zhangyingying/FinTechAI/回复/results/p1a/vtool16_summary.json`

## 1. 头条：P(段落含错 | 答案正确) 并排

| 写手 | V-tool P | 95% CI | n_ans | 规则(13) P | 答案正确率 | 精度 | 弃权率 |
|---|---:|---|---:|---:|---:|---:|---:|
| gpt-6-astra | **0.111** | [0.051, 0.172] | 99 | **0.000** | 0.495 | 0.988 | 0.096 |
| gpt-6-sol | **0.033** | [0.000, 0.077] | 91 | **0.000** | 0.455 | 0.992 | 0.094 |
| opus-5-5 | **0.203** | [0.116, 0.304] | 69 | **0.000** | 0.345 | 0.977 | 0.092 |

读数：规则版收紧后硬错误归零（P=0）；V-tool 在答案正确段落上重新给出非零但克制的含错率。精度都很高，弃权约 9%。

## 2. 答案正确段落里的错误类型（V-tool）

计数为单位：出现在 `error_labels` 里的标签（一段可多条）。

| | arith | unsupported | period | scale_unit | entity |
|---|---:|---:|---:|---:|---:|
| astra | 11 | 5 | 0 | 0 | 0 |
| sol | 1 | 1 | 1 | 0 | 0 |
| opus | 11 | 2 | 3 | 0 | 0 |

全库标签分布见 `vtool16_summary.json` → `labels`。

## 3. 每百词错误数 & 主张密度

| 写手 | 主张 / 100 词 | 硬错误 / 100 词 | 总主张 | 总词数 |
|---|---:|---:|---:|---:|
| astra | 7.42 | 0.079 | 2258 | （summary） |
| sol | 7.95 | 0.054 | 2190 | |
| opus | 10.14 | 0.208 | 2581 | |

## 4. 覆盖率 ≥0.8 敏感性

| 写手 | P 全量 | P cov≥0.8 | \|Δ\| | n_gated/200 |
|---|---:|---:|---:|---:|
| astra | 0.111 | 0.112 | **0.001** | 197 |
| sol | 0.033 | 0.034 | **0.001** | 193 |
| opus | 0.203 | 0.206 | **0.003** | 170 |

\|Δ\| ≪ 0.03 → **门槛不改头条**；主表用全量即可。

## 备注

- 探针 A 三分类已说明：答案错 ≠ 主张假；本表是「答案对」条件下的段落含错。
- 探针 B 注入召回与规则 0% 见 `/Users/zhangyingying/FinTechAI/回复/探针B_注入召回15.md`。
- 下一步按 16：J1/J2/J3 对照 V-tool 出 (b)。
