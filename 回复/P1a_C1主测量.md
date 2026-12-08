# P1a C1 主测量（中间稿）

- **状态**：C1×3×200 **已完成**（extract_v2 + 10 ef修复后）。
- **抽取器**：`claude-fable-5-2/anthropic_L/sfo`（fable-5-2）+ `extract_v2`；覆盖率见 `/Users/zhangyingying/FinTechAI/回复/抽取器覆盖率_06.md`（refined **0.991** / raw 0.628）。
- **核验器**：含 `entity_unchecked`（05）；假通过链 13.3%→2.1%。
- **注意**：下方「开头三个数」是 **v1 抽取时代 n=44** 的存档数字，**不是**当前 v2 重跑结果；v1 checkpoint 在 `/Users/zhangyingying/FinTechAI/回复/results/p1a/archive_extract_v1/`。

## 开头三个数（05/06）

1. **P(段落含错 | 答案正确)** = **0.522**（bootstrap 95% CI [0.304, 0.739]），n_ans_correct=23
2. **答案正确率** = **0.523**（23/44）
3. **答案正确段落的错误类型分布**（条数，非互斥按主张计）：{'entity_error': 4, 'unsupported': 8, 'arith_error': 6, 'scale_unit_error': 7}

### 答案正确且段落含错时的主张错误标签
- `unsupported`: 8
- `scale_unit_error`: 7
- `arith_error`: 6
- `entity_error`: 4

## 弃权率与精度绝对数（06）

| 指标 | 值 |
|---|---|
| 主张总数 | 496 |
| supported | 270 |
| 明确错误（进精度分母的错） | 71 |
| 弃权（entity_unchecked + unverifiable_extract + extract_failed） | 155（**0.312**） |
| 精度 | 270 / (496-155) = **0.792** |

标签全部分布：`{'supported': 270, 'entity_error': 8, 'entity_unchecked': 155, 'unsupported': 20, 'arith_error': 19, 'scale_unit_error': 20, 'period_error': 4}`

## 说明
- 主结论 X%=P(段落含错|答案正确) 在核验器偏弃权/假通过 2.1% 下是**下界**（真实段落错只会更多）。
- 完整 200×3 模型后替换本中间稿。


## 弃权率试放宽（07，只试一次）

在同一批 60 条审计样本上：

| 设定 | 假通过率 | 弃权率（60 条池内） |
|---|---:|---:|
| 阈值 0.5（05） | 2.0%（1/49） | 13.3%（8/60） |
| 阈值 0.3 + 同义词归一（07） | **2.0%（1/49）** | 13.3%（8/60） |

假通过仍 < 7% → **采用 0.3**。但在 P1a 已生成的 gpt-6-astra≈50 条上重标后，弃权率仍约 **31%**（与放宽前接近）：瓶颈主要是抽取的 `line_item` 过短/错位，不是阈值 0.5 单独造成。四个并排数字保留；后续报告主用不低于此的弃权率，并声明精度在非弃权子集上计算。

明细：`回复/results/p0/entity_retune_07.json`


## 08 抽取提示词 v2（已采用并重跑）

P0 10 段重抽弃权率 **18.8%**（13/69）< 20% → 采用 `extract_v2`（要求 `line_item`/`period` 逐字抄表），**清空旧 C1 checkpoint 重跑 200×3**。旧 astra 结果在 `/Users/zhangyingying/FinTechAI/回复/results/p1a/archive_extract_v1/`。

## 08b 软化 extract_failed（推送进度）

- 改动：`/Users/zhangyingying/FinTechAI/回复/code/agents.py` — 重试后若仍有 ≥1 条可用主张则保留，不再整段作废；仅零主张才标 `extract_failed`。
- 当前 v2 进度（`/Users/zhangyingying/FinTechAI/回复/results/p1a/c1_gpt-6-astra.jsonl`）：**n=9**，行级 ef=2；主张标签约 `supported=58, entity_unchecked=13, arith_error=3, scale_unit_error=2, unverifiable_extract=2`（n 小，不作结论）。
- 实验仍在跑；里程碑再推完整指标。


## 09 并发 + 段落覆盖率门槛

- runner：三模型同时跑，每模型线程池 workers=8–12；抽取在 fableo/fableg/fablen 轮转。
- 每段记 `n_claims` / `n_tokens`(06 refined) / `para_coverage`；主结论用 **coverage≥0.8**，并排全部段落版与低覆盖占比。
- 软化 extract_failed **保留**；偏差用覆盖率门槛分离，不改回硬作废。
- 每模型满 200 即推一次。

## 09 中间进度（11:51 推送）

- `gpt-6-astra`: n=88 ef=29 low_cov_frac=0.35 | P(err|ans) all=0.5185185185185185 (n_ans=27) / cov≥0.8=0.5384615384615384 (n_ans=26) | primary=either_ok
- `opus-5-5`: n=56 ef=26 low_cov_frac=0.70 | P(err|ans) all=0.8333333333333334 (n_ans=6) / cov≥0.8=0.8333333333333334 (n_ans=6) | primary=either_ok
- `gpt-6-sol`: n=86 ef=16 low_cov_frac=0.24 | P(err|ans) all=0.5333333333333333 (n_ans=30) / cov≥0.8=0.5357142857142857 (n_ans=28) | primary=either_ok

明细：`/Users/zhangyingying/FinTechAI/回复/results/p1a/summary.json`

## 09/10 sol 满 200（12:18）

- `gpt-6-sol`：**n=200**，ef=0（0.0%），low_cov_frac=0.04
- P(err|ans) all=0.516（n_ans=91） / cov≥0.8=0.517（n_ans=89）
- abstention=0.227；precision=0.821；primary=either_ok
- 其余仍在跑：见 summary.json

## 09/10 astra 满 200（12:21）

- `gpt-6-astra`：**n=200**，ef=0（0.0%），low_cov_frac=0.01
- P(err|ans) all=0.606（n_ans=99） / cov≥0.8=0.612（n_ans=98）
- abstention=0.216；precision=0.823；primary=either_ok
- opus 仍在跑（见 summary）
## P1a 三模型满 200（12:29）

- `gpt-6-astra`: n=200 ef=0(0.0%) acc=0.495 P(err|ans)=0.606 CI=[0.505, 0.697] prec=0.823 ab=0.216 | cov≥0.8 P=0.612
- `gpt-6-sol`: n=200 ef=0(0.0%) acc=0.455 P(err|ans)=0.516 CI=[0.418, 0.615] prec=0.821 ab=0.227 | cov≥0.8 P=0.517
- `opus-5-5`: n=200 ef=0(0.0%) acc=0.345 P(err|ans)=0.754 CI=[0.638, 0.855] prec=0.803 ab=0.207 | cov≥0.8 P=0.750

入稿两句话核对：
- 答案正确率最低：`opus-5-5`=0.345；忠实度(P)并非最低（最低P=`gpt-6-sol`=0.516）→ 不同向 **成立**
- 精度 [0.823, 0.821, 0.803] 几乎一样（约0.82）→ **成立**
