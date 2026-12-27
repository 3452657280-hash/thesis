"""由评估数据生成附录（测试集题目、预期条文与本文方法的排名），不手抄数据。

输入：qa-engine/eval/testset.csv、nonlegal_test.csv、results/test_details_20261227_210110.csv、test_report_20261227_210110.json
输出：work/ch/appendix.md
"""
import csv
import json
import os
from collections import OrderedDict

QA = next(q for q in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code", "qa-engine"),
                     r"D:\projects\thesis\code\qa-engine") if os.path.isdir(q))   # 仓库内相对路径优先
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ch", "appendix.md")
CAT = {"labor": "劳动", "consumer": "消费", "contract": "合同借贷", "traffic": "交通事故", "family": "婚姻家庭"}
# 逗号前的一段超过一行的问题，用“¦”标出换行位置（不输出），避免把词拆开（如“加班/费”）
BREAKS = {"公司让我每天加班到晚上十点却不给加班费，合法吗？": "公司让我每天加班到晚上十点¦却不给加班费，合法吗？"}


def fmt_expected(s):
    groups = OrderedDict()
    for item in s.split(";"):
        law, num = item.strip().rsplit("-", 1)
        groups.setdefault(law, []).append(num)
    return "；".join(f"{law}第{'、'.join(nums)}条" for law, nums in groups.items())


def main():
    tests = list(csv.DictReader(open(os.path.join(QA, "eval", "testset.csv"), encoding="utf-8-sig")))
    details = {}
    with open(os.path.join(QA, "eval", "results", "test_details_20261227_210110.csv"), encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["method"] == "nb_tfidf":
                details[row["id"]] = row
    report = json.load(open(os.path.join(QA, "eval", "results", "test_report_20261227_210110.json"), encoding="utf-8"))
    nonlegal = report["nonlegal"]["details"]
    assert len(tests) == 40 and len(details) == 40 and len(nonlegal) == 10
    assert all(d["status"] == "rejected" for d in nonlegal)

    lines = ["# 附录1  测试集题目与预期条文", ""]
    lines.append(
        "测试集共40道法律问题（五类各8题）和10道非法律问题，题目来自开题阶段编写的60道测试题，"
        "抽取规则与标注方法见6.1.2节，编号沿用原题号。{tA1_legal}列出40道法律问题的预期条文，"
        "以及本文方法检索结果中第一条预期条文的排名，前5条中没有预期条文时记为“—”；"
        "{tA1_nonlegal}列出10道非法律问题，系统对它们都判为非法律问题并拒答。")
    lines.append("")
    # 问题是说明文字，预期条文是条号列表，不缩进；问题折成两行时都在标点处换行（brk）
    lines.append("[[TABLE:tA1_legal|法律问题测试题与检索结果|sz=18;indent=3;brk=3]]")
    lines.append("编号 | 类别 | 问题 | 预期条文 | 排名")
    hits = 0
    for t in tests:
        d = details[t["id"]]
        assert d["question"] == t["question"], t["id"]
        rank = int(d["rank"]) if d["rank"].strip() else 0
        hits += rank > 0
        q = t["question"].replace("|", "｜").rstrip("。")  # 表内文字句末不加标点（问号保留）
        q = BREAKS.get(q, q)
        lines.append(f"{t['id']} | {CAT[t['category']]} | {q} | {fmt_expected(t['expected'])} | {rank if rank > 0 else '—'}")
    lines.append("[[/TABLE]]")
    lines.append("")
    lines.append("[[TABLE:tA1_nonlegal|非法律问题测试题|sz=18]]")
    lines.append("编号 | 问题 | 处理结果")
    for d in nonlegal:
        lines.append(f"{d['id']} | {d['question'].replace('|', '｜').rstrip('。')} | 拒答")
    lines.append("[[/TABLE]]")
    lines.append("")
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    print("written", OUT, "top5 hits", hits, "/ 40")


if __name__ == "__main__":
    main()
