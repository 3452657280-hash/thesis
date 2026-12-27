# 论文源文件

本目录是《基于TF-IDF与朴素贝叶斯的法律咨询系统的设计与实现》的排版源文件。交付的论文在 `../交付/王洁琼-毕业论文.docx`，同名 PDF 由 Word 导出。

> 平时直接在 Word 里修改交付文档即可，只有想整体重新生成时才用到这里的脚本。重新生成会用本目录的标记稿覆盖正文，Word 里对正文的手工修改不会保留；封面、声明书与授权书取自模板（默认就是交付文档本身），填写的内容会保留。

## 目录内容

| 文件 | 作用 |
| --- | --- |
| `ch/` | 各部分标记稿：`ch0.md` 绪论 … `ch6.md`，`ch7.md` 结论，`front.md` 中英文摘要，`ack.md` 致谢，`appendix.md` 附录（由 `gen_appendix.py` 生成）。标记格式见 `spec.md` 第2节 |
| `spec.md` | 写作依据：各项数据的来源与口径、术语表、图表登记表、参考文献条目 |
| `fig/`、`figs.py`、`shots/` | 全部插图；`figs.py` 生成示意图和统计图，界面图由 `shots/` 下的系统截图裁剪而成（`shots/` 不存在时到 `D:\tools\playwright-mcp\output` 找） |
| `build_docx.py` | 由标记稿生成 docx：封面与声明页、摘要、目录、正文、参考文献、致谢、附录，公式转为 Word 公式，表格为三线表 |
| `word_pages.ps1` | 用 Word 只读打开临时副本：读取各标题页码回填目录，统计摘要和结论的字数（`out/word_stats.json`），导出 PDF |
| `table_pages.ps1`、`make_splits.py` | 找出跨页的表格，按学校规范拆成“续表”（表题省略、表头重复、右上方写“续表”） |
| `full_build.sh` | 完整流程：续表分割点迭代到稳定 → 两遍 Word 回填目录页码 → 复查表格 |
| `gen_appendix.py` | 由 `code/qa-engine/eval` 中的测试集和评估明细生成附录表格 |
| `count_chars.py`、`wordcount.py`、`pdfpng.py` | 各章汉字数、近似的 Word 字数统计、PDF 转图片检查版面 |
| `tbl_debug.py`、`cell_lines.ps1`、`cell_check.py` | 表格折行检查：`tbl_debug.py` 重新生成文档并记录各表的列宽估算；`cell_lines.ps1` 用 Word 只读打开临时副本，读出每个单元格实际排成几行、每行是哪些字；`cell_check.py` 列出表头折行、短词组折行、西文词或数字被拆开、末行只剩一两个字等情况 |
| `gaps.py` | 列出页面底部留白超过阈值的页（`python gaps.py out/thesis.pdf 4`） |
| `linestart.py` | 列出排到行首的角标、标点，以及没有用宋体的中文引号 |
| `loose.py` | 列出两端对齐后字距被明显拉开的正文行（下一行行首往往是不能拆开的长西文词或行内公式），改几个字即可消除 |
| `make_audit_context.py` | 生成人工或自动版面检查用的背景文件 `out/audit_context.md`（页码对应、各标题页码、图表所在页） |

## 重新生成

需要 Windows 和 Microsoft Word（目录页码、字数统计、PDF 导出，以及公式转换用到的 Office 自带 `MML2OMML.XSL`），Python 3 及 `python-docx`、`lxml`、`latex2mathml`、`pymupdf`、`matplotlib`、`pillow`。在 Git Bash 中：

```bash
PY=/path/to/python ./full_build.sh fresh
```

输出为 `out/thesis.docx` 和 `out/thesis.pdf`。脚本只以只读方式打开临时副本，不会让 Word 保存文件。

改动表格后可以检查折行（约 4 分钟）：

```bash
$PY tbl_debug.py && powershell.exe -NoProfile -ExecutionPolicy Bypass -File cell_lines.ps1 && $PY cell_check.py
```

在 Word 里改动正文后，页码可能变化：在目录上右键“更新域”时选“只更新页码”（选“更新整个目录”会按 Word 默认的目录样式重排，字体可能变）。

## 当前版本的字数（Word 统计）

- 中文摘要 505 字（规范：300～500 字为宜，质量标准要求不少于 500 字）
- 英文摘要 1199 个字符（不计空格；规范要求 1200 字符左右）
- 结论 961 字（规范：一般在 1000 字以内）
