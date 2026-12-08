"""Build the Word (.docx) version of the THIRD written report from the LaTeX sources in report3/.

    cd report3 && latexmk -pdf CryoSand_ThirdReport.tex   # first: numbers and labels (.aux)
    python scripts/build_docx_report3.py                    # then: report3/CryoSand_ThirdReport.docx

Same pipeline as scripts/build_docx.py (first report); only the paths, chapter list and title-page
details differ.

The LaTeX files stay the single source. This script expands the result macros, numbers chapters,
equations, figures and tables the same way LaTeX does, converts the body with pandoc (equations become
native Word equations) and then applies the SJSU MSAE layout: title and copyright pages, roman-numbered
front matter, table of contents and lists of figures and tables, chapter-numbered equations, Times New
Roman 12 pt and 1 in margins.

Requires: pandoc, python-docx, lxml. Optional: LibreOffice, used to fill in the table of contents.
"""
from __future__ import annotations

import copy
import math
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.table import _Cell
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / "report3"
BUILD = REP / "build_docx"
OUT = REP / "CryoSand_ThirdReport.docx"

TITLE = "CryoSand: An Open Trade-Space Sandbox for In-Space Cryogenic Propellant Storage"
AUTHOR = "Vaishanth Srinivasan"
DATE = "December 2026"
SUBTITLE = "Third Written Report"
ADVISOR = "Dr. Periklis Papadopoulos"
YEAR = "2026"
FONT = "Times New Roman"

TABLE_SPECS: list = []       # column specs of every tabular, in document order
TEXT_W = 9360                # text width in twentieths of a point (6.5 in)

CHAPTERS = ["ch1_introduction.tex", "ch2_literature.tex", "ch3_model.tex", "ch4_closed_tank.tex",
            "ch5_tool.tex", "ch6_verification.tex", "ch7_results.tex", "ch8_discussion.tex",
            "ch9_limitations.tex"]
APPENDICES = ["appA_hand_check.tex", "appB_derivations.tex", "appC_register.tex",
              "appD_test_list.tex"]


# ============================================================ LaTeX side ===
def read(name: str) -> str:
    text = (REP / name).read_text(encoding="utf-8")
    return re.sub(r"(?<!\\)%.*", "", text)            # strip comments


def load_macros() -> dict[str, str]:
    macros = {}
    for name in ("results_macros.tex", "report_macros.tex"):
        if not (REP / name).exists():
            continue
        for m in re.finditer(r"\\newcommand\{\\(\w+)\}\{", read(name)):
            start = m.end()
            macros[m.group(1)] = read(name)[start:match_brace(read(name), start - 1)]
    return macros


