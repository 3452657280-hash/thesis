"""把 work/ch 下的标记稿排成符合学校撰写规范的 docx。

用法：python build_docx.py [输出路径]
  - 以旧论文 old.docx 为模板：沿用其样式表、封面与诚信声明（标题换成新题目），其余内容全部重新生成；
  - 顺序：封面 → 诚信声明书、授权书 → 中文摘要 → ABSTRACT → 目录 → 绪论～第6章 → 结论 → 参考文献 → 致谢 → 附录；
  - 每章单独一节（另起一页、页眉为章名），页码从绪论开始用阿拉伯数字连续编排，文前部分不编页码；
  - 目录是 TOC 域，页码取自 out/toc_pages.json（由 word_pages.ps1 用 Word 排版后读出）；没有该文件时页码先填 1；
  - 公式：LaTeX → MathML（latex2mathml）→ OMML（Office 自带 MML2OMML.XSL）。
"""
import copy
import datetime
import json
import os
import re
import sys
import zipfile

import docx
import latex2mathml.converter
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import parse_xml
from docx.oxml.parser import OxmlElement
from docx.oxml.ns import nsdecls, qn
from docx.parts.hdrftr import HeaderPart
from docx.shared import Cm
from lxml import etree

HERE = os.path.dirname(os.path.abspath(__file__))
# 模板只取封面、声明书与授权书（前 41 个正文元素）和样式：优先用环境变量 THESIS_TEMPLATE，其次同目录的 template.docx
TEMPLATE = os.environ.get("THESIS_TEMPLATE") or next(
    (p for p in (os.path.join(HERE, "template.docx"), os.path.join(HERE, "..", "交付", "王洁琼-毕业论文.docx"),
                 os.path.join(HERE, "..", "old.docx")) if os.path.exists(p)), "")
CH = os.path.join(HERE, "ch")
FIG = os.path.join(HERE, "fig")
SPEC = os.path.join(HERE, "spec.md")
OUTDIR = os.path.join(HERE, "out")
TOC_JSON = os.path.join(OUTDIR, "toc_pages.json")
SPLITS_JSON = os.path.join(OUTDIR, "table_splits.json")
XSL_PATH = r"C:\Program Files (x86)\Microsoft Office\root\Office16\MML2OMML.XSL"

TITLE = "基于TF-IDF与朴素贝叶斯的法律咨询系统的设计与实现"
OLD_TITLE = "基于大语言模型智能体的法律咨询系统的设计与实现"
KEEP_TEMPLATE_ELEMENTS = 41          # 模板正文前 41 个元素：封面（含节符，至 24）与声明书、授权书（至 40）
TEXT_W = 8789                         # 版心宽度（twips）：21cm − 左右各 2.5cm − 装订线 0.5cm
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

# 图宽（cm）。结构图与数据图不超过 14.5cm；截图按原始比例，竖长的图限制高度
FIG_W = {
    "fig_route": 13.5, "fig_usecase": 14.5, "fig_corpus": 11.5, "fig_nb": 14.5, "fig_qa_flow": 13.5,
    "fig_arch": 14.5, "fig_modules": 14.5, "fig_er": 14.5, "fig_seq": 14.5,
    "fig_ui_consult": 14.5, "fig_ui_algo": 14.5, "fig_ui_lowconf": 14.5, "fig_ui_special": 14.5,
    "fig_ui_laws": 14.5, "fig_ui_appoint": 9.0, "fig_ui_lawyer": 14.5, "fig_ui_dashboard": 14.5,
    "fig_ui_lawmanage": 14.5, "fig_ui_qadebug": 14.5, "fig_ui_qaeval": 14.5,
    "fig_pivot": 14.5, "fig_threshold": 14.5, "fig_perclass": 14.5, "fig_ablation": 14.5, "fig_methods": 14.5,
}

WARN = []


def warn(msg):
    WARN.append(msg)


# ───────────────────────────── 规格书：参考文献与图片登记表 ─────────────────────────────

