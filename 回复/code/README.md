# 实验代码运行顺序

1. 数据：`回复/data/finqa_raw/test.json`（FinQA test），`sample200_ids.json` / `sample10.json`（seed=42）
2. 本地密钥：仓库根 `.env`（已 gitignore），渠道 `claude55` 与 `gpt`
3. P0：`cd 回复/code && python3 run_p0.py`
4. 结果：`回复/results/p0/`，报告 `回复/P0_冒烟.md`

依赖：Python 3 标准库即可。