def match_brace(s: str, i: int) -> int:
    """Index of the brace closing the one at s[i]."""
    assert s[i] == "{", s[i:i + 30]
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{" and s[j - 1] != "\\":
            depth += 1
        elif s[j] == "}" and s[j - 1] != "\\":
            depth -= 1
            if depth == 0:
                return j
    raise ValueError("unbalanced braces near: " + s[i:i + 60])


def expand_macros(s: str, macros: dict[str, str]) -> str:
    names = sorted(macros, key=len, reverse=True)
    pat = re.compile(r"\\(" + "|".join(names) + r")(?![A-Za-z])")
    for _ in range(5):
        s2 = pat.sub(lambda m: macros[m.group(1)], s)
        if s2 == s:
            break
        s = s2
    return s


def eval_fp(s: str) -> str:
    out, i = [], 0
    while True:
        j = s.find("\\fpeval{", i)
        if j < 0:
            out.append(s[i:])
            return "".join(out)
        k = match_brace(s, j + 7)
        expr = s[j + 8:k]
        m = re.fullmatch(r"\s*round\((.*),\s*(\d+)\)\s*", expr)
        if m:
            val = round(eval(m.group(1), {"__builtins__": {}}, {}), int(m.group(2)))
            txt = str(int(val)) if int(m.group(2)) == 0 else f"{val:.{int(m.group(2))}f}"
        else:
            txt = f"{eval(expr, {'__builtins__': {}}, {}):g}"
        out.append(s[i:j] + txt)
        i = k + 1


def clean_colspec(spec: str) -> str:
    spec = spec.replace("@{}", "")
    while ">{" in spec:
        j = spec.index(">{")
        spec = spec[:j] + spec[match_brace(spec, j + 1) + 1:]
    return spec


def convert_longtables(s: str) -> str:
    while "\\begin{longtable}" in s:
        a = s.index("\\begin{longtable}")
        b = s.index("\\end{longtable}", a)
        k = match_brace(s, a + len("\\begin{longtable}"))
        spec = s[a + len("\\begin{longtable}") + 1:k]
        body = s[k + 1:b]
        caption = ""
        cm = re.match(r"\s*(\\caption\{)", body)
        if cm:
            ce = match_brace(body, cm.start(1) + len("\\caption"))
            rest = body[ce + 1:]
            lm = re.match(r"\s*\\label\{[^}]*\}", rest)
            caption = body[cm.start(1):ce + 1] + (lm.group(0) if lm else "")
            rest = rest[lm.end():] if lm else rest
            body = re.sub(r"^\s*\\\\", "", rest)
        if "\\endfirsthead" in body:
            head, rest = body.split("\\endfirsthead", 1)
            rest = rest.split("\\endhead", 1)[1]
        else:
            head, rest = body.split("\\endhead", 1)
        foot = ""
        if "\\endfoot" in rest:
            foot, rest = rest.split("\\endfoot", 1)
        rows = rest.rstrip()
        if "\\bottomrule" in foot and "\\bottomrule" not in rows:
            rows += "\n\\bottomrule"
        tab = ("\\begin{table}[H]\n" + caption + "\n\\begin{tabular}{" + spec + "}" + head + rows +
               "\n\\end{tabular}\n\\end{table}")
        s = s[:a] + tab + s[b + len("\\end{longtable}"):]
    return s


class Numberer:
    """Sequential numbering that mirrors the LaTeX report class."""

    def __init__(self):
        self.labels: dict[str, str] = {}
        self.chap = 0
        self.appendix = False
        self.sec = self.sub = self.eq = self.fig = self.tab = 0

    def chapter_id(self) -> str:
        return chr(ord("A") + self.chap - 1) if self.appendix else str(self.chap)

    def run(self, s: str) -> str:
        out, i = [], 0
        tok = re.compile(r"\\(chapter|section|subsection)\*?\{|\\appendix\b|\\begin\{(equation|figure|table)\}"
                         r"|\\label\{([^}]*)\}|\\caption\{|\\end\{equation\}")
        last = None
        in_float = None
        while True:
            m = tok.search(s, i)
            if not m:
                out.append(s[i:])
                break
            out.append(s[i:m.start()])
            t = m.group(0)
            if t.startswith("\\appendix"):
                self.appendix, self.chap = True, 0
                i = m.end()
                continue
            if m.group(1):
                level = m.group(1)
                starred = t[len(level) + 1] == "*"
                k = match_brace(s, m.end() - 1)
                title = s[m.end():k]
                if starred:
                    out.append(f"\\{level}*{{{title}}}")
                else:
                    if level == "chapter":
                        self.chap += 1
                        self.sec = self.sub = self.eq = self.fig = self.tab = 0
                        cid = self.chapter_id()
                        head = f"Appendix {cid} – {title}" if self.appendix else f"{cid}. {title}"
                        last = cid
                    elif level == "section":
                        self.sec += 1
                        self.sub = 0
                        last = f"{self.chapter_id()}.{self.sec}"
                        head = f"{last} {title}"
                    else:
                        self.sub += 1
                        last = f"{self.chapter_id()}.{self.sec}.{self.sub}"
                        head = f"{last} {title}"
                    out.append(f"\\{level}*{{{head}}}")
                i = k + 1
                continue
            if m.group(2):
                kind = m.group(2)
                if kind == "equation":
                    self.eq += 1
                    last = f"{self.chapter_id()}.{self.eq}"
                    out.append(f"\n\n⟦EQ:{last}⟧\n\n\\begin{{equation}}")
                else:
                    if kind == "figure":
                        self.fig += 1
                        last = f"{self.chapter_id()}.{self.fig}"
                        in_float = ("Figure", last)
                    else:
                        self.tab += 1
                        last = f"{self.chapter_id()}.{self.tab}"
                        in_float = ("Table", last)
                    out.append(t)
                i = m.end()
                continue
            if m.group(3) is not None:
                self.labels[m.group(3)] = last
                i = m.end()
                continue
            if t == "\\end{equation}":
                out.append(t + "\n\n")
                i = m.end()
                continue
            if t == "\\caption{":
                k = match_brace(s, m.end() - 1)
                kind, num = in_float
                out.append(f"\\caption{{{kind} {num} – {s[m.end():k]}}}")
                i = k + 1
                continue
        return "".join(out)


def bibliography(s: str) -> tuple[str, dict[str, int]]:
    a = s.index("\\begin{thebibliography}")
    b = s.index("\\end{thebibliography}")
    items = re.split(r"\\bibitem\{", s[a:b])[1:]
    order, paras = {}, []
    for n, it in enumerate(items, 1):
        key, text = it.split("}", 1)
        order[key] = n
        text = " ".join(text.split())
        paras.append(f"⟦REF⟧[{n}] {text}")
    block = "\\chapter*{References}\n\n" + "\n\n".join(paras) + "\n\n"
    return s[:a] + block + s[b + len("\\end{thebibliography}"):], order


def tidy(s: str, labels: dict[str, str], cites: dict[str, int]) -> str:
    s = re.sub(r"\\eqref\{([^}]*)\}", lambda m: f"({labels[m.group(1)]})", s)
    s = re.sub(r"\\ref\{([^}]*)\}", lambda m: labels[m.group(1)], s)
    s = re.sub(r"\\cite\{([^}]*)\}",
               lambda m: "[" + ", ".join(str(cites[k.strip()]) for k in m.group(1).split(",")) + "]", s)

    # column specifications
    out, i = [], 0
    while True:
        j = s.find("\\begin{tabular}{", i)
        if j < 0:
            out.append(s[i:])
            break
        k = match_brace(s, j + len("\\begin{tabular}"))
        spec = clean_colspec(s[j + 16:k])
        TABLE_SPECS.append(re.findall(r"p\{([\d.]+)cm\}|([lcr])", spec))
        out.append(s[i:j] + "\\begin{tabular}{" + spec + "}")
        i = k + 1
    s = "".join(out)
    s = s.replace("@{}", "")
    s = re.sub(r"\\cmidrule(\([a-z]*\))?\{[^}]*\}", "", s)   # partial rules: Word tables have none
    s = re.sub(r"\\begin\{enumerate\}\[[^\]]*\]", r"\\begin{enumerate}", s)
    s = re.sub(r"\\setlist\[[^\]]*\]\{[^}]*\}", "", s)
    s = s.replace("\\allowbreak{}", "").replace("\\allowbreak", "")
    s = s.replace("\\small", "").replace("\\raggedright", "").replace("\\arraybackslash", "")
    s = s.replace("\\ensuremath{^{\\circ}}", "°").replace("$^{\\circ}$", "°")
    s = s.replace("\\renewcommand{\\bibname}{References}", "")
    s = re.sub(r"\\setlength\{\\itemsep\}\{[^}]*\}", "", s)
    s = re.sub(r"\\includegraphics(\[[^\]]*\])?\{([^}]*)\.pdf\}", r"\\includegraphics\1{\2.png}", s)
    s = re.sub(r"\\includegraphics(\[[^\]]*\])?\{([^}.]*)\}", r"\\includegraphics\1{\2.png}", s)
    # dashes outside math
    parts = re.split(r"(\$[^$]*\$)", s)
    for n in range(0, len(parts), 2):
        p = parts[n].replace("------", "——")
        p = re.sub(r"(?<!-)---(?!-)", "—", p)
        p = re.sub(r"(?<![-!<])--(?![->])", "–", p)
        parts[n] = p
    return "".join(parts)


def latex_source() -> str:
    TABLE_SPECS.clear()
    macros = load_macros()
    front = [
        "⟦TITLEPAGE⟧",
        "\\chapter*{ABSTRACT}",
        f"⟦CENTERBOLD⟧{TITLE}",
        f"⟦CENTER⟧{AUTHOR}",
        read("abstract.tex"),
        "\\chapter*{ACKNOWLEDGEMENTS}",
        read("acknowledgements.tex"),
        "⟦TOC⟧", "⟦LOF⟧", "⟦LOT⟧",
        "\\chapter*{LIST OF SYMBOLS}",
        read("symbols.tex"),
        "⟦SECT_MAIN⟧",
    ]
    body = [read(f) for f in CHAPTERS] + [read("references.tex"), "\\appendix"] + \
           [read(f) for f in APPENDICES]
    s = "\n\n".join(front) + "\n\n" + "\n\n".join(body)
    s = expand_macros(s, macros)
    s = eval_fp(s)
    s = convert_longtables(s)
    s, cites = bibliography(s)
    num = Numberer()
    s = num.run(s)
    s = tidy(s, num.labels, cites)
    check_against_aux(num.labels)
    return s


def check_against_aux(labels: dict[str, str]) -> None:
    aux = REP / "CryoSand_ThirdReport.aux"
    if not aux.exists():
        print("warning: no .aux file; run latexmk first to cross-check numbering")
        return
    tex = {m.group(1): m.group(2) for m in
           re.finditer(r"\\newlabel\{([^}]*)\}\{\{([^}]*)\}", aux.read_text())}
    bad = {k: (v, tex.get(k)) for k, v in labels.items() if k in tex and tex[k] != v}
    if bad:
        sys.exit(f"numbering differs from LaTeX: {bad}")
    print(f"numbering matches LaTeX for {len(labels)} labels")


# ============================================================ Word side ===
class StyleMap:
    """Style lookup by display name that tolerates the capitalization pandoc uses."""

    def __init__(self, doc):
        self.by = {s.name.lower(): s for s in doc.styles}

    def __getitem__(self, name):
        return self.by[name.lower()]

    def __iter__(self):
        return iter(self.by.values())


def reference_docx(path: Path) -> None:
    data = subprocess.run(["pandoc", "--print-default-data-file", "reference.docx"],
                          capture_output=True, check=True).stdout
    path.write_bytes(data)
    doc = Document(str(path))
    st = StyleMap(doc)

    def font(style, size, bold=None, italic=False, color=True):
        style.font.name = FONT
        style.font.size = Pt(size)
        if bold is not None:
            style.font.bold = bold
        style.font.italic = italic
        if color:
            style.font.color.rgb = RGBColor(0, 0, 0)
        rpr = style.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.insert(0, rf)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(a), FONT)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if rf.get(qn(a)) is not None:
                del rf.attrib[qn(a)]

    for name in ("Normal", "Body Text", "First Paragraph", "Compact", "Block Text"):
        if name in [s.name for s in st]:
            font(st[name], 12)
            pf = st[name].paragraph_format
            pf.line_spacing = 1.0
            pf.space_before = Pt(0)
            pf.space_after = Pt(0 if name == "Compact" else 6)
    for name, size, before, after in (("Heading 1", 16, 0, 18), ("Heading 2", 14, 14, 8),
                                      ("Heading 3", 12, 10, 6)):
        font(st[name], size, bold=True)
        pf = st[name].paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        pf.keep_with_next = True
        pf.line_spacing = 1.0
        if name == "Heading 1":
            pf.page_break_before = True
    for name in ("Body Text", "First Paragraph"):
        if name in [x.name for x in st]:
            st[name].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for name in ("Image Caption", "Table Caption"):
        font(st[name], 12, bold=False, italic=False)
        pf = st[name].paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf.space_before, pf.space_after = Pt(4), Pt(10)
        if name == "Table Caption":
            pf.keep_with_next = True
    if "Captioned Figure" in [s.name for s in st]:
        st["Captioned Figure"].paragraph_format.keep_with_next = True
        st["Captioned Figure"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(st["Hyperlink"], 12)
    doc.save(str(path))


def justify_body(doc) -> None:
    """Justify running text as LaTeX does: body paragraphs and list items (not table cells) are
    justified; a caption that fits on one line is centred, a longer one is justified."""
    for p in doc.paragraphs:                      # top-level paragraphs only, so table cells stay left
        name = p.style.name if p.style is not None else ""
        txt = para_text(p).strip()
        if not txt:
            continue
        if name in ("Image Caption", "Table Caption"):
            p.alignment = (WD_ALIGN_PARAGRAPH.CENTER if len(txt) <= 92
                           else WD_ALIGN_PARAGRAPH.JUSTIFY)
        elif p.alignment is None and (name == "Compact" or (
                p._p.pPr is not None and p._p.pPr.find(qn("w:numPr")) is not None)):
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY  # list items
        elif name in ("Body Text", "First Paragraph") and p.alignment is None \
                and txt[:1] == "[" and p.paragraph_format.first_line_indent is not None:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY  # reference entries


def set_cell_border(cell, **edges):
    tcpr = cell._tc.get_or_add_tcPr()
    borders = tcpr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcpr.append(borders)
    for edge, sz in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)


