"""检查 PDF 中行首出现的上标引用和中文标点（避头标点），以及中文引号的字体（英文摘要里的撇号用 Times New Roman 是对的）。
用法：python linestart.py out/thesis.pdf"""
import re, sys
import pymupdf
doc = pymupdf.open(sys.argv[1] if len(sys.argv) > 1 else "out/thesis.pdf")
bad = 0
fonts = {}
for i, pg in enumerate(doc, 1):
    for b in pg.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            t = "".join(s["text"] for s in spans).strip()
            # 只看真正的行首：PyMuPDF 有时把行内公式后面的文字拆成单独一“行”，其左端在行中间
            at_start = spans[0]["bbox"][0] <= 130
            if at_start and re.match(r"^\[\d+(?:[,，\-–]\d+)*\]", t) and spans[0]["size"] < 9:
                print(f"p{i} 行首引用：{t[:40]}"); bad += 1
            if at_start and re.match(r"^[，。、；：？！）》”’]", t) and spans[0]["size"] > 10:
                print(f"p{i} 行首标点：{t[:40]}"); bad += 1
            for s in spans:
                for ch in "“”‘’":
                    if ch in s["text"]:
                        fonts[s["font"]] = fonts.get(s["font"], 0) + s["text"].count(ch)
print(f"共 {bad} 处；中文引号所用字体：{fonts}")
