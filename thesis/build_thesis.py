"""Build the BSc thesis (DOCX + PDF via Microsoft Word) from thesis/chapters/*.md.

Format (restart brief §10-11): A4, single column, Times New Roman 12 pt, 1.5 spacing, justified; margins
L 1.5", R/T/B 1"; chapter titles 16 pt bold on a new page, headings 14 pt bold, sub-headings 12 pt bold;
captions 10.5 pt (figure captions below figures, table captions above tables); IEEE numeric citations ordered by
first appearance; title page without page number, preliminary pages in lower-case Roman numerals, Arabic from
Chapter 1 (bottom centre); updateable TOC / List of Figures / List of Tables (Word fields); editable equations.

Markup: # chapter / ## section / ### subsection ({-} = unnumbered); **bold**, *italic*, `code`; $inline$;
$$display$$ {#eq:id}; [@key] or [@a; @b] citations; ![caption](path){#fig:id}; ::table file.csv {#tbl:id} caption;
pipe tables followed by ': caption {#tbl:id}'; @fig:id / @tbl:id / @eq:id cross-references; - / 1. lists;
::center text, ::big text, ::pagebreak, ::toc, ::lof, ::lot, ::section-prelim, ::section-main, ::signature.
Unknown citation keys, cross-references or figure files abort the build.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from latex2mathml.converter import convert as tex2mml
from lxml import etree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
XSL = Path(r"C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL")
_xslt = etree.XSLT(etree.parse(str(XSL)))
TNR = "Times New Roman"


# ------------------------------------------------------------------ bibliography (IEEE)
def load_refs() -> dict:
    refs = {}
    for f in (ROOT / "research" / "literature" / "sources").glob("*.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("status", "").startswith("verified"):
            refs[f.stem] = r
    for k, r in json.loads((ROOT / "research" / "literature" / "web_sources.json").read_text(encoding="utf-8")).items():
        refs[k] = r
    return refs


def ieee_authors(auth: list) -> str:
    names = []
    for a in auth:
        fam, giv = a.get("family", ""), a.get("given", "")
        ini = " ".join(f"{p[0]}." for p in re.split(r"[\s\-]+", giv) if p and p[0].isalpha())
        names.append(f"{ini} {fam}".strip())
    if not names:
        return ""
    if len(names) > 6:
        return names[0] + " et al."
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + (", and " if len(names) > 2 else " and ") + names[-1]


def ieee_entry(r: dict) -> list[tuple[str, bool]]:
    """Return runs [(text, italic)] of an IEEE-style reference."""
    if r.get("type") == "book":
        return [(f"{r['author']}, ", False), (r["title"], True),
                (f". {r['publisher']}, {r['year']}. [Online]. Available: {r['url']}", False)]
    if r.get("type") == "web":
        a = r.get("author", "")
        return [(f"{a}, “{r['title']},” ", False), (r.get("container", ""), True),
                (f", {r.get('year', 'n.d.')}. [Online]. Available: {r['url']} (accessed {r['accessed']}).", False)]
    au = ieee_authors(r.get("authors", []))
    title = re.sub(r"\s+", " ", r.get("title", "")).strip()
    runs = [(f"{au}, “{title},” ", False)]
    if r.get("arxiv"):
        runs.append((f"arXiv preprint arXiv:{r['arxiv']}, {r.get('year')}.", False))
        return runs
    cont = r.get("container", "")
    runs.append((cont, True))
    tail = ""
    if r.get("volume"):
        tail += f", vol. {r['volume']}"
    if r.get("issue"):
        tail += f", no. {r['issue']}"
    if r.get("pages"):
        p = str(r["pages"]).replace("-", "–")
        tail += f", pp. {p}" if "–" in p else f", Art. no. {p}"
    tail += f", {r.get('year')}"
    if r.get("doi"):
        tail += f", doi: {r['doi']}."
    runs.append((tail, False))
    return runs


# ------------------------------------------------------------------ docx helpers
def set_font(run, size=None, bold=None, italic=None):
    run.font.name = TNR
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), TNR)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_field(paragraph, instr: str, placeholder: str = " "):
    def fc(t):
        el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), t); return el
    r1 = paragraph.add_run(); r1._r.append(fc("begin"))
    r2 = paragraph.add_run(); it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = instr
    r2._r.append(it)
    r3 = paragraph.add_run(); r3._r.append(fc("separate"))
    r4 = paragraph.add_run(placeholder)
    r5 = paragraph.add_run(); r5._r.append(fc("end"))
    for r in (r1, r2, r3, r4, r5):
        set_font(r)


def omml(latex: str, display: bool):
    return _xslt(etree.fromstring(tex2mml(latex, display="block" if display else "inline").encode())).getroot()


def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), hexcolor)
    tcPr.append(s)


def no_borders(table):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{e}"); el.set(qn("w:val"), "nil"); b.append(el)
    tblPr.append(b)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trPr.append(h)
    cs = OxmlElement("w:cantSplit"); cs.set(qn("w:val"), "true"); trPr.append(cs)


def page_numbering(section, fmt: str, start: int | None):
    sectPr = section._sectPr
    pg = sectPr.find(qn("w:pgNumType"))
    if pg is None:
        pg = OxmlElement("w:pgNumType"); sectPr.append(pg)
    pg.set(qn("w:fmt"), fmt)
    if start is not None:
        pg.set(qn("w:start"), str(start))


# ------------------------------------------------------------------ builder
class Builder:
    def __init__(self, refs: dict, labels: dict):
        self.refs, self.labels = refs, labels
        self.order: list[str] = []
        self.doc = Document()
        self.chapter, self.chlabel, self.sec = 0, "0", [0, 0]
        self.n = {"fig": 0, "tbl": 0, "eq": 0}
        self.fresh_page = False
        self._styles()
        self._page(self.doc.sections[0])

    def _page(self, s):
        s.page_height, s.page_width = Cm(29.7), Cm(21.0)
        s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Inches(1.5), Inches(1), Inches(1), Inches(1)
        s.header_distance, s.footer_distance = Inches(0.5), Inches(0.5)

    def _styles(self):
        st = self.doc.styles
        n = st["Normal"]; n.font.name, n.font.size = TNR, Pt(12)
        n.element.rPr.rFonts.set(qn("w:eastAsia"), TNR)
        n.paragraph_format.line_spacing, n.paragraph_format.space_after = 1.5, Pt(6)
        for lvl, size in ((1, 16), (2, 14), (3, 12)):
            h = st[f"Heading {lvl}"]
            h.font.name, h.font.size, h.font.bold, h.font.italic = TNR, Pt(size), True, False
            h.font.color.rgb = RGBColor(0, 0, 0)
            rf = h.element.rPr.rFonts
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rf.set(qn(a), TNR)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            pf = h.paragraph_format
            pf.space_before, pf.space_after, pf.keep_with_next = Pt(18 if lvl > 1 else 0), Pt(10), True
            pf.line_spacing = 1.5
        for name in ("FigureCaption", "TableCaption"):
            s = st.add_style(name, 1)
            s.base_style = st["Normal"]
            s.font.name, s.font.size = TNR, Pt(10.5)
            s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            s.paragraph_format.line_spacing, s.paragraph_format.space_after = 1.15, Pt(10)
            s.paragraph_format.space_before = Pt(2 if name == "FigureCaption" else 8)
        for nm in ("TOC 1", "TOC 2", "TOC 3", "table of figures"):
            try:
                s = st[nm]
            except KeyError:
                s = st.add_style(nm, 1)
            s.font.name, s.font.size = TNR, Pt(12)
            s.paragraph_format.line_spacing, s.paragraph_format.space_after = 1.15, Pt(3)

    # ---- inline
    def cite(self, keys: list[str]) -> str:
        nums = []
        for k in keys:
            if k not in self.refs:
                raise KeyError(f"unknown citation key: {k}")
            if k not in self.order:
                self.order.append(k)
            nums.append(self.order.index(k) + 1)
        nums = sorted(set(nums))
        groups, i = [], 0
        while i < len(nums):
            j = i
            while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                j += 1
            groups.append(f"[{nums[i]}]–[{nums[j]}]" if j - i >= 2 else ", ".join(f"[{x}]" for x in nums[i:j + 1]))
            i = j + 1
        return ", ".join(groups)

    def resolve(self, text: str) -> str:
        text = re.sub(r"\[((?:@[\w\-]+(?:;\s*)?)+)\]", lambda m: self.cite(re.findall(r"@([\w\-]+)", m.group(1))), text)

        def xref(m):
            key = f"{m.group(1)}:{m.group(2)}"
            if key not in self.labels:
                raise KeyError(f"unknown cross-reference {key}")
            return {"fig": "Figure ", "tbl": "Table ", "eq": ""}[m.group(1)] + self.labels[key]
        return re.sub(r"@(fig|tbl|eq):([\w\-]+)", xref, text)

    def runs(self, p, text: str, size=None):
        text = self.resolve(text)
        for t in re.split(r"(\$[^$]+\$|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)", text):
            if not t:
                continue
            if t.startswith("$") and t.endswith("$") and len(t) > 2:
                p._p.append(omml(t[1:-1], False))
            elif t.startswith("**"):
                r = p.add_run(t[2:-2]); set_font(r, size, bold=True)
            elif t.startswith("*") and len(t) > 2:
                r = p.add_run(t[1:-1]); set_font(r, size, italic=True)
            elif t.startswith("`"):
                r = p.add_run(t[1:-1]); r.font.name = "Consolas"; r.font.size = Pt(10.5)
            else:
                r = p.add_run(t); set_font(r, size)

    # ---- blocks
    def para(self, text, style=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
        p = self.doc.add_paragraph(style=style)
        p.alignment = align
        self.runs(p, text)
        return p

    def heading(self, level: int, text: str):
        unnum = "{-}" in text
        text = text.replace("{-}", "").strip()
        if level == 1:
            am = re.match(r"Appendix ([A-Z])", text)
            if am:
                self.chlabel, self.n = am.group(1), {"fig": 0, "tbl": 0, "eq": 0}
            if not unnum:
                self.chapter += 1
                self.chlabel, self.sec, self.n = str(self.chapter), [0, 0], {"fig": 0, "tbl": 0, "eq": 0}
                h = self.doc.add_heading(level=1)
                h.alignment = WD_ALIGN_PARAGRAPH.CENTER
                h.paragraph_format.page_break_before = not self.fresh_page
                self.fresh_page = False
                r = h.add_run(f"CHAPTER {self.chapter}"); set_font(r, 16, bold=True)
                r.add_break()
                r2 = h.add_run(text.upper()); set_font(r2, 16, bold=True)
                return
            h = self.doc.add_heading(level=1)
            h.alignment = WD_ALIGN_PARAGRAPH.CENTER
            h.paragraph_format.page_break_before = not self.fresh_page
            self.fresh_page = False
            r = h.add_run(text.upper()); set_font(r, 16, bold=True)
            return
        if not unnum and self.chapter > 0 and not self.chlabel.isalpha():
            if level == 2:
                self.sec = [self.sec[0] + 1, 0]; text = f"{self.chapter}.{self.sec[0]} {text}"
            else:
                self.sec[1] += 1; text = f"{self.chapter}.{self.sec[0]}.{self.sec[1]} {text}"
        h = self.doc.add_heading(level=level)
        self.runs(h, text, size=14 if level == 2 else 12)

    def _num(self, kind):
        self.n[kind] += 1
        return f"{self.chlabel}.{self.n[kind]}"

    def equation(self, latex, label):
        num = self._num("eq")
        t = self.doc.add_table(rows=1, cols=2); no_borders(t); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c0, c1 = t.rows[0].cells
        c0.width, c1.width = Inches(5.2), Inches(0.8)
        p = c0.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        mp = OxmlElement("m:oMathPara"); mp.append(omml(latex, True)); p._p.append(mp)
        q = c1.paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = q.add_run(f"({num})"); set_font(r)
        for cell in (c0, c1):
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)

    def figure(self, caption, path, label, width_in=6.0):
        num = self._num("fig")
        full = (HERE / path).resolve()
        if not full.exists():
            raise FileNotFoundError(full)
        p = self.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.line_spacing = 1.0
        p.add_run().add_picture(str(full), width=Inches(width_in))
        c = self.doc.add_paragraph(style="FigureCaption")
        r = c.add_run(f"Figure {num}: "); set_font(r, 10.5, bold=True)
        self.runs(c, caption, size=10.5)

    def table(self, rows, caption, label, font=9.5):
        if caption or label:                     # uncaptioned tables (e.g. abbreviations) are unnumbered and not in the LOT
            num = self._num("tbl")
            c = self.doc.add_paragraph(style="TableCaption"); c.paragraph_format.keep_with_next = True
            r = c.add_run(f"Table {num}: "); set_font(r, 10.5, bold=True)
            self.runs(c, caption, size=10.5)
        t = self.doc.add_table(rows=len(rows), cols=len(rows[0])); t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        repeat_header(t.rows[0])
        keep = len(rows) <= 13                    # short tables are kept on one page (review item 17)
        textcol = {j for j in range(len(rows[0])) if any(len(str(r[j])) > 30 for r in rows[1:] if j < len(r))}
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                cell = t.cell(i, j)
                p = cell.paragraphs[0]
                p.paragraph_format.line_spacing, p.paragraph_format.space_after = 1.0, Pt(0)
                p.paragraph_format.keep_with_next = keep and i < len(rows) - 1
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if (j == 0 or j in textcol) else WD_ALIGN_PARAGRAPH.CENTER
                self.runs(p, str(val), size=font)
                if i == 0:
                    for rr in p.runs:
                        rr.bold = True
                    shade(cell, "E7E6E6")
            if i > 0:
                trPr = t.rows[i]._tr.get_or_add_trPr()
                cs = OxmlElement("w:cantSplit"); cs.set(qn("w:val"), "true"); trPr.append(cs)
        sp = self.doc.add_paragraph(); sp.paragraph_format.space_after = Pt(4); sp.paragraph_format.line_spacing = 1.0

    def new_section(self, fmt: str, start: int | None):
        s = self.doc.add_section(WD_SECTION.NEW_PAGE)
        self._page(s)
        s.footer.is_linked_to_previous = False
        fp = s.footer.paragraphs[0]
        fp.text = ""
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field(fp, "PAGE", "1")
        page_numbering(s, fmt, start)
        self.fresh_page = True

    def references(self):
        h = self.doc.add_heading(level=1); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        h.paragraph_format.page_break_before = True
        r = h.add_run("REFERENCES"); set_font(r, 16, bold=True)
        for i, k in enumerate(self.order, 1):
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(1.0), Cm(-1.0)
            p.paragraph_format.line_spacing, p.paragraph_format.space_after = 1.0, Pt(5)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(f"[{i}]\t"); set_font(r, 11)
            for txt, it in ieee_entry(self.refs[k]):
                r = p.add_run(txt); set_font(r, 11, italic=it)


def new_list_number(doc) -> int:
    """New numbering instance of the 'List Number' abstract numbering, restarting at 1."""
    style_num = doc.styles["List Number"].element.pPr.numPr.numId.val
    numbering = doc.part.numbering_part.element
    abstract = next(n.abstractNumId.val for n in numbering.num_lst if n.numId == style_num)
    num = numbering.add_num(abstract)
    num.add_lvlOverride(ilvl=0).add_startOverride(1)
    return num.numId


def first_pass(texts) -> dict:
    labels, ch, n = {}, "0", {}
    count = 0
    for t in texts:
        for line in t.splitlines():
            if line.startswith("# "):
                am = re.match(r"# Appendix ([A-Z])", line)
                if am:
                    ch, n = am.group(1), {}
                elif "{-}" not in line:
                    count += 1; ch, n = str(count), {}
            for kind in ("fig", "tbl", "eq"):
                for lab in re.findall(r"\{#" + kind + r":([\w\-]+)\}", line):
                    n[kind] = n.get(kind, 0) + 1
                    labels[f"{kind}:{lab}"] = f"({ch}.{n[kind]})" if kind == "eq" else f"{ch}.{n[kind]}"
    return labels


def build(out: Path):
    files = sorted((HERE / "chapters").glob("*.md"))
    texts = [f.read_text(encoding="utf-8") for f in files]
    b = Builder(load_refs(), first_pass(texts))
    for fname, text in zip(files, texts):
        if fname.name.startswith("90"):
            b.references()
        lines, i, buf = text.splitlines(), 0, []

        def flush():
            if buf:
                b.para(" ".join(buf)); buf.clear()
        while i < len(lines):
            ln = lines[i].rstrip()
            s = ln.strip()
            if not s:
                flush(); i += 1; continue
            if s.startswith("<!--"):
                flush()
                while "-->" not in lines[i]:
                    i += 1
                i += 1; continue
            m = re.match(r"^(#{1,3})\s+(.*)", ln)
            if m:
                flush(); b.heading(len(m.group(1)), m.group(2)); i += 1; continue
            if s.startswith("::section-prelim"):
                flush(); b.new_section("lowerRoman", 2); i += 1; continue
            if s.startswith("::section-main"):
                flush(); b.new_section("decimal", 1); i += 1; continue
            if s.startswith("::pagebreak"):
                flush(); b.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE); i += 1; continue
            if s.startswith(("::center", "::big")):
                flush()
                p = b.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(4)
                b.runs(p, s.split(" ", 1)[1] if " " in s else "", size=18 if s.startswith("::big") else 12)
                if s.startswith("::big"):
                    for r in p.runs:
                        r.bold = True
                i += 1; continue
            if s in ("::toc", "::lof", "::lot"):
                flush()
                title = {"::toc": "TABLE OF CONTENTS", "::lof": "LIST OF FIGURES", "::lot": "LIST OF TABLES"}[s]
                h = b.doc.add_paragraph() if s == "::toc" else b.doc.add_heading(level=1)
                h.alignment = WD_ALIGN_PARAGRAPH.CENTER
                h.paragraph_format.page_break_before = True
                r = h.add_run(title); set_font(r, 16, bold=True)
                instr = {"::toc": 'TOC \\o "1-3" \\h \\z \\u', "::lof": 'TOC \\h \\z \\t "FigureCaption,1"',
                         "::lot": 'TOC \\h \\z \\t "TableCaption,1"'}[s]
                add_field(b.doc.add_paragraph(), instr, "Right-click and select Update Field.")
                i += 1; continue
            if s.startswith("::table"):
                flush()
                m = re.match(r"::table\s+(\S+)\s*(\{#tbl:([\w\-]+)\})?\s*(.*)", s)
                rows = list(csv.reader(open(HERE / m.group(1), encoding="utf-8")))
                b.table(rows, m.group(4), m.group(3)); i += 1; continue
            if s.startswith("$$"):
                flush()
                body = s[2:]
                while "$$" not in body:
                    i += 1; body += " " + lines[i].strip()
                eq, rest = body.split("$$", 1)
                lab = re.search(r"\{#eq:([\w\-]+)\}", rest)
                b.equation(eq.strip(), lab.group(1) if lab else None); i += 1; continue
            m = re.match(r"!\[(.*)\]\((.+?)\)\s*(\{#fig:([\w\-]+)(?:\s+width=([\d.]+))?\})?", s)
            if m:
                flush(); b.figure(m.group(1), m.group(2), m.group(4), float(m.group(5) or 6.0)); i += 1; continue
            if s.startswith("|"):
                flush()
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                        rows.append(cells)
                    i += 1
                cap, lab = "", None
                if i < len(lines) and lines[i].startswith(":"):
                    cap = lines[i][1:].strip()
                    lm = re.search(r"\{#tbl:([\w\-]+)\}", cap)
                    if lm:
                        lab, cap = lm.group(1), cap.replace(lm.group(0), "").strip()
                    i += 1
                b.table(rows, cap, lab); continue
            m = re.match(r"^\s*([-*]|\d+\.)\s+(.*)", ln)
            if m:
                flush()
                numbered = m.group(1) not in "-*"
                p = b.para(m.group(2), style="List Number" if numbered else "List Bullet")
                if numbered:
                    if not getattr(b, "in_numbered", False):
                        b.list_num_id = new_list_number(b.doc)
                    pPr = p._p.get_or_add_pPr(); numPr = pPr.get_or_add_numPr()
                    numPr.get_or_add_ilvl().val = 0; numPr.get_or_add_numId().val = b.list_num_id
                b.in_numbered = numbered
                p.paragraph_format.space_after = Pt(3)
                i += 1; continue
            if s.startswith(">"):
                flush()
                p = b.para(s.lstrip("> "))
                p.paragraph_format.left_indent = Cm(1.0)
                i += 1; continue
            b.in_numbered = False
            buf.append(s); i += 1
        flush()
    if not any(f.name.startswith("90") for f in files):
        b.references()
    b.doc.save(out)
    json.dump({"order": b.order}, open(HERE / "build" / "citation_order.json", "w"), indent=1)
    print(f"saved {out}; cited {len(b.order)} references")
    return b


def to_pdf(docx: Path, pdf: Path):
    import win32com.client as win32
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        d = word.Documents.Open(str(docx))
        # TOC / LOF / LOT entries in single spacing so the lists do not spill onto an extra page (review item 16);
        # set on Word's own built-in styles, which the TOC fields use
        for name in ("TOC 1", "TOC 2", "TOC 3", "Table of Figures"):
            try:
                pf = d.Styles(name).ParagraphFormat
                pf.LineSpacingRule, pf.SpaceBefore, pf.SpaceAfter = 0, 0, 1     # 0 = wdLineSpaceSingle
            except Exception:  # noqa: BLE001
                pass
        for _ in range(2):
            d.Fields.Update()
            for t in d.TablesOfContents:
                t.Update()
        d.Save()
        d.SaveAs2(str(pdf), FileFormat=17)
        d.Close(False)
    finally:
        word.Quit()
    print(f"saved {pdf}")


if __name__ == "__main__":
    out = HERE / "build"
    out.mkdir(exist_ok=True)
    name = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--name=")), "Solar_Intelligence_Thesis")
    dx = out / f"{name}.docx"
    build(dx)
    if "--pdf" in sys.argv:
        to_pdf(dx, out / f"{name}.pdf")
