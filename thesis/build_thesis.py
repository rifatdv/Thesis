"""Build the thesis manuscript (DOCX, and PDF via Microsoft Word) from thesis/chapters/*.md.

Markup supported (a small, strict subset):
  # / ## / ###            chapter / section / subsection (chapters auto-numbered unless {-})
  **bold**, *italic*, `code`
  $...$ inline math, $$...$$ {#eq:id} display math (native Word equations, numbered (c.n))
  [@key] / [@a; @b]      parenthetical citations (author-year);  @key -> narrative citation
  ![caption](path){#fig:id}           figure;  @fig:id / @tbl:id / @eq:id cross-references
  ::table path.csv {#tbl:id} caption   table from CSV;  | a | b | pipe tables with ": caption {#tbl:id}"
  - item / 1. item        lists
  ::pagebreak, ::toc, ::lof, ::lot    special blocks
Unknown citation keys or cross-references abort the build (no silent fabrication).
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from latex2mathml.converter import convert as tex2mml
from lxml import etree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
XSL = Path(r"C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL")
_xslt = etree.XSLT(etree.parse(str(XSL)))


# ------------------------------------------------------------------ bibliography
def parse_bib(text: str) -> dict:
    entries, i = {}, 0
    while True:
        m = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,").search(text, i)
        if not m:
            break
        depth, j = 1, m.end()
        while depth and j < len(text):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        body = text[m.end(): j - 1]
        fields, k = {}, 0
        for fm in re.finditer(r"(\w+)\s*=\s*", body):
            if fm.start() < k:
                continue
            s = fm.end()
            if body[s] == "{":
                d, e = 1, s + 1
                while d:
                    d += {"{": 1, "}": -1}.get(body[e], 0)
                    e += 1
                val = body[s + 1: e - 1]
            else:
                e = body.find(",", s)
                e = len(body) if e < 0 else e
                val = body[s:e].strip().strip('"')
            fields[fm.group(1).lower()] = val
            k = e
        fields["_type"] = m.group(1).lower()
        entries[m.group(2)] = fields
        i = j
    return entries


def _clean(s: str) -> str:
    s = re.sub(r"\\textendash\{?\}?|\\textemdash\{?\}?", "–", s)
    s = s.replace("{\\'E}", "É").replace("{\\\"a}", "ä").replace("{\\\"u}", "ü").replace("{\\\"e}", "ë")
    s = s.replace("{\\~n}", "ñ").replace("\\&", "&").replace("--", "–")
    s = re.sub(r"\\url\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\$\\less\$|\\textless", "<", s)
    s = re.sub(r"\$\\greater\$|\\textgreater", ">", s)
    return re.sub(r"[{}]", "", s).replace("\\", "").strip()


def _authors(e: dict) -> list[tuple[str, str]]:
    raw = e.get("author", "").strip()
    if raw.startswith("{") and raw.endswith("}"):  # corporate author, e.g. {NASA Langley Research Center}
        return [(_clean(raw), "")]
    out = []
    for a in re.split(r"\s+and\s+", raw):
        a = _clean(a)
        if not a:
            continue
        if "," in a:
            last, first = [x.strip() for x in a.split(",", 1)]
        else:
            parts = a.split()
            last, first = parts[-1], " ".join(parts[:-1])
        out.append((last, first))
    return out


def cite_label(e: dict) -> tuple[str, str]:
    au = _authors(e)
    y = e.get("year", "n.d.")
    if not au:
        return "Anon.", y
    if len(au) == 1 or (len(au) == 1 and au[0][0].startswith("NASA")):
        return au[0][0], y
    if len(au) == 2:
        return f"{au[0][0]} & {au[1][0]}", y
    return f"{au[0][0]} et al.", y


def reference_text(e: dict) -> list[tuple[str, str]]:
    """Return runs [(text, style)] in APA-like format; style '' or 'i'."""
    au = _authors(e)
    names = []
    for last, first in au[:20]:
        ini = " ".join(f"{p[0]}." for p in re.split(r"[\s\-]+", first) if p and p[0].isalpha())
        names.append(f"{last}, {ini}".strip().rstrip(","))
    if len(names) > 1:
        auth = ", ".join(names[:-1]) + ", & " + names[-1]
    else:
        auth = names[0] if names else "Anon."
    runs = [(f"{auth} ({e.get('year', 'n.d.')}). {_clean(e.get('title', ''))}. ", "")]
    t = e["_type"]
    if t == "article":
        runs.append((_clean(e.get("journal", "")), "i"))
        vol = _clean(e.get("volume", ""))
        if vol:
            runs.append((", ", "")); runs.append((vol, "i"))
        if e.get("number"):
            runs.append((f"({_clean(e['number'])})", ""))
        if e.get("pages"):
            runs.append((f", {_clean(e['pages'])}", ""))
        runs.append((". ", ""))
    elif t in ("inproceedings", "incollection"):
        runs.append(("In ", "")); runs.append((_clean(e.get("booktitle", "")), "i"))
        if e.get("pages"):
            runs.append((f" (pp. {_clean(e['pages'])})", ""))
        runs.append((". ", ""))
    elif t == "book":
        series = f"({_clean(e['series'])} No. {_clean(e.get('number', ''))})" if e.get("series") else ""
        ed = f"({_clean(e['edition'])}rd ed.)" if e.get("edition") == "3" else ""
        extra = " ".join(x for x in (series, ed) if x)
        if extra:
            runs[-1] = (runs[-1][0].rstrip(". ") + f" {extra}. ", "")
        runs.append((f"{_clean(e.get('publisher', ''))}. ", ""))
    elif t == "techreport":
        runs.append((f"({_clean(e.get('number', ''))}). {_clean(e.get('institution', ''))}. ", ""))
    elif t == "misc":
        if e.get("eprint"):
            runs.append((f"arXiv preprint arXiv:{e['eprint']}. ", ""))
        elif e.get("note"):
            runs.append((f"{_clean(e['note'])}. ", ""))
    if e.get("doi"):
        runs.append((f"https://doi.org/{_clean(e['doi'])}", ""))
    elif e.get("url") or e.get("howpublished"):
        runs.append((_clean(e.get("url") or e.get("howpublished")), ""))
    return runs


# ------------------------------------------------------------------ docx helpers
def set_cell_shading(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def add_field(paragraph, instr: str, placeholder: str = "Right-click → Update Field"):
    r = paragraph.add_run()
    for tag, extra in (("begin", None), ("instr", instr), ("separate", None), ("text", placeholder), ("end", None)):
        if tag == "instr":
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = instr
            r._r.append(el)
        elif tag == "text":
            r2 = paragraph.add_run(placeholder)
            r = r2
        else:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), tag)
            (r._r if tag != "end" else paragraph.add_run()._r).append(el)


def omml(latex: str, display: bool):
    mml = tex2mml(latex, display="block" if display else "inline")
    tree = etree.fromstring(mml.encode())
    om = _xslt(tree)
    return om.getroot()


class Builder:
    def __init__(self, bib: dict):
        self.bib = bib
        self.cited: list[str] = []
        self.doc = Document()
        self.chapter = 0
        self.chlabel = "0"
        self.n = {"fig": 0, "tbl": 0, "eq": 0}
        self.labels: dict[str, str] = {}
        self._setup()

    # -- page and styles
    def _setup(self):
        d = self.doc
        sec = d.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.left_margin, sec.right_margin = Cm(3.5), Cm(2.5)
        sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.5)
        st = d.styles["Normal"]
        st.font.name, st.font.size = "Times New Roman", Pt(12)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        pf = st.paragraph_format
        pf.line_spacing, pf.space_after = 1.5, Pt(6)
        for lvl, size in ((1, 16), (2, 14), (3, 12)):
            h = d.styles[f"Heading {lvl}"]
            h.font.name, h.font.size, h.font.bold = "Times New Roman", Pt(size), True
            h.font.color.rgb = RGBColor(0, 0, 0)
            h.element.rPr.rFonts.set(qn("w:asciiTheme"), "")
            rf = h.element.rPr.rFonts
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rf.set(qn(a), "Times New Roman")
            h.paragraph_format.space_before = Pt(18 if lvl == 1 else 12)
            h.paragraph_format.space_after = Pt(12 if lvl == 1 else 6)
            h.paragraph_format.keep_with_next = True
        cap = d.styles["Caption"]
        cap.font.name, cap.font.size, cap.font.italic, cap.font.bold = "Times New Roman", Pt(10.5), False, False
        cap.font.color.rgb = RGBColor(0, 0, 0)
        # page numbers in footer
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field(fp, "PAGE", "1")

    # -- inline text with citations, math, emphasis, cross-refs
    def cite_paren(self, keys):
        parts = []
        for k in keys:
            if k not in self.bib:
                raise KeyError(f"unknown citation key: {k}")
            if k not in self.cited:
                self.cited.append(k)
            a, y = cite_label(self.bib[k])
            parts.append(f"{a}, {y}")
        return "(" + "; ".join(parts) + ")"

    def cite_text(self, k):
        if k not in self.bib:
            raise KeyError(f"unknown citation key: {k}")
        if k not in self.cited:
            self.cited.append(k)
        a, y = cite_label(self.bib[k])
        return f"{a} ({y})"

    def resolve(self, text: str) -> str:
        text = re.sub(r"\[((?:@[\w\-:]+(?:;\s*)?)+)\]",
                      lambda m: self.cite_paren(re.findall(r"@([\w\-:]+)", m.group(1))), text)

        def xref(m):
            key = f"{m.group(1)}:{m.group(2)}"
            if key not in self.labels:
                raise KeyError(f"unknown cross-reference: {key}")
            return {"fig": "Figure ", "tbl": "Table ", "eq": "Eq. "}[m.group(1)] + self.labels[key]
        text = re.sub(r"@(fig|tbl|eq):([\w\-]+)", xref, text)
        text = re.sub(r"(?<![\w@])@([a-z][\w\-]*\d{4}[\w\-]*)", lambda m: self.cite_text(m.group(1)), text)
        return text

    def add_runs(self, p, text: str):
        text = self.resolve(text)
        tokens = re.split(r"(\$[^$]+\$|\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text)
        for t in tokens:
            if not t:
                continue
            if t.startswith("$") and t.endswith("$") and len(t) > 2:
                p._p.append(omml(t[1:-1], display=False))
            elif t.startswith("**"):
                p.add_run(t[2:-2]).bold = True
            elif t.startswith("*") and len(t) > 2:
                p.add_run(t[1:-1]).italic = True
            elif t.startswith("`"):
                r = p.add_run(t[1:-1]); r.font.name = "Consolas"; r.font.size = Pt(10.5)
            else:
                p.add_run(t)

    # -- blocks
    def heading(self, level: int, text: str):
        unnum = "{-}" in text
        text = text.replace("{-}", "").strip()
        if level == 1:
            if self.chapter > 0 or unnum:
                self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            am = re.match(r"Appendix ([A-Z])", text)
            if am:
                self.chlabel = am.group(1)
                self.n = {"fig": 0, "tbl": 0, "eq": 0}
            if not unnum:
                self.chapter += 1
                self.chlabel = str(self.chapter)
                self.sec = [0, 0]
                self.n = {"fig": 0, "tbl": 0, "eq": 0}
                text = f"Chapter {self.chapter}\n{text}"
        elif not unnum and self.chapter > 0:
            if level == 2:
                self.sec = [self.sec[0] + 1, 0]
                text = f"{self.chapter}.{self.sec[0]} {text}"
            else:
                self.sec[1] += 1
                text = f"{self.chapter}.{self.sec[0]}.{self.sec[1]} {text}"
        h = self.doc.add_heading(level=level)
        if level == 1:
            h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.add_runs(h, text)

    def paragraph(self, text: str, style=None, align_justify=True):
        p = self.doc.add_paragraph(style=style)
        if align_justify:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        self.add_runs(p, text)
        return p

    def _num(self, kind):
        self.n[kind] += 1
        return f"{self.chlabel}.{self.n[kind]}" if self.chapter else f"{self.n[kind]}"

    def equation(self, latex: str, label: str | None):
        num = self._num("eq")
        if label:
            self.labels[f"eq:{label}"] = f"({num})"
        t = self.doc.add_table(rows=1, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c0, c1 = t.rows[0].cells
        c0.width, c1.width = Cm(13.0), Cm(2.0)
        p = c0.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para = OxmlElement("m:oMathPara")
        para.append(omml(latex, display=True))
        p._p.append(para)
        q = c1.paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        q.add_run(f"({num})")

    def figure(self, caption, path, label):
        num = self._num("fig")
        if label:
            self.labels[f"fig:{label}"] = num
        full = (HERE / path).resolve() if not Path(path).is_absolute() else Path(path)
        if not full.exists():
            raise FileNotFoundError(full)
        p = self.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(full), width=Cm(14.5))
        p.paragraph_format.keep_with_next = True
        c = self.doc.add_paragraph(style="Caption"); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.add_run(f"Figure {num}. ").bold = True
        self.add_runs(c, caption)

    def table(self, rows: list[list[str]], caption: str, label: str | None, font=9.5):
        num = self._num("tbl")
        if label:
            self.labels[f"tbl:{label}"] = num
        c = self.doc.add_paragraph(style="Caption"); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.keep_with_next = True
        c.add_run(f"Table {num}. ").bold = True
        self.add_runs(c, caption)
        t = self.doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                cell = t.cell(i, j)
                p = cell.paragraphs[0]
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.space_after = Pt(0)
                self.add_runs(p, str(val))
                for r in p.runs:
                    r.font.size = Pt(font)
                    if i == 0:
                        r.bold = True
                if i == 0:
                    set_cell_shading(cell, "E7E6E6")
        self.doc.add_paragraph()

    def references(self):
        self.heading(1, "References {-}")
        keys = sorted(self.cited, key=lambda k: (cite_label(self.bib[k])[0].lower(), self.bib[k].get("year", "")))
        for k in keys:
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-1.0)
            p.paragraph_format.line_spacing = 1.15
            for txt, sty in reference_text(self.bib[k]):
                r = p.add_run(txt)
                r.italic = sty == "i"
                r.font.size = Pt(11)


def first_pass_labels(chapters: list[str]) -> dict[str, str]:
    """Pre-compute numbers for forward cross-references."""
    labels, ch = {}, 0
    n = {}
    for text in chapters:
        for line in text.splitlines():
            if line.startswith("# ") and "{-}" not in line:
                ch += 1
                n = {"fig": 0, "tbl": 0, "eq": 0}
            am = re.match(r"# Appendix ([A-Z])", line)
            if am:
                ch = am.group(1)
                n = {"fig": 0, "tbl": 0, "eq": 0}
            for kind in ("fig", "tbl", "eq"):
                for lab in re.findall(r"\{#" + kind + r":([\w\-]+)\}", line):
                    n[kind] = n.get(kind, 0) + 1
                    labels[f"{kind}:{lab}"] = (f"({ch}.{n[kind]})" if kind == "eq" else f"{ch}.{n[kind]}")
    return labels


def build(out_docx: Path):
    bib = parse_bib((HERE / "references.bib").read_text(encoding="utf-8"))
    b = Builder(bib)
    files = sorted((HERE / "chapters").glob("*.md"))
    texts = [f.read_text(encoding="utf-8") for f in files]
    b.labels.update(first_pass_labels(texts))
    for fname, text in zip(files, texts):
        if fname.name.startswith("09"):
            b.references()
        lines = text.splitlines()
        i, para = 0, []

        def flush():
            if para:
                b.paragraph(" ".join(para))
                para.clear()
        while i < len(lines):
            ln = lines[i].rstrip()
            if not ln.strip():
                flush(); i += 1; continue
            if ln.startswith("<!--"):
                flush()
                while "-->" not in lines[i]:
                    i += 1
                i += 1; continue
            m = re.match(r"^(#{1,3})\s+(.*)", ln)
            if m:
                flush(); b.heading(len(m.group(1)), m.group(2)); i += 1; continue
            if ln.startswith("::center") or ln.startswith("::big"):
                flush()
                big = ln.startswith("::big")
                p = b.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                b.add_runs(p, ln.split(" ", 1)[1] if " " in ln else "")
                for r in p.runs:
                    if big:
                        r.font.size = Pt(18); r.bold = True
                i += 1; continue
            if ln.startswith("::pagebreak"):
                flush(); b.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE); i += 1; continue
            if ln.startswith("::toc") or ln.startswith("::lof") or ln.startswith("::lot"):
                flush()
                kind = ln[2:5]
                title = {"toc": "Table of Contents", "lof": "List of Figures", "lot": "List of Tables"}[kind]
                b.heading(1, title + " {-}")
                instr = {"toc": 'TOC \\o "1-3" \\h \\z \\u', "lof": 'TOC \\h \\z \\c "Figure"',
                         "lot": 'TOC \\h \\z \\c "Table"'}[kind]
                if kind == "toc":
                    add_field(b.doc.add_paragraph(), instr)
                else:
                    # captions are plain text; list built by Word from caption paragraphs is not available,
                    # so we generate static lists in a post-pass (see _static_lists)
                    b.doc.add_paragraph(f"[[{kind.upper()}]]")
                i += 1; continue
            if ln.startswith("::table"):
                flush()
                m = re.match(r"::table\s+(\S+)\s*(\{#tbl:([\w\-]+)\})?\s*(.*)", ln)
                rows = list(csv.reader(open(HERE / m.group(1), encoding="utf-8")))
                b.table(rows, m.group(4), m.group(3)); i += 1; continue
            if ln.startswith("$$"):
                flush()
                body = ln[2:]
                while "$$" not in body:
                    i += 1; body += " " + lines[i].strip()
                eq, rest = body.split("$$", 1)
                lab = re.search(r"\{#eq:([\w\-]+)\}", rest)
                b.equation(eq.strip(), lab.group(1) if lab else None)
                i += 1; continue
            m = re.match(r"!\[(.*)\]\((.+?)\)\s*(\{#fig:([\w\-]+)\})?", ln)
            if m:
                flush(); b.figure(m.group(1), m.group(2), m.group(4)); i += 1; continue
            if ln.startswith("|"):
                flush()
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                        rows.append(cells)
                    i += 1
                cap, lab = "", None
                if i < len(lines) and lines[i].startswith(":"):
                    cap = lines[i][1:].strip()
                    lm = re.search(r"\{#tbl:([\w\-]+)\}", cap)
                    if lm:
                        lab = lm.group(1); cap = cap.replace(lm.group(0), "").strip()
                    i += 1
                b.table(rows, cap, lab); continue
            m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", ln)
            if m:
                flush()
                style = "List Bullet" if m.group(2) in "-*" else "List Number"
                p = b.paragraph(m.group(3), style=style)
                p.paragraph_format.space_after = Pt(2)
                i += 1; continue
            if ln.startswith(">"):
                flush()
                p = b.paragraph(ln.lstrip("> "))
                p.paragraph_format.left_indent = Cm(1.0)
                i += 1; continue
            para.append(ln.strip()); i += 1
        flush()
    if not any(f.name.startswith("09") for f in files):
        b.references()
    _static_lists(b)
    b.doc.save(out_docx)
    unused = sorted(set(bib) - set(b.cited))
    print(f"saved {out_docx}; cited {len(b.cited)} of {len(bib)} verified references; uncited: {unused}")


def _static_lists(b: Builder):
    """Replace [[LOF]] / [[LOT]] placeholders with lists of caption paragraphs (page numbers via Word TOC
    is not possible for plain captions, so lists show numbers and titles)."""
    caps = {"Figure": [], "Table": []}
    for p in b.doc.paragraphs:
        if p.style.name == "Caption":
            m = re.match(r"(Figure|Table) ([\d.]+)\. (.*)", p.text)
            if m:
                caps[m.group(1)].append((m.group(2), m.group(3)))
    for p in b.doc.paragraphs:
        for tag, kind in (("[[LOF]]", "Figure"), ("[[LOT]]", "Table")):
            if p.text == tag:
                p.text = ""
                anchor = p
                for num, title in caps[kind]:
                    short = title.split(". ")[0]
                    newp = OxmlElement("w:p")
                    anchor._p.addnext(newp)
                    from docx.text.paragraph import Paragraph
                    np_ = Paragraph(newp, p._parent)
                    np_.paragraph_format.line_spacing = 1.15
                    np_.paragraph_format.space_after = Pt(3)
                    np_.add_run(f"{kind} {num}\t{short}")
                    anchor = np_


def to_pdf(docx: Path, pdf: Path):
    import win32com.client as win32
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    try:
        d = word.Documents.Open(str(docx))
        d.TablesOfContents(1).Update() if d.TablesOfContents.Count else None
        d.Fields.Update()
        d.Save()
        d.SaveAs2(str(pdf), FileFormat=17)
        d.Close(False)
    finally:
        word.Quit()
    print(f"saved {pdf}")


if __name__ == "__main__":
    out = HERE / "build"
    out.mkdir(exist_ok=True)
    dx = out / "Solar_Intelligence_Thesis.docx"
    build(dx)
    if "--pdf" in sys.argv:
        to_pdf(dx, out / "Solar_Intelligence_Thesis.pdf")
