# extract_failed 诊断（10）

- 样本：三模型各 5 条 ef，seed=42 重抽；抽取 `claude-fable-5-2/anthropic_L/sfo` via `fableo`，`max_tokens=2500`（与当前生产一致）。
- 归类计数：{'格式OK可解析': 1, '输出被截断': 12, '拒答或跑题': 2}

## 逐条

### gpt-6-astra · `PPG/2012/page_29.pdf-3`
- 归类：**格式OK可解析**；words=156；num_tokens=20；raw_len=4449；parse_ok=True；n_claims=14
- raw 头：
```
{"claims":[{"claim_text":"PPG’s capital spending related to business acquisitions increased by $22 million from 2010 to 2011","value":22,"unit":"USD","scale":"million","period":"2010 to 2011","line_item":"capital spending related to business acquisitions","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"diff","operands":["$56 million","$34 million"]},{"claim_text":"ri
```
- raw 尾：
```
abel_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"excluding currency and acquisition effects, operating working capital declined by $21 million","value":21,"unit":"USD","scale":"million","period":"2012","line_item":"operating working capital","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"diff","operands":[]}]}
```

### gpt-6-astra · `AON/2007/page_175.pdf-1`
- 归类：**输出被截断**；words=140；num_tokens=20；raw_len=611；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"Aon's unpaid restructuring liabilities decreased by $71 million during 2007","value":71,"unit":"USD","scale":"million","period":"2007","line_item":"unpaid restructuring liabilities decrease","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"diff","operands":["$134 million at December 31, 2006","$63 million at December 31, 2007"]},{"claim_text"
```
- raw 尾：
```
ease","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"diff","operands":["$134 million at December 31, 2006","$63 million at December 31, 2007"]},{"claim_text":"falling from $134 million at December 31, 2006","value":134,"unit":"USD","scale":"million","period":null,"line_item":"balance at december 31 2006","row_label_verbatim":true,"source":"table","claim_type":"looku
```

### gpt-6-astra · `JPM/2018/page_90.pdf-1`
- 归类：**输出被截断**；words=149；num_tokens=17；raw_len=1791；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"CIB Markets net interest income represented approximately 5.54% of JPMorgan Chase's managed net interest income in 2018","value":5.54,"unit":null,"scale":"percent","period":"2018","line_item":"CIB Markets net interest income as a share of managed net interest income","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"ratio","operands":["$3,087 
```
- raw 尾：
```
$46,780 million in 2017","value":46780,"unit":"USD","scale":"million","period":"2017","line_item":"net interest income excluding cib markets ( a )","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"Net interest income excluding CIB Markets rose approximately 12.4%","value":12.4,"unit":null,"scale":"percent","period":"2018 vs 2017","line
```

### gpt-6-astra · `GS/2014/page_40.pdf-2`
- 归类：**输出被截断**；words=155；num_tokens=19；raw_len=3758；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"Operating expenses recorded negative growth of 2.1% in 2013","value":-2.1,"unit":"percent","scale":"percent","period":"year ended december 2013","line_item":"operating expenses","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"pct_change","operands":["total operating expenses year ended december 2013","total operating expenses year ended dece
```
- raw 尾：
```
 increased to 32,900 from 32,400","value":32400,"unit":"persons","scale":"none","period":"year ended december 2012","line_item":"total staff at period-end","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"Non-compensation expenses declined by $156 million","value":156,"unit":"USD","scale":"million","period":"year ended december 2013","
```

### gpt-6-astra · `C/2009/page_243.pdf-2`
- 归类：**输出被截断**；words=151；num_tokens=22；raw_len=3743；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"the ratio of aggregate cost to fair value for loans held-for-sale carried at LOCOM was 1.5625 times at December 31, 2009","value":1.5625,"unit":"times","scale":"none","period":"December 31, 2009","line_item":"ratio of aggregate cost to fair value for loans held-for-sale carried at LOCOM","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"ratio"
```
- raw 尾：
```
e":0.8,"unit":"usd","scale":"billion","period":"december 31 2008","line_item":"level 2","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"Level 2 fair value declined to $0.3 billion","value":0.3,"unit":"usd","scale":"billion","period":"december 31 2009","line_item":"level 2","row_label_verbatim":true,"source":"table","claim_type":"looku
```

### opus-5-5 · `IPG/2008/page_72.pdf-4`
- 归类：**输出被截断**；words=130；num_tokens=18；raw_len=3747；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"Of the $148.8 million balance of unrecognized tax benefits at December 31, 2008","value":148.8,"unit":"USD","scale":"million","period":"2008","line_item":"balance at end of period","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"$131.8 million would affect the effective tax rate if recognized","value":131.8,"
```
- raw 尾：
```
it":"USD","scale":"million","period":"2008","line_item":"settlements with taxing authorities","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"$1.7 million of lapsed statutes","value":1.7,"unit":"USD","scale":"million","period":"2008","line_item":"lapse of statutes of limitation","row_label_verbatim":true,"source":"table","claim_type":
```

### opus-5-5 · `AES/2001/page_33.pdf-1`
- 归类：**拒答或跑题**；words=151；num_tokens=19；raw_len=0；parse_ok=False；n_claims=None
- raw 头：
```
(empty)
```
- raw 尾：
```
(empty)
```

### opus-5-5 · `ETFC/2007/page_18.pdf-2`
- 归类：**拒答或跑题**；words=157；num_tokens=19；raw_len=0；parse_ok=False；n_claims=None
- raw 头：
```
(empty)
```
- raw 尾：
```
(empty)
```

### opus-5-5 · `CB/2010/page_103.pdf-2`
- 归类：**输出被截断**；words=152；num_tokens=23；raw_len=2619；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"Treasury holdings were $2,068 million in the prior year","value":2068,"unit":"usd","scale":"million","period":"2010 market value","line_item":"treasury","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"Treasury holdings rose to $2,075 million","value":2075,"unit":"usd","scale":"million","period":"2010 market v
```
- raw 尾：
```
,"claim_type":"derived","operation":"diff","operands":["48983","44753"]},{"claim_text":"about 9.5 percent increase in total market value","value":9.5,"unit":"percent","scale":"percent","period":null,"line_item":"total market value","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"pct_change","operands":["48983","44753"]},{"claim_text":"$4.8 billion fair-value increase
```

### opus-5-5 · `PNC/2012/page_174.pdf-1`
- 归类：**输出被截断**；words=144；num_tokens=20；raw_len=3420；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"Specific reserves in the allowance for loan and lease losses tied to the total TDR portfolio stood at $587 million at December 31, 2012","value":587,"unit":"USD","scale":"million","period":"December 31, 2012","line_item":"specific reserves in the allowance for loan and lease losses tied to the total TDR portfolio","row_label_verbatim":false,"source":"text","claim_type":"l
```
- raw 尾：
```
1,141 million","value":1141,"unit":"USD","scale":"million","period":"dec . 312011","line_item":"nonperforming","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"accruing TDRs were $1,037 million","value":1037,"unit":"USD","scale":"million","period":"dec . 312012","line_item":"accruing ( b )","row_label_verbatim":true,"source":"table","c
```

### gpt-6-sol · `UNP/2009/page_35.pdf-2`
- 归类：**输出被截断**；words=146；num_tokens=23；raw_len=2394；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"If the average of the 2008 and 2009 operating-ratio improvements recurs after 2009, the 2010 operating ratio would be 74.35%","value":74.35,"unit":"percent","scale":"percent","period":"2010","line_item":"2010 operating ratio","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"sum","operands":["2009 operating ratio of 76.0%","average improvement
```
- raw 尾：
```
"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"revenue ton-miles declined 15%","value":15,"unit":"percent","scale":"percent","period":"% (  % ) change 2009 v 2008","line_item":"revenue ton-miles ( billions )","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"revenue ton-miles declined 15% to 479.2 
```

### gpt-6-sol · `MRO/2007/page_136.pdf-1`
- 归类：**输出被截断**；words=119；num_tokens=23；raw_len=1827；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"The total vesting-date fair value of restricted stock awards that vested during 2007, 2006 and 2005 was $74 million.","value":74,"unit":"USD","scale":"million","period":"2007, 2006 and 2005","line_item":"total vesting-date fair value of restricted stock awards that vested","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"sum","operands":["$29
```
- raw 尾：
```
tim":false,"source":"text","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"The weighted-average grant-date fair value of restricted stock awards granted in 2007 was $54.97.","value":54.97,"unit":"USD","scale":"none","period":"weightedaverage grantdate fair value","line_item":"granted","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":
```

### gpt-6-sol · `APD/2018/page_121.pdf-2`
- 归类：**输出被截断**；words=139；num_tokens=25；raw_len=3299；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"The total fair value of restricted stock that vested was $4.1 in fiscal 2017","value":4.1,"unit":"USD","scale":null,"period":"fiscal 2017","line_item":"total fair value of restricted stock that vested","row_label_verbatim":false,"source":"text","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"The total fair value of restricted stock that vested fell to
```
- raw 尾：
```
:"Those vested shares had a weighted-average grant-date fair value of $121.90","value":121.9,"unit":"USD","scale":null,"period":"weighted averagegrant-date fair value","line_item":"vested","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"The weighted-average grant-date fair value of shares still outstanding was $135.74 at September 30,
```

### gpt-6-sol · `BLK/2012/page_145.pdf-3`
- 归类：**输出被截断**；words=125；num_tokens=23；raw_len=1896；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"$2.5 billion of the company's $5.7 billion in long-term borrowings by maturity amount was due in the next 36 months","value":2.5,"unit":"USD","scale":"billion","period":"next 36 months","line_item":"long-term borrowings by maturity amount due in the next 36 months","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"sum","operands":["floating ra
```
- raw 尾：
```
,"value":750,"unit":"USD","scale":"million","period":"maturity amount","line_item":"floating rate notes due 2013","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"$1.0 billion of notes due in 2014","value":1000,"unit":"USD","scale":"million","period":"maturity amount","line_item":"3.50% ( 3.50 % ) notes due 2014","row_label_verbatim":t
```

### gpt-6-sol · `MRO/2007/page_136.pdf-2`
- 归类：**输出被截断**；words=132；num_tokens=20；raw_len=1865；parse_ok=False；n_claims=None
- raw 头：
```
{"claims":[{"claim_text":"As of December 31, 2007, Marathon reported $37 million of unrecognized compensation cost related to restricted stock awards","value":37,"unit":"USD","scale":"million","period":"as of December 31, 2007","line_item":"unrecognized compensation cost related to restricted stock awards","row_label_verbatim":false,"source":"text","claim_type":"lookup","operation":null,"operands"
```
- raw 尾：
```
","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"while 557,096 vested","value":557096,"unit":"awards","scale":"none","period":"restricted stock awards","line_item":"vested","row_label_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"and 40,268 were forfeited","value":40268,"unit":"a
```

## 每类一条代表性片段

### 格式OK可解析（gpt-6-astra / PPG/2012/page_29.pdf-3）
```
abel_verbatim":true,"source":"table","claim_type":"lookup","operation":null,"operands":[]},{"claim_text":"excluding currency and acquisition effects, operating working capital declined by $21 million","value":21,"unit":"USD","scale":"million","period":"2012","line_item":"operating working capital","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"diff","operands":[]}]}
```

### 输出被截断（gpt-6-astra / AON/2007/page_175.pdf-1）
```
ease","row_label_verbatim":false,"source":"text","claim_type":"derived","operation":"diff","operands":["$134 million at December 31, 2006","$63 million at December 31, 2007"]},{"claim_text":"falling from $134 million at December 31, 2006","value":134,"unit":"USD","scale":"million","period":null,"line_item":"balance at december 31 2006","row_label_verbatim":true,"source":"table","claim_type":"looku
```

### 拒答或跑题（opus-5-5 / AES/2001/page_33.pdf-1）
```

```

## 初步结论

- **主因倾向于截断**（见上计数）。下一步：`max_tokens`→8000+，数字多的段落前后半段分两次抽再合并；同批重测 ef。

明细 JSON：`/Users/zhangyingying/FinTechAI/回复/results/p1a/ef_diagnose_10.json`

## 修复动作（诊断后立即做）

1. `EXTRACT_MAX_TOKENS`：2500 → **8192**
2. 数字 token≥12 或 words≥120：前后半段**分两次抽**再合并去重
3. 截断 JSON **salvage** 完整 claim 对象；空返回重试一次

同批 15 条重测见 `回复/results/p1a/ef_retest_10.json`（跑完后补率）。

## 同批重测（修复后）

- 15/15 **全部成功**，ef_rate=**0%**（目标：三模型 <15% 且差距 <10pp；此探针已达标）。
- 明细：`/Users/zhangyingying/FinTechAI/回复/results/p1a/ef_retest_10.json`
- 下一步：删掉各模型 jsonl 中的 ef 行，用新抽取器重跑这些样本 + 跑满 200。