def clear_table_borders(tbl) -> None:
    """Remove every border from a table and its cells (Report 3 fix: the numbered
    equation tables printed a rule under each equation in Word)."""
    def none_borders(parent, tag):
        el = parent.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            parent.append(el)
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = el.find(qn(f"w:{edge}"))
            if e is None:
                e = OxmlElement(f"w:{edge}")
                el.append(e)
            e.set(qn("w:val"), "none")
            e.set(qn("w:sz"), "0")
            e.set(qn("w:space"), "0")
    none_borders(tbl._tbl.tblPr, "w:tblBorders")
    for row in tbl.rows:
        for c in row.cells:
            none_borders(c._tc.get_or_add_tcPr(), "w:tcBorders")


def style_tables(doc: Document, skip: set) -> None:
    for t in doc.tables:
        if t._tbl in skip:
            continue
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        rows = t.rows
        for tc in rows[0]._tr.findall(qn("w:tc")):
            set_cell_border(_Cell(tc, t), top=12, bottom=6)
        for tc in rows[-1]._tr.findall(qn("w:tc")):
            set_cell_border(_Cell(tc, t), bottom=12)
        seen = set()
        for row in rows:
            for c in row.cells:
                if id(c._tc) in seen:
                    continue
                seen.add(id(c._tc))
                for p in c.paragraphs:
                    p.paragraph_format.space_after = Pt(1)
                    p.paragraph_format.space_before = Pt(1)
                tcpr = c._tc.get_or_add_tcPr()
                mar = OxmlElement("w:tcMar")
                for side in ("left", "right"):
                    e = OxmlElement(f"w:{side}")
                    e.set(qn("w:w"), "80")
                    e.set(qn("w:type"), "dxa")
                    mar.append(e)
                tcpr.append(mar)
        # keep rows together and header repeated
        trpr = rows[0]._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader")
        trpr.append(th)


