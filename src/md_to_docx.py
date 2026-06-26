# src/md_to_docx.py
# Minimal Markdown -> .docx converter tailored to the CG-Soup paper draft.
# Handles: #/##/###/#### headings, **bold**/*italic*/`code` inline, pipe tables
# (including tables nested in '>' blockquotes), bullet lists, '---' rules, and
# embeds any PNG referenced in backticks (used by the figure index).
#
# Usage:
#   .venv\Scripts\python.exe src\md_to_docx.py docs\paper_draft_methods_results_discussion.md [out.docx]

from __future__ import annotations
import os, re, sys

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

INLINE = re.compile(r"(\*\*.+?\*\*|\*[^*]+?\*|`[^`]+?`)")
IMG_IN_CODE = re.compile(r"`([^`]+\.png)`")


def add_runs(p, text):
    for tok in INLINE.split(text):
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = p.add_run(tok[2:-2]); r.bold = True
        elif tok.startswith("*") and tok.endswith("*"):
            r = p.add_run(tok[1:-1]); r.italic = True
        elif tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1]); r.font.name = "Consolas"; r.font.size = Pt(9)
            r.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        else:
            p.add_run(tok)


def _set_cell_bg(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def add_table(doc, rows):
    header, body = rows[0], rows[2:]            # rows[1] is the |---| separator
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    for j, c in enumerate(header):
        cell = t.rows[0].cells[j]; cell.paragraphs[0].clear()
        add_runs(cell.paragraphs[0], c.strip())
        for run in cell.paragraphs[0].runs:
            run.bold = True
        _set_cell_bg(cell, "D9E2F3")
    for row in body:
        cells = t.add_row().cells
        for j, c in enumerate(row):
            if j < len(cells):
                cells[j].paragraphs[0].clear()
                add_runs(cells[j].paragraphs[0], c.strip())
    doc.add_paragraph()


def parse_table_block(lines):
    """lines: list of raw '|...|' rows -> list of cell-lists."""
    rows = []
    for ln in lines:
        cells = [c for c in ln.strip().strip("|").split("|")]
        rows.append(cells)
    return rows


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "docs/paper_draft_methods_results_discussion.md"
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.expanduser("~"), "Downloads", "CG-Soup_Paper_Draft.docx")
    base = os.path.dirname(os.path.abspath(src))
    root = os.path.dirname(base)                 # repo root (for output/figures paths)

    with open(src, encoding="utf-8") as f:
        raw = [l.rstrip("\n") for l in f]

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)

    i = 0
    while i < len(raw):
        line = raw[i]
        s = line.strip()

        # strip a single leading blockquote marker so quoted tables/captions render
        if s.startswith(">"):
            s = s[1:].strip()

        if not s:
            i += 1; continue

        # tables (consecutive lines containing '|'), possibly blockquoted
        def is_tab(x):
            x = x.strip()
            x = x[1:].strip() if x.startswith(">") else x
            return x.startswith("|") and x.count("|") >= 2
        if is_tab(line):
            block = []
            while i < len(raw) and is_tab(raw[i]):
                t = raw[i].strip()
                t = t[1:].strip() if t.startswith(">") else t
                block.append(t)
                i += 1
            if len(block) >= 2:
                add_table(doc, parse_table_block(block))
            continue

        if s.startswith("#### "):
            doc.add_heading(s[5:], level=3)
        elif s.startswith("### "):
            doc.add_heading(s[4:], level=2)
        elif s.startswith("## "):
            doc.add_heading(s[3:], level=1)
        elif s.startswith("# "):
            h = doc.add_heading("", level=0); add_runs(h, s[2:])
        elif s.startswith("---"):
            doc.add_paragraph()                  # light separator
        elif s.startswith(("* ", "- ")):
            p = doc.add_paragraph(style="List Bullet")
            add_runs(p, s[2:])
            m = IMG_IN_CODE.search(s)            # embed figure if a .png is referenced
            if m:
                path = os.path.join(root, m.group(1))
                if os.path.exists(path):
                    doc.add_picture(path, width=Inches(6.0))
                    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            p = doc.add_paragraph()
            add_runs(p, s)

        i += 1

    os.makedirs(os.path.dirname(out), exist_ok=True)
    doc.save(out)
    print("[save]", out)


if __name__ == "__main__":
    main()
