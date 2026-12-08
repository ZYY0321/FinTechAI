"""Build slides/FinTechAI_slides_v2.pptx: academic layout, figures from make_figs.py, notes = speaker script."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copy
from lxml import etree
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.oxml.ns import qn

from notes import NOTES

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figs")
OUT = os.path.join(os.path.dirname(HERE), "FinTechAI_slides_v2.pptx")

NAVY = RGBColor(0x1F, 0x3A, 0x5F)
INK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x6B, 0x6B, 0x6B)
RED = RGBColor(0xA2, 0x3B, 0x2C)
RULE = RGBColor(0x33, 0x33, 0x33)
LIGHTRULE = RGBColor(0xBF, 0xBF, 0xBF)

HEAD = "Cambria"
BODY = "Calibri"
SHORT_TITLE = "Right Answer, Wrong Numbers"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
L, R = 0.6, 12.733          # content left / right edges (inches)
W = R - L


# ---------------------------------------------------------------- helpers
def textbox(slide, x, y, w, h, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", 0)
    return tf


def add_run(p, text, size=18, bold=False, italic=False, color=INK, font=BODY):
    r = p.add_run()
    r.text = text
    f = r.font
    f.name = font
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.color.rgb = color
    return r


def para(tf, first):
    return tf.paragraphs[0] if first else tf.add_paragraph()


def set_bullet(p, level_in=0.28):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(level_in))))
    pPr.set("indent", str(-int(Inches(level_in))))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for e in pPr.findall(qn(tag)):
            pPr.remove(e)
    buClr = etree.SubElement(pPr, qn("a:buClr"))
    clr = etree.SubElement(buClr, qn("a:srgbClr"))
    clr.set("val", "1F3A5F")
    buFont = etree.SubElement(pPr, qn("a:buFont"))
    buFont.set("typeface", "Arial")
    bu = etree.SubElement(pPr, qn("a:buChar"))
    bu.set("char", "•")


def bullets(slide, x, y, w, h, items, size=18, space=10):
    """items: list of str or list of (text, style) run tuples."""
    tf = textbox(slide, x, y, w, h)
    for i, item in enumerate(items):
        p = para(tf, i == 0)
        p.space_after = Pt(space)
        p.line_spacing = 1.08
        set_bullet(p)
        runs = item if isinstance(item, list) else [(item, {})]
        for text, st in runs:
            add_run(p, text, size=st.get("size", size), bold=st.get("bold", False),
                    italic=st.get("italic", False), color=st.get("color", INK))
    return tf


def title(slide, text, number=None):
    tf = textbox(slide, L, 0.42, W, 0.7, anchor=MSO_ANCHOR.TOP)
    p = tf.paragraphs[0]
    add_run(p, text, size=30, bold=True, color=NAVY, font=HEAD)


def footer(slide, n):
    tf = textbox(slide, L, 7.0, 6.0, 0.3)
    add_run(tf.paragraphs[0], SHORT_TITLE, size=11, color=MUTED)
    tf = textbox(slide, R - 1.0, 7.0, 1.0, 0.3)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    add_run(p, str(n), size=11, color=MUTED)


def caption(slide, x, y, w, text, h=0.5):
    tf = textbox(slide, x, y, w, h)
    add_run(tf.paragraphs[0], text, size=13, italic=True, color=MUTED)


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w is not None:
        kw["width"] = Inches(w)
    if h is not None:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(path, Inches(x), Inches(y), **kw)


def fit_picture(slide, path, x, y, max_w, max_h):
    """Place a picture as large as possible inside the box, centred horizontally."""
    from PIL import Image
    iw, ih = Image.open(path).size
    scale = min(max_w / iw, max_h / ih)
    w, h = iw * scale, ih * scale
    return picture(slide, path, x + (max_w - w) / 2, y, w=w, h=h), h


def _ln(tcPr, tag, width_pt, color):
    for e in tcPr.findall(qn(tag)):
        tcPr.remove(e)
    ln = etree.SubElement(tcPr, qn(tag))
    if width_pt is None:
        ln.set("w", "0")
        etree.SubElement(ln, qn("a:noFill"))
    else:
        ln.set("w", str(int(Pt(width_pt))))
        sf = etree.SubElement(ln, qn("a:solidFill"))
        c = etree.SubElement(sf, qn("a:srgbClr"))
        c.set("val", "%02X%02X%02X" % (color[0], color[1], color[2]))
    return ln


def table(slide, x, y, w, rows, col_w, size=16, row_h=0.42, header_bold=True,
          align=None, styles=None):
    """Three-line table. rows[0] is the header. styles: {(r, c): dict(bold=, color=)}."""
    nr, nc = len(rows), len(rows[0])
    heights = row_h if isinstance(row_h, list) else [row_h] * nr
    shape = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(sum(heights)))
    tbl = shape.table
    # no built-in style, no banding
    tblPr = tbl._tbl.tblPr
    for attr in ("firstRow", "bandRow", "firstCol", "lastRow", "lastCol", "bandCol"):
        tblPr.set(attr, "0")
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is None:
        sid = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    for i in range(nr):
        tbl.rows[i].height = Inches(heights[i])
        for j in range(nc):
            cell = tbl.cell(i, j)
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            st = (styles or {}).get((i, j), {})
            add_run(p, rows[i][j], size=st.get("size", size),
                    bold=st.get("bold", header_bold and i == 0),
                    color=st.get("color", INK), italic=st.get("italic", False))
            if align and align[j] == "r":
                p.alignment = PP_ALIGN.RIGHT
            elif align and align[j] == "c":
                p.alignment = PP_ALIGN.CENTER
            tcPr = cell._tc.get_or_add_tcPr()
            for e in list(tcPr):
                if e.tag in (qn("a:solidFill"), qn("a:noFill")):
                    tcPr.remove(e)
            _ln(tcPr, "a:lnL", None, None)
            _ln(tcPr, "a:lnR", None, None)
            top = (1.5, RULE) if i == 0 else ((0.75, RULE) if i == 1 else (None, None))
            bot = (1.5, RULE) if i == nr - 1 else (None, None)
            _ln(tcPr, "a:lnT", top[0], top[1])
            _ln(tcPr, "a:lnB", bot[0], bot[1])
            etree.SubElement(tcPr, qn("a:noFill"))
            # schema order: lnL lnR lnT lnB ... fill
            order = [qn("a:lnL"), qn("a:lnR"), qn("a:lnT"), qn("a:lnB"), qn("a:noFill")]
            kids = sorted(list(tcPr), key=lambda e: order.index(e.tag) if e.tag in order else 99)
            for e in list(tcPr):
                tcPr.remove(e)
            for e in kids:
                tcPr.append(e)
    return shape


def box(slide, x, y, w, h, text, sub=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.background()
    shp.line.color.rgb = NAVY
    shp.line.width = Pt(1.25)
    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    add_run(p, text, size=19, bold=True, color=NAVY)
    return shp


def arrow(slide, x1, y, x2):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y), Inches(x2), Inches(y))
    c.line.color.rgb = NAVY
    c.line.width = Pt(1.5)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")


def new_slide(n, heading):
    s = prs.slides.add_slide(BLANK)
    if heading:
        title(s, heading)
        footer(s, n)
    s.notes_slide.notes_text_frame.text = NOTES.get(n, "")
    return s


# ---------------------------------------------------------------- 1 title
s = new_slide(1, None)
tf = textbox(s, 1.0, 2.0, 11.3, 1.0)
add_run(tf.paragraphs[0], "Right Answer, Wrong Numbers", size=44, bold=True, color=NAVY, font=HEAD)
tf = textbox(s, 1.0, 3.0, 11.6, 1.0)
add_run(tf.paragraphs[0], "Measuring Numerical Faithfulness in LLM-Written Financial Commentary",
        size=24, color=INK, font=HEAD)
tf = textbox(s, 1.0, 4.55, 11.3, 1.2)
add_run(tf.paragraphs[0], "Author 1 · Author 2 · Author 3 · Author 4", size=18, color=INK)
p = tf.add_paragraph()
p.space_before = Pt(6)
add_run(p, "Group N · FinTech and Artificial Intelligence · December 2026", size=16, color=MUTED)

# ---------------------------------------------------------------- 2 motivation
s = new_slide(2, "1. Motivation: one paragraph, many numbers")
tf = textbox(s, L, 1.5, 6.3, 5.3)
p = para(tf, True)
add_run(p, "Question (FinQA, Republic Services, 2012)", size=14, bold=True, color=MUTED)
p = para(tf, False)
p.space_before = Pt(4)
add_run(p, "What was the percentage change in the additions charged to expense from 2011 to 2012?", size=18)
p = para(tf, False)
p.space_before = Pt(8)
add_run(p, "Model answer: 41.4%", size=18, bold=True)
add_run(p, "   (gold answer 41.4%)", size=18, color=MUTED)
p = para(tf, False)
p.space_before = Pt(30)
add_run(p, "Excerpt from the paragraph written by claude-opus-5-5", size=14, bold=True, color=MUTED)
p = para(tf, False)
p.space_before = Pt(4)
p.line_spacing = 1.12
add_run(p, "“Additions charged to expense [rose] to $29.7 million in 2012 from $21.0 million in 2011, "
           "an increase of about 41.4% … the allowance balance declined to $45.3 million at year-end 2012 "
           "from $48.1 million at the start of the year, ", size=18, italic=True)
add_run(p, "itself down from $50.9 million at the beginning of 2010", size=18, italic=True, bold=True, color=RED)
add_run(p, ".”", size=18, italic=True)

tx = 7.35
tf = textbox(s, tx, 1.5, R - tx, 0.35)
add_run(tf.paragraphs[0], "Source table ($ million)", size=14, bold=True, color=MUTED)
rows = [["", "2012", "2011", "2010"],
        ["Balance at beginning of year", "48.1", "50.9", "55.2"],
        ["Additions charged to expense", "29.7", "21.0", "23.6"],
        ["Accounts written off", "(32.5)", "(23.8)", "(27.9)"],
        ["Balance at end of year", "45.3", "48.1", "50.9"]]
table(s, tx, 1.98, R - tx, rows, [3.023, 0.78, 0.78, 0.8], size=15, row_h=0.46,
      align=["l", "r", "r", "r"],
      styles={(1, 3): {"bold": True, "color": NAVY}, (1, 2): {"bold": True, "color": RED}})
caption(s, tx, 4.55, R - tx,
        "The stated $50.9m is the opening balance of 2011 (red). "
        "The opening balance of 2010 is $55.2m (blue).", h=0.8)

# ---------------------------------------------------------------- 3 evaluation practice
s = new_slide(3, "2. How such output is evaluated today")
rows = [["Practice", "What is checked", "What is not checked"],
        ["Financial QA benchmarks\n(FinQA, TAT-QA, FinanceBench)", "One final answer per example,\ncompared with a gold value",
         "Every other number written\nin the paragraph"],
        ["Claim-level factuality\n(FActScore, SAFE)", "Each statement, judged by a\nmodel against the source",
         "Derived values (growth, margins,\nratios) that require recomputation"]]
table(s, L, 1.6, W, rows, [3.9, 4.05, 4.183], size=17, row_h=[0.5, 0.95, 0.95])
tf = textbox(s, L, 4.4, W, 1.6)
p = para(tf, True)
add_run(p, "Research questions", size=16, bold=True, color=NAVY)
for t in ["How often does a paragraph whose final answer is correct still contain a wrong number?",
          "Can that frequency be measured reliably enough to report?"]:
    p = para(tf, False)
    p.space_before = Pt(6)
    set_bullet(p)
    add_run(p, t, size=18)

# ---------------------------------------------------------------- 4 method
s = new_slide(4, "3. Method: writer, claim extraction, verification")
bw, gap = 3.45, 0.89
xs = [L + i * (bw + gap) for i in range(3)]
for x, t in zip(xs, ["Writer", "Claim extraction", "Verification"]):
    box(s, x, 1.55, bw, 0.75, t)
for i in range(2):
    arrow(s, xs[i] + bw + 0.08, 1.925, xs[i + 1] - 0.08)
descs = ["Writes a 120–180-word analyst paragraph from a FinQA table and its surrounding text.",
         "Turns every number into an atomic claim: value, scale, period, line item; for derived values, the operation and operands.",
         "Checks each claim against the source and assigns one label, or abstains when the cells cannot be located."]
for x, d in zip(xs, descs):
    tf = textbox(s, x, 2.48, bw, 1.3)
    add_run(tf.paragraphs[0], d, size=15, color=INK)
rows = [["Label", "Meaning", "Example"],
        ["Supported", "Matches the source after recomputation", "—"],
        ["Arithmetic", "Operands correct, computed value wrong", "growth stated as 12% instead of 10%"],
        ["Scale or unit", "Wrong order of magnitude or unit", "$1.2 billion for $1.2 million"],
        ["Period", "Value belongs to another year", "2011 figure attributed to 2010"],
        ["Line item", "Value belongs to another row", "net income quoted as revenue"],
        ["Unsupported", "Value appears nowhere in the source", "an invented subtotal"]]
table(s, L, 3.95, W, rows, [2.2, 5.0, 4.933], size=15, row_h=0.39)

# ---------------------------------------------------------------- 5 setup
s = new_slide(5, "4. Experimental setup")
rows = [["Component", "Choice"],
        ["Data", "200 FinQA test examples (seed 42); 600 paragraphs in total"],
        ["Writers", "gpt-6-astra, gpt-6-sol, claude-opus-5-5; temperature 0"],
        ["Extractor", "claude-fable-5-2; covers 99.1% of checkable number tokens"],
        ["Verifier", "gpt-6-astra locates cells and writes the formula; Python compares the values"],
        ["Adjudicator", "gpt-6-sol with Python; never judges its own output, does not see the verifier’s reasoning"],
        ["Metric", "Share of answer-correct paragraphs with ≥ 1 wrong number; bootstrap 95% CI (1,000 resamples)"]]
table(s, L, 1.6, W, rows, [2.3, 9.833], size=17, row_h=0.62)

# ---------------------------------------------------------------- 6 main result
s = new_slide(6, "5. Main result")
rows = [["Writer", "Ans. acc.", "Faulty", "Rate", "95% CI"],
        ["gpt-6-astra", "0.495", "3 / 99", "3.0%", "[0.0, 7.1]"],
        ["gpt-6-sol", "0.455", "2 / 91", "2.2%", "[0.0, 5.5]"],
        ["claude-opus-5-5", "0.345", "8 / 69", "11.6%", "[4.3, 20.3]"]]
table(s, L, 1.6, 6.2, rows, [1.95, 1.05, 1.05, 0.9, 1.25], size=15, row_h=0.46,
      align=["l", "r", "r", "r", "r"], styles={(3, 3): {"bold": True}})
caption(s, L, 3.6, 6.2, "Table 1. Faulty: answer-correct paragraphs with at least one adjudication-confirmed error.", h=0.5)
bullets(s, L, 4.3, 6.2, 2.5, [
    "All 92 verifier flags were adjudicated individually; 36 were confirmed.",
    "The intervals separate claude-opus-5-5 from the other two writers, but not gpt-6-astra from gpt-6-sol.",
    "claude-opus-5-5 has the lowest answer accuracy and the highest error rate.",
], size=17, space=8)
pic, h = fit_picture(s, os.path.join(FIG, "main_result.png"), 7.0, 1.5, R - 7.0, 4.75)
caption(s, 7.0, 1.5 + h + 0.08, R - 7.0,
        "Figure 1. Estimate before adjudication (light) and after (dark); bars show 95% CIs.", h=0.5)

# ---------------------------------------------------------------- 7 composition
s = new_slide(7, "6. Composition of the confirmed errors")
rows = [["Writer", "Claims per\n100 words", "Confirmed errors\nper 100 words", "Error types in answer-correct paragraphs"],
        ["gpt-6-astra", "7.42", "0.016", "unsupported 4"],
        ["gpt-6-sol", "7.95", "0.007", "unsupported 1, period 1"],
        ["claude-opus-5-5", "10.14", "0.114", "period 3, arithmetic 3, unsupported 2"]]
table(s, L, 1.6, W, rows, [2.4, 1.9, 2.4, 5.433], size=16, row_h=[0.66, 0.45, 0.45, 0.45],
      align=["l", "r", "r", "l"])
caption(s, L, 3.68, W, "Table 2. Claim density and confirmed errors by writer.", h=0.4)
rows = [["Error type (all 36 confirmed)", "Count"],
        ["Period", "12"], ["Unsupported", "11"], ["Arithmetic", "9"],
        ["Scale or unit", "3"], ["Line item", "1"]]
table(s, L, 4.2, 5.2, rows, [3.9, 1.3], size=15, row_h=0.37, align=["l", "r"])
bullets(s, 6.4, 4.25, R - 6.4, 2.4, [
    "claude-opus-5-5 states about 10 numerical claims per 100 words, against 7 to 8 for the others.",
    "Its confirmed errors per 100 words are 7 to 16 times higher.",
    "Wrong periods and unsupported values are more common than arithmetic errors.",
], size=17, space=8)

# ---------------------------------------------------------------- 8 two verifiers
s = new_slide(8, "7. Two verifier designs")
pic, h = fit_picture(s, os.path.join(FIG, "inject_recall.png"), L, 1.5, 6.6, 4.75)
caption(s, L, 1.5 + h + 0.08, 6.6, "Figure 2. Detection of 300 injected errors (60 per type).", h=0.4)
tf = textbox(s, 7.6, 1.6, R - 7.6, 5.0)
blocks = [("Deterministic rules", ["Match each claim to table cells and recompute in code.",
                                   "Wrong on 100 of 100 adjudicated disputes.",
                                   "After repair: 0 of 300 injected errors detected."]),
          ("Enforced recomputation", ["A model locates the cells and writes the formula; Python decides.",
                                      "92.7% of injected errors detected.",
                                      "1 false pass in 80 audited “supported” claims."])]
first = True
for head, items in blocks:
    p = para(tf, first)
    if not first:
        p.space_before = Pt(18)
    first = False
    add_run(p, head, size=18, bold=True, color=NAVY)
    for it in items:
        p = para(tf, False)
        p.space_before = Pt(6)
        set_bullet(p)
        add_run(p, it, size=17)

# ---------------------------------------------------------------- 9 census
s = new_slide(9, "8. Census of all 92 verifier flags")
pic, h = fit_picture(s, os.path.join(FIG, "census_by_label.png"), L, 1.5, 6.6, 4.75)
caption(s, L, 1.5 + h + 0.08, 6.6, "Figure 3. Share of flags confirmed by the adjudicator, by label.", h=0.4)
rows = [["Flags", "Confirmed", "Share"],
        ["All labels", "36 / 92", "39.1%"],
        ["Arithmetic", "9 / 62", "14.5%"],
        ["All other labels", "27 / 30", "90.0%"]]
table(s, 7.6, 1.65, R - 7.6, rows, [2.4, 1.4, 1.333], size=16, row_h=0.46,
      align=["l", "r", "r"], styles={(2, 0): {"color": RED, "bold": True}, (2, 1): {"color": RED},
                                     (2, 2): {"color": RED, "bold": True}})
bullets(s, 7.6, 3.85, R - 7.6, 2.8, [
    "Arithmetic is the most frequent label and the least reliable one.",
    "Excluding it, the verifier is right on 27 of 30 flags.",
    "The main table therefore counts confirmed errors only.",
], size=17, space=8)

# ---------------------------------------------------------------- 10 arithmetic flags
s = new_slide(10, "9. Why most arithmetic flags are wrong")
pic, h = fit_picture(s, os.path.join(FIG, "arith_false_flags.png"), L, 1.5, 7.1, 4.75)
caption(s, L, 1.5 + h + 0.08, 7.1,
        "Figure 4. The 53 incorrect arithmetic flags by cause; red: no computation to check.", h=0.5)
tf = textbox(s, 8.05, 1.6, R - 8.05, 5.1)
p = para(tf, True)
add_run(p, "Flagged sentences that were correct", size=16, bold=True, color=NAVY)
examples = [("“Direct lending collateral pools remained unchanged at $85 billion.”", "no change asserted"),
            ("“Roughly one dollar in seven of operating cash flow was distributed to shareholders.”", "approximation"),
            ("“The excerpt reports a 36% decline in operating earnings.”", "different convention")]
for q, tag in examples:
    p = para(tf, False)
    p.space_before = Pt(12)
    p.line_spacing = 1.05
    add_run(p, q, size=16, italic=True)
    p = para(tf, False)
    p.space_before = Pt(2)
    add_run(p, tag, size=14, color=MUTED)

# ---------------------------------------------------------------- 11 blind spot
s = new_slide(11, "10. What the verifier cannot detect")
rows = [["Manipulation of a correct claim", "Detected"],
        ["Stated value replaced\n(injected line-item error)", "80% (48 / 60)"],
        ["One operand swapped with the\nvalue in the adjacent row", "25% (10 / 40)"]]
table(s, L, 1.65, 5.9, rows, [3.9, 2.0], size=17, row_h=[0.5, 0.8, 0.8], align=["l", "r"],
      styles={(2, 1): {"bold": True, "color": RED}})
caption(s, L, 3.95, 5.9, "Table 3. Detection by enforced recomputation.", h=0.5)
bullets(s, 7.1, 1.7, R - 7.1, 4.8, [
    "The verifier finds cells by following the claim’s own description.",
    "If the writer quoted the wrong row, the verifier reads the same wrong row and finds the claim consistent.",
    "It detects implausible values more reliably than misattributed ones.",
    "All reported error rates are therefore lower bounds.",
], size=18, space=12)

# ---------------------------------------------------------------- 12 validating the reference
s = new_slide(12, "11. Validating the reference itself")
rows = [["Estimate nearly reported", "Reference it relied on", "What an audit of the reference found"],
        ["52–75% of answer-correct\nparagraphs contain an error", "Flags of the deterministic\nrule verifier",
         "0 of 100 disputed flags\nwere real errors"],
        ["Verifier recall of 1.2%", "Assumption: wrong final answer\nimplies a false claim",
         "57 of 60 such claims were true\nstatements about another quantity"],
        ["LLM judges recover\n30–41% of errors", "The 92 flags of enforced\nrecomputation",
         "56 of the 92 flags\nwere not errors"]]
table(s, L, 1.6, W, rows, [3.9, 3.9, 4.333], size=17, row_h=[0.5, 0.95, 0.95, 0.95])
caption(s, L, 5.4, W, "Table 4. Estimates withdrawn during the project. None of them appears in the results.", h=0.5)

# ---------------------------------------------------------------- 13 limitations
s = new_slide(13, "12. Limitations")
bullets(s, L, 1.6, W, 5.0, [
    "One dataset (FinQA, US filings) and short paragraphs of 120–180 words rather than full reports.",
    "Only numerical claims are checked; qualitative wording such as “strong growth” is not.",
    "36 confirmed errors in total (2, 3 and 8 faulty paragraphs per writer): one writer is separated, not a full ranking.",
    "The adjudicator is a model with Python, not a human expert; a manual check is planned for the final report.",
    "Conditions with calculator, table lookup and revision were generated but not evaluated.",
], size=19, space=16)

# ---------------------------------------------------------------- 14 conclusion
s = new_slide(14, "13. Conclusion")
bullets(s, L, 1.6, W, 5.0, [
    "Among paragraphs with a correct final answer, 2–12% contain a confirmed wrong number; the writer with the lowest answer accuracy has the highest rate.",
    "Deterministic rules both raised false alarms and missed injected errors; enforced recomputation detects 92.7% of injected errors, but only 14.5% of its arithmetic flags are correct.",
    "Most incorrect flags concern sentences that make no checkable calculation, so deciding whether a sentence can be checked is the harder step.",
    "Next steps: an explicit “anything to check?” step before verification, a larger sample, and a human-checked subset.",
], size=19, space=16)

# ---------------------------------------------------------------- 15 references
s = new_slide(15, "References")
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
tf = textbox(s, L, 1.55, W, 5.2)
for i, r_ in enumerate(refs):
    p = para(tf, i == 0)
    p.space_after = Pt(7)
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(0.45))))
    pPr.set("indent", str(-int(Inches(0.45))))
    add_run(p, f"[{i + 1}]  {r_}", size=15)

# ---------------------------------------------------------------- 16 division of work
s = new_slide(16, "Division of work")
rows = [["Member", "Contribution"],
        ["Author 1", ""], ["Author 2", ""], ["Author 3", ""], ["Author 4", ""]]
table(s, L, 1.6, W, rows, [3.0, 9.133], size=17, row_h=0.6)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
