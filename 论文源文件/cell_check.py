"""检查 Word 实际排版的表格折行（cell_lines.ps1 的输出），列出不该出现的折行，并和列宽估算对比。"""
import io, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
cells = json.load(io.open(os.path.join(HERE, "out", "cell_lines.json"), encoding="utf-8-sig"))
dbg = json.load(io.open(os.path.join(HERE, "out", "tbl_debug.json"), encoding="utf-8"))
def clean(s):
    return re.sub(r"[​‍\r\x07¦]", "", s)
by_t = {}
for c in cells:
    c["lines"] = [clean(x) for x in (c["lines"] if isinstance(c["lines"], list) else [c["lines"]])]
    by_t.setdefault(c["t"], []).append(c)
issues, diffs, wrapped = [], [], 0
for ti, cs in sorted(by_t.items()):
    head = ["".join(c["lines"]).strip() for c in cs if c["r"] == 1]
    match = [i for i, t in enumerate(dbg) if [clean(x) for x in t["head"]] == head]
    name = f"T{ti}" + (f"/dbg{match[0]}" if match else "")
    pred = {}
    if match:
        for ri, ci, txt, n in dbg[match[0]]["multi"]:
            pred[(clean(txt), ci)] = n
    for c in cs:
        ls = c["lines"]
        full = "".join(ls)
        n = len(ls)
        e = pred.get((full, c["c"] - 1), 1) if match else None
        if match and e != n:
            diffs.append(f"{name} r{c['r']}c{c['c']} 估算{e} 实际{n}：{' ⏎ '.join(ls)[:70]}")
        if n == 1:
            continue
        wrapped += 1
        why = []
        if c["r"] == 1:
            why.append("表头折行")
        if len(full) <= 8 and not re.search(r"[，、；：,;/ （(]", full):
            why.append("短词组折行")
        for a, b in zip(ls, ls[1:]):
            if re.search(r"[A-Za-z0-9_.\-]$", a) and re.match(r"[A-Za-z0-9_.\-]", b):
                why.append(f"西文词断开（{a[-6:]}|{b[:6]}）")
            if len(b.strip()) <= 2 and b is ls[-1]:
                why.append(f"末行只有“{b.strip()}”")
        if why:
            issues.append(f"{name} r{c['r']}c{c['c']} {'；'.join(why)}：{' ⏎ '.join(ls)[:80]}")
print(f"折行的单元格 {wrapped} 个")
print("== 不该出现的折行 ==")
print("\n".join(issues) or "（无）")
print("\n== 估算与 Word 不一致 ==")
print("\n".join(diffs) or "（无）")
