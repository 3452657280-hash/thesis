"""三种检索方法（均自行实现）：TF-IDF 余弦相似度、BM25、关键词匹配。

TF-IDF（本文方法）：
    tf(t,d)  = 1 + ln(count(t,d))                       亚线性词频，count=0 时为 0
    idf(t)   = ln((1 + N) / (1 + df(t))) + 1             平滑逆文档频率
    w(t,d)   = tf(t,d) · idf(t)，向量再做 L2 归一化
    sim(q,d) = Σ_t w(t,q)·w(t,d)                         归一化后点积即余弦相似度
BM25（对照）：
    idf(t)   = ln(1 + (N - df + 0.5) / (df + 0.5))
    score    = Σ_t idf(t) · f·(k1+1) / (f + k1·(1 - b + b·|d|/avgdl))，k1=1.5，b=0.75
关键词匹配（对照）：
    score    = 问题与条文共有的不同词的个数，同分时条文越短越靠前
"""
import math
from collections import Counter


class TfidfIndex:
    def __init__(self, docs, ids, sublinear=True, idf=None, pivot_slope=None):
        """docs: 每篇文档的词序列；ids: 文档编号（与 docs 一一对应）。
        sublinear: 词频取 1+ln(tf)（False 时用原始词频）；idf: 外部传入的 IDF 表（None 时在 docs 内统计）；
        pivot_slope: 枢轴长度归一化的斜率 s（None 为标准余弦归一化）。
            文档向量除以 (1-s)·pivot + s·||d||，pivot 取所有文档范数的平均值。s<1 时减轻余弦对短条文的偏好。"""
        self.ids = list(ids)
        self.N = len(docs)
        self.sublinear = sublinear
        self.pivot_slope = pivot_slope
        df = Counter()
        for words in docs:
            df.update(set(words))
        self.df = df
        self.idf = idf if idf is not None else self.compute_idf(docs)
        if pivot_slope is None:
            self.vectors = [self._vector(words) for words in docs]
        else:
            raw = [self._raw(words) for words in docs]
            norms = [math.sqrt(sum(v * v for v in r.values())) for r in raw]
            pivot = sum(norms) / len(norms) if norms else 1.0
            self.vectors = [{t: v / ((1 - pivot_slope) * pivot + pivot_slope * n) for t, v in r.items()} if n else {}
                            for r, n in zip(raw, norms)]
        # 倒排表：词 -> [(文档下标, 权重)]，查询时只遍历含查询词的文档
        self.postings = {}
        for i, vec in enumerate(self.vectors):
            for t, w in vec.items():
                self.postings.setdefault(t, []).append((i, w))

    @staticmethod
    def compute_idf(docs):
        n = len(docs)
        df = Counter()
        for words in docs:
            df.update(set(words))
        return {t: math.log((1 + n) / (1 + k)) + 1 for t, k in df.items()}

    def _raw(self, words, weights=None):
        tf = Counter(w for w in words if w in self.idf and (w in self.df or not self.df))
        vec = {t: ((1 + math.log(c)) if self.sublinear else c) * self.idf[t] for t, c in tf.items()}
        if weights:
            vec = {t: v * weights.get(t, 1.0) for t, v in vec.items()}
        return vec

    def _vector(self, words, weights=None):
        vec = self._raw(words, weights)
        norm = math.sqrt(sum(v * v for v in vec.values()))
        return {t: v / norm for t, v in vec.items()} if norm else {}

    def query_vector(self, words):
        return self._vector(words)

    def search(self, words, top_k=5, weights=None):
        """weights: 查询词的附加权重 {词: 倍数}，用于查询词加权；文档向量不受影响。"""
        q = self._vector(words, weights)
        scores = Counter()
        for t, wq in q.items():
            for i, wd in self.postings.get(t, ()):
                scores[i] += wq * wd
        ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:top_k]
        return [(self.ids[i], s) for i, s in ranked], q

    def explain(self, words, doc_id, weights=None):
        """返回某篇文档与查询的逐词贡献，用于界面展示"为什么检索到这一条"。"""
        i = self.ids.index(doc_id)
        q = self._vector(words, weights)
        d = self.vectors[i]
        contrib = [(t, q[t] * d[t]) for t in q if t in d]
        contrib.sort(key=lambda x: -x[1])
        return contrib


class BM25Index:
    def __init__(self, docs, ids, k1=1.5, b=0.75):
        self.ids = list(ids)
        self.k1, self.b = k1, b
        self.N = len(docs)
        self.tfs = [Counter(words) for words in docs]
        self.lens = [len(words) for words in docs]
        self.avgdl = sum(self.lens) / self.N if self.N else 0
        df = Counter()
        for words in docs:
            df.update(set(words))
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in df.items()}
        self.postings = {}
        for i, tf in enumerate(self.tfs):
            for t in tf:
                self.postings.setdefault(t, []).append(i)

    def search(self, words, top_k=5):
        scores = Counter()
        for t in set(words):
            if t not in self.idf:
                continue
            idf = self.idf[t]
            for i in self.postings[t]:
                f = self.tfs[i][t]
                denom = f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avgdl)
                scores[i] += idf * f * (self.k1 + 1) / denom
        ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:top_k]
        return [(self.ids[i], s) for i, s in ranked]


class KeywordIndex:
    def __init__(self, docs, ids):
        self.ids = list(ids)
        self.sets = [set(words) for words in docs]
        self.lens = [len(words) for words in docs]

    def search(self, words, top_k=5):
        q = set(words)
        scored = [(len(q & s), -self.lens[i], i) for i, s in enumerate(self.sets) if q & s]
        scored.sort(reverse=True)
        return [(self.ids[i], float(n)) for n, _, i in scored[:top_k]]
