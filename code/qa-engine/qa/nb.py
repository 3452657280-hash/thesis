"""多项式朴素贝叶斯文本分类器（自行实现，不依赖 scikit-learn）。

训练：
    先验      P(c) = N_c / N                       （prior="uniform" 时取 1/K）
    条件概率  P(w|c) = (count(w,c) + α) / (Σ_w' count(w',c) + α·|V|)   拉普拉斯平滑，α 默认 1
预测：
    score(c) = log P(c) + Σ_w tf(w) · log P(w|c)    只累加词表内的词
    后验      P(c|d) = exp(score(c)) / Σ_c' exp(score(c'))   （先减去最大值再取指数，防止下溢）
"""
import math
from collections import Counter, defaultdict


class MultinomialNB:
    def __init__(self, alpha: float = 1.0, prior: str = "empirical"):
        if alpha <= 0:
            raise ValueError("alpha 必须大于 0")
        if prior not in ("empirical", "uniform"):
            raise ValueError("prior 只能是 empirical 或 uniform")
        self.alpha = alpha
        self.prior = prior
        self.classes = []
        self.vocab = set()
        self.class_doc_count = {}
        self.class_word_count = {}
        self.class_total = {}
        self.log_prior = {}
        self.log_cond = {}
        self.log_unseen = {}

    def fit(self, docs, labels):
        """docs: 词序列的列表；labels: 与 docs 等长的类别列表。"""
        if len(docs) != len(labels) or not docs:
            raise ValueError("训练样本为空或 docs 与 labels 长度不一致")
        self.classes = sorted(set(labels))
        self.class_doc_count = Counter(labels)
        counts = defaultdict(Counter)
        for words, c in zip(docs, labels):
            counts[c].update(words)
            self.vocab.update(words)
        V = len(self.vocab)
        n = len(docs)
        k = len(self.classes)
        for c in self.classes:
            total = sum(counts[c].values())
            self.class_word_count[c] = counts[c]
            self.class_total[c] = total
            self.log_prior[c] = math.log(1.0 / k) if self.prior == "uniform" else math.log(self.class_doc_count[c] / n)
            denom = total + self.alpha * V
            self.log_cond[c] = {w: math.log((cnt + self.alpha) / denom) for w, cnt in counts[c].items()}
            # 词表内但在类 c 中没出现过的词，平滑后的概率都相同
            self.log_unseen[c] = math.log(self.alpha / denom)
        return self

    def joint_log_likelihood(self, words):
        tf = Counter(w for w in words if w in self.vocab)
        scores = {}
        for c in self.classes:
            s = self.log_prior[c]
            cond, unseen = self.log_cond[c], self.log_unseen[c]
            for w, f in tf.items():
                s += f * cond.get(w, unseen)
            scores[c] = s
        return scores, sum(tf.values())

    def predict_proba(self, words):
        """返回 ({类别: 后验概率}, 命中词表的词数)。"""
        scores, known = self.joint_log_likelihood(words)
        m = max(scores.values())
        exp = {c: math.exp(s - m) for c, s in scores.items()}
        z = sum(exp.values())
        return {c: v / z for c, v in exp.items()}, known

    def predict(self, words):
        proba, _ = self.predict_proba(words)
        return max(proba, key=proba.get)

    def top_words(self, c, n=15):
        """类 c 中相对其他类最有区分度的词：log P(w|c) - 其他类平均 log P(w|c')。用于后台展示。"""
        others = [x for x in self.classes if x != c]
        res = []
        for w, cnt in self.class_word_count[c].items():
            if cnt < 2:
                continue
            mine = self.log_cond[c][w]
            avg = sum(self.log_cond[o].get(w, self.log_unseen[o]) for o in others) / len(others)
            res.append((w, mine - avg))
        res.sort(key=lambda x: -x[1])
        return res[:n]

    def to_dict(self):
        return {
            "alpha": self.alpha, "prior": self.prior, "classes": self.classes, "vocab_size": len(self.vocab),
            "class_doc_count": dict(self.class_doc_count), "class_total": self.class_total,
            "log_prior": self.log_prior,
        }
