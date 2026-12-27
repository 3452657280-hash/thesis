"""把官方 Word 原文整理成"一条一段"的条文库，并校验条号连续。

输入：data/raw/<法律名称>.docx（由 fetch_laws.py 从国家法律法规数据库下载）
      data/raw/_来源记录.json（公布日期、施行日期）
输出：data/corpus/articles.json        条文库（算法模块读取）
      data/corpus/<法律名称>.txt       每条一段、段间空行，便于人工核对
      ../sql/law_article_data.sql      业务系统 law_article 表的初始化数据
用法：python scripts/build_corpus.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from qa.categories import label_article  # noqa: E402
from qa.cn_num import cn2int  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "corpus")
SQL = os.path.join(ROOT, "..", "sql", "law_article_data.sql")

NUM = "一二三四五六七八九十百千零〇"
ART = re.compile(rf"^(第[{NUM}]+条)\s*(.*)$")
HEAD = re.compile(rf"^第[{NUM}]+(分编|编|章|节)\s*(.*)$")
FUJI = re.compile(r"^附\s*则$")


def norm(s: str) -> str:
    """全角空格、连续空白统一成一个半角空格。"""
    return re.sub(r"\s+", " ", s.replace("　", " ")).strip()


def read_lines(path):
    from docx import Document
    return [norm(p.text) for p in Document(path).paragraphs if norm(p.text)]


def skip_toc(lines):
    """官方 docx 开头有一份目录（只有编章节标题、没有条文），从第一条"第一条"之前最近的标题开始取正文。"""
    first = next(i for i, l in enumerate(lines) if ART.match(l))
    start = first
    while start > 0 and (HEAD.match(lines[start - 1]) or FUJI.match(lines[start - 1])):
        start -= 1
    return lines[start:]


def parse(lines):
    """逐行扫描：标题行更新当前的编/分编/章/节，条文行开启新条，其余行并入当前条（条内各款）。"""
    arts, ctx, cur = [], {"part": "", "subpart": "", "chapter": "", "section": ""}, None

    def flush():
        if cur:
            arts.append(cur)

    for line in lines:
        m = ART.match(line)
        if m:
            flush()
            cur = {"article_no": m.group(1), "num": cn2int(m.group(1)[1:-1]), **ctx,
                   "paras": [m.group(2).strip()] if m.group(2).strip() else []}
            continue
        h = HEAD.match(line)
        if h and len(line) <= 40:
            flush()
            cur = None
            kind = h.group(1)
            # "第三编 合　　同" -> "第三编 合同"：标题文字内的排版空格去掉
            line = line[:h.start(2)].strip() + " " + h.group(2).replace(" ", "")
            if kind == "编":
                ctx = {"part": line, "subpart": "", "chapter": "", "section": ""}
            elif kind == "分编":
                ctx.update(subpart=line, chapter="", section="")
            elif kind == "章":
                ctx.update(chapter=line, section="")
            else:
                ctx.update(section=line)
            continue
        if FUJI.match(line):
            flush()
            cur = None
            ctx = {"part": "附则", "subpart": "", "chapter": "", "section": ""}
            continue
        if cur is None:
            continue  # 标题、公布令等正文之前的内容
        cur["paras"].append(line)
    flush()
    return arts


def check(law, arts):
    """条号必须从 1 开始逐条连续，条数等于最后一条的条号。"""
    gaps = [(i + 1, a["num"]) for i, a in enumerate(arts) if a["num"] != i + 1]
    empty = [a["article_no"] for a in arts if not a["paras"]]
    return gaps, empty


def main():
    meta_path = os.path.join(RAW, "_来源记录.json")
    meta = {m["name"]: m for m in json.load(open(meta_path, encoding="utf-8"))} if os.path.exists(meta_path) else {}
    os.makedirs(OUT, exist_ok=True)
    corpus, ok = [], True
    for fn in sorted(os.listdir(RAW)):
        if not fn.endswith(".docx"):
            continue
        law = fn[:-5]
        arts = parse(skip_toc(read_lines(os.path.join(RAW, fn))))
        gaps, empty = check(law, arts)
        status = "条号连续" if not gaps and not empty else f"异常 gaps={gaps[:5]} empty={empty[:5]}"
        ok &= not gaps and not empty
        short = law.replace("中华人民共和国", "")
        print(f"{short}: {len(arts)} 条，最后一条 {arts[-1]['article_no']}，{status}")
        with open(os.path.join(OUT, law + ".txt"), "w", encoding="utf-8") as f:
            for a in arts:
                where = " ".join(x for x in (a["part"], a["subpart"], a["chapter"], a["section"]) if x)
                f.write(f"《{law}》{a['article_no']}（{where}）{' '.join(a['paras'])}\n\n")
        for a in arts:
            corpus.append({
                "id": f"{short}-{a['num']}",
                "law": law,
                "law_short": short,
                "article_no": a["article_no"],
                "num": a["num"],
                "part": a["part"],
                "subpart": a["subpart"],
                "chapter": a["chapter"],
                "section": a["section"],
                "text": "\n".join(a["paras"]),
                "category": label_article(law, a["part"], a["chapter"]),
                "effective_date": meta.get(law, {}).get("sxrq"),
            })
    with open(os.path.join(OUT, "articles.json"), "w", encoding="utf-8") as f:
        json.dump(corpus, f, ensure_ascii=False, indent=1)
    write_sql(corpus)
    stat = {}
    for a in corpus:
        stat[a["category"]] = stat.get(a["category"], 0) + 1
    print(f"合计 {len(corpus)} 条；类别分布 {stat}；最长条文 {max(len(a['text']) for a in corpus)} 字")
    print("校验通过" if ok else "校验未通过")
    return 0 if ok else 1


def esc(s):
    return s.replace("\\", "\\\\").replace("'", "''")


def write_sql(corpus):
    rows = []
    for a in corpus:
        chapter = "·".join(x for x in (a["part"], a["subpart"], a["chapter"], a["section"]) if x)
        d = f"'{a['effective_date']}'" if a["effective_date"] else "NULL"
        rows.append(f"('{esc(a['law'])}','{esc(chapter)}','{a['article_no']}',{a['num']},"
                    f"'{esc(a['text'])}','{a['category']}',{d})")
    head = ("INSERT INTO law_article(law_name,chapter,article_no,article_num,content,category,effective_date)"
            " VALUES\n")
    with open(SQL, "w", encoding="utf-8") as f:
        f.write("DELETE FROM law_article;\n")
        for i in range(0, len(rows), 200):
            f.write(head + ",\n".join(rows[i:i + 200]) + ";\n")


if __name__ == "__main__":
    sys.exit(main())
