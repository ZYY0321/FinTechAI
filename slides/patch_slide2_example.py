import sys
sys.path.insert(0, r"C:\Users\claudeuser\FinTechAI\slides")
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from build_pptx import style_three_line_table, NAVY, BLACK, GRAY

PATH = r"C:\Users\claudeuser\FinTechAI\slides\FinTechAI_slides.pptx"
prs = Presentation(PATH)
s = prs.slides[1]

# remove the old bullet body (TextBox 3), keep page number and title
for sh in list(s.shapes):
    if sh.name == "TextBox 3":
        sh._element.getparent().remove(sh._element)

def tb(l, t, w, h):
    box = s.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    return tf

def para(tf, first=False):
    return tf.paragraphs[0] if first else tf.add_paragraph()

def run(p, text, size=14, bold=False, italic=False, color=BLACK):
    r = p.add_run()
    r.text = text
    r.font.name = "Times New Roman"
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.color.rgb = color
    return r

# ---- left: the paragraph, with the faulty sentence in navy bold
tf = tb(0.7, 1.22, 7.1, 4.3)
p = para(tf, first=True)
p.space_after = Pt(6)
run(p, "claude-opus-5-5, on Republic Services (RSG 2012):", 14, italic=True, color=GRAY)

p = para(tf)
p.line_spacing = 1.15
run(p, "\u201cAdditions charged to expense rose to $29.7 million in 2012 from "
       "$21.0 million in 2011, an increase of about ", 15)
run(p, "41.4%", 15, bold=True)
run(p, ". \u2026 The allowance balance declined to $45.3 million at year-end 2012 "
       "from $48.1 million at the start of the year, ", 15)
run(p, "itself down from $50.9 million at the beginning of 2010", 15, bold=True, color=NAVY)
run(p, ".\u201d", 15)

# ---- right: the table rows
tf = tb(8.15, 1.22, 4.5, 0.4)
p = para(tf, first=True)
run(p, "Allowance for doubtful accounts ($m)", 13, italic=True, color=GRAY)

rows, cols = 4, 4
tbl = s.shapes.add_table(rows, cols, Inches(8.15), Inches(1.62),
                         Inches(4.5), Inches(1.5)).table
data = [["", "2012", "2011", "2010"],
        ["balance at beginning of year", "48.1", "50.9", "55.2"],
        ["additions charged to expense", "29.7", "21.0", "23.6"],
        ["balance at end of year", "45.3", "48.1", "50.9"]]
tbl.columns[0].width = Inches(2.34)
for c in range(1, 4):
    tbl.columns[c].width = Inches(0.72)
for i, row in enumerate(data):
    for j, val in enumerate(row):
        cell = tbl.cell(i, j)
        cell.text = val
        pa = cell.text_frame.paragraphs[0]
        r = pa.runs[0] if pa.runs else pa.add_run()
        r.font.name = "Times New Roman"
        r.font.size = Pt(13)
        r.font.bold = (i == 0)
        navy_cell = (i == 1 and j == 3)
        r.font.color.rgb = NAVY if navy_cell else BLACK
        r.font.bold = r.font.bold or navy_cell
style_three_line_table(tbl, rows, cols)

tf = tb(8.15, 3.25, 4.5, 1.2)
p = para(tf, first=True)
run(p, "The 2010 beginning balance is $55.2m. "
       "$50.9m is the 2011 beginning balance.", 14, color=NAVY)

# ---- bottom: the two-line punchline
tf = tb(0.7, 5.62, 11.93, 1.2)
p = para(tf, first=True)
p.space_after = Pt(4)
run(p, "Question: percentage change in additions charged to expense, 2011 to 2012.   "
       "Model answers 41.4%  \u2014  correct, and scored correct.", 17)
p = para(tf)
run(p, "The paragraph around that correct answer states a figure that is not in the table "
       "for the period it names.", 17, bold=True)

notes = s.notes_slide.notes_text_frame
notes.text = (
    "Here is the situation we are concerned with, and it is easier to show than to describe. "
    "An analyst asks a model about Republic Services' allowance for doubtful accounts, "
    "specifically how much the additions charged to expense changed between 2011 and 2012. "
    "The model answers forty-one point four per cent, which is correct, and on any question-answering "
    "benchmark this example scores full marks and we move on. But read the rest of what it wrote. "
    "Towards the end of the paragraph it says that the allowance balance was itself down from "
    "fifty point nine million at the beginning of 2010. If you look at the table on the right, "
    "the beginning balance for 2010 is fifty-five point two million. Fifty point nine is the beginning "
    "balance for 2011, one column across. Nothing about this is a hallucinated company or an invented "
    "figure \u2014 the number is real, it is simply attached to the wrong year, and it sits in a sentence "
    "that reads perfectly well. The question this paper asks is how often that happens in commentary "
    "we have already marked as correct, and whether we can measure it reliably."
)
prs.save(PATH)
print("ok")
