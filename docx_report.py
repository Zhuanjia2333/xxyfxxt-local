# -*- coding: utf-8 -*-
"""把分析报告 Markdown 转成 .docx（Word 可继续编辑）。"""
from __future__ import annotations

import io
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

NAVY = RGBColor(0x1F, 0x4E, 0x79)
INK = RGBColor(0x26, 0x26, 0x26)
GREY = RGBColor(0x59, 0x59, 0x59)
_BOLD = re.compile(r"(\*\*[^*]+\*\*)")


def _font(run, size=10.5, bold=False, color=INK, name="微软雅黑"):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def _spacing(p, before=0, after=4, line=1.5):
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line


def _cell_bg(cell, hexcolor):
    from docx.oxml import OxmlElement
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def _add_table(doc, header, rows):
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, h in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _spacing(p, 2, 2, 1.15)
        _font(p.add_run(h), 9, True, RGBColor(0xFF, 0xFF, 0xFF))
        _cell_bg(cell, "1F4E79")
    for row in rows:
        cells = table.add_row().cells
        for i, v in enumerate(row[: len(header)]):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            _spacing(p, 1, 1, 1.15)
            align = WD_ALIGN_PARAGRAPH.CENTER if (i > 0 and _numeric(v)) else WD_ALIGN_PARAGRAPH.LEFT
            p.alignment = align
            _font(p.add_run(str(v)), 9, False, INK)
    doc.add_paragraph()


def _numeric(v):
    s = str(v).replace(",", "").replace("%", "").strip()
    try:
        float(s)
        return True
    except ValueError:
        return False


def build_docx(res: dict, ledger: dict | None = None) -> bytes:
    from report import build_report

    md = build_report(res, ledger)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    style = doc.styles["Normal"]
    style.font.name = "微软雅黑"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    table_buf: list[list[str]] = []

    def flush_table():
        nonlocal table_buf
        if not table_buf:
            return
        header = table_buf[0]
        body = [r for r in table_buf[1:]]
        _add_table(doc, header, body)
        table_buf = []

    for raw in md.split("\n"):
        line = raw.rstrip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            table_buf.append(cells)
            continue
        flush_table()
        if not line.strip():
            continue
        if line.startswith("# "):
            p = doc.add_paragraph()
            _spacing(p, 0, 10, 1.3)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _font(p.add_run(line[2:].strip()), 18, True, NAVY)
        elif line.startswith("## "):
            p = doc.add_paragraph()
            _spacing(p, 14, 6, 1.3)
            _font(p.add_run(line[3:].strip()), 13, True, NAVY)
            pPr = p._p.get_or_add_pPr()
            from docx.oxml import OxmlElement
            bdr = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "8")
            bottom.set(qn("w:space"), "2")
            bottom.set(qn("w:color"), "1F4E79")
            bdr.append(bottom)
            pPr.append(bdr)
        elif line.startswith("> "):
            p = doc.add_paragraph()
            _spacing(p, 6, 6, 1.4)
            p.paragraph_format.left_indent = Cm(0.6)
            _font(p.add_run(line[2:].strip()), 9.5, False, GREY)
        elif line.strip().startswith("|"):
            continue
        else:
            p = doc.add_paragraph()
            _spacing(p, 2, 4, 1.6)
            p.paragraph_format.first_line_indent = Cm(0.74)
            for seg in _BOLD.split(line.strip()):
                if not seg:
                    continue
                bold = seg.startswith("**") and seg.endswith("**")
                _font(p.add_run(seg[2:-2] if bold else seg), 10.5, bold)
    flush_table()

    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()
