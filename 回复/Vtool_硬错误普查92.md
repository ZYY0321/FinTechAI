# V-tool 硬错误普查 92（20）

日期：2026-12-08。仲裁=`gpt-6-sol`，**不看** V-tool rationale / 裁判判断。

材料：`/Users/zhangyingying/FinTechAI/回复/results/j/vtool_hard_census20/summary.json`

## 总结果

| who | n | 比例 |
|---|---:|---:|
| program_right（确实是错） | **36** | **39.1%** |
| claim_ok（其实成立 = 假报错） | **56** | 60.9% |
| unverifiable | 0 | 0.0% |

**program_right = 39.1% < 60% → 按 20：`(b)` 整节不写。**  
只交代：无法建立足够可信的错误真值来评估裁判。(a) 与《失败模式》不受影响。

## 按 V-tool 标签拆开（重点看 arith）

| vtool_label | program_right | claim_ok |
|---|---:|---:|
| arith_error (62) | **9** | **53** |
| unsupported (13) | 11 | 2 |
| period_error (13) | 12 | 1 |
| scale_unit_error (3) | 3 | 0 |
| entity_error (1) | 1 | 0 |

**arith 那 62 条里只有 9 条站得住**——假报错几乎全来自 arith。period/scale/entity/unsupported 反而多数 program_right。

## 所有「其实成立」条目（56）

