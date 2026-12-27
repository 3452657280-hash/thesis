#!/bin/bash
# 完整构建：续表分割点迭代到稳定 → 两遍 Word（目录页码）→ 复查表格不再跨页。任何一步失败立即停止。
set -e
cd "$(dirname "$0")"
PY="${PY:-/tmp/thesis/venv/Scripts/python.exe}"   # 可用环境变量 PY 指定装好依赖的 Python
WP="$(cygpath -w "$PWD/word_pages.ps1")"
TP="$(cygpath -w "$PWD/table_pages.ps1")"
build() { PYTHONIOENCODING=utf-8 $PY build_docx.py out/thesis.docx | grep -E "warnings|  -" ; }
tables() { rm -f out/table_pages.json; timeout 300 powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$TP" > /dev/null; test -s out/table_pages.json; PYTHONIOENCODING=utf-8 $PY make_splits.py; }
pages() { rm -f out/thesis.pdf; timeout 300 powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$WP" | tail -1; test -s out/thesis.pdf; }
[ "$1" = "fresh" ] && rm -f out/table_splits.json
for i in 1 2 3 4; do
  build
  if tables | tee /dev/stderr | grep -q "(unchanged)"; then break; fi
done
pages; cp out/toc_pages.json out/toc_pages_pass1.json
build; pages
diff <(tr -d '\r' < out/toc_pages_pass1.json) <(tr -d '\r' < out/toc_pages.json) > /dev/null && echo "TOC stable" || echo "TOC CHANGED - run again"
tables | tail -1