M_T = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"


def cell_text(cell) -> str:
    """Visible text of a cell, equations included (python-docx reads w:t only)."""
    out = []
    for p in cell._tc.iter(qn("w:p")):
        out.append("".join(x.text or "" for x in p.iter() if x.tag in (qn("w:t"), M_T)))
    return "\n".join(out)


def set_table_widths(tables, specs) -> None:
    """Column widths from the LaTeX column specification (p{..cm}) or from the cell text."""
    if len(tables) != len(specs):
        print(f"warning: {len(tables)} tables but {len(specs)} column specs; widths left to Word")
        return
    for t, spec in zip(tables, specs):
        ncol = len(t.columns)
        if len(spec) != ncol:
            continue
        chars = [0] * ncol
        words = [0] * ncol
        for row in t.rows:
            cells = row.cells
            if len(cells) != ncol:
                continue
            for n, c in enumerate(cells):
                merged = (n > 0 and cells[n - 1]._tc is c._tc) or (n + 1 < ncol and cells[n + 1]._tc is c._tc)
                if merged:                      # a spanning cell's text spreads over its span
                    continue
                txt = cell_text(c)
                chars[n] = max(chars[n], min(len(txt), 60))
                words[n] = max(words[n], max((len(w) for w in txt.split()), default=0))
        fixed = [float(w) * 567 if w else None for w, _ in spec]        # cm -> twips
        free = [n for n, f in enumerate(fixed) if f is None]
        if all(f is None for f in fixed):
            est = [c * 115 + 300 for c in chars]                        # ~12 pt Times per char
            mins = [w * 125 + 320 for w in words]                       # never split a word
            est = [max(e, m) for e, m in zip(est, mins)]
            total = sum(est)
            room = TEXT_W - sum(mins)
            extra = [e - m for e, m in zip(est, mins)]
            if total <= TEXT_W:
                widths = est
            elif room > 0 and sum(extra) > 0:
                widths = [m + x * room / sum(extra) for m, x in zip(mins, extra)]
            else:
                widths = [w * TEXT_W / total for w in est]
        else:
            ptot = sum(f for f in fixed if f is not None)
            est = {n: chars[n] * 115 + 300 for n in free}
            if free:
                room = max(TEXT_W - ptot, 600 * len(free))
                etot = sum(est.values())
                for n in free:
                    fixed[n] = min(est[n], room * est[n] / etot) if etot else room / len(free)
            total = sum(fixed)
            widths = [w * TEXT_W / total for w in fixed] if total > TEXT_W or not free else fixed
            if not free:
                widths = [w * TEXT_W / total for w in fixed]
        widths = [int(w) for w in widths]
        tblpr = t._tbl.tblPr
        tw = tblpr.find(qn("w:tblW"))
        tw.set(qn("w:type"), "dxa")
        tw.set(qn("w:w"), str(sum(widths)))
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblpr.append(lay)
        for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths):
            gc.set(qn("w:w"), str(w))
        for row in t.rows:
            g = 0
            for c in row._tr.findall(qn("w:tc")):
                tcpr = c.get_or_add_tcPr()
                tcw = tcpr.find(qn("w:tcW"))
                if tcw is None:
                    tcw = OxmlElement("w:tcW")
                    tcpr.insert(0, tcw)
                span = tcpr.find(qn("w:gridSpan"))
                k = int(span.get(qn("w:val"))) if span is not None else 1
                tcw.set(qn("w:type"), "dxa")
                tcw.set(qn("w:w"), str(sum(widths[g:g + k])))
                g += k


