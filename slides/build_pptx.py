#!/usr/bin/env python3
"""Render deck_outline_and_script.md → FinTechAI_slides.pptx (layout only)."""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.oxml import parse_xml
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "FinTechAI_slides.pptx"
FIGS = ROOT / "回复" / "figs"

# 16:9
W, H = Inches(13.333), Inches(7.5)
MARGIN_L, MARGIN_R = Inches(0.7), Inches(0.7)
MARGIN_T = Inches(0.45)
NAVY = RGBColor(0x2C, 0x5A, 0xA0)
BLACK = RGBColor(0x00, 0x00, 0x00)
GRAY = RGBColor(0x44, 0x44, 0x44)
LIGHT = RGBColor(0x66, 0x66, 0x66)


def set_run(run, size_pt, bold=False, italic=False, color=BLACK, font="Times New Roman"):
    run.font.name = font
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


def add_text_box(slide, left, top, width, height):
    return slide.shapes.add_textbox(left, top, width, height)


def write_title(slide, text: str):
    box = add_text_box(slide, MARGIN_L, MARGIN_T, W - MARGIN_L - MARGIN_R, Inches(0.7))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    run = p.add_run()
    run.text = text
    set_run(run, 28, bold=True, color=BLACK)


def add_bullets(slide, items: list[str], top=Inches(1.25), size=20, max_items=5):
    box = add_text_box(
        slide,
        MARGIN_L,
        top,
        W - MARGIN_L - MARGIN_R,
        Inches(5.2),
    )
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items[:max_items]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.level = 0
        p.space_after = Pt(10)
        run = p.add_run()
        run.text = "•  " + item
        set_run(run, size, color=BLACK)


def add_notes(slide, script: str):
    notes = slide.notes_slide.notes_text_frame
    notes.clear()
    p = notes.paragraphs[0]
    run = p.add_run()
    run.text = script.strip()
    set_run(run, 12, color=BLACK)


def add_page_number(slide, n: int, total_skip_first=True):
    if n <= 1:
        return
    box = add_text_box(slide, W - Inches(1.2), H - Inches(0.4), Inches(0.9), Inches(0.3))
    tf = box.text_frame
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    run = p.add_run()
    run.text = str(n)
    set_run(run, 12, color=GRAY)


