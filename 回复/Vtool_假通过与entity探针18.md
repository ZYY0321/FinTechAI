# 18：V-tool 假通过审计 + entity-swap 探针

日期：2026-12-08。仲裁=`gpt-6-sol`（不看 V-tool rationale）。

## 1. 分层假通过 80 — PASS

抽样：astra 40 + sol 40；derived 40（全为多操作数）+ lookup 40（全为 `source=text`）；seed=42。

| | n |
|---|---:|
| 确为 supported | 78 |
| 其实是错的（假通过） | **1**（period_error） |
| 判不了 | 1 |
| **假通过率** | **1/80 = 1.25% ≤ 7%** ✅ |

材料：`/Users/zhangyingying/FinTechAI/回复/results/j/vtool_false_pass18/summary.json`

**按 18：(a) 可以写进论文。** 写法须带假通过率 1.25%、注入召回 92.7%、弃权 ~9.5%，不能写成「基本可靠」。

## 2. Entity-swap 40 — 召回 25%（弱点坐实）

从 supported derived 抽 40，把一操作数换成同列相邻行值，重跑 V-tool：

| | n |
|---|---:|
| 抓住（硬错误） | **10** |
| 仍判 supported | **30** |
| **召回** | **10/40 = 25%** |

材料：`/Users/zhangyingying/FinTechAI/回复/results/j/entity_swap40/summary.json`

**结论**：顺着主张描述去定位单元格时，V-tool 容易复述写作者选错的行——这是方法理论弱点，须进 Limitations / 失败模式；与探针 B 里 entity=80%（整值替换）不同，**相邻行置换更隐蔽**。

## 3. 与 (a) 合读

| 证据 | 数 |
|---|---|
| P(段含错\|答对) astra/sol/opus | 0.111 / 0.033 / 0.203 |
| 假通过（本审计） | 1.25% |
| 注入召回（探针 B） | 92.7% |
| 相邻行 entity-swap 召回 | **25%** |

假通过关过了；entity 隐蔽错仍是开放风险，论文必须写明。