def field(paragraph, instr: str, placeholder: str = "") -> None:
    """Insert a complex field (TOC, PAGE, ...) into a paragraph."""
    def r(tag, **attrs):
        run = OxmlElement("w:r")
        el = OxmlElement(tag)
        for k, v in attrs.items():
            el.set(qn(k), v)
        if tag == "w:instrText":
            el.set(qn("xml:space"), "preserve")
            el.text = instr
        run.append(el)
        return run
    paragraph._p.append(r("w:fldChar", **{"w:fldCharType": "begin", "w:dirty": "true"}))
    paragraph._p.append(r("w:instrText"))
    paragraph._p.append(r("w:fldChar", **{"w:fldCharType": "separate"}))
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = placeholder
    run.append(t)
    paragraph._p.append(run)
    paragraph._p.append(r("w:fldChar", **{"w:fldCharType": "end"}))


def fill_list(p, instr: str, entries, pages: dict) -> None:
    """TOC-type field whose result is pre-filled, so the list reads correctly before Word refreshes it."""
    from docx.text.paragraph import Paragraph

    def tabs(ppr, indent):
        tb = OxmlElement("w:tabs")
        t = OxmlElement("w:tab")
        t.set(qn("w:val"), "right")
        t.set(qn("w:leader"), "dot")
        t.set(qn("w:pos"), str(TEXT_W - 10))
        tb.append(t)
        ppr.append(tb)
        sp = OxmlElement("w:spacing")
        sp.set(qn("w:after"), "60")
        ppr.append(sp)
        ind = OxmlElement("w:ind")
        ind.set(qn("w:left"), str(indent))
        ind.set(qn("w:right"), "500")
        ppr.append(ind)

    def run(par, text=None, tab=False, fld=None, instr_text=None):
        r = OxmlElement("w:r")
        if fld:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), fld)
            r.append(e)
        elif instr_text:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = instr_text
            r.append(e)
        elif tab:
            r.append(OxmlElement("w:tab"))
        else:
            e = OxmlElement("w:t")
            e.set(qn("xml:space"), "preserve")
            e.text = text
            r.append(e)
        par.append(r)

    cur = p._p
    ppr = cur.get_or_add_pPr()
    first = True
    for n, (text, level) in enumerate(entries or [("(right-click and choose Update Field)", 0)]):
        if first:
            par = cur
            run(par, fld="begin")
            run(par, instr_text=instr)
            run(par, fld="separate")
            tabs(ppr, 0 if level == 0 else 240 * level)
            first = False
        else:
            par = OxmlElement("w:p")
            tabs(par.get_or_add_pPr(), 240 * level)
            cur.addnext(par)
            cur = par
        run(par, text)
        run(par, tab=True)
        run(par, pages.get(text, ""))
    run(cur, fld="end")


def page_map(pdf: Path, doc_path: Path) -> dict:
    """Page label of every heading and caption, read from a LibreOffice rendering."""
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
    pages = txt.split("\f")
    labels, norm = [], []
    for pg in pages:
        lines = [l.strip() for l in pg.splitlines() if l.strip()]
        lab = lines[-1] if lines and re.fullmatch(r"[ivxlc]+|\d+", lines[-1]) else ""
        labels.append(lab)
        norm.append(re.sub(r"\s+", "", pg))
    doc = Document(str(doc_path))
    heads = [(para_text(q).strip(), q.style.name) for q in doc.paragraphs
             if q.style.name in ("Heading 1", "Heading 2", "Heading 3", "Image Caption", "Table Caption")]
    out = {"⟦TOC⟧": {}, "⟦LOF⟧": {}, "⟦LOT⟧": {}}
    start_main = next((i for i, n in enumerate(norm) if "1.Introduction" in n and "..." not in n.split(
        "1.Introduction", 1)[1][:4]), 0)
    cursor = {"h": 1, "c": start_main}
    for text, sty in heads:
        key = re.sub(r"\s+", "", text)[:40]
        is_cap = "Caption" in sty
        c0 = cursor["c" if is_cap else "h"]
        for i in range(c0, len(norm)):
            j = norm[i].find(key)
            while j >= 0 and norm[i][j + len(key): j + len(key) + 3].startswith(".."):
                j = norm[i].find(key, j + 1)
            if j >= 0 and not (is_cap and i < start_main):
                if is_cap:
                    out["⟦LOF⟧" if sty == "Image Caption" else "⟦LOT⟧"][text] = labels[i]
                    cursor["c"] = i
                else:
                    out["⟦TOC⟧"][text] = labels[i]
                    cursor["h"] = i
                break
    return out


