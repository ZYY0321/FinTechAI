"""Shared layout helpers for the FinTechAI deck."""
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
    tf = textbox(slide, L, 0.45, W, 0.75, anchor=MSO_ANCHOR.TOP)
    p = tf.paragraphs[0]
    add_run(p, text, size=32, bold=True, color=NAVY, font=HEAD)


def footer(slide, n):
    tf = textbox(slide, L, 7.0, 6.0, 0.3)
    add_run(tf.paragraphs[0], SHORT_TITLE, size=11, color=MUTED)
    tf = textbox(slide, R - 1.0, 7.0, 1.0, 0.3)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    add_run(p, str(n), size=11, color=MUTED)


def caption(slide, x, y, w, text, h=0.5):
    tf = textbox(slide, x, y, w, h)
    add_run(tf.paragraphs[0], text, size=14, italic=True, color=MUTED)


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


def new_slide(n, heading, notes=""):
    s = prs.slides.add_slide(BLANK)
    if heading:
        title(s, heading)
        footer(s, n)
    s.notes_slide.notes_text_frame.text = notes
    return s


