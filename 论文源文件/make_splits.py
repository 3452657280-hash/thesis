"""由 out/table_pages.json（table_pages.ps1 的输出）更新 out/table_splits.json。
分割点用原表的行号（表头为第 1 行）记录，已经拆开的表（续表）如果又跨页，换算回原表行号后合并。
输出仍跨页的表格；没有输出说明所有表格都不再自行跨页。"""
import json, os, re
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
pages = json.load(open(os.path.join(OUT, "table_pages.json"), encoding="utf-8-sig"))
sp_path = os.path.join(OUT, "table_splits.json")
splits = json.load(open(sp_path, encoding="utf-8-sig")) if os.path.exists(sp_path) else {}
cur, start = None, 1          # 当前表的编号，以及本段第一行数据在原表中的行号
changed = False
for t in pages:
    cap = (t.get("caption") or "").strip()
    if re.match(r"^（[^（）]{1,12}）$", cap):      # 表题和表格之间有单位行（如“（ms）”）
        cap = (t.get("caption2") or "").strip()
    m = re.match(r"^((?:附表|表)\d+-\d+)\s", cap)
    if m:
        cur, start = m.group(1), 2
    elif cap.startswith("续表") and cur:
        # 本段从上一个分割点开始
        done = [c for c in sorted(splits.get(cur, [])) if c > start]
        start = done[0] if done else start
    else:
        continue
    if t["first_page"] != t["last_page"]:
        for r in t["split_rows"]:
            orig = start + (r - 2)
            print(f"{cur}: 第 {r} 行（原表第 {orig} 行）排到下一页（第 {t['first_page']}→{t['last_page']} 页）")
            if orig not in splits.get(cur, []):
                splits.setdefault(cur, []).append(orig)
                splits[cur].sort()
                changed = True
json.dump(splits, open(sp_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("splits:", splits, "(changed)" if changed else "(unchanged)")