ORDER = {
    "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign "
            "hideMark",
    "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc "
             "tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription",
    "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd "
           "tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi "
           "adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc "
           "textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
    "settings": "writeProtection view zoom removePersonalInformation removeDateAndTime "
                "doNotDisplayPageBoundaries displayBackgroundShape printPostScriptOverText "
                "printFractionalCharacterWidth printFormsData embedTrueTypeFonts embedSystemFonts "
                "saveSubsetFonts saveFormsData mirrorMargins alignBordersAndEdges bordersDoNotSurroundHeader "
                "bordersDoNotSurroundFooter gutterAtTop hideSpellingErrors hideGrammaticalErrors "
                "activeWritingStyle proofState formsDesign attachedTemplate linkStyles stylePaneFormatFilter "
                "stylePaneSortMethod documentType mailMerge revisionView trackRevisions doNotTrackMoves "
                "doNotTrackFormatting documentProtection autoFormatOverride styleLockTheme styleLockQFSet "
                "defaultTabStop autoHyphenation consecutiveHyphenLimit hyphenationZone doNotHyphenateCaps "
                "showEnvelope summaryLength clickAndTypeStyle defaultTableStyle evenAndOddHeaders "
                "bookFoldRevPrinting bookFoldPrinting bookFoldPrintingSheets drawingGridHorizontalSpacing "
                "drawingGridVerticalSpacing displayHorizontalDrawingGridEvery "
                "displayVerticalDrawingGridEvery doNotUseMarginsForDrawingGridOrigin "
                "drawingGridHorizontalOrigin drawingGridVerticalOrigin doNotShadeFormData "
                "noPunctuationKerning characterSpacingControl printTwoOnOne strictFirstAndLastChars "
                "noLineBreaksAfter noLineBreaksBefore savePreviewPicture doNotValidateAgainstSchema "
                "saveInvalidXml ignoreMixedContent alwaysShowPlaceholderText doNotDemarcateInvalidXml "
                "saveXmlDataOnly useXSLTWhenSaving saveThroughXslt showXMLTags alwaysMergeEmptyNamespace "
                "updateFields hdrShapeDefaults footnotePr endnotePr compat docVars rsids mathPr "
                "attachedSchema themeFontLang clrSchemeMapping doNotIncludeSubdocsInStats "
                "doNotAutoCompressPictures forceUpgrade captions readModeInkLockDown smartTagType "
                "schemaLibrary shapeDefaults doNotEmbedSmartTags decimalSymbol listSeparator",
}


def schema_order(root) -> None:
    """Put child elements in the order the WordprocessingML schema requires."""
    for tag, names in ORDER.items():
        rank = {n: i for i, n in enumerate(names.split())}
        els = [root] if root.tag == qn(f"w:{tag}") else list(root.iter(qn(f"w:{tag}")))
        for el in els:
            kids = list(el)
            kids.sort(key=lambda k: rank.get(k.tag.split("}")[1], len(rank)))
            for k in kids:
                el.remove(k)
                el.append(k)
    m = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    for rpr in root.iter(m + "rPr"):                  # pandoc writes <m:nor/> and <m:sty/> together
        if rpr.find(m + "nor") is not None:
            for sty in rpr.findall(m + "sty"):
                rpr.remove(sty)
    drank = {n: i for i, n in enumerate("begChr sepChr endChr grow shp ctrlPr".split())}
    for dpr in root.iter(m + "dPr"):
        kids = sorted(list(dpr), key=lambda k: drank.get(k.tag.split("}")[1], 9))
        for k in kids:
            dpr.remove(k)
            dpr.append(k)
    for pm in root.iter(qn("w:pgMar")):
        for a, v in (("header", "720"), ("footer", "720"), ("gutter", "0")):
            if pm.get(qn(f"w:{a}")) is None:
                pm.set(qn(f"w:{a}"), v)


def para_text(p) -> str:
    return "".join(t.text or "" for t in p._p.iter(qn("w:t")))


def new_para_before(p, text="", size=12, bold=False, italic=False, align="center", space_after=0):
    np_ = OxmlElement("w:p")
    p._p.addprevious(np_)
    from docx.text.paragraph import Paragraph
    para = Paragraph(np_, p._parent)
    para.style = StyleMap(p.part.document)["Body Text"]
    if align == "center":
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.paragraph_format.space_after = Pt(space_after)
    if text:
        run = para.add_run(text)
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.name = FONT
    return para


def section_break_after(para, fmt: str, start: int | None, footer: bool) -> None:
    """Close the section at `para` (paragraph-level sectPr)."""
    ppr = para._p.get_or_add_pPr()
    sp = OxmlElement("w:sectPr")
    typ = OxmlElement("w:type")
    typ.set(qn("w:val"), "nextPage")
    sp.append(typ)
    pg = OxmlElement("w:pgSz")
    pg.set(qn("w:w"), "12240")
    pg.set(qn("w:h"), "15840")
    sp.append(pg)
    mar = OxmlElement("w:pgMar")
    for k, v in (("top", 1440), ("right", 1440), ("bottom", 1440), ("left", 1440), ("header", 720),
                 ("footer", 720), ("gutter", 0)):
        mar.set(qn(f"w:{k}"), str(v))
    sp.append(mar)
    num = OxmlElement("w:pgNumType")
    num.set(qn("w:fmt"), fmt)
    if start is not None:
        num.set(qn("w:start"), str(start))
    sp.append(num)
    ppr.append(sp)
    return sp