def set_cell_border(cell, top=None, bottom=None, left=None, right=None):
    """Set borders via tcPr ln elements. None = no line; tuple (pt, color)."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    # remove existing ln*
    for tag in ("lnL", "lnR", "lnT", "lnB"):
        el = tcPr.find(qn(f"a:{tag}"))
        if el is not None:
            tcPr.remove(el)

    def add_ln(name, spec):
        if spec is None:
            # empty border
            xml = (
                f'<a:{name} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="0">'
                f"<a:noFill/></a:{name}>"
            )
        else:
            w_emu = int(spec[0] * 12700)  # pt to EMU roughly 12700
            rgb = spec[1]
            hexcol = f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
            xml = (
                f'<a:{name} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="{w_emu}">'
                f'<a:solidFill><a:srgbClr val="{hexcol}"/></a:solidFill>'
                f"<a:prstDash val=\"solid\"/></a:{name}>"
            )
        tcPr.append(parse_xml(xml))

    add_ln("lnT", top)
    add_ln("lnB", bottom)
    add_ln("lnL", left)
    add_ln("lnR", right)


def style_three_line_table(table, rows, cols):
    thick = (1.5, (0, 0, 0))
    thin = (0.75, (0, 0, 0))
    for r in range(rows):
        for c in range(cols):
            cell = table.cell(r, c)
            # no verticals
            top = thick if r == 0 else (thin if r == 1 else None)
            bottom = thick if r == rows - 1 else None
            if r == 0:
                top = thick
                bottom = thin
            elif r == rows - 1:
                top = None
                bottom = thick
            else:
                top = None
                bottom = None
            set_cell_border(cell, top=top, bottom=bottom, left=None, right=None)
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    set_run(run, 16, bold=(r == 0), color=BLACK)


def fill_cell(cell, text, bold=False, size=16):
    tf = cell.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = text
    set_run(run, size, bold=bold, color=BLACK)


def add_caption(slide, text: str, top):
    box = add_text_box(slide, MARGIN_L, top, W - MARGIN_L - MARGIN_R, Inches(0.45))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    set_run(run, 14, italic=True, color=GRAY)


def build():
    prs = Presentation()
    prs.slide_width = W
    prs.slide_height = H
    blank = prs.slide_layouts[6]
    page = 0

    def new_slide():
        nonlocal page
        page += 1
        s = prs.slides.add_slide(blank)
        add_page_number(s, page)
        return s

    # --- 1 Title ---
    s = new_slide()
    box = add_text_box(s, MARGIN_L, Inches(2.0), W - MARGIN_L - MARGIN_R, Inches(2.2))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = (
        "Right Answer, Wrong Numbers: Measuring Numerical Faithfulness "
        "in LLM-Written Financial Commentary"
    )
    set_run(run, 28, bold=True)
    box2 = add_text_box(s, MARGIN_L, Inches(4.3), W - MARGIN_L - MARGIN_R, Inches(1.2))
    tf = box2.text_frame
    for i, line in enumerate(
        [
            "Group N · FinTech and Artificial Intelligence · December 2026",
            "Author 1 · Author 2 · Author 3 · Author 4",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        p.space_after = Pt(8)
        run = p.add_run()
        run.text = line
        set_run(run, 20, color=GRAY)
    add_notes(
        s,
        "Good afternoon. Our project looks at what happens when a language model is asked to write financial commentary rather than simply answer a question, and in particular at whether the numbers it puts in that commentary can be trusted. The title gives away our main finding: a model can get the answer right and still get the numbers wrong.",
    )

    # --- 2 Motivation ---
    s = new_slide()
    write_title(s, "1. Motivation: one paragraph, many numbers")
    add_bullets(
        s,
        [
            "An analyst asks a model a question about a filing; the model writes a short commentary rather than a bare number.",
            "The paragraph can contain several figures, only one of which answers the question that was asked.",
            "Example: the growth rate is calculated correctly, yet a revenue figure beside it is taken from the wrong year.",
            "By a QA benchmark the output scores full marks; a reader who trusts the paragraph has still been misled.",
            "Caption idea: Example from FinQA. The growth rate is correct; the base-year figure is taken from the wrong column.",
        ],
    )
    add_notes(
        s,
        "Here is the situation we care about. An analyst asks a model a question about a filing, and instead of a bare number the model writes a short commentary, which is much closer to how these systems are actually used. The paragraph on the left contains four figures, and only one of them is the answer to the question that was asked. In this particular example the growth rate is calculated correctly, so by the standard of a question-answering benchmark this output is completely correct, and yet the revenue figure beside it has been taken from the wrong year. A reader who trusts the paragraph has been misled, even though the system scored full marks.",
    )

    # --- 3 Two evaluations ---
    s = new_slide()
    write_title(s, "2. Two standard evaluations, and what each one misses")
    rows = [
        ["Evaluation", "What it checks", "Blind spot"],
        ["Financial QA (FinQA, TAT-QA)", "One gold answer per example", "The other numbers in the text"],
        [
            "LLM-as-judge factuality (FActScore-style)",
            "Each statement, judged by a model",
            "Derived values the judge does not recompute",
        ],
    ]
    table = s.shapes.add_table(3, 3, MARGIN_L, Inches(1.4), W - MARGIN_L - MARGIN_R, Inches(2.4)).table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            fill_cell(table.cell(r, c), val, bold=(r == 0), size=16)
    style_three_line_table(table, 3, 3)
    add_notes(
        s,
        "There are two established ways of measuring this, and our argument is that each of them has a blind spot. The first is financial question answering, where the model's single answer is compared against a gold value; this is a clean protocol, but it only ever inspects one number per example. The second borrows from work on long-form factuality: the text is split into individual statements and a second model is asked whether each statement is supported by the source. That approach does look at every statement, but it relies on the judge noticing the error by reading, which works well for a name or a date and much less well for a growth rate, because a growth rate has to be recomputed from two cells before anyone can tell whether it is right.",
    )

    # --- 4 Protocol ---
    s = new_slide()
    write_title(s, "3. Our protocol")
    add_bullets(
        s,
        [
            "Pipeline: Writer → Claim extraction → Programmatic verification.",
            "Extractor records value, scale, period, line item, and for derived claims the operation and operands.",
            "Verifier recomputes rather than judges, so failures can be named by kind.",
            "Six labels: supported · arithmetic · scale/unit · period · entity · unsupported.",
            "Plus two abstentions: entity-unchecked · unverifiable.",
        ],
    )
    add_notes(
        s,
        "Our protocol has three stages. A writer model is given a table and some surrounding text from a filing and is asked for a short analyst commentary; an extractor then decomposes that commentary into atomic numerical claims, recording for each one the value, the scale, the period, the line item and, where the value is derived, the operation and its operands; and finally a verifier checks every claim against the table. The important point is that the verifier recomputes rather than judges, which means that when a claim fails we can say which kind of failure it is: the arithmetic is wrong, the scale is out by a factor of a thousand, the figure belongs to another period, or it belongs to another line item. Two of the labels are abstentions, and we will come back to why we kept them.",
    )

    # --- 5 Setup ---
    s = new_slide()
    write_title(s, "4. Experimental setup")
    rows = [
        ["Item", "Choice"],
        ["Writers", "gpt-6-astra, claude-opus-5-5, gpt-6-sol"],
        ["Extractor", "claude-fable-5-2"],
        ["Judges", "claude-opus-5-5, gpt-6-sol"],
        ["Data", "FinQA test, 200 examples, seed 42; temperature 0"],
    ]
    table = s.shapes.add_table(5, 2, MARGIN_L, Inches(1.3), W - MARGIN_L - MARGIN_R, Inches(3.2)).table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            fill_cell(table.cell(r, c), val, bold=(r == 0 or c == 0), size=16)
    style_three_line_table(table, 5, 2)
    box = add_text_box(s, MARGIN_L, Inches(4.8), W - MARGIN_L - MARGIN_R, Inches(1.2))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = (
        "Footnote: extractor covers 99.1% of the verifiable number tokens in a paragraph "
        "(0.628 before excluding bare years, repeats and ordinals)."
    )
    set_run(run, 14, italic=True, color=GRAY)
    add_notes(
        s,
        "For the experiments we use two hundred examples drawn from the FinQA test set with a fixed seed, and three writer models of different families and sizes. The extractor is deliberately a different model from all three writers, and the judges we compare against are different again, so that no model is ever marking its own work. One number on this slide is worth pausing on: the extractor captures just over ninety-nine per cent of the verifiable numeric tokens in a paragraph, where by verifiable we mean that we exclude bare years, repeated mentions and list numbering, none of which are claims in their own right. Without that correction the figure looks like sixty-three per cent, and we report both so the comparison is honest.",
    )

    # --- 6 Result A + fig1 ---
    s = new_slide()
    write_title(s, "5. Result A: a correct answer does not mean correct numbers")
    add_bullets(
        s,
        [
            "2–12% of answer-correct paragraphs contain at least one confirmed wrong number (sol 0.022, astra 0.030, opus 0.116).",
            "Every error was individually adjudicated; before adjudication the same pipeline said 3–20%.",
            "Paired bars: before adjudication vs confirmed, with bootstrap 95% CIs; 200 examples per writer.",
            "Answer accuracy and numerical faithfulness are genuinely different quantities.",
        ],
        top=Inches(1.15),
        size=18,
        max_items=4,
    )
    img = FIGS / "fig1_P_by_model.png"
    pic_w = Inches(7.5)
    left = (W - pic_w) / 2
    s.shapes.add_picture(str(img), left, Inches(3.35), width=pic_w)
    add_caption(
        s,
        "Figure 1: P(paragraph contains at least one wrong number | final answer correct), by model, with bootstrap 95% confidence intervals.",
        Inches(6.55),
    )
    add_notes(
        s,
        "This is our first result. Among the paragraphs whose final answer is correct — that is, the ones a question-answering benchmark would score as a success — between two and twelve per cent still contain at least one incorrect number somewhere else in the text, where every one of those errors has been checked individually rather than taken from the verifier's word. The interval shown is a bootstrap confidence interval over examples. What this says is that answer accuracy and numerical faithfulness are genuinely different quantities, and that reporting only the first one gives a reader a misleading picture of how reliable the writing is.",
    )

    # --- 7 Which errors ---
    s = new_slide()
    write_title(s, "6. Which kinds of error survive a correct answer")
    add_bullets(
        s,
        [
            "Confirmed errors inside answer-correct paragraphs: unsupported 7 · period 4 · arithmetic 3.",
            "Pooled confirmed errors overall: period 12 · unsupported 11 · arithmetic 9 · scale 3 · line item 1.",
            "Arithmetic being large is encouraging for a calculator; scale and unsupported figures are not.",
            "That ordering shapes what one can do about the errors in practice.",
        ],
    )
    add_notes(
        s,
        "It is also worth asking what kind of errors these are, because that shapes what one can do about them. In our data the single largest category is plain arithmetic, followed by scale and unit confusions and by values with no support in the source at all. That ordering matters for the last part of the talk. Arithmetic being the largest category is in one sense encouraging, because a calculator ought to address it directly, and so the interesting question becomes whether handing the writer a calculator actually removes those errors in practice; the roughly two fifths of errors that are scale confusions or unsupported figures, on the other hand, are not something a calculator can help with at all.",
    )

    # --- 8 Two verifiers: fig3 left, fig2 right ---
    s = new_slide()
    write_title(s, "7. Two verifiers, two opposite failures")
    img_l = FIGS / "fig3_label_accuracy.png"
    img_r = FIGS / "fig2_inject_recall.png"
    pic_w = Inches(5.6)
    s.shapes.add_picture(str(img_l), MARGIN_L, Inches(1.25), width=pic_w)
    s.shapes.add_picture(str(img_r), MARGIN_L + pic_w + Inches(0.3), Inches(1.25), width=pic_w)
    add_caption(
        s,
        "Figure 3 (left): census accuracy by verifier label. Figure 2 (right): recall on 300 injected errors — rules 0%, enforced recomputation 92.7%.",
        Inches(5.5),
    )
    add_bullets(
        s,
        [
            "Deterministic rules: wrong on every one of 100 disputed cases; after repair, 0/300 injected errors.",
            "Enforced recomputation: 92.7% on injected errors, but arithmetic flags are right only ~1 in 7 (n=62).",
        ],
        top=Inches(5.95),
        size=16,
        max_items=2,
    )
    add_notes(
        s,
        "Our second result is about the measuring instrument rather than the writers, and it has two halves that point in opposite directions. The deterministic verifier we built first, which checks claims by rule and recomputation in code, turned out to flag errors that were not errors: of a hundred disputed cases we adjudicated, it was wrong in every single one, and once we had repaired the faults that caused that, it detected none of three hundred errors we deliberately injected. Enforced recomputation, where a model locates the cells and writes the formula but the program decides whether the numbers agree, recovers ninety-three per cent of those injected errors. However, it fails in its own way, and the census on the left shows exactly where: it is reliable on periods, on line items and on unsupported values, and it is right only about one time in seven when it reports an arithmetic error — which is also the error it reports most often.",
    )

    # --- 9 Why + fig4 ---
    s = new_slide()
    write_title(s, "8. Why that happens, and why it matters")
    add_bullets(
        s,
        [
            "53 incorrect arithmetic flags: convention mismatch 23 · arguable 14 · approximation 8 · no computation at all 4 · aggregation 4.",
            'Examples: "remained unchanged at $85 billion" · "roughly one dollar in seven" · "nearly doubled".',
            "The hard part is deciding whether a sentence is making a checkable numerical assertion.",
        ],
        top=Inches(1.15),
        size=18,
        max_items=3,
    )
    pic_w = Inches(7.2)
    left = (W - pic_w) / 2
    s.shapes.add_picture(str(FIGS / "fig4_arith_classes.png"), left, Inches(3.2), width=pic_w)
    add_caption(
        s,
        "Figure 4: Classification of the 53 incorrect arithmetic flags.",
        Inches(6.55),
    )
    add_notes(
        s,
        "When we classified those false flags, the reason turned out to be instructive. In about half the cases there genuinely is a computation, but the convention differs — which year serves as the base, whether a figure is a ratio or a percentage, how the result is rounded. In the rest there is no computation to check at all: the sentence says that a quantity remained unchanged, or that something roughly doubled, and the verifier, having been asked to verify, obligingly invents a formula and then reports that the formula does not come out. The lesson we take from this is that the difficult half of the problem is not doing the arithmetic. It is deciding whether a sentence is making a checkable numerical assertion in the first place, and neither of our verifiers makes that judgement explicitly.",
    )

    # --- 9b ---
    s = new_slide()
    write_title(s, "8b. What we are not reporting")
    add_bullets(
        s,
        [
            "We ran the LLM-judge comparison and are not reporting it.",
            "Judges recovered only about a third of verifier flags — but most flags were not true errors.",
            "On confirmed errors the sample is too small to say anything.",
            "Third time an unvalidated reference nearly became ground truth; auditing the reference caught it.",
        ],
    )
    add_notes(
        s,
        "We should mention an experiment we ran and decided not to report. We had intended to compare these verifiers against a language model acting as a judge, and the first numbers looked quite striking: the judges recovered only a third of the errors our verifier had flagged. But the census then told us that most of those flags were not errors, so a judge that refused to confirm them was simply right, and the apparent gap was in large part a measurement of our own mistakes. Restricted to the errors we could confirm, the sample is too small to say anything. This was the third occasion in the project where something unvalidated nearly became our ground truth, and in each case what caught it was auditing the reference rather than the system we were pointing it at.",
    )

    # --- 10 cannot see ---
    s = new_slide()
    write_title(s, "9. What the verifier still cannot see")
    add_bullets(
        s,
        [
            "Adjacent-row operand swap: detection 10/40 = 25%, against 80% when the substituted value is arbitrary.",
            "The verifier follows the claim's own description, so a wrong row leads it to the same wrong row.",
            "What the method detects is implausibility rather than misattribution.",
            "Reported rates are therefore lower bounds, loosest where one most wants them tight.",
        ],
    )
    add_notes(
        s,
        "There is one more limitation we want to put on the record, because it bounds everything on the earlier slides. Our verifier locates the cells a claim refers to by following the claim's own description, which means that when a writer has quoted the wrong row, the verifier is led to the same wrong row, recomputes consistently from it and finds nothing amiss. We tested this by taking supported claims and swapping one operand for the value in the neighbouring row, so that the magnitude stays plausible, and detection fell to one case in four. What the method detects, in other words, is implausibility rather than misattribution — and misattribution is precisely the quiet failure that matters in financial writing. The rates we reported are therefore lower bounds, and they are loosest exactly where one would most want them to be tight.",
    )

    # --- 11 Limitations ---
    s = new_slide()
    write_title(s, "10. Limitations")
    add_bullets(
        s,
        [
            "Single dataset of US filings.",
            "Short paragraphs rather than full reports.",
            "Only numeric claims, not qualitative language such as \"strong growth\".",
            "Extraction errors propagate into the measurement.",
            "Human audit covers 30 claims.",
        ],
    )
    add_notes(
        s,
        "We should be clear about what this does not establish. All of our evidence comes from one dataset of US filings and from short paragraphs rather than full reports; we check numbers and not qualitative characterisations such as calling growth strong; and because extraction sits upstream of verification, any claim the extractor mangles is a claim we cannot judge. The thirty claims we are checking by hand are there to put a bound on the last of these, not to remove it.",
    )

    # --- 12 Conclusion ---
    s = new_slide()
    write_title(s, "11. Conclusion")
    add_bullets(
        s,
        [
            "Answer accuracy and numerical faithfulness rank these systems differently.",
            "Both verification strategies fail, in opposite directions.",
            "The hard part is deciding what is checkable, not doing the arithmetic.",
        ],
    )
    add_notes(
        s,
        "To summarise: if a system writes financial commentary, the score it earns on a question-answering benchmark does not tell you how trustworthy its numbers are, and in our three writers it ranks them in the opposite order. Checking those numbers automatically is harder than it appears — a deterministic checker flagged errors that were not there and then, once corrected, found none that were, while enforced recomputation works well except on the category it invokes most often. What we would leave you with is the part that surprised us most: the difficult judgement is not arithmetic but deciding whether a sentence is making a checkable claim at all. Thank you — we are happy to take questions.",
    )

    # --- 13 References ---
    s = new_slide()
    write_title(s, "References")
    refs = [
        "Chen et al., FinQA: A Dataset of Numerical Reasoning over Financial Data, EMNLP 2021",
        "Zhu et al., TAT-QA: A Question Answering Benchmark on a Hybrid of Tabular and Textual Content in Finance, ACL 2021",
        "Min et al., FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation, EMNLP 2023",
        "FinVerify; FinGround; PAL; ReAct; CRITIC — full list in the report",
    ]
    add_bullets(s, refs, size=14, max_items=5)
    add_notes(s, "FinQA; TAT-QA; FActScore; FinVerify; FinGround; PAL; ReAct; CRITIC. Full list in the report.")

    # --- 14 Division ---
    s = new_slide()
    write_title(s, "Division of work")
    rows = [
        ["Workstream", "Owner"],
        ["Literature and related work", ""],
        ["Experiment and verifier", ""],
        ["Analysis and figures", ""],
        ["Writing and presentation", ""],
    ]
    table = s.shapes.add_table(5, 2, MARGIN_L, Inches(1.5), W - MARGIN_L - MARGIN_R, Inches(3.5)).table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            fill_cell(table.cell(r, c), val, bold=(r == 0), size=16)
    style_three_line_table(table, 5, 2)
    add_notes(s, "Names to be filled in.")

    prs.save(OUT)
    print(f"wrote {OUT} pages={page} size={OUT.stat().st_size}")


if __name__ == "__main__":
    build()
