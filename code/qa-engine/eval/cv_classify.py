"""朴素贝叶斯分类器的 5 折分层交叉验证（只用训练问题，测试集不参与）。

每一折：用其余 4 折问题 + 条文样本训练，在留出的 1 折问题上计算分类准确率。
比较平滑系数 α、条文样本数（分层抽样）、问题样本权重、先验取法。
用法：python eval/cv_classify.py
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from qa.categories import CODES  # noqa: E402
from qa.engine import QAEngine, load_questions  # noqa: E402
from qa.nb import MultinomialNB  # noqa: E402

K = 5


def folds(questions, k=K, seed=42):
    """按类别分层切成 k 折。"""
    rng = random.Random(seed)
    by = {c: [q for q in questions if q[1] == c] for c in CODES}
    out = [[] for _ in range(k)]
    for c, qs in by.items():
        qs = qs[:]
        rng.shuffle(qs)
        for i, q in enumerate(qs):
            out[i % k].append(q)
    return out


def cv_accuracy(engine, questions, cfg):
    engine.config.update(cfg)
    fs = folds(questions)
    correct = total = 0
    for i in range(K):
        train = [q for j, f in enumerate(fs) if j != i for q in f]
        docs, labels = engine.training_set(train)
        nb = MultinomialNB(alpha=engine.config["alpha"], prior=engine.config["prior"]).fit(docs, labels)
        for q, c in fs[i]:
            correct += nb.predict(engine.pre.terms(q)) == c
            total += 1
    return correct / total


VARIANTS = [
    ("默认 α=1 过采样到最大类(538条) 问题×4 经验先验", {}),
    ("α=0.1", {"alpha": 0.1}),
    ("α=0.5", {"alpha": 0.5}),
    ("α=2", {"alpha": 2.0}),
    ("只用问题样本（不加条文）", {"article_samples": 0}),
    ("只用条文样本（不加问题）", {"question_weight": 0}),
    ("全部条文不抽样（类别不均衡）", {"article_samples": -1}),
    ("全部条文不抽样+均匀先验", {"article_samples": -1, "prior": "uniform"}),
    ("每类60条条文", {"article_samples": 60}),
    ("每类120条条文 问题×2（v2做法）", {"article_samples": 120, "question_weight": 2}),
    ("每类240条条文", {"article_samples": 240}),
    ("问题×2", {"question_weight": 2}),
    ("问题×8", {"question_weight": 8}),
]


def main():
    questions = load_questions()
    base = QAEngine()
    pre = base.pre
    defaults = dict(base.config)
    print(f"训练问题 {len(questions)} 条，{K} 折分层交叉验证")
    for name, cfg in VARIANTS:
        base.config = dict(defaults)
        if cfg.get("question_weight") == 0:
            # 只用条文样本时，问题全部作为验证集，相当于"用条文训练、用口语问题测试"
            base.config.update(cfg)
            docs, labels = base.training_set([])
            nb = MultinomialNB(alpha=base.config["alpha"], prior=base.config["prior"]).fit(docs, labels)
            acc = sum(nb.predict(pre.terms(q)) == c for q, c in questions) / len(questions)
        else:
            acc = cv_accuracy(base, questions, cfg)
        print(f"  {name:<30} 准确率 {acc:.3f}")


if __name__ == "__main__":
    main()
