# V-tool 两关验证（14）

日期：2026-12-08。核验器用 `gpt-6-astra`；独立仲裁用 `gpt-6-sol`。

## 第一关 · 100 回归 — PASS

相对 arb100：`agree=93/100`（≥90）。材料：

- `/Users/zhangyingying/FinTechAI/回复/results/j/vtool100_summary.json`
- `/Users/zhangyingying/FinTechAI/回复/results/j/vtool100_regress.jsonl`

## 第二关 · 双向 80+80 — 未开跑（池不够）

按 14：「过不了就报我，不要自己接着调。」

从原 P1a 三模型 claims 抽 **800** 条（优先旧硬错误 250 + supported 250，再扩到 500+300）用 V-tool 重标：

| vtool_label | n |
|---|---|
| supported | 689 |
| unverifiable_extract | 99 |
| arith_error | 11 |
| period_error | 1 |
| **硬错误合计** | **12** |

硬错误池只有 **12**，凑不满 80，假报错臂无法按口径开跑。supported 池够（抽了 80 未审）。

材料：

- `/Users/zhangyingying/FinTechAI/回复/results/j/vtool_dual80/sample_meta.json`
- `/Users/zhangyingying/FinTechAI/回复/results/j/vtool_dual80/vtool_labels.jsonl`

## 读数

1. 相对旧规则核验器，V-tool 几乎不报硬错误（旧标大量 arith/scale → 多数变成 supported / unverifiable）。
2. 第一关高一致，主要因为 arb100 本身几乎全是「主张其实对」——回归测的是「别乱报错」，不是「会抓错」。
3. **第二关按现行 80+80 口径无法验收**；需要远端定：放宽错误池定义、改抽法、还是接受「硬错误极稀」并改审计设计。

**未全量重判。** 等指示。
