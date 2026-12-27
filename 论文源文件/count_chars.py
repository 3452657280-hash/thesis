"""统计各章中文字符数（不含表格、算法、代码、公式块和行内公式）。"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
files = sys.argv[1:] or sorted(glob.glob(os.path.join(HERE, "ch", "*.md")))
total = 0
for f in files:
    s = open(f, encoding="utf-8").read()
    s = re.sub(r"\[\[(TABLE|ALGO|CODE|EQ)[^\]]*\]\].*?\[\[/\1\]\]", "", s, flags=re.S)
    s = re.sub(r"\$[^$]*\$", "", s)
    n = len(re.findall(r"[一-鿿]", s))
    total += n
    print(f"{os.path.basename(f):12s} {n}")
print("total", total)
