
# 23：把 PPT 渲染成 .pptx 文件（内容我已经写好了）

日期：2026-12-08。实验到此为止，**不要再开任何新实验**。剩下的交付只有一件：把 `slides/deck_outline_and_script.md` 渲染成一个真正的 `.pptx` 文件。

内容和讲稿我都写完了，你只负责**排版渲染**，**不要改措辞**。用 `python-pptx`。

## 1. 输出

`slides/FinTechAI_slides.pptx`，16:9。

## 2. 样式（学术规整，不要任何花哨效果）

- 字体：标题 **Times New Roman 28pt 加粗**，正文 **Times New Roman 20pt**，表格内 16pt，图注 14pt 斜体；
- 配色：**只用黑白灰加一个深蓝**（和 fig1 的深蓝一致）。不要渐变、不要阴影、不要圆角色块、不要图标；
- 每页标题就用 md 里 `##` 后面那行（包含前面的编号，例如 "1. Motivation: one paragraph, many numbers"），**不要自己改写成口号**；
- 正文一律用短句要点，**每页不超过 5 条**，每条不超过两行；md 里是整段描述的，你按意思拆成要点，但用词照抄，不要新造说法；
- 表格一律**三线表**：只有顶线、表头下横线、底线，**不要竖线、不要隔行底色**；
- 页脚右下角放页码；首页不放页码。

## 3. 图

- Slide 6 放 `回复/figs/fig1_P_by_model.png`
- Slide 8 放 `回复/figs/fig3_label_accuracy.png`（左）和 `fig2_inject_recall.png`（右）
- Slide 9 放 `回复/figs/fig4_arith_classes.png`
- 图片居中，宽度占版心 70%–80%，下方加一行 14pt 斜体图注，内容用 md 里 "Figure N:" 那句。

## 4. 讲稿放进备注栏

md 里每页 `**Script.**` 下面那段，**原文照抄**进对应幻灯片的 speaker notes（备注栏），一个字都不要改、不要缩写、不要翻译。这是要照着念的。

## 5. 页数与顺序

严格按 md 的顺序：Title / 1 Motivation / 2 Two standard evaluations / 3 Our protocol / 4 Setup / 5 Result A / 6 Which errors survive / 7 Two verifiers two failures / 8 Why that happens / 8b What we are not reporting / 9 What the verifier cannot see / 10 Limitations / 11 Conclusion / References / Division of work。

- Slide 1 作者写 `Author 1 · Author 2 · Author 3 · Author 4`（占位，不要编名字）；
- References 页列 md 里那几篇，格式 `作者, 标题, 会议 年份`，10pt 可以小一点；
- 最后一页"Division of work"保留四行占位，不要填名字。

## 6. 做完回报

推送后在 `回复/问题.md` 写一行：页数、文件大小、有没有哪一页内容塞不下需要我删减。

**如果某页要点超过 5 条塞不下，不要自己删内容，告诉我是哪一页，我来决定删哪句。**
