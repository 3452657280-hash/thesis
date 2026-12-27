"""找两端对齐后字距被明显拉开的正文行：同一行里相邻两个汉字的平均步进超过字号 0.8 磅以上。
用法：python loose.py [out/thesis.pdf] [阈值磅数，默认 0.8]
常见原因：下一行行首是不能拆开的长西文词、行内公式或带括号的数字，整体挤到下一行，本行的空位平均分到字间。"""
import re
import sys

import fitz

CJK = re.compile(r"[一-鿿]")


def lines_of(page):
    d = page.get_text("rawdict")
    out = []
    for b in d["blocks"]:
        for ln in b.get("lines", []):
            chars = []
            for sp in ln["spans"]:
                for ch in sp["chars"]:
                    chars.append((ch["c"], ch["bbox"], sp["size"]))
            if chars:
                out.append(chars)
    return out


def main():
    pdf = sys.argv[1] if len(sys.argv) > 1 else "out/thesis.pdf"
    thr = float(sys.argv[2]) if len(sys.argv) > 2 else 0.8
    doc = fitz.open(pdf)
    hits = 0
    for pno in range(len(doc)):
        lns = lines_of(doc[pno])
        for i, chars in enumerate(lns):
            sizes = [s for c, b, s in chars if CJK.match(c)]
            if len(sizes) < 8:
                continue
            size = max(set(sizes), key=sizes.count)
            if size < 11.5:            # 只看小四正文
                continue
            x0 = chars[0][1][0]
            x1 = chars[-1][1][2]
            if x1 - x0 < 380:           # 段落末行（左对齐，不拉开）不算
                continue
            steps = [chars[k + 1][1][0] - chars[k][1][0] for k in range(len(chars) - 1)
                     if CJK.match(chars[k][0]) and CJK.match(chars[k + 1][0]) and chars[k][2] == size]
            if len(steps) < 6:
                continue
            avg = sum(steps) / len(steps)
            if avg - size > thr:
                text = "".join(c for c, b, s in chars)
                nxt = "".join(c for c, b, s in lns[i + 1])[:20] if i + 1 < len(lns) else ""
                print(f"p{pno + 1:03d} +{avg - size:.2f}pt  {text[:40]}… ⏎ {nxt}")
                hits += 1
    print(f"共 {hits} 行")


if __name__ == "__main__":
    main()