- `gpt-6-astra|STT/2009/page_25.pdf-2|4` · vtool=`arith_error` · Direct lending collateral pools remained unchanged at $85 billion.
- `gpt-6-astra|STT/2011/page_69.pdf-1|8` · vtool=`unsupported` · expected aggregate pre-tax restructuring charges of approximately $400 million
- `gpt-6-astra|MSI/2007/page_70.pdf-2|4` · vtool=`arith_error` · The excerpt reports a 36% decline in operating earnings
- `gpt-6-astra|PNC/2012/page_65.pdf-4|1` · vtool=`arith_error` · subtracting $367 million from the reported $51,052 million
- `gpt-6-astra|MAR/2018/page_43.pdf-1|1` · vtool=`arith_error` · calculated by dividing $2,073 million by $13,208 million
- `gpt-6-astra|UPS/2010/page_52.pdf-1|1` · vtool=`arith_error` · $1,334 million divided by $23,556 million
- `gpt-6-astra|UPS/2010/page_52.pdf-1|3` · vtool=`arith_error` · the listed 2012 debt principal payment of $2,014 million alone exceeds that year's reported total
- `gpt-6-astra|IPG/2008/page_72.pdf-1|1` · vtool=`arith_error` · calculated by dividing $131.8 million by the $148.8 million year-end balance
- `gpt-6-astra|PPG/2008/page_52.pdf-2|11` · vtool=`arith_error` · Accrued interest and penalties increased to $10 million
- `gpt-6-astra|PPG/2008/page_52.pdf-2|12` · vtool=`arith_error` · Accrued interest and penalties increased to $10 million from $9 million
- `gpt-6-astra|BLK/2012/page_145.pdf-3|6` · vtool=`arith_error` · A meaningful but minority share of long-term debt maturities falls over the next 36 months from December 31, 2012
- `gpt-6-astra|ABMD/2012/page_41.pdf-4|2` · vtool=`arith_error` · ROI is calculated as ($99.02 minus $100) divided by $100
- `gpt-6-astra|C/2009/page_243.pdf-2|10` · vtool=`arith_error` · Despite that contraction, Level 3 fair value remained unchanged at $1.3 billion.
- `gpt-6-astra|FIS/2016/page_31.pdf-1|4` · vtool=`arith_error` · rather than a return of 311.81%
- `gpt-6-astra|AMT/2006/page_113.pdf-2|0` · vtool=`arith_error` · employee separations liability decreased by $1.574 million during 2004
- `gpt-6-astra|AMT/2006/page_113.pdf-2|7` · vtool=`arith_error` · Net reduction in total accrued restructuring liabilities of $2.593 million
- `gpt-6-astra|AMT/2008/page_94.pdf-2|7` · vtool=`arith_error` · $0.780 million of net unamortized discounts and premiums reconciling that figure to the reported carrying value
- `gpt-6-astra|SNA/2007/page_69.pdf-2|1` · vtool=`arith_error` · calculated as the difference between $17.3 million and $16.8 million divided by $16.8 million
- `gpt-6-astra|ILMN/2008/page_86.pdf-2|1` · vtool=`arith_error` · calculated as ($2.6 million divided by $1.4 million minus one) multiplied by 100
- `gpt-6-sol|GS/2014/page_51.pdf-2|6` · vtool=`arith_error` · total assets fell by $55,267 million, or approximately 6.1%, to $856,240 million
- `gpt-6-sol|GS/2014/page_51.pdf-2|8` · vtool=`arith_error` · decreasing by $52,745 million to $210,641 million
- `gpt-6-sol|GS/2014/page_51.pdf-2|10` · vtool=`arith_error` · Investing and lending assets rose by $18,474 million to $79,497 million
- `gpt-6-sol|GS/2014/page_51.pdf-2|12` · vtool=`arith_error` · global core liquid assets and cash edged up by $889 million to $190,752 million
- `gpt-6-sol|UPS/2007/page_49.pdf-4|1` · vtool=`arith_error` · The table shows $3,465 million of pension fundings out of $28,809 million in total obligations and commitments.
- `gpt-6-sol|RSG/2010/page_57.pdf-1|4` · vtool=`arith_error` · The ratio of the principal amounts of the 5.000% notes to the 6.200% notes was therefore 17:13
- `gpt-6-sol|IPG/2006/page_77.pdf-3|3` · vtool=`arith_error` · did not cause an 11.1% increase in debt
- `gpt-6-sol|MRO/2003/page_45.pdf-1|4` · vtool=`arith_error` · MAP's total refined product sales rose from 1.304 million barrels per day in 2001
- `gpt-6-sol|MRO/2003/page_45.pdf-1|5` · vtool=`arith_error` · MAP's total refined product sales reached 1.357 million barrels per day in 2003
- `gpt-6-sol|AMT/2006/page_113.pdf-2|0` · vtool=`arith_error` · The employee separations liability fell by $1.574 million during 2004
- `gpt-6-sol|UNP/2011/page_33.pdf-4|11` · vtool=`arith_error` · It improved by 5.5 points to 70.6%.
- `gpt-6-sol|PNC/2014/page_111.pdf-2|7` · vtool=`arith_error` · its balance grew $325 million to $6,265 million
- `gpt-6-sol|JKHY/2017/page_26.pdf-3|3` · vtool=`arith_error` · rather than a return of 203.87% in that year alone
- `opus-5-5|SLG/2011/page_91.pdf-2|7` · vtool=`arith_error` · restricted-stock compensation expense recorded rebounded 13.3% to $17,365,401 in 2011
- `opus-5-5|STT/2009/page_25.pdf-2|6` · vtool=`arith_error` · the direct lending collateral pools were unchanged at $85 billion across 2008
- `opus-5-5|IPG/2017/page_92.pdf-3|8` · vtool=`unsupported` · the 2020 tranche of $62.9 million is the table's single biggest line
- `opus-5-5|UNP/2011/page_24.pdf-2|3` · vtool=`arith_error` · roughly one dollar in seven of operating cash flow was distributed to shareholders
- `opus-5-5|LMT/2014/page_77.pdf-4|12` · vtool=`arith_error` · The 2013 exclusion of 2.4 million, down from 8.0 million
- `opus-5-5|GS/2014/page_51.pdf-2|14` · vtool=`arith_error` · Loans receivable nearly doubled, reaching $28,938 million from $14,895 million
- `opus-5-5|HOLX/2006/page_100.pdf-1|0` · vtool=`arith_error` · the $6.9 million shown in the allocation table equals roughly 22% of the $31.3 million estimated purchase price
- `opus-5-5|HOLX/2006/page_100.pdf-1|9` · vtool=`arith_error` · $400,000 for the trade name
- `opus-5-5|AMT/2006/page_113.pdf-1|9` · vtool=`period_error` · Lease terminations and other facility closing costs liability started at $1,450 thousand
- `opus-5-5|APD/2018/page_121.pdf-2|5` · vtool=`arith_error` · Shares outstanding were 42,000 at 30 September 2018
- `opus-5-5|JPM/2015/page_82.pdf-2|11` · vtool=`arith_error` · Total net revenue fell 2% to $93,543 million from $95,112 million
- `opus-5-5|MRO/2011/page_108.pdf-2|9` · vtool=`arith_error` · $3,773 million
- `opus-5-5|C/2009/page_243.pdf-2|13` · vtool=`arith_error` · level 3 held flat at $1.3 billion
- `opus-5-5|CMCSA/2015/page_67.pdf-1|11` · vtool=`arith_error` · the NBCUniversal segments lifted capital expenditures 13.5%
- `opus-5-5|SNA/2007/page_29.pdf-2|14` · vtool=`arith_error` · 2007 added only about 3.5%, from $191.27 to $198.05
- `opus-5-5|ABMD/2012/page_41.pdf-4|14` · vtool=`arith_error` · both trailed the composite by more than 20 percentage points
- `opus-5-5|BLL/2006/page_67.pdf-2|10` · vtool=`arith_error` · Goodwill of $411.1 million was 51.2% of net assets acquired
- `opus-5-5|UPS/2016/page_114.pdf-1|5` · vtool=`arith_error` · aircraft edged up $2 million to $2,291 million
- `opus-5-5|UPS/2016/page_114.pdf-1|8` · vtool=`arith_error` · buildings dropped $17 million to $190 million
- `opus-5-5|AMT/2006/page_113.pdf-2|4` · vtool=`arith_error` · That is a net decrease of $1.574 million
- `opus-5-5|AMT/2006/page_113.pdf-2|15` · vtool=`arith_error` · a $2.593 million decline
- `opus-5-5|GPN/2010/page_89.pdf-4|11` · vtool=`arith_error` · forfeitures more than tripling from 27 thousand a year earlier
- `opus-5-5|BLK/2015/page_124.pdf-1|4` · vtool=`arith_error` · spread across 2016 through 2020 at a notably flat $120–134 million a year
- `opus-5-5|AWK/2014/page_121.pdf-1|4` · vtool=`arith_error` · The net increase equals $36,528 of decreases from prior-period measurement.

## 读数

第三次栽在未验证真值上：用这 92 条算的 J 召回 30–41% **不能进论文作 (b)**。确认真错仅 36 条，即使重算也低于 60% 门槛要求的「整节不写」。

方法论提醒已由远端提出，可写入论文：每建立一个新真值集，先问「这个真值自己被谁审过」。
