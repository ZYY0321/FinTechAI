# P1a C1 主测量（中间稿）

- **状态**：部分结果。仅 `gpt-6-astra`，**n=44/200**；`opus-5-5` / `gpt-6-sol` 尚未开始。跑完会覆盖本文件。
- **抽取器**：`claude-fable-5-2/anthropic_L/sfo`（fable-5-2）；覆盖率见 `回复/抽取器覆盖率_06.md`（refined **0.991** / raw 0.628）。
- **核验器**：含 `entity_unchecked`（05）；假通过链 13.3%→2.1%。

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
