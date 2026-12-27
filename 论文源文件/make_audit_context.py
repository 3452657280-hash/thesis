"""为版面检查生成背景文件 out/audit_context.md：页码对应、各级标题页码、图表所在物理页与标题。"""
import io, json, os, re
import pymupdf
HERE = os.path.dirname(os.path.abspath(__file__))
O = os.path.join(HERE, "out")
meta = json.load(io.open(os.path.join(O, "build_meta.json"), encoding="utf-8"))
toc = json.load(io.open(os.path.join(O, "toc_pages.json"), encoding="utf-8-sig"))
doc = pymupdf.open(os.path.join(O, "thesis.pdf"))
# 印刷页码 1 所在的物理页：第一个页脚数字为 1 的页
offset = None
for i, pg in enumerate(doc, 1):
    lines = [l.strip() for l in pg.get_text().split("\n") if l.strip()]
    if "1" in lines[:3] or (lines and lines[-1] == "1"):   # 页脚数字在文字流里可能排在页眉之后
        offset = i - 1
        break
cap = re.compile(r"^((?:附)?表\d+-\d+|图\d+-\d+|算法\d+-\d+|代码\d+-\d+|续表)(\s+.*)?$")
items = []
for i, pg in enumerate(doc, 1):
    for l in pg.get_text().split("\n"):
        l = l.strip()
        m = cap.match(l)
        if m and (m.group(1) == "续表" or (m.group(2) and len(l) < 60 and not re.search(r"[，。；]|所示", l))):
            items.append((i, l))
out = ["## 页码对应",
       f"物理页（PDF 第几页、图片文件名 pNNN.png）= 印刷页码 + {offset}（从绪论开始）。共 {doc.page_count} 页。"
       f"物理第1页封面，第2页声明与授权书，第3页中文摘要，第4页英文摘要，第5页起为目录，第{offset + 1}页起为绪论（页脚印刷页码1）。",
       "", "## 各级标题所在的印刷页码（目录应与此一致）"]
for h in meta["headings"]:
    lvl, title, bm = h[0], h[1], h[2]
    if lvl <= 2:
        out.append(("  " if lvl == 2 else "") + f"{title} …… {toc.get(bm)}")
out += ["", "## 表格（物理页）"]
seen = set()
for p, l in items:
    if l.startswith(("表", "附表", "续表")):
        out.append(f"- {l}：物理第{p}页")
out += ["", "## 图、算法、代码（物理页、编号与标题）"]
for p, l in items:
    if l.startswith(("图", "算法", "代码")):
        out.append(f"- {l}：物理第{p}页")
io.open(os.path.join(O, "audit_context.md"), "w", encoding="utf-8").write("\n".join(out) + "\n")
print("offset", offset, "items", len(items))
