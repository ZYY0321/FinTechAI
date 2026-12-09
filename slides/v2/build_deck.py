"""Build slides/FinTechAI_slides_v2.pptx. Layout helpers in deckkit.py, script in notes.py, figures from make_figs.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

from deckkit import (prs, OUT, FIG, L, R, W, NAVY, INK, MUTED, RED, HEAD,
                     textbox, add_run, para, set_bullet, bullets, caption, fit_picture,
                     table, box, arrow, new_slide)
from notes import NOTES


def slide(n, heading):
    return new_slide(n, heading, NOTES.get(n, ""))


def label(s, x, y, w, text, size=15):
    tf = textbox(s, x, y, w, 0.4)
    add_run(tf.paragraphs[0], text, size=size, bold=True, color=MUTED)


def headed_bullets(s, x, y, w, h, blocks, size=19, head_size=20, gap=18, space=7):
    tf = textbox(s, x, y, w, h)
    first = True
    for head, items in blocks:
        p = para(tf, first)
        if not first:
            p.space_before = Pt(gap)
        first = False
        add_run(p, head, size=head_size, bold=True, color=NAVY)
        for it in items:
            p = para(tf, False)
            p.space_before = Pt(space)
            set_bullet(p)
            runs = it if isinstance(it, list) else [(it, {})]
            for text, st in runs:
                add_run(p, text, size=st.get("size", size), bold=st.get("bold", False),
                        color=st.get("color", INK), italic=st.get("italic", False))
    return tf


# ================================================================ 1 title
s = slide(1, None)
tf = textbox(s, 1.0, 2.05, 11.3, 1.0)
add_run(tf.paragraphs[0], "Right Answer, Wrong Numbers", size=48, bold=True, color=NAVY, font=HEAD)
tf = textbox(s, 1.0, 3.15, 11.6, 1.0)
add_run(tf.paragraphs[0], "Measuring Numerical Faithfulness in LLM-Written Financial Commentary",
        size=26, color=INK, font=HEAD)
tf = textbox(s, 1.0, 4.75, 11.3, 1.2)
add_run(tf.paragraphs[0], "张荧滢 · 梅子健 · 葛东林 · 陆晓天 · 陈智凯", size=20, color=INK)
p = tf.add_paragraph()
p.space_before = Pt(8)
add_run(p, "Group N · FinTech and Artificial Intelligence · December 2026", size=17, color=MUTED)

# ================================================================ 2 motivation
s = slide(2, "1. Motivation: one paragraph, many numbers")
tf = textbox(s, L, 1.55, 6.2, 5.2)
p = para(tf, True)
add_run(p, "Question (FinQA, Republic Services, 2012)", size=15, bold=True, color=MUTED)
p = para(tf, False)
p.space_before = Pt(5)
add_run(p, "What was the percentage change in the additions charged to expense from 2011 to 2012?", size=20)
p = para(tf, False)
p.space_before = Pt(10)
add_run(p, "Model answer: 41.4%", size=20, bold=True)
add_run(p, "   gold answer: 41.4%", size=20, color=MUTED)
p = para(tf, False)
p.space_before = Pt(30)
add_run(p, "From the paragraph written by claude-opus-5-5", size=15, bold=True, color=MUTED)
p = para(tf, False)
p.space_before = Pt(5)
p.line_spacing = 1.12
add_run(p, "“Additions charged to expense [rose] to $29.7 million in 2012 from $21.0 million in 2011, "
           "an increase of about 41.4% … the allowance balance declined to $45.3 million at year-end 2012 "
           "from $48.1 million at the start of the year, ", size=20, italic=True)
add_run(p, "itself down from $50.9 million at the beginning of 2010", size=20, italic=True, bold=True, color=RED)
add_run(p, ".”", size=20, italic=True)

tx = 7.2
label(s, tx, 1.55, R - tx, "Source table ($ million)")
rows = [["", "2012", "2011", "2010"],
        ["Balance at beginning of year", "48.1", "50.9", "55.2"],
        ["Additions charged to expense", "29.7", "21.0", "23.6"],
        ["Accounts written off", "(32.5)", "(23.8)", "(27.9)"],
        ["Balance at end of year", "45.3", "48.1", "50.9"]]
table(s, tx, 2.05, R - tx, rows, [3.133, 0.8, 0.8, 0.8], size=16, row_h=0.55,
      align=["l", "r", "r", "r"],
      styles={(1, 3): {"bold": True, "color": NAVY}, (1, 2): {"bold": True, "color": RED}})
tf = textbox(s, tx, 5.3, R - tx, 1.4)
p = para(tf, True)
add_run(p, "$50.9m", size=17, bold=True, color=RED)
add_run(p, " is the opening balance of 2011.", size=17)
p = para(tf, False)
p.space_before = Pt(4)
add_run(p, "$55.2m", size=17, bold=True, color=NAVY)
add_run(p, " is the opening balance of 2010.", size=17)
p = para(tf, False)
p.space_before = Pt(10)
add_run(p, "Final answer correct; paragraph contains a period error.", size=17, italic=True, color=MUTED)

# ================================================================ 3 evaluation practice
s = slide(3, "2. How such output is evaluated today")
rows = [["Practice", "What is checked", "What is not checked"],
        ["Financial QA benchmarks\n(FinQA, TAT-QA, FinanceBench)", "One final answer per example,\ncompared with a gold value",
         "Every other number written\nin the paragraph"],
        ["Claim-level factuality\n(FActScore, SAFE)", "Each statement, judged by a\nmodel against the source",
         "Derived values (growth, margins,\nratios) that require recomputation"]]
table(s, L, 1.6, W, rows, [3.9, 4.05, 4.183], size=19, row_h=[0.6, 1.15, 1.15])
tf = textbox(s, L, 5.0, W, 1.7)
p = para(tf, True)
add_run(p, "Research questions", size=20, bold=True, color=NAVY)
for t in ["RQ1. How often does a paragraph whose final answer is correct still contain a wrong number?",
          "RQ2. Can that frequency be measured reliably enough to report?"]:
    p = para(tf, False)
    p.space_before = Pt(8)
    set_bullet(p)
    add_run(p, t, size=20)

# ================================================================ 4 method
s = slide(4, "3. Method: writer, claim extraction, verification")
bw, gap = 3.55, 0.74
xs = [L + i * (bw + gap) for i in range(3)]
for x, t in zip(xs, ["Writer", "Claim extraction", "Verification"]):
    box(s, x, 1.55, bw, 0.72, t)
for i in range(2):
    arrow(s, xs[i] + bw + 0.08, 1.91, xs[i + 1] - 0.08)
descs = ["Writes a 120–180-word analyst paragraph from a FinQA table and its surrounding text.",
         "Turns every number into an atomic claim: value, scale, period, line item; for derived values, the operation and operands.",
         "Checks each claim against the source and assigns one of five error labels or “supported”; abstains if the cells cannot be located."]
for x, d in zip(xs, descs):
    tf = textbox(s, x, 2.45, bw, 1.45)
    add_run(tf.paragraphs[0], d, size=16, color=INK)
label(s, L, 3.95, W, "Worked example (the case on slide 2, simplified)")
rows = [["Sentence in the paragraph", "Extracted claim", "Verification"],
        ["“… itself down from $50.9 million\nat the beginning of 2010.”",
         "value 50.9 · scale million\nperiod: beginning of 2010\nline item: balance at beginning of year",
         "cell (beginning balance, 2010) = 55.2\n50.9 found under 2011 instead\nlabel: period error"]]
table(s, L, 4.4, W, rows, [3.9, 4.05, 4.183], size=16, row_h=[0.5, 1.45],
      styles={(1, 0): {"italic": True, "size": 16}, (1, 2): {"size": 16}})

# ================================================================ 5 taxonomy
s = slide(5, "4. Error types, with confirmed cases from our data")
rows = [["Type", "What the model wrote", "What the source shows"],
        ["Period", "“balance at beginning of period of $134.8 million in 2007”",
         "2007 opening balance is $266.9m; $134.8m is the 2008 opening balance"],
        ["Unsupported", "“expected aggregate pre-tax restructuring charges of approximately $450 million”",
         "The filing gives a range of approximately $400m to $450m"],
        ["Arithmetic", "“the year-earlier high exceeded the fourth-quarter 2001 high by roughly 75.5%”",
         "$72.81 vs. $17.80 is about 309% higher; 75.5% is the decline"],
        ["Scale or unit", "“Cadence stock price was $232.55 on 12/28/2013”",
         "232.55 is the value of a $100 investment, not a share price"],
        ["Line item", "“other income … net income effect: 20692”",
         "20,692 is in the “gain on swaps” column; the effect is 2,014"]]
table(s, L, 1.55, W, rows, [1.9, 5.2, 5.033], size=16, row_h=[0.5, 0.9, 0.9, 0.9, 0.9, 0.9],
      styles={(i, 1): {"italic": True, "size": 16} for i in range(1, 6)})
caption(s, L, 6.55, W, "Every case was confirmed by the adjudicator. Writers: gpt-6-sol (period), gpt-6-astra (unsupported), "
        "claude-opus-5-5 (others).", h=0.4)

# ================================================================ 6 setup
s = slide(6, "5. Experimental setup")
stats = [("600", "paragraphs"), ("7,029", "numerical claims"), ("83,427", "words"),
         ("300", "injected errors"), ("92 / 92", "flags adjudicated")]
sw = W / len(stats)
for i, (num, lab) in enumerate(stats):
    tf = textbox(s, L + i * sw, 1.5, sw, 1.15)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    add_run(p, num, size=36, bold=True, color=NAVY, font=HEAD)
    p = tf.add_paragraph()
    p.alignment = PP_ALIGN.CENTER
    add_run(p, lab, size=16, color=MUTED)
rows = [["Component", "Choice"],
        ["Data", "200 FinQA test examples (seed 42), three writers each"],
        ["Writers", "gpt-6-astra, gpt-6-sol, claude-opus-5-5; temperature 0"],
        ["Extractor", "claude-fable-5-2; covers 99.1% of checkable number tokens"],
        ["Verifier", "gpt-6-astra locates cells and writes the formula; Python compares the values"],
        ["Adjudicator", "gpt-6-sol with Python; never judges its own output, does not see the verifier’s reasoning"],
        ["Metric", "Share of answer-correct paragraphs with ≥ 1 wrong number; bootstrap 95% CI (1,000 resamples)"]]
table(s, L, 2.95, W, rows, [2.3, 9.833], size=17, row_h=0.48)

# ================================================================ 7 measurement reliability
s = slide(7, "6. Making the measurement reliable")
rows = [["Check", "What we found", "What we changed", "Result"],
        ["Extraction failures", "19–46% of paragraphs, varying by writer;\n12 of 15 sampled failures were truncated output",
         "Larger output budget; split number-dense\nparagraphs; keep complete claims", "0 of 15 failures"],
        ["Unverifiable claims", "31% abstained: extracted row labels\nwere paraphrased", "Require verbatim row labels",
         "18.8%, then ≈ 9.5%"],
        ["Extraction coverage", "Not known", "Compare with a regular-expression\nsweep of number tokens",
         "99.1% covered,\n2.4% fabricated"],
        ["False passes", "Not known", "Adjudicate 80 “supported” claims,\nstratified towards hard cases",
         "1 of 80"],
        ["Recall", "Not known", "Inject 300 errors of five types\ninto supported claims", "92.7% detected"]]
table(s, L, 1.55, W, rows, [2.4, 4.1, 3.8, 1.833], size=16, row_h=[0.5, 0.9, 0.75, 0.75, 0.75, 0.75],
      styles={(i, 3): {"bold": True, "color": NAVY, "size": 16} for i in range(1, 6)})
caption(s, L, 6.5, W, "Each component was measured directly before the main experiment, not assumed to work.", h=0.4)

# ================================================================ 8 main result
s = slide(8, "7. Main result")
rows = [["Writer", "Ans. acc.", "Faulty", "Rate", "95% CI"],
        ["gpt-6-astra", "0.495", "3 / 99", "3.0%", "[0.0, 7.1]"],
        ["gpt-6-sol", "0.455", "2 / 91", "2.2%", "[0.0, 5.5]"],
        ["claude-opus-5-5", "0.345", "8 / 69", "11.6%", "[4.3, 20.3]"]]
table(s, L, 1.6, 6.3, rows, [2.0, 1.1, 1.0, 0.95, 1.25], size=17, row_h=0.55,
      align=["l", "r", "r", "r", "r"], styles={(3, 3): {"bold": True}})
caption(s, L, 3.85, 6.3, "Table 1. Faulty: answer-correct paragraphs with at least one adjudication-confirmed error.", h=0.6)
bullets(s, L, 4.6, 6.3, 2.2, [
    "All 92 verifier flags were adjudicated individually; 36 were confirmed.",
    "claude-opus-5-5 is separated from the other two writers; gpt-6-astra and gpt-6-sol are not.",
    "The writer with the lowest answer accuracy has the highest error rate.",
], size=18, space=9)
pic, h = fit_picture(s, os.path.join(FIG, "main_result.png"), 7.2, 1.45, R - 7.2, 4.85)
caption(s, 7.2, 1.45 + h + 0.05, R - 7.2,
        "Figure 1. Before adjudication (light) and confirmed only (dark); 95% CIs.", h=0.4)

# ================================================================ 9 composition
s = slide(9, "8. Composition of the confirmed errors")
rows = [["Writer", "Claims per\n100 words", "Confirmed errors\nper 100 words", "Error types in answer-correct paragraphs"],
        ["gpt-6-astra", "7.42", "0.016", "unsupported 4"],
        ["gpt-6-sol", "7.95", "0.007", "unsupported 1, period 1"],
        ["claude-opus-5-5", "10.14", "0.114", "period 3, arithmetic 3, unsupported 2"]]
table(s, L, 1.55, W, rows, [2.5, 1.9, 2.4, 5.333], size=18, row_h=[0.72, 0.52, 0.52, 0.52],
      align=["l", "r", "r", "l"])
caption(s, L, 3.9, W, "Table 2. Claim density and confirmed errors by writer.", h=0.4)
rows = [["All 36 confirmed errors", "Count"],
        ["Period", "12"], ["Unsupported", "11"], ["Arithmetic", "9"],
        ["Scale or unit", "3"], ["Line item", "1"]]
table(s, L, 4.45, 5.0, rows, [3.7, 1.3], size=16, row_h=0.37, align=["l", "r"])
bullets(s, 6.3, 4.5, R - 6.3, 2.3, [
    "claude-opus-5-5 states about 10 numerical claims per 100 words, against 7 to 8 for the others.",
    "Its confirmed errors per 100 words are 7 to 16 times higher.",
    "Wrong periods and unsupported values outnumber arithmetic errors.",
], size=18, space=9)

# ================================================================ 10 two verifiers
s = slide(10, "9. Two verifier designs")
pic, h = fit_picture(s, os.path.join(FIG, "inject_recall.png"), L, 1.45, 6.9, 4.85)
caption(s, L, 1.45 + h + 0.05, 6.9, "Figure 2. Detection of 300 injected errors (60 per type).", h=0.4)
headed_bullets(s, 7.85, 1.65, R - 7.85, 5.0, [
    ("Deterministic rules", ["Match each claim to table cells and recompute in code.",
                             "Wrong on 100 of 100 adjudicated disputes.",
                             "After repair: 0 of 300 injected errors detected."]),
    ("Enforced recomputation", ["A model locates the cells and writes the formula; Python decides.",
                                "92.7% of injected errors detected.",
                                "1 false pass in 80 audited “supported” claims."]),
], size=18, head_size=20, gap=26, space=8)

# ================================================================ 11 census
s = slide(11, "10. Census of all 92 verifier flags")
pic, h = fit_picture(s, os.path.join(FIG, "census_by_label.png"), L, 1.45, 6.9, 4.85)
caption(s, L, 1.45 + h + 0.05, 6.9, "Figure 3. Share of flags confirmed by the adjudicator, by label.", h=0.4)
rows = [["Flags", "Confirmed", "Share"],
        ["All labels", "36 / 92", "39.1%"],
        ["Arithmetic", "9 / 62", "14.5%"],
        ["All other labels", "27 / 30", "90.0%"]]
table(s, 7.85, 1.65, R - 7.85, rows, [2.05, 1.55, 1.283], size=18, row_h=0.55,
      align=["l", "r", "r"], styles={(2, 0): {"color": RED, "bold": True}, (2, 1): {"color": RED},
                                     (2, 2): {"color": RED, "bold": True}})
bullets(s, 7.85, 4.2, R - 7.85, 2.5, [
    "Arithmetic is the most frequent label and the least reliable one.",
    "Excluding it, the verifier is right on 27 of 30 flags.",
    "The main table therefore counts confirmed errors only.",
], size=18, space=9)

# ================================================================ 12 arithmetic flags
s = slide(12, "11. Why most arithmetic flags are wrong")
pic, h = fit_picture(s, os.path.join(FIG, "arith_false_flags.png"), L, 1.45, 7.3, 4.85)
caption(s, L, 1.45 + h + 0.05, 7.3,
        "Figure 4. The 53 incorrect arithmetic flags by cause; red: nothing to compute.", h=0.4)
tf = textbox(s, 8.2, 1.6, R - 8.2, 5.1)
p = para(tf, True)
add_run(p, "Flagged as arithmetic errors, but correct", size=18, bold=True, color=NAVY)
examples = [("“Direct lending collateral pools remained unchanged at $85 billion.”", "no change asserted"),
            ("“Roughly one dollar in seven of operating cash flow was distributed to shareholders.”", "approximation"),
            ("“The excerpt reports a 36% decline in operating earnings.”", "different convention")]
for q, tag in examples:
    p = para(tf, False)
    p.space_before = Pt(16)
    p.line_spacing = 1.05
    add_run(p, q, size=17, italic=True)
    p = para(tf, False)
    p.space_before = Pt(3)
    add_run(p, tag, size=15, color=MUTED)

# ================================================================ 13 the gate
s = slide(13, "12. A step that decides what the sentence asserts")
rows = [["Verifier", "Flags", "Precision", "Arith.", "Retained", "Injected recall"],
        ["Enforced recomputation", "92", "39.1%", "14.5%", "36 / 36", "92.3%"],
        ["+ rule gate", "78", "46.2%", "18.8%", "36 / 36", "90.0%"],
        ["+ interpret, then verify", "83", "42.2%", "15.1%", "35 / 36", "96.0%"]]
table(s, L, 1.55, W, rows, [3.6, 1.2, 1.7, 1.3, 1.6, 2.733], size=17,
      row_h=[0.62, 0.52, 0.52, 0.52],
      align=["l", "r", "r", "r", "r", "r"],
      styles={(2, 2): {"bold": True}, (3, 5): {"bold": True}})
caption(s, L, 3.85, W, "Table 3. Both gates were frozen before any new data was verified. Precision is the metric "
        "the rule gate was tuned on, so that column favours it.", h=0.5)
headed_bullets(s, L, 4.55, 6.0, 2.45, [
    ("The gate fixes the reading first", [
        "Direction and base taken from the wording, not chosen to fit.",
        "Tolerance for “roughly” or “nearly” declared in advance.",
        "An error is reported only if no admissible reading agrees."]),
], size=17, head_size=18, space=6)
headed_bullets(s, 6.9, 4.55, R - 6.9, 2.45, [
    ("The two gates buy different things", [
        "Rules raise precision by admitting more conventions as legitimate.",
        "Interpreting first raises recall and passes fewer claims it should not.",
        "Dropping one convention costs 2.8 points of precision, returns 15 of scale recall."]),
], size=17, head_size=18, space=6)

# ================================================================ 14 blind spot
s = slide(14, "13. What the verifier cannot detect")
rows = [["Manipulation of a correct claim", "Detected"],
        ["Stated value replaced\n(injected line-item error)", "80% (48 / 60)"],
        ["One operand swapped with the\nvalue in the adjacent row", "25% (10 / 40)"]]
table(s, L, 2.2, 6.4, rows, [4.3, 2.1], size=19, row_h=[0.6, 1.0, 1.0],
      align=["l", "r"], styles={(2, 1): {"bold": True, "color": RED}})
caption(s, L, 5.3, 6.4, "Table 3. Detection by enforced recomputation.", h=0.4)
bullets(s, 7.3, 2.25, R - 7.3, 4.4, [
    "The verifier finds cells by following the claim’s own description, so a wrong row leads it to the same wrong row.",
    "Neither gate repairs this: 11, 11 and 14 of the same 40 swaps are detected.",
    "Every detection is labelled an arithmetic error, not a line-item error.",
    "Implausible values are caught; misattributed ones are not, so all reported rates are lower bounds.",
], size=19, space=14)

# ================================================================ 15 validating the reference
s = slide(15, "14. Validating the reference itself")
rows = [["Estimate nearly reported", "Reference it relied on", "What an audit of the reference found"],
        ["52–75% of answer-correct\nparagraphs contain an error", "Flags of the deterministic\nrule verifier",
         "0 of 100 disputed flags\nwere real errors"],
        ["Verifier recall of 1.2%", "Assumption: wrong final answer\nimplies a false claim",
         "57 of 60 such claims were true\nstatements about another quantity"],
        ["LLM judges recover\n30–41% of errors", "The 92 flags of enforced\nrecomputation",
         "56 of the 92 flags\nwere not errors"]]
table(s, L, 1.6, W, rows, [3.9, 3.9, 4.333], size=19, row_h=[0.62, 1.2, 1.2, 1.2])
caption(s, L, 6.0, W, "Table 4. Estimates withdrawn during the project. None of them appears in the results.", h=0.4)

# ================================================================ 16 limitations and ongoing work
s = slide(16, "15. Limitations and ongoing work")
headed_bullets(s, L, 1.85, 5.8, 4.9, [
    ("Limitations of the present results", [
        "One dataset (FinQA, US filings); paragraphs of 120–180 words.",
        "Only numerical claims; wording such as “strong growth” is not checked.",
        "36 confirmed errors: one writer is separated, not a full ranking.",
        "The adjudicator is a model with Python, not a human expert."]),
], size=19, head_size=21, space=16)
headed_bullets(s, 6.9, 1.85, R - 6.9, 4.9, [
    ("In progress for the final report", [
        "400 further FinQA examples and 200 from TAT-QA, gate frozen beforehand, every flag adjudicated.",
        "LLM judges compared on confirmed errors, copied against derived values.",
        "Calculator, table-lookup and revision conditions.",
        "A manual check of a claim sample, to bound the model adjudicator."]),
], size=19, head_size=21, space=16)

# ================================================================ 17 conclusion
s = slide(17, "16. Conclusion")
bullets(s, L, 1.7, W, 5.0, [
    "Among paragraphs with a correct final answer, 2–12% contain a confirmed wrong number; the writer with the "
    "lowest answer accuracy has the highest rate.",
    "Deterministic rules both raised false alarms and missed injected errors; enforced recomputation detects 92.7% "
    "of injected errors, but only 14.5% of its arithmetic flags are correct.",
    "Most incorrect flags concern sentences that contain no checkable calculation: deciding whether a sentence can be "
    "checked is the harder step.",
    "Every error counted in the results was adjudicated individually.",
], size=22, space=30)

# ================================================================ 18 references
s = slide(18, "References")
refs = [
    "Chen et al. FinQA: A Dataset of Numerical Reasoning over Financial Data. EMNLP 2021.",
    "Zhu et al. TAT-QA: A Question Answering Benchmark on a Hybrid of Tabular and Textual Content in Finance. ACL 2021.",
    "Chen et al. ConvFinQA: Exploring the Chain of Numerical Reasoning in Conversational Finance QA. EMNLP 2022.",
    "Islam et al. FinanceBench: A New Benchmark for Financial Question Answering. arXiv 2023.",
    "Min et al. FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation. EMNLP 2023.",
    "Wei et al. Long-form Factuality in Large Language Models. NeurIPS 2024.",
    "Gao et al. PAL: Program-aided Language Models. ICML 2023.",
    "Gou et al. CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing. ICLR 2024.",
    "Huang et al. Large Language Models Cannot Self-Correct Reasoning Yet. ICLR 2024.",
    "Guan et al. FinVerify: A Verification Framework for Financial Agents. arXiv 2026.",
]
tf = textbox(s, L, 1.6, W, 5.2)
for i, r_ in enumerate(refs):
    p = para(tf, i == 0)
    p.space_after = Pt(8)
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(0.5))))
    pPr.set("indent", str(-int(Inches(0.5))))
    add_run(p, f"[{i + 1}]  {r_}", size=16)

# ================================================================ 19 division of work
s = slide(19, "Division of work")
rows = [["Member", "Speaks", "Workstream for the written report"],
        ["张荧滢", "1–2", "Study design; verifier and audits; paper"],
        ["梅子健", "3–5", "Related work; error taxonomy and examples"],
        ["葛东林", "6–8", "Data and generation; extraction quality"],
        ["陆晓天", "9–12", "Verifier comparison; injection benchmark"],
        ["陈智凯", "13–17", "Checkability gate; held-out evaluation"]]
table(s, L, 1.7, W, rows, [2.4, 2.0, 7.733], size=19,
      row_h=[0.7, 0.62, 0.62, 0.62, 0.62, 0.62])
caption(s, L, 5.55, W, "Slide numbers refer to this deck. Each member hands off in order; 陈智凯 closes on slide 17.", h=0.4)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
