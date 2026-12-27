"""在开发集上比较检索参数（只用开发集，测试集不参与调参）。

用法：python eval/tune.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from eval.evaluate import evaluate, load_set  # noqa: E402
from qa.engine import QAEngine  # noqa: E402

VARIANTS = [
    ("默认：类内IDF+亚线性TF+章节标题", {}),
    ("全库IDF", {"idf_scope": "global"}),
    ("原始词频", {"sublinear_tf": False}),
    ("不拼章节标题", {"doc_title": False}),
    ("全库IDF+不拼章节标题", {"idf_scope": "global", "doc_title": False}),
]


def main():
    rows = load_set("dev")
    pre = QAEngine().pre  # 与默认参数一致的预处理器，各组合共用以节省时间
    print(f"{'参数组合':<24}{'Top1':>7}{'Top3':>7}{'Top5':>7}{'MRR':>7}   类内BM25 Top1/Top3")
    for name, cfg in VARIANTS:
        e = QAEngine(config=cfg, preprocessor=pre)
        s, _ = evaluate(e, rows, methods=["nb_tfidf", "nb_bm25"])
        a, b = s["nb_tfidf"], s["nb_bm25"]
        print(f"{name:<24}{a['top1']:>7.3f}{a['top3']:>7.3f}{a['top5']:>7.3f}{a['mrr']:>7.3f}   {b['top1']:.3f}/{b['top3']:.3f}")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def threshold_table():
    """阈值对引用精确率与引用正确率的影响（开发集）。"""
    rows = load_set("dev")
    pre = QAEngine().pre  # 与默认参数一致的预处理器，各组合共用以节省时间
    print(f"\n{'阈值':<8}{'引用正确率':>10}{'引用精确率':>10}{'平均引用条数':>12}")
    for th in [0.05, 0.08, 0.10, 0.12, 0.15, 0.20, 0.25]:
        e = QAEngine(config={"threshold": th}, preprocessor=pre)
        s, _ = evaluate(e, rows, methods=["nb_tfidf"])
        a = s["nb_tfidf"]
        print(f"{th:<8.2f}{a['cite_ok']:>12.3f}{a['cite_precision']:>12.3f}{a['avg_cited']:>14.2f}")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "threshold":
    threshold_table()


def pivot_table():
    """枢轴长度归一化斜率 s 的影响（三个开发集；s=None 为标准余弦归一化）。"""
    pre = QAEngine().pre
    sets = ["dev", "dev2", "dev3"]
    print(f"\n{'斜率s':<8}" + "".join(f"{n + ' Top1/Top3/MRR':>26}" for n in sets))
    for s in [None, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7]:
        e = QAEngine(config={"pivot_slope": s}, preprocessor=pre)
        cells = []
        for n in sets:
            a = evaluate(e, load_set(n), methods=["nb_tfidf"])[0]["nb_tfidf"]
            cells.append(f"{a['top1']:.3f}/{a['top3']:.3f}/{a['mrr']:.3f}")
        print(f"{str(s):<8}" + "".join(f"{c:>26}" for c in cells))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pivot":
    pivot_table()