def clean_package(path: Path) -> None:
    """Fix schema slips inherited from pandoc's default template so strict readers accept the file."""
    import zipfile
    m = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    out = []
    for info, data in items:
        name = info.filename
        if name in ("word/document.xml", "word/styles.xml", "word/numbering.xml"):
            root = etree.fromstring(data)
            if name == "word/document.xml":
                for mcpr in root.iter(m + "mcPr"):          # schema order: count, then mcJc
                    for c in mcpr.findall(m + "count"):
                        mcpr.remove(c)
                        mcpr.insert(0, c)
            elif name == "word/styles.xml":
                for el in root.iter(w + "rPr", w + "pPr"):  # stray '>' text in pandoc's Abstract Title
                    el.text = None
                    for c in el:
                        c.tail = None
                schema_order(root)
                rank = {n: i for i, n in enumerate(
                    "name aliases basedOn next link autoRedefine hidden uiPriority semiHidden "
                    "unhideWhenUsed qFormat locked personal personalCompose personalReply rsid "
                    "pPr rPr tblPr trPr tcPr tblStylePr".split())}
                for st in root.iter(w + "style"):
                    for k in sorted(list(st), key=lambda k: rank.get(k.tag.split("}")[1], 99)):
                        st.remove(k)
                        st.append(k)
            else:
                for ns in root.iter(w + "nsid"):            # nsid is 8 hex digits
                    v = ns.get(w + "val", "")
                    ns.set(w + "val", (v + "00000000")[:8].upper())
            data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        out.append((info, data))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for info, data in out:
            z.writestr(info, data)


