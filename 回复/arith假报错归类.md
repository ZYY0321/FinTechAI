# arith 假报错归类（21）· 53 条

来源：普查中 V-tool=`arith_error` 且仲裁=`claim_ok` 的 53 条。

材料：`/Users/zhangyingying/FinTechAI/回复/results/j/arith_false_alarm_classes21.json`

## 分布

| 模式 | n | 含义 |
|---|---:|---|
| convention_pct_ratio | **23** | 有运算，但百分比/比值/四舍五入/基准年约定与 V-tool 不一致 |
| other_forced_arith | **14** | 勉强可算，但句子重点不是可核验算式，或取数口径争议 |
| qualitative_approx | **8** | 「大约 / nearly / roughly / more than」等定性表述被当精确式 |
| no_op_unchanged | **4** | 「unchanged / held flat / remained」——**根本没有算术** |
| aggregation_identity | **4** | 合计/净额/「单独超过合计」类叙述，强行套运算 |

## 每类 2 例

**no_op_unchanged**
- Direct lending collateral pools remained unchanged at $85 billion.
- Despite that contraction, Level 3 fair value remained unchanged at $1.3 billion.

**qualitative_approx**
- roughly one dollar in seven of operating cash flow was distributed to shareholders
- total assets fell by $55,267 million, or approximately 6.1%, to $856,240 million

**convention_pct_ratio**
- calculated by dividing $2,073 million by $13,208 million
- The excerpt reports a 36% decline in operating earnings

**aggregation_identity**
- the listed 2012 debt principal payment of $2,014 million alone exceeds that year's reported total
- Net reduction in total accrued restructuring liabilities of $2.593 million

**other_forced_arith**
- subtracting $367 million from the reported $51,052 million
- Accrued interest and penalties increased to $10 million

## 论文可用句

强制重算修好了规则匹配，但带来新病：**会给不含运算或只是定性比较的句子强行安一个运算，再判它算错。** 对「保持不变」「大约七分之一」，正确动作是弃权，不是 `arith_error`。非 arith 标签准确率约 90%；arith 仅 14.5%。
