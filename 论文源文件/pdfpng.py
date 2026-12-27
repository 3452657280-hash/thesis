"""把 PDF 的指定页渲染成 PNG：python pdfpng.py out/thesis.pdf 1,2,5-7 [dpi]"""
import sys, os, fitz
pdf, spec = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 80
doc = fitz.open(pdf)
pages = []
for part in spec.split(","):
    if part == "all":
        pages = list(range(1, doc.page_count + 1)); break
    if "-" in part:
        a, b = part.split("-"); pages += list(range(int(a), int(b) + 1))
    else:
        pages.append(int(part))
out = os.path.join(os.path.dirname(pdf), "png")
os.makedirs(out, exist_ok=True)
for p in pages:
    pix = doc[p - 1].get_pixmap(dpi=dpi)
    pix.save(os.path.join(out, f"p{p:03d}.png"))
print(doc.page_count, "pages; rendered", len(pages))