def build(pages: dict | None = None) -> None:
    BUILD.mkdir(exist_ok=True)
    src = latex_source()
    (BUILD / "report_for_word.tex").write_text(src, encoding="utf-8")
    ref = BUILD / "reference.docx"
    reference_docx(ref)
    raw = BUILD / "pandoc_raw.docx"
    subprocess.run(["pandoc", "-f", "latex", str(BUILD / "report_for_word.tex"), "-o", str(raw),
                    "--reference-doc", str(ref), "--resource-path", str(REP / "figures")], check=True)
    doc = Document(str(raw))
    body = doc.element.body

    # ---- page setup for the final (main) section
    sec = doc.sections[-1]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(1))

    paras = list(doc.paragraphs)

    # ---- equations: marker paragraph + math paragraph -> borderless 3-column table
    eq_tbls = set()
    for p in paras:
        txt = para_text(p)
        m = re.fullmatch(r"\s*⟦EQ:([^⟧]+)⟧\s*", txt)
        if not m:
            continue
        nxt = p._p.getnext()
        math = None
        while nxt is not None and nxt.tag == qn("w:p"):
            math = nxt.find(qn("m:oMathPara"))
            if math is not None:
                break
            nxt = nxt.getnext()
        if math is None:
            raise RuntimeError("no equation after marker " + m.group(1))
        tbl = doc.add_table(rows=1, cols=3)
        eq_tbls.add(tbl._tbl)
        widths = (Inches(0.6), Inches(5.3), Inches(0.6))
        for c, w in zip(tbl.rows[0].cells, widths):
            c.width = w
        c_eq, c_no = tbl.rows[0].cells[1], tbl.rows[0].cells[2]
        c_eq.paragraphs[0]._p.append(copy.deepcopy(math))
        c_eq.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        c_no.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = c_no.paragraphs[0].add_run(f"({m.group(1)})")
        run.font.name = FONT
        run.font.size = Pt(12)
        for c in tbl.rows[0].cells:
            c.vertical_alignment = 1  # center
            for pp in c.paragraphs:
                pp.paragraph_format.space_after = Pt(3)
                pp.paragraph_format.space_before = Pt(3)
        tblpr = tbl._tbl.tblPr
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblpr.append(lay)
        clear_table_borders(tbl)            # equation tables carry no rules (Report 3 fix)
        nxt.addprevious(tbl._tbl)
        body.remove(nxt)
        body.remove(p._p)
    style_tables(doc, eq_tbls)
    set_table_widths([t for t in doc.tables if t._tbl not in eq_tbls], TABLE_SPECS)

    # ---- images: full text width
    for inline in body.iter(qn("wp:inline")):
        ext = inline.find(qn("wp:extent"))
        cx, cy = int(ext.get("cx")), int(ext.get("cy"))
        new_cx = int(Inches(6.5))
        new_cy = int(cy * new_cx / cx)
        ext.set("cx", str(new_cx))
        ext.set("cy", str(new_cy))
        for e in inline.iter(qn("a:ext")):
            e.set("cx", str(new_cx))
            e.set("cy", str(new_cy))

    paras = list(doc.paragraphs)
    front_headings = {"ABSTRACT", "ACKNOWLEDGEMENTS", "LIST OF SYMBOLS", "LIST OF FIGURES",
                      "LIST OF TABLES"}
    sect_title_para = None
    for p in paras:
        txt = para_text(p).strip()
        if p.style.name == "Heading 1" and txt in front_headings:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if txt.startswith("⟦CENTERBOLD⟧") or txt.startswith("⟦CENTER⟧"):
            bold = txt.startswith("⟦CENTERBOLD⟧")
            for t in p._p.iter(qn("w:t")):
                t.text = t.text.replace("⟦CENTERBOLD⟧", "").replace("⟦CENTER⟧", "")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                r.font.bold = bold
        if txt.startswith("⟦REF⟧"):
            for t in p._p.iter(qn("w:t")):
                t.text = t.text.replace("⟦REF⟧", "")
            pf = p.paragraph_format
            pf.left_indent = Inches(0.4)
            pf.first_line_indent = Inches(-0.4)
            pf.space_after = Pt(4)

    # ---- title page and copyright page (section 1, no page numbers shown)
    for p in paras:
        if para_text(p).strip() == "⟦TITLEPAGE⟧":
            tp = p
            break
    lines = [("", 12, False, False, 60), (TITLE, 28, True, False, 20),
             (SUBTITLE, 14, False, False, 30),
             ("a project presented to", 12, False, False, 0),
             ("The Faculty of the Department of Aerospace Engineering", 12, False, False, 0),
             ("San José State University", 12, False, False, 16),
             ("in partial fulfillment of the requirements for the degree", 12, False, False, 16),
             ("Master of Science in Aerospace Engineering", 14, True, True, 16),
             ("by", 12, False, False, 16), (AUTHOR, 18, True, False, 16), (DATE, 12, False, False, 44),
             ("approved by", 10, False, False, 26), (ADVISOR, 12, False, False, 0),
             ("Faculty Advisor", 10, False, False, 0)]
    for text, size, bold, italic, after in lines:
        new_para_before(tp, text, size, bold, italic, space_after=after)
    brk = new_para_before(tp)
    brk.add_run().add_break(WD_BREAK.PAGE)
    for _ in range(14):
        new_para_before(tp)
    new_para_before(tp, f"© {YEAR}", space_after=4)
    new_para_before(tp, AUTHOR, space_after=4)
    last = new_para_before(tp, "ALL RIGHTS RESERVED")
    section_break_after(last, "lowerRoman", 1, footer=False)
    body.remove(tp._p)

    # ---- TOC, LOF, LOT
    fields_todo = []
    for p in list(doc.paragraphs):
        txt = para_text(p).strip()
        spec = {"⟦TOC⟧": ("TABLE OF CONTENTS", 'TOC \\o "1-3" \\h \\z \\u', False),
                "⟦LOF⟧": ("LIST OF FIGURES", 'TOC \\h \\z \\t "Image Caption,1"', True),
                "⟦LOT⟧": ("LIST OF TABLES", 'TOC \\h \\z \\t "Table Caption,1"', True)}.get(txt)
        if not spec:
            continue
        title, instr, as_heading = spec
        h = new_para_before(p, "" if as_heading else title, 16, True, space_after=18)
        if as_heading:
            h.style = StyleMap(doc)["Heading 1"]
            h.alignment = WD_ALIGN_PARAGRAPH.CENTER
            h.add_run(title)
        else:
            h.paragraph_format.page_break_before = True
        for t in p._p.iter(qn("w:t")):
            t.text = ""
        fields_todo.append((p, instr, txt))

    for p, instr, kind in fields_todo:
        if kind == "⟦TOC⟧":
            entries = [(para_text(q).strip(), int(q.style.name[-1]) - 1) for q in doc.paragraphs
                       if q.style.name in ("Heading 1", "Heading 2", "Heading 3")]
        else:
            sty = "Image Caption" if kind == "⟦LOF⟧" else "Table Caption"
            entries = [(para_text(q).strip(), 0) for q in doc.paragraphs if q.style.name == sty]
        fill_list(p, instr, entries, (pages or {}).get(kind, {}))

    # ---- section break before Chapter 1; first headings of sections start without extra break
    for p in list(doc.paragraphs):
        if para_text(p).strip() == "⟦SECT_MAIN⟧":
            for t in p._p.iter(qn("w:t")):
                t.text = ""
            section_break_after(p, "lowerRoman", 3, footer=True)
            nxt = p._p.getnext()
            break
    for p in doc.paragraphs:
        txt = para_text(p).strip()
        if p.style.name == "Heading 1" and (txt == "ABSTRACT" or txt.startswith("1. ")):
            p.paragraph_format.page_break_before = False
    main = doc.sections[-1]
    main.start_type = WD_SECTION.NEW_PAGE
    pn = main._sectPr.find(qn("w:pgNumType"))
    if pn is None:
        pn = OxmlElement("w:pgNumType")
        main._sectPr.append(pn)
    pn.set(qn("w:fmt"), "decimal")
    pn.set(qn("w:start"), "1")

    # ---- footers: centered page number in sections 2 and 3; blank in section 1
    for i, s in enumerate(doc.sections):
        s.page_width, s.page_height = Inches(8.5), Inches(11)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(s, side, Inches(1))
        s.footer.is_linked_to_previous = False
        fp = s.footer.paragraphs[0]
        for r in list(fp.runs):
            r._r.getparent().remove(r._r)
        if i > 0:
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            field(fp, "PAGE", "1")

    # ---- ask Word to refresh fields (TOC, lists, page numbers) when the file is opened
    settings = doc.settings.element
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    settings.append(uf)

    justify_body(doc)
    schema_order(doc.element.body)
    schema_order(doc.settings.element)
    doc.core_properties.title = TITLE
    doc.core_properties.author = AUTHOR
    doc.save(str(OUT))
    clean_package(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    build()
    lo = ROOT / "scripts" / "lo_render.py"
    pdf = BUILD / "layout_preview.pdf"
    try:
        subprocess.run(["python3", str(lo), str(OUT), str(pdf)], check=True, timeout=600,
                       capture_output=True)
        build(page_map(pdf, OUT))
        print("contents lists pre-filled with page numbers")
    except (OSError, subprocess.SubprocessError) as exc:
        print("LibreOffice not available; contents lists will fill when Word updates fields:", exc)
