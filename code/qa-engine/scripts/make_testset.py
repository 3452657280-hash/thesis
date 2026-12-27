"""从开题阶段（2026-11-03）编写的 60 题测试集中，按固定规则抽取本文评估用的 40 题。

规则（在算法实现之前确定，不看算法结果）：
  1. 去掉 10 道非法律问题（另作拒答测试）；
  2. 去掉预期依据标为"知识库未覆盖"的题（六部法律中没有对应条文，无法计算命中率）；
  3. 每类按原题号顺序取前 8 道，五类共 40 道。
原测试集的类别名换成本文的五类：劳动用工→劳动，消费维权→消费，合同纠纷→合同借贷，交通事故、婚姻家庭不变。
预期条文沿用原标注（标注依据见 测试/testset_标注依据.md），格式换成"简称-条号"。
输出：eval/testset.csv（40 题）、eval/nonlegal_test.csv（10 道非法律问题）
"""
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from qa.cn_num import cn2int  # noqa: E402

SRC = os.path.join(ROOT, "..", "..", "测试", "testset.csv")
MAP = {"劳动用工": "labor", "消费维权": "consumer", "合同纠纷": "contract", "交通事故": "traffic", "婚姻家庭": "family"}
CITE = re.compile(r"《中华人民共和国(.+?)》第([一二三四五六七八九十百千零〇]+)条")


def main():
    rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
    picked, nonlegal, per = [], [], {}
    for r in rows:
        if r["category"] == "非法律问题":
            nonlegal.append({"id": r["id"], "question": r["question"]})
            continue
        if r["expected_law"] == "知识库未覆盖":
            continue
        code = MAP[r["category"]]
        if per.get(code, 0) >= 8:
            continue
        per[code] = per.get(code, 0) + 1
        arts = [f"{law}-{cn2int(n)}" for law, n in CITE.findall(r["expected_articles"])]
        picked.append({"id": r["id"], "category": code, "question": r["question"], "expected": ";".join(arts)})
    os.makedirs(os.path.join(ROOT, "eval"), exist_ok=True)
    with open(os.path.join(ROOT, "eval", "testset.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["id", "category", "question", "expected"])
        w.writeheader()
        w.writerows(picked)
    with open(os.path.join(ROOT, "eval", "nonlegal_test.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["id", "question"])
        w.writeheader()
        w.writerows(nonlegal)
    print(f"法律题 {len(picked)} 道 {per}，非法律题 {len(nonlegal)} 道")
    print("入选题号：", ",".join(r["id"] for r in picked))


if __name__ == "__main__":
    main()