def load_spec():
    text = open(SPEC, encoding="utf-8").read()
    refs, figs = {}, {}
    sec = None
    for ln in text.split("\n"):
        if ln.startswith("## "):
            sec = "refs" if "参考文献登记表" in ln else ("figs" if "图片登记表" in ln else None)
            continue
        if not ln.startswith("|") or ln.startswith("|---") or ln.startswith("| key") or ln.startswith("| id"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if sec == "refs" and len(cells) >= 2:
            refs[cells[0]] = cells[1]
        elif sec == "figs" and len(cells) >= 2:
            figs[cells[0]] = cells[1]
    return refs, figs


# ───────────────────────────── 标记稿解析 ─────────────────────────────

def join_lines(parts):
    out = ""
    for p in parts:
        p = p.strip()
        if out and re.match(r"[A-Za-z0-9]", out[-1]) and re.match(r"[A-Za-z0-9]", p[:1] or " "):
            out += " "
        out += p
    return out


def parse_md(path):
    lines = open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n")
    blocks, para, i = [], [], 0

    def flush():
        if para:
            blocks.append(("p", join_lines(para)))
            para.clear()

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            flush()
            i += 1
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if m:
            flush()
            blocks.append(("h%d" % len(m.group(1)), m.group(2).strip()))
            i += 1
            continue
        m = re.match(r"^\[\[FIG:(\w+)\]\]$", s)
        if m:
            flush()
            blocks.append(("fig", m.group(1)))
            i += 1
            continue
        m = re.match(r"^\[\[(TABLE|ALGO|CODE):(\w+)\|(.*)\]\]$", s)
        if m:
            flush()
            kind, bid, title = m.groups()
            end, body = "[[/%s]]" % kind, []
            i += 1
            while i < len(lines) and lines[i].strip() != end:
                body.append(lines[i].rstrip())
                i += 1
            if i >= len(lines):
                raise SystemExit(f"{path}: {kind} {bid} 没有结束标记")
            i += 1
            while body and not body[-1].strip():
                body.pop()
            while body and not body[0].strip():
                body.pop(0)
            opts = {}
            if kind == "TABLE" and "|" in title:
                title, _, raw = title.partition("|")
                for kv in raw.split(";"):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        opts[k.strip()] = v.strip()
            blocks.append((kind.lower(), bid, title.strip(), body, opts))
            continue
        m = re.match(r"^\[\[EQ:(\w+)\]\]$", s)
        if m:
            flush()
            body = []
            i += 1
            while i < len(lines) and lines[i].strip() != "[[/EQ]]":
                if lines[i].strip():
                    body.append(lines[i].strip())
                i += 1
            if i >= len(lines):
                raise SystemExit(f"{path}: EQ {m.group(1)} 没有结束标记")
            i += 1
            blocks.append(("eq", m.group(1), " ".join(body)))
            continue
        if s.startswith("[[") and s.endswith("]]"):
            warn(f"{os.path.basename(path)}: 未识别的标记 {s[:60]}")
        para.append(ln)
        i += 1
    flush()
    return blocks


def parse_front(path):
    """front.md：[[ABSTRACT_ZH]] … [[KEYWORDS_ZH]] … [[ABSTRACT_EN]] … [[KEYWORDS_EN]] …"""
    out = {"ABSTRACT_ZH": [], "KEYWORDS_ZH": [], "ABSTRACT_EN": [], "KEYWORDS_EN": []}
    if not os.path.exists(path):
        warn("缺少 front.md，摘要用占位文字")
        out["ABSTRACT_ZH"] = ["（中文摘要待写）"]
        out["KEYWORDS_ZH"] = ["法律咨询；朴素贝叶斯；TF-IDF；文本检索；前后端分离"]
        out["ABSTRACT_EN"] = ["(Abstract to be written.)"]
        out["KEYWORDS_EN"] = ["legal consultation; naive Bayes; TF-IDF; text retrieval; front-end and back-end separation"]
        return out
    cur, buf = None, []

    def flush():
        if cur and buf:
            out[cur].append(join_lines(buf))
            buf.clear()

    for ln in open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n"):
        s = ln.strip()
        m = re.match(r"^\[\[(ABSTRACT_ZH|KEYWORDS_ZH|ABSTRACT_EN|KEYWORDS_EN)\]\]$", s)
        if m:
            flush()
            cur = m.group(1)
            continue
        if not s:
            flush()
            continue
        buf.append(s)
    flush()
    return out


def split_heading(text):
    """'3.1  语料构建与条号校验' → ('3.1', '语料构建与条号校验')；'绪论' → ('', '绪论')"""
    m = re.match(r"^([0-9]+(?:\.[0-9]+)*)\s+(.*)$", text)
    if m:
        return m.group(1), m.group(2).strip()
    m = re.match(r"^(附录[0-9一二三四五六七八九]+)\s*(.*)$", text)
    if m:
        return m.group(1), m.group(2).strip()
    return "", text.strip()


# ───────────────────────────── 低层 XML 工具 ─────────────────────────────

def el(tag, attrs=None, children=None, text=None):
    e = OxmlElement(tag)
    for k, v in (attrs or {}).items():
        e.set(qn(k), str(v))
    for c in children or []:
        if c is not None:
            e.append(c)
    if text is not None:
        e.text = text
    return e


def rpr(east=None, ascii_font=None, sz=None, bold=None, italic=False, sup=False, color=None, sub=False, hint=None):
    r = el("w:rPr")
    if east or ascii_font or hint:
        f = el("w:rFonts")
        if ascii_font:
            f.set(qn("w:ascii"), ascii_font)
            f.set(qn("w:hAnsi"), ascii_font)
        if east:
            f.set(qn("w:eastAsia"), east)
        if hint:
            f.set(qn("w:hint"), hint)
        r.append(f)
    if bold is True:
        r.append(el("w:b"))
        r.append(el("w:bCs"))
    elif bold is False:
        r.append(el("w:b", {"w:val": "0"}))
        r.append(el("w:bCs", {"w:val": "0"}))
    if italic:
        r.append(el("w:i"))
    if color:
        r.append(el("w:color", {"w:val": color}))
    if sz:
        r.append(el("w:sz", {"w:val": sz}))
        r.append(el("w:szCs", {"w:val": sz}))
    if sup:
        r.append(el("w:vertAlign", {"w:val": "superscript"}))
    elif sub:
        r.append(el("w:vertAlign", {"w:val": "subscript"}))
    return r


LONG_TOKEN = re.compile(r"[A-Za-z0-9_./{}\-]{12,}")
CJK_OR_QUOTE = re.compile(r"[\u2E80-\uFFFF\u2018\u2019\u201C\u201D\u2026\u2014]")


def run(text, **kw):
    r = el("w:r")
    if "hint" not in kw and CJK_OR_QUOTE.search(text):
        kw["hint"] = "eastAsia"      # 否则中文句子里的弯引号会按 Times New Roman 排成窄的西文引号
    r.append(rpr(**kw))
    t = el("w:t", text=text)
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(t)
    return r


# 希腊字母、×、÷、±、箭头、数学运算符：和汉字同在一个 run 时，eastAsia 提示会让它们用宋体的全角字形，
# 同一个符号在不同位置宽窄、高低不一（如“默认（α=1”与“α=0.1”）。拆成单独的 run，不加提示，统一用 Times New Roman
# “×”前后挨着数字、字母、括号或空格时是乘号（问题×4、α × |V|）；“第×条”“××法”里的“×”是占位符，仍用宋体全角
SYM_TNR = re.compile(r"(?:[\u0370-\u03FF\u00F7\u00B1\u2190-\u21FF\u2200-\u22FF]"
                     r"|(?<=[0-9A-Za-z)|\s])\u00D7|\u00D7(?=\s*[0-9A-Za-z(|]))+")
SEG_EXAMPLE = re.compile(r"“([\u4e00-\u9fff]+(?:/[\u4e00-\u9fff]+)+)”")
CJK_SLASH = re.compile(r"(?<=[\u4e00-\u9fff])/(?=[\u4e00-\u9fff])")
VAR_CMP = re.compile(r"(?<![A-Za-z])([A-Za-z])([≈=<>≤≥])(\d)")


def sym_runs(text, **kw):
    if "hint" in kw or not CJK_OR_QUOTE.search(text) or not SYM_TNR.search(text):
        return [run(text, **kw)]
    out, pos = [], 0
    for m in SYM_TNR.finditer(text):
        if m.start() > pos:
            out.append(run(text[pos:m.start()], **kw))
        out.append(run(m.group(0), hint=None, **kw))
        pos = m.end()
    if pos < len(text):
        out.append(run(text[pos:], **kw))
    return out


def run_nbh(text, **kw):
    """编号里的连字符用不断行连字符，避免“式（3-”与“2）”被拆到两行。"""
    r = el("w:r")
    r.append(rpr(**kw))
    parts = text.split("-")
    for i, part in enumerate(parts):
        if i:
            r.append(el("w:noBreakHyphen"))
        if part:
            t = el("w:t", text=part)
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            r.append(t)
    return r


def ppr(style=None, jc=None, before=0, after=0, line=300, rule="auto", first=None, left=None, hanging=None,
        keep_next=False, keep_lines=False, outline=None, tabs=None, widow=True, page_break_before=False,
        first_chars=None, right=None):
    p = el("w:pPr")
    if style:
        p.append(el("w:pStyle", {"w:val": style}))
    if keep_next:
        p.append(el("w:keepNext"))
    if keep_lines:
        p.append(el("w:keepLines"))
    if page_break_before:
        p.append(el("w:pageBreakBefore"))
    if not widow:
        p.append(el("w:widowControl", {"w:val": "0"}))
    if tabs:
        t = el("w:tabs")
        for val, pos, leader in tabs:
            a = {"w:val": val, "w:pos": pos}
            if leader:
                a["w:leader"] = leader
            t.append(el("w:tab", a))
        p.append(t)
    p.append(el("w:spacing", {"w:before": before, "w:after": after, "w:line": line, "w:lineRule": rule}))
    ind = {}
    if left is not None:
        ind["w:left"] = left
    if hanging is not None:
        ind["w:hanging"] = hanging
    if first is not None:
        ind["w:firstLine"] = first
    if first_chars is not None:
        ind["w:firstLineChars"] = first_chars
    if right is not None:
        ind["w:right"] = right
    if ind:
        p.append(el("w:ind", ind))
    if jc:
        p.append(el("w:jc", {"w:val": jc}))
    if outline is not None:
        p.append(el("w:outlineLvl", {"w:val": outline}))
    return p


def para(pp, runs=()):
    p = el("w:p")
    p.append(pp)
    for r in runs:
        p.append(r)
    return p


# ───────────────────────────── 公式：LaTeX → OMML ─────────────────────────────

_XSL = None


def _xsl():
    global _XSL
    if _XSL is None:
        _XSL = etree.XSLT(etree.parse(XSL_PATH))
    return _XSL


def prep_latex(tex, display=False):
    t = tex.strip()
    # latex2mathml 把 \arg 原样输出为文字 "\arg"：argmax 改写成正体算子；
    # 独立公式里下标写在算子正下方，行内公式里写成右下角下标，避免把行距撑大
    t = re.sub(r"\\mathrm\{arg\}\s*\\max", r"\\arg\\max", t)
    if display:
        t = re.sub(r"\\arg\s*\\max\s*_\s*(\{[^{}]*\}|\\?\w)", lambda m: r"\underset{%s}{\mathrm{argmax}}" % m.group(1).strip("{}"), t)
        t = re.sub(r"\\max\s*_\s*(\{[^{}]*\}|\\?\w)", lambda m: r"\underset{%s}{\max}" % m.group(1).strip("{}"), t)
    t = t.replace(r"\arg\max", r"\mathrm{argmax}")
    # （函数名后的细空在 OMML 里补：MML2OMML 会丢掉 mspace）
    # 独立公式里 \left( … \right) 保留为可伸缩括号（Word 的 m:d 定界符结构，高度随括号内的分式、求和号变化）；
    # 行内公式改回普通括号，免得撑大行距
    if not display:
        t = t.replace(r"\left(", "(").replace(r"\right)", ")")
        t = t.replace(r"\left[", "[").replace(r"\right]", "]")
    t = t.replace(r"\left|", "|").replace(r"\right|", "|")
    t = t.replace(r"\lVert", r"\|").replace(r"\rVert", r"\|")
    return t


def omml(tex, sz=None, display=False):
    t = prep_latex(tex, display)
    try:
        mml = latex2mathml.converter.convert(t, display="block" if display else "inline")
        root = _xsl()(etree.fromstring(mml.encode("utf-8"))).getroot()
    except Exception as e:  # noqa: BLE001
        warn(f"公式转换失败：{tex!r}：{e}")
        return run(tex, italic=True)
    if root.tag != "{%s}oMath" % M_NS:
        found = root.find(".//{%s}oMath" % M_NS)
        root = found if found is not None else root
    fix_delims(root)
    fix_nary(root)
    fix_funcs(root)
    # 每个数学 run 加上字体与字号，表格里的公式随表格文字用五号
    for mr in root.iter("{%s}r" % M_NS):
        w_rpr = el("w:rPr")
        w_rpr.append(el("w:rFonts", {"w:ascii": "Cambria Math", "w:hAnsi": "Cambria Math"}))
        if sz:
            w_rpr.append(el("w:sz", {"w:val": sz}))
            w_rpr.append(el("w:szCs", {"w:val": sz}))
        mrpr = mr.find("{%s}rPr" % M_NS)
        if mrpr is not None:
            mrpr.addnext(w_rpr)
        else:
            mr.insert(0, w_rpr)
        mt = mr.find("{%s}t" % M_NS)
        if mt is not None and mt.text and "\\" in mt.text:
            warn(f"公式里残留反斜杠：{tex!r} → {mt.text!r}")
    if not display and len("".join(root.itertext())) <= 24:
        # 行内短公式整体不断行：Word 会在 · + = 等运算符处把行内公式拆到两行
        M = "{%s}" % M_NS
        box = etree.Element(M + "box")
        bpr = etree.SubElement(box, M + "boxPr")
        etree.SubElement(bpr, M + "noBreak")
        e = etree.SubElement(box, M + "e")
        for child in list(root):
            e.append(child)
        root.append(box)
    if display:
        mp = etree.Element("{%s}oMathPara" % M_NS)
        mpp = etree.SubElement(mp, "{%s}oMathParaPr" % M_NS)
        etree.SubElement(mpp, "{%s}jc" % M_NS).set("{%s}val" % M_NS, "center")
        mp.append(root)
        return mp
    return root


FUNC_NAMES = {"log", "ln", "exp", "max", "min", "arg\u2009max"}
NO_SPACE_BEFORE = "([{|,=+-−·⋅.<>≤≥≈∣\u2009\u2061"


def fix_delims(root):
    """\\left( … \\right) 经 MML2OMML 变成 m:d，但括号里的运算符若都相同（如只有一个 +），
    会被当成分隔符（m:sepChr），括号内容被拆成几个 m:e。合并成一个 m:e，把运算符放回原处。"""
    M = "{%s}" % M_NS
    for d in list(root.iter(M + "d")):
        dpr = d.find(M + "dPr")
        beg = dpr.find(M + "begChr") if dpr is not None else None
        end = dpr.find(M + "endChr") if dpr is not None else None
        b = beg.get(M + "val") if beg is not None else "("
        if b in ("‖", "∥", "|") and not any(x.tag in (M + "f", M + "nary") for x in d.iter()):
            # 范数、绝对值里没有分式等高内容：改成普通竖线字符，与 s‖w_d‖ 等写法一致
            en = end.get(M + "val") if end is not None else ")"
            par, idx = d.getparent(), d.getparent().index(d)
            items = []
            for k, e in enumerate(d.findall(M + "e")):
                if k:
                    r = etree.Element(M + "r")
                    etree.SubElement(r, M + "t").text = "|"
                    items.append(r)
                items.extend(list(e))
            r1, r2 = etree.Element(M + "r"), etree.Element(M + "r")
            etree.SubElement(r1, M + "t").text = b
            etree.SubElement(r2, M + "t").text = en
            par.remove(d)
            for j, x in enumerate([r1] + items + [r2]):
                par.insert(idx + j, x)
            continue
        es = d.findall(M + "e")
        if len(es) <= 1:
            continue
        sc = dpr.find(M + "sepChr") if dpr is not None else None
        sep = sc.get(M + "val") if sc is not None else "|"
        first = es[0]
        for e in es[1:]:
            if sep:
                r = etree.SubElement(first, M + "r")
                etree.SubElement(r, M + "t").text = sep
            for ch in list(e):
                first.append(ch)
            d.remove(e)
        if dpr is None:
            dpr = etree.Element(M + "dPr")
            d.insert(0, dpr)
        if sc is None:
            sc = etree.Element(M + "sepChr")
            beg = dpr.find(M + "begChr")
            if beg is not None:
                beg.addnext(sc)
            else:
                dpr.insert(0, sc)
        sc.set(M + "val", "")
NARY_STOP = set("+−-=,;<>≤≥≈")


def fix_nary(root):
    """MML2OMML 只把求和/连乘号后面的第一个记号放进算子的被操作数（m:e），其余留在外面，
    Word 会在两者之间留出空隙（如“∏P( w_i∣c)”“∑count (v,c)”）。这里把后面的乘积项都移进 m:e：
    直到括号外遇到 + − = 等运算符、多出的右括号或公式结束为止，必要时把一个 m:r 从中间拆开。"""
    import copy
    M = "{%s}" % M_NS
    for nary in list(root.iter(M + "nary")):
        npr = nary.find(M + "naryPr")
        grow = npr.find(M + "grow") if npr is not None else None
        if grow is not None:
            npr.remove(grow)          # 不随被操作数增高，各式的求和号大小一致
        e = nary.find(M + "e")
        if e is None:
            continue
        txt = "".join(e.itertext())
        depth = txt.count("(") - txt.count(")")
        while True:
            nxt = nary.getnext()
            if nxt is None:
                break
            if nxt.tag == M + "r":
                t = nxt.find(M + "t")
                s = t.text if t is not None and t.text else ""
                cut = len(s)
                for i, ch in enumerate(s):
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        if depth == 0:
                            cut = i
                            break
                        depth -= 1
                    elif depth == 0 and ch in NARY_STOP:
                        cut = i
                        break
                if cut == 0:
                    break
                if cut == len(s):
                    e.append(nxt)
                    continue
                head = copy.deepcopy(nxt)
                head.find(M + "t").text = s[:cut]
                e.append(head)
                t.text = s[cut:]
                break
            if depth == 0 and nxt.tag == M + "nary":
                break
            inner = "".join(nxt.itertext())
            e.append(nxt)
            depth += inner.count("(") - inner.count(")")


def fix_funcs(root):
    """函数名用正体，并在函数名（或带下标的函数名整体）后补一个细空。"""
    M = "{%s}" % M_NS
    for mr in list(root.iter(M + "r")):
        mt = mr.find(M + "t")
        if mt is None or not mt.text:
            continue
        if "argmax" in mt.text:
            mt.text = mt.text.replace("argmax", "arg\u2009max")
        if mt.text not in FUNC_NAMES:
            continue
        mrpr = mr.find(M + "rPr")
        if mrpr is None:
            mrpr = etree.Element(M + "rPr")
            mr.insert(0, mrpr)
        sty = mrpr.find(M + "sty")
        if sty is None:
            sty = etree.SubElement(mrpr, M + "sty")
        sty.set(M + "val", "p")
        host = mr
        par = mr.getparent()
        if par is not None and par.tag == M + "e" and par.getparent() is not None and \
                par.getparent().tag in (M + "sSub", M + "limLow", M + "sSubSup") and len(par) == 1:
            host = par.getparent()
        # 函数名前面紧挨着变量或右括号时也补细空（f_{t,d} log、tf(w,q) log、h log h）
        prv = host.getprevious()
        while prv is not None and prv.tag != M + "r" and not "".join(prv.itertext()):
            prv = prv.getprevious()
        if prv is not None:
            ptext = "".join(prv.itertext())
            if ptext and ptext[-1] not in NO_SPACE_BEFORE and not ptext[-1].isspace():
                sp = etree.Element(M + "r")
                etree.SubElement(sp, M + "t").text = "\u2009"
                host.addprevious(sp)
        nxt = host.getnext()
        if nxt is None or nxt.tag == M + "d":
            continue
        ntext = "".join(nxt.itertext()).lstrip("\u2061")
        if ntext and ntext[0] not in "()[]|,=+-−·⋅.":
            sp = etree.Element(M + "r")
            etree.SubElement(sp, M + "t").text = "\u2009"
            host.addnext(sp)


# ───────────────────────────── 文档构建 ─────────────────────────────

class Builder:
    def __init__(self):
        self.refs_db, self.fig_titles = load_spec()
        self.doc = docx.Document(TEMPLATE)
        self.body = self.doc.element.body
        self.labels = {}           # id → 引用文字（图3-1 / 表3-1 / 式（3-1） / 算法3-1 / 代码5-1）
        self.numbers = {}          # id → 编号文字（3-1）
        self.cite_order = []       # 参考文献按首次引用排序
        self.headings = []         # (level, text, bookmark) 供目录使用
        self.bm_id = 100
        self.pages = {}
        if os.path.exists(TOC_JSON):
            self.pages = json.load(open(TOC_JSON, encoding="utf-8-sig"))
        # 跨页表格的分割点：{"表6-3": [23]}，数字是 Word 中排到下一页的第一行（表头为第 1 行），由 table_pages.ps1 得出
        self.splits = {}
        if os.path.exists(SPLITS_JSON):
            self.splits = json.load(open(SPLITS_JSON, encoding="utf-8-sig"))
        self.placed_figs = []
        self.used_ids = set()
        self.cur_props = {}
        self.stat_names = []       # 统计字数用的书签（摘要、结论）

    # ── 预扫描：编号与文献顺序 ──
    def prescan(self, docs):
        for chap_key, blocks in docs:
            counters = {}
            for b in blocks:
                kind = b[0]
                if kind in ("p",):
                    self._scan_text(b[1])
                elif kind in ("h1", "h2", "h3"):
                    self._scan_text(b[1])
                elif kind == "fig":
                    self._assign(chap_key, "fig", b[1], counters)
                elif kind in ("table", "algo", "code"):
                    self._assign(chap_key, kind, b[1], counters)
                    self._scan_text(b[2])
                    for ln in b[3]:
                        self._scan_text(ln)
                elif kind == "eq":
                    self._assign(chap_key, "eq", b[1], counters)

    def _assign(self, chap_key, kind, bid, counters):
        if bid in self.labels:
            warn(f"编号重复定义：{bid}")
            return
        n = counters.get(kind, 0) + 1
        counters[kind] = n
        if chap_key.startswith("附录"):
            k = chap_key[2:]
            num = f"{k}-{n}"
            prefix = {"fig": "附图", "table": "附表", "eq": "式", "algo": "附算法", "code": "附代码"}[kind]
        else:
            num = f"{chap_key}-{n}"
            prefix = {"fig": "图", "table": "表", "eq": "式", "algo": "算法", "code": "代码"}[kind]
        self.numbers[bid] = num
        self.labels[bid] = f"式（{num}）" if kind == "eq" else f"{prefix}{num}"
        self.kinds = getattr(self, "kinds", {})
        self.kinds[bid] = (kind, prefix)

    def _scan_text(self, s):
        for m in re.finditer(r"\[@(\w+)\]", s):
            k = m.group(1)
            if k not in self.refs_db:
                warn(f"未登记的文献 key：{k}")
                continue
            if k not in self.cite_order:
                self.cite_order.append(k)

    # ── 行内文字：引用、图表编号、行内公式 ──
    TOK = re.compile(r"((?:\[@\w+\])+)|\{(\w+)\}|\$([^$]+)\$")

    def plain(self, text, subs=False, **kw):
        if not getattr(self, "in_table", False):
            # 正文两端对齐：长路径放不下时整个挪到下一行，上一行字距被拉得很开；
            # 在路径中间的 / 后加零宽空格，允许在这里断行（“/api/admin/”+“stats”）。
            # 开头的 / 后不断（否则行末只剩一个“/”），标识符也不在 _ 处断开。表格单元格左对齐，不需要
            text = LONG_TOKEN.sub(lambda m: re.sub(r"(?<=[A-Za-z0-9}])/(?=[A-Za-z0-9{])", "/\u200b", m.group(0)), text)
            # 引号里的短分词示例（如“解除/劳动合同”）整体不断行
            text = SEG_EXAMPLE.sub(lambda m: "“" + "\u200d".join(m.group(1)) + "”", text)
            # 汉字后紧接以 / 开头的路径（如“以/api/admin”）：Word 只在路径与后面的汉字之间自动加间距，
            # 前面不加；补一个空格，使路径两侧间距一致
            text = re.sub(r"(?<=[\u4e00-\u9fff])(?=/[A-Za-z])", " ", text)
        # 汉字间的斜杠不排在行首（分词结果、“次/秒”），U+200D 把它和前一个字连在一起
        text = CJK_SLASH.sub("\u200d/", text)
        # “p≈0.039”这类单字母变量与比较符、数字之间不断行
        text = VAR_CMP.sub(lambda m: m.group(1) + "\u200d" + m.group(2) + "\u200d" + m.group(3), text)
        if not subs:
            return sym_runs(text, **kw)
        out, pos = [], 0
        for m in re.finditer(r"(?<=[A-Za-z])_([A-Za-z0-9]+)", text):
            out.extend(sym_runs(text[pos:m.start()], **kw))
            out.append(run(m.group(1), sub=True, **kw))
            pos = m.end()
        out.extend(sym_runs(text[pos:], **kw))
        return out

    CLOSE_PUNCT = re.compile(r"[，。、；：？！）》”’]")

    def inline(self, s, sz=None, east=None, ascii_font=None, bold=None, subs=False):
        out = []
        pos = 0
        prev_math = False

        def text_after(t):
            # 行内公式后紧跟的中文标点：Word 不对公式对象做避头处理，标点可能排到下一行行首；
            # 加一个 U+200D 把标点和公式连在一起（Word 实测有效）
            if prev_math and self.CLOSE_PUNCT.match(t):
                t = "\u200d" + t
            return self.plain(t, subs=subs, sz=sz, east=east, ascii_font=ascii_font, bold=bold)

        for m in self.TOK.finditer(s):
            if m.start() > pos:
                out.extend(text_after(s[pos:m.start()]))
                prev_math = False
            if m.group(1):
                keys = re.findall(r"\[@(\w+)\]", m.group(1))
                nums = sorted({self.cite_order.index(k) + 1 for k in keys if k in self.cite_order})
                out.append(run("\u200d", sz=sz))
                out.append(run("[" + fmt_nums(nums) + "]", sz=sz, sup=True))
            elif m.group(2) is not None:
                rid = m.group(2)
                if rid in self.labels:
                    self.used_ids.add(rid)
                    out.append(run_nbh(self.labels[rid], sz=sz, east=east, ascii_font=ascii_font, bold=bold))
                else:
                    if re.match(r"^(fig_|t\d|e\d|a\d|c\d|tA|ta)", rid):
                        warn(f"引用了未定义的编号：{{{rid}}}")
                    out.append(run(m.group(0), sz=sz, east=east, ascii_font=ascii_font, bold=bold))
            else:
                out.append(omml(m.group(3), sz=sz))
            prev_math = m.group(1) is None and m.group(2) is None
            pos = m.end()
        if pos < len(s):
            out.extend(text_after(s[pos:]))
        if len(out) == 1 and out[0].tag == "{%s}oMath" % M_NS:
            # 段落里只有一个公式时 Word 按独立公式居中排（如表 6-6 的“α = 0.1”单元格）；
            # 补一个零宽字符，使它仍按行内公式随段落对齐
            out.append(run("\u200d", sz=sz))
        return out

    def add(self, e):
        self.body.append(e)
        return e

    # ── 模板处理 ──
    def strip_template(self):
        kids = list(self.body.iterchildren())
        final_sect = kids[-1]
        assert final_sect.tag == qn("w:sectPr")
        self.base_sect = copy.deepcopy(final_sect)
        for k in kids[KEEP_TEMPLATE_ELEMENTS:]:
            self.body.remove(k)
        # 封面题目与声明书中的题目
        for p in self.body.iter(qn("w:p")):
            for t in p.iter(qn("w:t")):
                if t.text and OLD_TITLE in t.text:
                    t.text = t.text.replace(OLD_TITLE, TITLE)
        txt = "".join(t.text or "" for t in self.body.iter(qn("w:t")))
        assert TITLE in txt and OLD_TITLE not in txt, "题目替换失败"
        for p in self.body.iter(qn("w:p")):
            ts = list(p.iter(qn("w:t")))
            if len(ts) == 1 and ts[0].text == TITLE:
                head, tail = TITLE.split("朴素贝叶斯的")
                ts[0].text = head + "朴素贝叶斯的"
                r = ts[0].getparent()
                r2 = copy.deepcopy(r)
                r2.find(qn("w:t")).text = tail
                br = el("w:br")
                r2.insert(len(r2) - 1, br)
                r.addnext(r2)
                break
        # 找到模板中可复用的页脚（带 PAGE 域）
        self.page_footer_rid = None
        for rel in self.doc.part.rels.values():
            if rel.reltype == RT.FOOTER and "PAGE" in etree.tostring(rel.target_part.element, encoding="unicode"):
                self.page_footer_rid = rel.rId
                break
        assert self.page_footer_rid, "模板里没有带页码的页脚"

    def new_header(self, text):
        part = HeaderPart.new(self.doc.part.package)
        hdr = part.element
        for c in list(hdr):
            hdr.remove(c)
        pp = ppr(style="a5", jc="center", line=240)
        pbdr = el("w:pBdr", children=[el("w:bottom", {"w:val": "single", "w:sz": 6, "w:space": 1, "w:color": "000000"})])
        pp.find(qn("w:spacing")).addprevious(pbdr)
        hdr.append(para(pp, [run(text, sz=18, east="宋体", ascii_font="Times New Roman")]))
        return self.doc.part.relate_to(part, RT.HEADER)

    def sect_pr(self, header_text=None, footer_rid=None, restart=False):
        s = copy.deepcopy(self.base_sect)
        for r in s.findall(qn("w:headerReference")) + s.findall(qn("w:footerReference")):
            s.remove(r)
        for t in s.findall(qn("w:titlePg")) + s.findall(qn("w:pgNumType")) + s.findall(qn("w:type")):
            s.remove(t)
        first = s[0]
        if header_text is not None:
            rid = self.new_header(header_text)
            first.addprevious(el("w:headerReference", {"w:type": "default", "r:id": rid}))
        if footer_rid:
            first.addprevious(el("w:footerReference", {"w:type": "default", "r:id": footer_rid}))
        if restart:
            s.find(qn("w:cols")).addprevious(el("w:pgNumType", {"w:start": 1}))
        return s

    def end_section(self, header_text=None, footer_rid=None, restart=False, last=False):
        s = self.sect_pr(header_text, footer_rid, restart)
        if last:
            self.add(s)
            return
        # 节符单独放在一个极小的空段里：放进两端对齐的正文末段时，Word 会把该段最后一行拉开
        pp = ppr(line=20, rule="exact")
        pp.append(el("w:rPr", children=[el("w:sz", {"w:val": 2}), el("w:szCs", {"w:val": 2})]))
        pp.append(s)
        self.add(para(pp))

    # ── 各部分 ──
    def heading_bm(self, p, text, level):
        self.bm_id += 1
        name = f"_Toc9{self.bm_id:07d}"
        start = el("w:bookmarkStart", {"w:id": self.bm_id, "w:name": name})
        end = el("w:bookmarkEnd", {"w:id": self.bm_id})
        p.find(qn("w:pPr")).addnext(start)
        p.append(end)
        self.headings.append((level, text, name))

    def stat_bm(self, first, last, name):
        """统计用书签（在 Word 中按书签范围数字数），不进目录。"""
        self.bm_id += 1
        first.find(qn("w:pPr")).addnext(el("w:bookmarkStart", {"w:id": self.bm_id, "w:name": name}))
        last.append(el("w:bookmarkEnd", {"w:id": self.bm_id}))
        self.stat_names.append(name)

    def h1(self, text, center=False, size=30, toc=True, indent_chars=None):
        num, title = split_heading(text)
        shown = f"{num}  {title}" if num else title
        pp = ppr(style="1", before=0 if center else 240, after=300 if center else 240, line=300,
                 jc="center" if center else None, keep_next=True, keep_lines=True,
                 first=None if indent_chars is None else int(indent_chars * size * 10))
        p = para(pp, [run(shown, east="黑体", ascii_font="Times New Roman", sz=size, bold=False)])
        self.add(p)
        if toc:
            self.heading_bm(p, shown, 1)
        return shown

    def h2(self, text):
        num, title = split_heading(text)
        shown = f"{num}  {title}"
        p = para(ppr(style="21", before=120, after=120, line=300, keep_next=True, keep_lines=True),
                 [run(shown, east="黑体", ascii_font="Times New Roman", sz=28, bold=False)])
        self.add(p)
        self.heading_bm(p, shown, 2)

    def h3(self, text):
        num, title = split_heading(text)
        shown = f"{num}  {title}"
        p = para(ppr(style="31", before=60, after=60, line=300, keep_next=True, keep_lines=True),
                 [run(shown, east="黑体", ascii_font="Times New Roman", sz=24, bold=False)])
        self.add(p)

    def body_p(self, text, sz=None, first=480, line=300):
        return self.add(para(ppr(line=line, first=first, jc="both"), self.inline(text, sz=sz)))

    def caption(self, label_text, title, above):
        pp = ppr(jc="center", before=240 if above else 60, after=60 if above else 240, line=300, keep_next=above)
        return self.add(para(pp, [run(f"{label_text}  {title}", east="黑体", ascii_font="Times New Roman", sz=21, bold=False)]))

    def figure(self, fid):
        path = os.path.join(FIG, fid + ".png")
        if not os.path.exists(path):
            warn(f"缺少图片文件：{path}")
            return
        if fid not in self.labels:
            warn(f"图未编号：{fid}")
            return
        if fid not in self.used_ids:
            warn(f"{self.labels[fid]}（{fid}）放置前正文没有提到")
        title = self.fig_titles.get(fid)
        if not title:
            warn(f"图片登记表里没有 {fid}")
            title = fid
        p = self.add(para(ppr(jc="center", before=240, after=0, line=240, keep_next=True)))
        self._para_obj(p).add_run().add_picture(path, width=Cm(FIG_W.get(fid, 14.5)))
        self.caption(self.labels[fid], title, above=False)
        self.placed_figs.append(fid)

    def _para_obj(self, p):
        from docx.text.paragraph import Paragraph
        return Paragraph(p, self.doc._body)

    def spacer(self, sz=21):
        self.add(para(ppr(line=240), [run("", sz=sz)]))

    def table(self, tid, title, rows, appendix=False, opts=None):
        opts = opts or {}
        if tid not in self.used_ids:
            warn(f"{self.labels.get(tid, tid)}（{tid}）放置前正文没有提到")
        cells = [[c.strip() for c in re.split(r"\s+\|\s+|\s*\|\s*", r.strip().strip("|").strip())] for r in rows if r.strip()]
        ncol = len(cells[0])
        for i, r in enumerate(cells):
            if len(r) != ncol:
                warn(f"表 {tid} 第{i + 1}行有 {len(r)} 列，表头 {ncol} 列：{r}")
                while len(r) < ncol:
                    r.append("")
                del r[ncol:]
        self.caption(self.labels[tid], title, above=True)
        widths, aligns, explains = col_widths(cells, sz=int(opts.get("sz", 21)), opts=opts)
        sz = int(opts.get("sz", 21))
        side = (TEXT_W - sum(widths)) // 2      # 表格居中，单位和“续表”与表格右边线对齐
        if opts.get("unit"):
            # 全表用同一单位时，单位符号移至表头右上角，加圆括号（学校规范）
            self.add(para(ppr(jc="right", line=240, after=40, keep_next=True, right=side),
                          [run(f"（{opts['unit']}）", east="宋体", ascii_font="Times New Roman", sz=21)]))
        cuts = [r - 1 for r in self.splits.get(self.labels[tid], []) if 1 < r <= len(cells)]
        bounds = [1] + sorted(set(cuts)) + [len(cells)]
        for k in range(len(bounds) - 1):
            part = [cells[0]] + cells[bounds[k]:bounds[k + 1]]
            if k > 0:
                # 接写：表题省略，右上方写“续表”，表头重复书写（学校规范）
                self.add(para(ppr(jc="right", line=240, after=60, keep_next=True, page_break_before=True, right=side),
                              [run("续表", east="宋体", ascii_font="Times New Roman", sz=21)]))
            self.add(self._table_el(part, widths, aligns, explains, keep_all=len(cells) <= 16, sz=sz,
                                    keeps=_cols_opt(opts, "keep") or set(), brks=_cols_opt(opts, "brk") or set()))
        self.spacer()

    def _table_el(self, cells, widths, aligns, explains, keep_all, sz=21, keeps=(), brks=()):
        tbl = el("w:tbl")
        tblpr = el("w:tblPr", children=[
            el("w:tblW", {"w:w": sum(widths), "w:type": "dxa"}),
            el("w:jc", {"w:val": "center"}),
            el("w:tblBorders", children=[
                el("w:top", {"w:val": "single", "w:sz": 12, "w:space": 0, "w:color": "000000"}),
                el("w:left", {"w:val": "nil"}),
                el("w:bottom", {"w:val": "single", "w:sz": 12, "w:space": 0, "w:color": "000000"}),
                el("w:right", {"w:val": "nil"}),
                el("w:insideH", {"w:val": "nil"}),
                el("w:insideV", {"w:val": "nil"}),
            ]),
            el("w:tblLayout", {"w:type": "fixed"}),
            el("w:tblCellMar", children=[
                el("w:top", {"w:w": 28, "w:type": "dxa"}), el("w:left", {"w:w": 85, "w:type": "dxa"}),
                el("w:bottom", {"w:w": 28, "w:type": "dxa"}), el("w:right", {"w:w": 85, "w:type": "dxa"}),
            ]),
            el("w:tblLook", {"w:val": "04A0", "w:firstRow": 1, "w:lastRow": 0, "w:firstColumn": 0,
                             "w:lastColumn": 0, "w:noHBand": 1, "w:noVBand": 1}),
        ])
        tbl.append(tblpr)
        grid = el("w:tblGrid", children=[el("w:gridCol", {"w:w": w}) for w in widths])
        tbl.append(grid)
        nrows = len(cells)
        vm = merge_plan(cells)
        for ri, r in enumerate(cells):
            tr = el("w:tr")
            trpr = el("w:trPr", children=[el("w:cantSplit")])
            if ri == 0:
                trpr.append(el("w:tblHeader"))
            trpr.append(el("w:jc", {"w:val": "center"}))
            tr.append(trpr)
            for ci, c in enumerate(r):
                tcpr = el("w:tcPr", children=[el("w:tcW", {"w:w": widths[ci], "w:type": "dxa"})])
                if vm[ri][ci] == "restart":
                    tcpr.append(el("w:vMerge", {"w:val": "restart"}))
                elif vm[ri][ci] == "continue":
                    tcpr.append(el("w:vMerge"))
                if ri == 0:
                    tcpr.append(el("w:tcBorders", children=[
                        el("w:bottom", {"w:val": "single", "w:sz": 6, "w:space": 0, "w:color": "000000"})]))
                tcpr.append(el("w:vAlign", {"w:val": "center"}))
                tc = el("w:tc", children=[tcpr])
                jc = "center" if ri == 0 else aligns[ci]
                keep = (ri < nrows - 1) and (keep_all or ri < 2)
                # 表内文字说明：起行空一格、转行顶格（左对齐且以汉字开头的说明文字）
                first = sz * 10 if ri > 0 and explains[ci] and c else None
                pp = ppr(jc=jc, line=240, keep_next=keep, first=first)
                if vm[ri][ci] == "continue":
                    tc.append(para(pp, [run("", sz=sz)]))
                else:
                    self.in_table = True
                    parts = [c]
                    if ri > 0 and aligns[ci] == "left" and c:
                        parts = nice_break(c, widths[ci], first or 0, sz / 21, prefer=ci in brks)
                    runs = []
                    for k, part in enumerate(parts):
                        # “第26条”“第20、45、55条”不在数字与“第”“条”之间断行（U+200D 在 Word 里起连接作用）
                        part = re.sub(r"第(\d[\d、]*)条", "第\u200d\\1\u200d条", part)
                        if ri > 0 and (ci in keeps or "¦" in part):
                            # keep 列：条目内部逐字用 U+200D 连起来，只在顿号、逗号后断行；
                            # 含“¦”的格子只在“¦”处断行（“¦”本身不输出）
                            part = re.sub(r"[^、，；,;/¦\s$\[\]{}\u200d]{2,}", lambda m: "\u200d".join(m.group(0)), part)
                            part = part.replace("¦", "")
                        if k:
                            runs.append(el("w:r", children=[el("w:br")]))
                        runs.extend(self.inline(part, sz=sz, bold=True if ri == 0 else None))
                    tc.append(para(pp, runs))
                    self.in_table = False
                tr.append(tc)
            tbl.append(tr)
        return tbl

    def equation(self, eid, tex):
        num = self.numbers[eid]
        if eid not in self.used_ids:
            # 公式可以先出现后引用，这里只记录
            pass
        w_side = 1100
        w_mid = TEXT_W - 2 * w_side
        tbl = el("w:tbl")
        tbl.append(el("w:tblPr", children=[
            el("w:tblW", {"w:w": TEXT_W, "w:type": "dxa"}),
            el("w:jc", {"w:val": "center"}),
            el("w:tblBorders", children=[el("w:" + s, {"w:val": "nil"}) for s in
                                         ("top", "left", "bottom", "right", "insideH", "insideV")]),
            el("w:tblLayout", {"w:type": "fixed"}),
            el("w:tblCellMar", children=[el("w:left", {"w:w": 0, "w:type": "dxa"}),
                                         el("w:right", {"w:w": 0, "w:type": "dxa"})]),
            el("w:tblLook", {"w:val": "0000", "w:firstRow": 0, "w:lastRow": 0, "w:firstColumn": 0,
                             "w:lastColumn": 0, "w:noHBand": 1, "w:noVBand": 1}),
        ]))
        tbl.append(el("w:tblGrid", children=[el("w:gridCol", {"w:w": w}) for w in (w_side, w_mid, w_side)]))
        tr = el("w:tr", children=[el("w:trPr", children=[el("w:cantSplit"), el("w:jc", {"w:val": "center"})])])

        def cell(w, content_p):
            tc = el("w:tc", children=[el("w:tcPr", children=[el("w:tcW", {"w:w": w, "w:type": "dxa"}),
                                                             el("w:vAlign", {"w:val": "center"})])])
            tc.append(content_p)
            return tc

        tr.append(cell(w_side, para(ppr(line=240))))
        pm = para(ppr(jc="center", before=100, after=100, line=240))
        pm.append(omml(tex, display=True))
        tr.append(cell(w_mid, pm))
        tr.append(cell(w_side, para(ppr(jc="right", line=240), [run(f"({num})", ascii_font="Times New Roman")])))
        tbl.append(tr)
        self.add(tbl)

    def algo(self, aid, title, lines):
        if aid not in self.used_ids:
            warn(f"{self.labels[aid]}（{aid}）放置前正文没有提到")
        self.spacer(sz=12)
        tbl = el("w:tbl")
        tbl.append(el("w:tblPr", children=[
            el("w:tblW", {"w:w": TEXT_W, "w:type": "dxa"}),
            el("w:jc", {"w:val": "center"}),
            el("w:tblBorders", children=[
                el("w:top", {"w:val": "single", "w:sz": 12, "w:space": 0, "w:color": "000000"}),
                el("w:left", {"w:val": "nil"}),
                el("w:bottom", {"w:val": "single", "w:sz": 12, "w:space": 0, "w:color": "000000"}),
                el("w:right", {"w:val": "nil"}),
                el("w:insideH", {"w:val": "single", "w:sz": 6, "w:space": 0, "w:color": "000000"}),
                el("w:insideV", {"w:val": "nil"}),
            ]),
            el("w:tblLayout", {"w:type": "fixed"}),
            el("w:tblCellMar", children=[el("w:top", {"w:w": 40, "w:type": "dxa"}),
                                         el("w:left", {"w:w": 100, "w:type": "dxa"}),
                                         el("w:bottom", {"w:w": 40, "w:type": "dxa"}),
                                         el("w:right", {"w:w": 100, "w:type": "dxa"})]),
            el("w:tblLook", {"w:val": "0000", "w:firstRow": 0, "w:lastRow": 0, "w:firstColumn": 0,
                             "w:lastColumn": 0, "w:noHBand": 1, "w:noVBand": 1}),
        ]))
        tbl.append(el("w:tblGrid", children=[el("w:gridCol", {"w:w": TEXT_W})]))

        def row(paras, header=False):
            tr = el("w:tr", children=[el("w:trPr", children=[el("w:cantSplit")] + ([el("w:tblHeader")] if header else []))])
            tc = el("w:tc", children=[el("w:tcPr", children=[el("w:tcW", {"w:w": TEXT_W, "w:type": "dxa"})])])
            for p in paras:
                tc.append(p)
            tr.append(tc)
            return tr

        cap = para(ppr(line=240, keep_next=True),
                   [run(f"{self.labels[aid]}  {title}", east="黑体", ascii_font="Times New Roman", sz=21, bold=False)])
        tbl.append(row([cap], header=True))
        ps = []
        for i, ln in enumerate(lines):
            raw = ln.rstrip()
            n_sp = len(raw) - len(raw.lstrip(" "))
            n_sp += 4 * (len(raw) - len(raw.lstrip("\t")))
            text = raw.strip()
            level = n_sp // 4 if n_sp >= 4 else (1 if n_sp >= 2 else 0)
            m = re.match(r"^(\d+[.:：]|输入[:：]|输出[:：])\s*", text)
            if m and m.group(1)[0].isdigit():
                # 行号后用制表符对齐正文：一位数和两位数行号的正文左端一致。
                # 源文件里行号连同其后空格占 4 格，再往后每 4 个空格为一层嵌套，每层缩进一个字
                num = m.group(1)
                body = text[len(num):].lstrip(" ")
                nest = max(0, (len(text) - len(body) - 4) // 4)
                left = level * 420 + 420 + nest * 210
                pp = ppr(line=260, left=left, hanging=left - level * 420, keep_next=i < len(lines) - 1)
                ps.append(para(pp, self.inline(num, sz=21, subs=True) + [el("w:r", children=[el("w:tab")])]
                               + self.inline(body, sz=21, subs=True)))
                continue
            elif m:
                left, hang = level * 420 + 630, 630
            else:
                left, hang = level * 420, None
            pp = ppr(line=260, left=left, hanging=hang, keep_next=i < len(lines) - 1)
            ps.append(para(pp, self.inline(text, sz=21, subs=True)))
        tbl.append(row(ps))
        self.add(tbl)
        self.spacer()

    def code(self, cid, title, lines):
        if cid not in self.used_ids:
            warn(f"{self.labels[cid]}（{cid}）放置前正文没有提到")
        if len(lines) > 25:
            warn(f"代码 {cid} 有 {len(lines)} 行，超过 25 行")
        self.caption(self.labels[cid], title, above=True)
        tbl = el("w:tbl")
        tbl.append(el("w:tblPr", children=[
            el("w:tblW", {"w:w": TEXT_W, "w:type": "dxa"}),
            el("w:jc", {"w:val": "center"}),
            el("w:tblBorders", children=[el("w:" + s, {"w:val": "single", "w:sz": 4, "w:space": 0, "w:color": "808080"})
                                         for s in ("top", "left", "bottom", "right")]),
            el("w:tblLayout", {"w:type": "fixed"}),
            el("w:tblCellMar", children=[el("w:top", {"w:w": 60, "w:type": "dxa"}),
                                         el("w:left", {"w:w": 120, "w:type": "dxa"}),
                                         el("w:bottom", {"w:w": 60, "w:type": "dxa"}),
                                         el("w:right", {"w:w": 120, "w:type": "dxa"})]),
            el("w:tblLook", {"w:val": "0000", "w:firstRow": 0, "w:lastRow": 0, "w:firstColumn": 0,
                             "w:lastColumn": 0, "w:noHBand": 1, "w:noVBand": 1}),
        ]))
        tbl.append(el("w:tblGrid", children=[el("w:gridCol", {"w:w": TEXT_W})]))
        tr = el("w:tr")
        tc = el("w:tc", children=[el("w:tcPr", children=[
            el("w:tcW", {"w:w": TEXT_W, "w:type": "dxa"}),
            el("w:shd", {"w:val": "clear", "w:color": "auto", "w:fill": "F5F5F5"})])])
        for i, ln in enumerate(lines):
            text = ln.rstrip().replace("\t", "    ")
            if len(text.encode("gbk", "replace")) > 86:
                warn(f"代码 {cid} 第{i + 1}行超过 86 个字符，会自动折行：{text.strip()[:30]}")
            p = para(ppr(line=240, keep_next=i < len(lines) - 1))
            p.append(run(text, sz=18, east="宋体", ascii_font="Consolas"))
            tc.append(p)
        tr.append(tc)
        tbl.append(tr)
        self.add(tbl)
        self.spacer()

    # ── 章 ──
    def render_blocks(self, blocks, chap_kind="chapter"):
        for b in blocks:
            kind = b[0]
            if kind == "h1":
                continue
            if kind == "h2":
                self.h2(b[1])
            elif kind == "h3":
                self.h3(b[1])
            elif kind == "p":
                if chap_kind == "ack":
                    self.body_p(b[1], sz=21, first=420)
                else:
                    self.body_p(b[1])
            elif kind == "fig":
                self.figure(b[1])
            elif kind == "table":
                self.table(b[1], b[2], b[3], opts=b[4] if len(b) > 4 else {})
            elif kind == "eq":
                self.equation(b[1], b[2])
            elif kind == "algo":
                self.algo(b[1], b[2], b[3])
            elif kind == "code":
                self.code(b[1], b[2], b[3])

    # ── 摘要、目录、参考文献 ──
    def abstract_zh(self, front):
        self.add(para(ppr(jc="center", line=240, after=300),
                      [run("摘  要", east="黑体", ascii_font="Times New Roman", sz=36, bold=False)]))
        ps = [self.body_p(t) for t in front["ABSTRACT_ZH"]]
        if ps:
            self.stat_bm(ps[0], ps[-1], "_StatAbsZh")
        kws = [k.strip() for k in re.split(r"[；;]", " ".join(front["KEYWORDS_ZH"])) if k.strip()]
        self.add(para(ppr(before=300, line=300),
                      [run("关键词：", east="黑体", ascii_font="Times New Roman", sz=24)] +
                      [run("； ".join(kws), east="宋体", ascii_font="Times New Roman", sz=24)]))
        self.end_section(header_text="摘要")

    def abstract_en(self, front):
        self.add(para(ppr(jc="center", line=240, after=300),
                      [run("ABSTRACT", east="Times New Roman", ascii_font="Times New Roman", sz=36, bold=True)]))
        ps = [self.add(para(ppr(line=300, first=480, jc="both"), self.inline(t, east="Times New Roman")))
              for t in front["ABSTRACT_EN"]]
        if ps:
            self.stat_bm(ps[0], ps[-1], "_StatAbsEn")
        kws = [k.strip() for k in re.split(r";", " ".join(front["KEYWORDS_EN"])) if k.strip()]
        self.add(para(ppr(before=300, line=300, jc="both"),
                      [run("Key words: ", east="Times New Roman", ascii_font="Times New Roman", sz=24, bold=True),
                       run("; ".join(kws), east="Times New Roman", ascii_font="Times New Roman", sz=24)]))
        self.end_section(header_text="ABSTRACT")

    def toc_placeholder(self):
        """目录先占位，正文排完后再回填条目（需要全部标题）。"""
        self.add(para(ppr(jc="center", line=240, after=300),
                      [run("目    录", east="黑体", ascii_font="Times New Roman", sz=36, bold=False)]))
        self.toc_anchor = self.add(para(ppr(line=240)))
        self.end_section(header_text="目录")

    def fill_toc(self):
        anchor = self.toc_anchor
        entries = [h for h in self.headings if h[0] <= 2]
        prev = anchor
        nodes = []
        for i, (level, text, bm) in enumerate(entries):
            page = str(self.pages.get(bm, 1))
            pp = ppr(style="TOC1" if level == 1 else "TOC2", line=240, before=60 if level == 1 else 0,
                     left=0 if level == 1 else 420,
                     tabs=[("right", TEXT_W - 10, "dot")])
            p = para(pp)
            if i == 0:
                p.append(fld_run("begin"))
                p.append(instr_run('TOC \\o "1-2" \\h \\z \\u'))
                p.append(fld_run("separate"))
            hl = el("w:hyperlink", {"w:anchor": bm, "w:history": 1})
            east = "黑体" if level == 1 else "宋体"
            hl.append(run(text, east=east, ascii_font="Times New Roman", sz=24))
            hl.append(tab_run())
            hl.append(fld_run("begin", sz=24))
            hl.append(instr_run(f" PAGEREF {bm} \\h ", sz=24))
            hl.append(fld_run("separate", sz=24))
            hl.append(run(page, ascii_font="Times New Roman", sz=24))
            hl.append(fld_run("end", sz=24))
            p.append(hl)
            if i == len(entries) - 1:
                p.append(fld_run("end"))
            nodes.append(p)
        for p in nodes:
            anchor.addprevious(p)
        assert anchor.find(qn("w:pPr") + "/" + qn("w:sectPr")) is None
        anchor.getparent().remove(anchor)

    def references(self):
        for i, k in enumerate(self.cite_order, 1):
            entry = self.refs_db[k]
            num = f"[{i}]"
            pp = ppr(line=300, left=540, hanging=540, jc="left")
            runs = [run(num + "  ", sz=18, east="宋体", ascii_font="Times New Roman")]
            for k2, part in enumerate(re.split(r"(\[\d{4}-\d{2}-\d{2}\]|\(\d{4}-\d{2}-\d{2}\))", entry)):
                if part:
                    f = run_nbh if k2 % 2 else run
                    runs.append(f(part, sz=18, east="宋体", ascii_font="Times New Roman"))
            self.add(para(pp, runs))
        unused = [k for k in self.refs_db if k not in self.cite_order]
        if unused:
            warn(f"登记表里有文献没被引用：{unused}")

    # ── 收尾 ──
    def prune_rels(self):
        xml = etree.tostring(self.doc.element, encoding="unicode")
        used = set(re.findall(r'r:(?:id|embed|link|pict)="(rId\d+)"', xml))
        for rid, rel in list(self.doc.part.rels.items()):
            if rel.reltype in (RT.IMAGE, RT.HEADER, RT.FOOTER, RT.HYPERLINK) and rid not in used:
                del self.doc.part.rels[rid]

    def core_props(self):
        cp = self.doc.core_properties
        cp.title = TITLE
        cp.subject = ""
        cp.author = ""
        cp.last_modified_by = ""
        cp.keywords = ""
        cp.comments = ""
        cp.revision = 1
        now = datetime.datetime(2026, 12, 27, 23, 0, 0)
        cp.created = now
        cp.modified = now


def fld_run(kind, sz=None):
    r = el("w:r")
    if sz:
        r.append(rpr(sz=sz))
    r.append(el("w:fldChar", {"w:fldCharType": kind}))
    return r


def instr_run(text, sz=None):
    r = el("w:r")
    if sz:
        r.append(rpr(sz=sz))
    t = el("w:instrText", text=text)
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(t)
    return r


def tab_run():
    r = el("w:r")
    r.append(el("w:tab"))
    return r


def fmt_nums(nums):
    """[1,2,3,5] → '1-3,5'；[2,3] → '2,3'"""
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            out.append(f"{nums[i]}-{nums[j]}")
        else:
            out.extend(str(n) for n in nums[i:j + 1])
        i = j + 1
    return ",".join(out)


# Times New Roman 字宽（千分之一 em）；五号字 10.5pt 下 1 em = 210 twips
_TNR = dict(zip("abcdefghijklmnopqrstuvwxyz",
                [444, 500, 444, 500, 444, 333, 500, 500, 278, 278, 500, 278, 778, 500, 500, 500, 500, 333, 389, 278, 500,
                 500, 722, 500, 500, 444]))
_TNR.update(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                [722, 667, 667, 722, 611, 556, 722, 722, 333, 389, 722, 611, 889, 722, 722, 556, 722, 667, 556, 611, 722,
                 722, 944, 722, 722, 611]))
_TNR.update({d: 500 for d in "0123456789"})
_TNR.update({" ": 250, "!": 333, '"': 408, "#": 500, "$": 500, "%": 833, "&": 778, "'": 180, "(": 333, ")": 333,
             "*": 500, "+": 564, ",": 250, "-": 333, ".": 250, "/": 278, ":": 278, ";": 278, "<": 564, "=": 564,
             ">": 564, "?": 444, "@": 921, "[": 333, "\\": 278, "]": 333, "^": 469, "_": 500, "`": 333, "{": 480,
             "|": 200, "}": 480, "~": 541})
_FULL = re.compile(r"[\u2E80-\uFFFF\u2018\u2019\u201C\u201D\u2026\u2014]")


def disp_w(s, bold=False):
    """五号字下的显示宽度（twips）：汉字与全角符号 1 em，西文按 Times New Roman 字宽，另加中西文之间的自动间距。"""
    s = re.sub(r"\$([^$]+)\$", lambda m: "x" * max(1, len(re.sub(r"\\[a-zA-Z]+|[{}_^]", "", m.group(1)))), s)
    s = re.sub(r"\[@\w+\]", "[1]", s)
    units = 0
    for ch in s:
        if ch in "\u200b\u200d\ufeff\u2060\u00a6":
            continue
        if _FULL.match(ch):
            units += 1000
        else:
            units += _TNR.get(ch, 556) * (1.05 if bold else 1)
    w = units * 0.21
    # Word 在汉字与西文、数字交界处自动加约 1/4 字宽的间距
    w += 52 * len(re.findall(r"(?<=[\u2E80-\uFFFF])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[\u2E80-\uFFFF])", s))
    return int(w + 0.5)


NUM_CELL = re.compile(r"^[-+]?\d[\d,]*(\.\d+)?%?$|^[—\-–]$")


def merge_plan(cells):
    """通栏：数据行中上下相邻且相同的文字合并为一格（数值和空缺符号“—”不合并，规范要求逐一标注）。
    返回与 cells 同形的列表，元素为 None / "restart" / "continue"。"""
    n, m = len(cells), len(cells[0])
    vm = [[None] * m for _ in range(n)]
    for ci in range(m):
        ri = 1
        while ri < n:
            v, rj = cells[ri][ci], ri
            while rj + 1 < n and cells[rj + 1][ci] == v:
                rj += 1
            if rj > ri and v and not NUM_CELL.match(v):
                vm[ri][ci] = "restart"
                for k in range(ri + 1, rj + 1):
                    vm[k][ci] = "continue"
            ri = rj + 1
    return vm


CELL_MARGIN = 170          # 单元格左右边距合计（tblCellMar 左右各 85）
SLACK = 60                 # 估算误差的余量


# 条目：顿号、逗号、分号、斜杠或“¦”（单元格里标出的换行位置，本身不输出）分隔
KEEP_ITEM = re.compile(r"[^、，；,;/¦\s]+[、，；,;/¦]?\s*")


def _layout(text, width, indent, scale, bold=False, keep=False):
    """单元格文字在给定列宽下大约占几行，以及末行的宽度（twips）。汉字处处可断，按连续文字估算；
    keep 列（顿号、逗号分隔的条目整体不断开）按条目逐个排。"""
    # 纯汉字的宽度是准确的，只留很小的余量；含西文时按字宽表估算，多留一些
    avail = width - CELL_MARGIN - (SLACK if re.search(r"[A-Za-z0-9]", text) else 15)
    if keep or "¦" in text:
        n, cur, cap = 1, 0, avail - indent
        for tok in KEEP_ITEM.findall(text):
            tw = disp_w(tok, bold) * scale
            if cur and cur + tw > cap:
                n, cur, cap = n + 1, 0, avail
            cur += tw
        return n, cur
    w = disp_w(text, bold) * scale
    first = avail - indent
    if w <= first:
        return 1, w
    rest = w - first
    n = 1 + int(-(-rest // max(1, avail)))
    return n, rest - (n - 2) * avail


def nice_break(text, width, indent, scale, prefer=False):
    """左对齐单元格估计折成两行、第二行很短（不到 3.6 个字，如“……补充同”/“义词表”“……双倍返”/“还吗？”）时，
    改在句中的逗号、分号、冒号、问号后换行（其次是“第×条”和左括号之前，再次是顿号之后），两行长短尽量接近；
    第一行不短于一行的四成（末行只剩一两个字时放宽到三成）。找不到合适的断点就不动。估计的末行不到半个字时可能其实排得下一行，也不动。
    prefer：表格选项 brk 指定的列（如附录的问题列），凡折成两行的都优先在标点处换行，使整列做法一致。"""
    if "$" in text or "{" in text or "[@" in text or "¦" in text:
        return [text]
    n, last = _layout(text, width, indent, scale)
    if n != 2 or (not prefer and last >= 3.6 * 210 * scale) or last < 0.5 * 210 * scale:
        return [text]
    avail = width - CELL_MARGIN - (SLACK if re.search(r"[A-Za-z0-9]", text) else 15)
    best = None
    for m in re.finditer(r"[，；：、？！]|(?<=[\u4e00-\u9fff])(?=第\d|（)", text):
        a, b = text[:m.end()], text[m.end():]
        if not a or not b:
            continue
        wa, wb = disp_w(a) * scale, disp_w(b) * scale
        lo = 0.3 if prefer or last < 2.6 * 210 * scale else 0.4
        if wa > avail - indent or wb > avail or wa < lo * (avail - indent):
            continue
        rank = 2 if m.group(0) == "、" else (1 if m.group(0) == "" else 0)
        key = (rank, abs((wa + indent) - wb))
        if best is None or key < best[0]:
            best = (key, a, b)
    return [best[1], best[2]] if best else [text]


def _lines(text, width, indent, scale, bold=False, keep=False):
    return _layout(text, width, indent, scale, bold, keep)[0]


def _cost(cells, widths, indents, scale, keeps=()):
    """越小越好：表格高度（各行最多的行数之和，含表头）；末行只剩一两个字的单元格数；全部单元格的行数之和。"""
    height = short = lines = 0
    for ri, r in enumerate(cells):
        ls = []
        for ci, (x, w, ind) in enumerate(zip(r, widths, indents)):
            if not x:
                ls.append(1)
                continue
            n, last = _layout(x, w, ind if ri else 0, scale, bold=ri == 0, keep=ri > 0 and ci in keeps)
            ls.append(n)
            if n > 1 and last < 2.6 * 210 * scale:
                short += 1
        height += max(ls)
        lines += sum(ls)
    return height, short, lines


def _balance(cells, widths, cols, minimum, indents, scale, steps=(840, 420, 210, 105, 52), keeps=()):
    """在 cols 这几列之间挪动宽度，直到表格不能再变矮、折行不能再变少。
    步长从 4 个汉字试到 1/4 个汉字：只挪半个字常常还差一点，要一次挪够才看得出改善。"""
    widths = list(widths)
    best = _cost(cells, widths, indents, scale, keeps)
    improved = True
    while improved:
        improved = False
        for step in steps:
            for a in cols:
                for b in cols:
                    if a == b or widths[b] - step < minimum[b]:
                        continue
                    trial = list(widths)
                    trial[a] += step
                    trial[b] -= step
                    cost = _cost(cells, trial, indents, scale, keeps)
                    if cost < best:
                        best, widths, improved = cost, trial, True
    return widths


def _cols_opt(opts, key):
    """表格选项里的列号（从 1 起，逗号分隔）→ 下标集合；没有这个选项时返回 None。"""
    if key not in opts:
        return None
    return {int(x) - 1 for x in re.split(r"[,，]", opts[key]) if x.strip()}


def col_widths(cells, sz=21, opts=None):
    """列宽（twips）、对齐方式、是否为说明文字列（首行空一格）。sz 为表内字号（半磅）。
    opts 可指定 indent（说明文字列，覆盖自动判断）、nowrap（不允许折行的列）
    和 keep（顿号、逗号分隔的条目整体不断开的列，如“劳动12、消费10、合同借贷14”）。"""
    opts = opts or {}
    force_indent = _cols_opt(opts, "indent")
    nowrap = _cols_opt(opts, "nowrap") or set()
    keeps = _cols_opt(opts, "keep") or set()
    scale = sz / 21
    ncol = len(cells[0])
    pad = CELL_MARGIN + SLACK
    indent = sz * 10
    natural, minimum, aligns, explains = [], [], [], []
    for c in range(ncol):
        col = [r[c] for r in cells]
        body = [x for x in col[1:] if x]
        head_w = disp_w(col[0], bold=True) * scale
        nat = max([head_w] + [disp_w(x) * scale for x in body]) + pad
        long_text = max((disp_w(x) for x in body), default=0) > 14 * 210
        aligns.append("left" if long_text else "center")
        # 说明文字列：左对齐且以汉字为主（字段名、路径、版本号等以西文为主的列不算），整列首行空一格
        chars = "".join(re.sub(r"\s", "", x) for x in body)
        cjk = len(_FULL.findall(chars))
        explain = long_text and cjk >= 0.5 * max(1, len(chars))
        if force_indent is not None:
            explain = c in force_indent
        if explain:
            aligns[-1] = "left"
        explains.append(explain)
        # 最小宽度：表头不折行（不超过 8 个汉字时），西文长词（含括号，如 VARCHAR(500)）不拆，
        # 不含标点的短词组（如“非法律问题处理”，不超过 8 个汉字）不拆
        head = head_w + pad if head_w <= 8 * 210 * scale else 4 * 210 * scale + pad
        words = [disp_w(w) * scale for x in body for w in re.findall(r"[A-Za-z0-9_.:()\[\]\-]+", x)]
        words += [disp_w(x) * scale for x in body if disp_w(x) <= 8 * 210 and not re.search(r"[，、；：,;/ （(]", x)]
        if c in keeps:
            words += [disp_w(t) * scale for x in body for t in KEEP_ITEM.findall(x)]
        # 含“¦”的格子：每段都不拆；首行空一格只加在每格的第一段上
        brk = [disp_w(t) * scale + (indent if explain and i == 0 else 0)
               for x in body if "¦" in x for i, t in enumerate(KEEP_ITEM.findall(x))]
        longest_word = max(max(words, default=0) + (indent if explain else 0), max(brk, default=0)) + pad
        mn = max(head, min(longest_word, 3000), 2 * 210 * scale + pad)
        if explain:
            nat += indent
        if c in nowrap:
            mn = nat
        natural.append(int(nat))
        minimum.append(int(min(mn, nat)))
    indents = [indent if e else 0 for e in explains]
    if sum(natural) <= TEXT_W:
        # 版心放得下：按自然宽度，再整体放宽一点（不超过版心）留出余量
        k = min(1.06, TEXT_W / sum(natural))
        return [int(n * k) for n in natural], aligns, explains
    # 水位法：把宽列压到同一个上限 cap，使总宽等于版心宽
    lo, hi = 0, max(natural)
    for _ in range(60):
        cap = (lo + hi) / 2
        tot = sum(min(n, max(cap, m)) for n, m in zip(natural, minimum))
        if tot > TEXT_W:
            hi = cap
        else:
            lo = cap
    widths = [int(min(n, max(lo, m))) for n, m in zip(natural, minimum)]
    widths[widths.index(max(widths))] += TEXT_W - sum(widths)
    # 在所有列之间挪动宽度，使表格最矮、折行最少（不压到最小宽度以下）
    widths = _balance(cells, widths, list(range(ncol)), minimum, indents, scale, keeps=keeps)
    if sum(widths) > TEXT_W + 5:
        warn(f"表格过宽：{[r[0] for r in cells[:1]]}")
    return widths, aligns, explains


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(OUTDIR, "thesis.docx")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    b = Builder()

    chapters = []
    for i in range(0, 7):
        path = os.path.join(CH, f"ch{i}.md")
        chapters.append(parse_md(path))
    concl = parse_md(os.path.join(CH, "ch7.md")) if os.path.exists(os.path.join(CH, "ch7.md")) else \
        [("h1", "结论"), ("p", "（结论待写）")]
    ack = parse_md(os.path.join(CH, "ack.md")) if os.path.exists(os.path.join(CH, "ack.md")) else \
        [("h1", "致谢"), ("p", "（致谢待写）")]
    appendix = parse_md(os.path.join(CH, "appendix.md")) if os.path.exists(os.path.join(CH, "appendix.md")) else []
    front = parse_front(os.path.join(CH, "front.md"))

    # 章号：绪论为 0
    docs = []
    for blocks in chapters:
        h = blocks[0]
        assert h[0] == "h1", f"每章第一行必须是一级标题：{h}"
        num, title = split_heading(h[1])
        docs.append(("0" if title == "绪论" else num, blocks))
    docs.append(("结论", concl))
    # 附录可能有多个“# 附录N”
    app_parts, cur = [], None
    for blk in appendix:
        if blk[0] == "h1":
            cur = [blk]
            app_parts.append(cur)
        elif cur is not None:
            cur.append(blk)
    for part in app_parts:
        num, _ = split_heading(part[0][1])
        docs.append((num, part))
    # 先扫描摘要（摘要中不应有引用），再扫描正文
    b.prescan([(k, v) for k, v in docs])

    b.strip_template()
    b.abstract_zh(front)
    b.abstract_en(front)
    b.toc_placeholder()

    for idx, (key, blocks) in enumerate(docs[:7]):
        shown = b.h1(blocks[0][1])
        b.render_blocks(blocks[1:])
        b.end_section(header_text=shown, footer_rid=b.page_footer_rid if idx == 0 else None, restart=idx == 0)
    b.h1("结论")
    n0 = len(b.body)
    b.render_blocks(concl[1:])
    new_ps = [e for e in list(b.body)[n0:] if e.tag == qn("w:p")]
    if new_ps:
        b.stat_bm(new_ps[0], new_ps[-1], "_StatConcl")
    b.end_section(header_text="结论")
    b.h1("参考文献", center=True, size=28)
    b.references()
    b.end_section(header_text="参考文献")
    b.h1("致  谢", center=True, size=28)
    b.render_blocks(ack[1:], chap_kind="ack")
    if app_parts:
        b.end_section(header_text="致谢")
        for k, part in enumerate(app_parts):
            num, title = split_heading(part[0][1])
            b.h1(part[0][1], size=28, indent_chars=2)
            b.render_blocks(part[1:])
            b.end_section(header_text="附录", last=(k == len(app_parts) - 1))
    else:
        b.end_section(header_text="致谢", last=True)

    b.fill_toc()
    # 检查：所有图表都被引用、所有登记的图都放置
    for fid in b.fig_titles:
        if fid not in b.placed_figs:
            warn(f"登记的图没有放置：{fid}")
    for rid, lab in b.labels.items():
        if rid not in b.used_ids:
            warn(f"{lab}（{rid}）正文中没有引用")
    b.prune_rels()
    b.core_props()
    tmp = out_path + ".tmp"
    b.doc.save(tmp)
    clean_package(tmp, out_path)
    os.remove(tmp)

    meta = {
        "headings": b.headings,
        "labels": b.labels,
        "cite_order": b.cite_order,
        "warnings": WARN,
        "stat_ranges": b.stat_names,
    }
    json.dump(meta, open(os.path.join(OUTDIR, "build_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", out_path)
    print("warnings:", len(WARN))
    for w in WARN:
        print("  -", w)


def clean_package(src, dst):
    """去掉模板带来的敏感度标签（docMetadata/LabelInfo.xml）和过时的统计信息。"""
    zin = zipfile.ZipFile(src)
    zout = zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename.startswith("docMetadata/"):
            continue
        if item.filename == "_rels/.rels":
            s = data.decode("utf-8")
            s = re.sub(r'<Relationship [^>]*Target="docMetadata/[^"]*"[^>]*/>', "", s)
            data = s.encode("utf-8")
        elif item.filename == "[Content_Types].xml":
            s = data.decode("utf-8")
            s = re.sub(r'<Override PartName="/docMetadata/[^"]*"[^>]*/>', "", s)
            data = s.encode("utf-8")
        elif item.filename == "docProps/app.xml":
            s = data.decode("utf-8")
            for tag in ("Pages", "Words", "Characters", "Lines", "Paragraphs", "CharactersWithSpaces", "TotalTime"):
                s = re.sub(rf"<{tag}>[^<]*</{tag}>", "", s)
            data = s.encode("utf-8")
        zout.writestr(item, data)
    zout.close()
    zin.close()


if __name__ == "__main__":
    main()
