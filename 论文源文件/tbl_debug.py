"""列宽调试：记录每张表算出的列宽、对齐、说明列，以及按估算每个单元格的行数。"""
import importlib.util, io, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("b", os.path.join(HERE, "build_docx.py"))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
log = []
orig = b.col_widths
orig_table = b.Builder.table if hasattr(b, "Builder") else None

def wrapped(cells, sz=21, opts=None):
    w, a, e = orig(cells, sz, opts)
    scale = sz / 21
    ind = [sz * 10 if x else 0 for x in e]
    lines = [[b._lines(x, ww, ii if ri else 0, scale, bold=ri == 0) if x else 1 for x, ww, ii in zip(r, w, ind)]
             for ri, r in enumerate(cells)]
    log.append({"head": cells[0], "widths_cm": [round(x / 567, 2) for x in w], "total_cm": round(sum(w) / 567, 2),
                "aligns": a, "explains": e, "multi": [(ri, ci, cells[ri][ci], n) for ri, r in enumerate(lines)
                                                      for ci, n in enumerate(r) if n > 1]})
    return w, a, e

b.col_widths = wrapped
sys.argv = [sys.argv[0]]
b.main()
io.open(os.path.join(HERE, "out", "tbl_debug.json"), "w", encoding="utf-8").write(json.dumps(log, ensure_ascii=False, indent=1))
print(len(log), "tables")
