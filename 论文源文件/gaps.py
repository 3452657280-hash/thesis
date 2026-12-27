"""每页正文区底部的空白高度（cm），列出超过阈值的页（PDF 页码）。"""
import sys, pymupdf
doc = pymupdf.open(sys.argv[1] if len(sys.argv) > 1 else "out/thesis.pdf")
lim = float(sys.argv[2]) if len(sys.argv) > 2 else 4
out = []
for i, pg in enumerate(doc, 1):
    H = pg.rect.height
    ys = [b[3] for b in pg.get_text("blocks") if b[4].strip() and b[3] < H - 70]
    ys += [r["rect"].y1 for r in pg.get_drawings() if r["rect"].y1 < H - 70]
    ys += [im["bbox"][3] for im in pg.get_image_info()]
    g = round((H - 70 - (max(ys) if ys else 0)) / 28.35, 1)
    if g > lim:
        out.append((i, g))
print(f"{doc.page_count} pages; 页底空白>{lim}cm:", out)
