"""问答引擎：把预处理、朴素贝叶斯分类、类内 TF-IDF 检索和四段式答复串成一次完整的问答。

一次提问的流程：
    1. 预处理：jieba 分词（加载法律术语词典）→ 去停用词 → 同义词扩展
    2. 分类：朴素贝叶斯计算五个类别的后验概率，取最大者；问题中没有任何词表内的词时判为非法律问题
    3. 检索：只在该类条文范围内计算 TF-IDF 余弦相似度，取前 top_k 条；最高相似度低于阈值时判为依据不足
    4. 组装：按问题分析、法律依据、处理建议、风险提示四段输出，法律依据写明法律名称与条号
"""
import csv
import json
import math
import os
import random
import time
from collections import Counter

from .answer import build_answer
from .categories import CATEGORIES, CATEGORY_BY_CODE, CODES
from .nb import MultinomialNB
from .retrieval import BM25Index, KeywordIndex, TfidfIndex
from .text import Preprocessor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CORPUS = os.path.join(ROOT, "data", "corpus", "articles.json")
TRAIN_Q = os.path.join(ROOT, "data", "train", "questions.csv")

DEFAULT_CONFIG = {
    "alpha": 1.0,               # 拉普拉斯平滑系数
    "prior": "empirical",       # 先验：按训练样本比例
    "article_samples": "max",   # 分层抽样：每类条文样本数；"max" 表示过采样到最大类的条文数（每条至少出现一次）
    "question_weight": 4,       # 口语问题样本的重复次数（问题样本少，适当加权）
    "top_k": 5,                 # 返回的候选条文数
    "threshold": 0.15,          # TF-IDF 相似度阈值，低于它判为依据不足（开发集上确定）
    "low_confidence": 0.6,      # 分类后验概率低于它时提示用户确认类别
    "seed": 42,
    "use_legal_dict": True,
    "use_synonyms": True,
    "idf_scope": "class",       # IDF 统计范围：class=类内，global=全部条文
    "sublinear_tf": True,       # 词频取 1+ln(tf)
    "doc_title": True,          # 建索引时把章节标题拼进条文
    "pmi_weight": 0.0,          # 查询词按"词-类别"点互信息加权的系数 λ（0 表示不加权）
    "legal_boost": 1.0,         # 法律术语与同义词扩展词的查询权重倍数 β（1 表示不加权）
    "pivot_slope": 0.3,         # 枢轴长度归一化斜率 s（None 为标准余弦）
    "search_mode": True,        # 搜索引擎模式：长词补充词典内的二字、三字子词
    "lowfreq_split": 20,        # 低频短语拆分：问题中 jieba 词频低于该值的非法律短语逐字检查触发词（0 表示关闭）
    "subword_min_freq": 100,    # 搜索引擎模式子词的最低词频（过滤"动车""通事"这类跨词碎片）
}


def load_articles(path=CORPUS):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_questions(path=TRAIN_Q):
    with open(path, encoding="utf-8") as f:
        return [(r["question"], r["category"]) for r in csv.DictReader(f)]


def doc_text(a, title=True):
    """建索引用的文本：章节标题（去掉"第X章"）+ 条文正文。"""
    heads = [h.split(" ", 1)[1] for h in (a.get("chapter"), a.get("section")) if h and " " in h] if title else []
    return " ".join(heads + [a["text"]])


class QAEngine:
    def __init__(self, articles=None, questions=None, config=None, preprocessor=None):
        self.config = {**DEFAULT_CONFIG, **(config or {})}
        self.pre = preprocessor or Preprocessor(use_legal_dict=self.config["use_legal_dict"],
                                                use_synonyms=self.config["use_synonyms"],
                                                search_mode=self.config["search_mode"],
                                                lowfreq_split=self.config["lowfreq_split"],
                                                subword_min_freq=self.config["subword_min_freq"])
        self.questions = questions if questions is not None else load_questions()
        self.build(articles if articles is not None else load_articles())

    # ---------- 建模 ----------
    def build(self, articles):
        """建立条文索引并训练分类器。条文维护后调用本方法即可重建。"""
        t0 = time.perf_counter()
        self.articles = articles
        self.by_id = {a["id"]: a for a in articles}
        cfg = self.config
        self.doc_terms = {a["id"]: self.pre.terms(doc_text(a, cfg["doc_title"]), query=False) for a in articles}
        self.scope = {c: [a["id"] for a in articles if a["category"] == c] for c in CODES}
        # 条文库词表：领域判断以它为准（分类器只见过抽样的条文，词表比条文库小）
        self.corpus_vocab = set().union(*self.doc_terms.values()) if self.doc_terms else set()
        # 每个类别单独建一个 TF-IDF 索引，检索只在类内进行
        gidf = TfidfIndex.compute_idf(list(self.doc_terms.values())) if cfg["idf_scope"] == "global" else None
        self.indexes = {c: TfidfIndex([self.doc_terms[i] for i in ids], ids, sublinear=cfg["sublinear_tf"], idf=gidf,
                                      pivot_slope=cfg["pivot_slope"])
                        for c, ids in self.scope.items() if ids}
        self._baselines = None
        self._expansion_words = {x for v in self.pre.synonyms.values() for x in v}
        self.train()
        self.updated_at = time.strftime("%Y-%m-%d %H:%M:%S")
        self.build_ms = (time.perf_counter() - t0) * 1000

    def training_set(self, questions=None):
        """训练样本 = 分层抽样后的条文样本 + 编写的口语问题样本（data/train/questions.csv）。"""
        cfg = self.config
        rng = random.Random(cfg["seed"])
        docs, labels = [], []
        largest = max((len(self.scope[c]) for c in CODES), default=0)
        for c in CODES:
            ids = self.scope[c]
            n = cfg["article_samples"]
            if n == "max":                  # 过采样到最大类的条文数：每条条文至少出现一次，小类随机重复补足
                n = largest
            if n == -1:                     # 不做分层抽样：全部条文都作为样本（类别不均衡）
                picked = list(ids)
            elif n and ids:
                picked = rng.sample(ids, n) if len(ids) >= n else ids + [rng.choice(ids) for _ in range(n - len(ids))]
            else:
                picked = []
            if picked:
                for i in picked:
                    docs.append(self.doc_terms[i])
                    labels.append(c)
        qs = self.questions if questions is None else questions
        for q, c in qs:
            terms = self.pre.terms(q)
            for _ in range(cfg["question_weight"]):
                docs.append(terms)
                labels.append(c)
        return docs, labels

    def train(self, questions=None):
        docs, labels = self.training_set(questions)
        self.nb = MultinomialNB(alpha=self.config["alpha"], prior=self.config["prior"]).fit(docs, labels)
        self.train_size = Counter(labels)
        return self.nb

    # ---------- 推理 ----------
    def classify(self, terms):
        proba, known = self.nb.predict_proba(terms)
        ranked = sorted(proba.items(), key=lambda x: -x[1])
        return ranked, known

    def pmi(self, term, category):
        """词与类别的点互信息 PMI(t,c) = log P(t|c) - log Σ_c' P(c')P(t|c')，由朴素贝叶斯的参数直接算出。"""
        nb = self.nb
        if term not in nb.vocab:
            return 0.0
        lp = {c: nb.log_cond[c].get(term, nb.log_unseen[c]) for c in nb.classes}
        pt = sum(math.exp(nb.log_prior[c] + lp[c]) for c in nb.classes)
        return lp[category] - math.log(pt)

    def query_weights(self, terms, category):
        """查询词加权：β 放大法律术语与扩展得到的规范用语，λ 按词与所属类别的点互信息放大类别相关词。"""
        cfg = self.config
        lam, beta = cfg["pmi_weight"], cfg["legal_boost"]
        if not lam and beta == 1.0:
            return None
        w = {}
        for t in set(terms):
            m = 1.0
            if beta != 1.0 and t in self.pre.domain_words | set(self.pre.legal_terms) | self._expansion_words:
                m *= beta
            if lam:
                m *= 1 + lam * max(0.0, self.pmi(t, category))
            w[t] = m
        return w

    def retrieve(self, terms, category, top_k=None):
        top_k = top_k or self.config["top_k"]
        weights = self.query_weights(terms, category)
        hits, qvec = self.indexes[category].search(terms, top_k, weights)
        return hits, qvec

    def ask(self, question: str, category: str = None, top_k: int = None, polish: bool = False, polisher=None):
        t0 = time.perf_counter()
        cfg = self.config
        tk = self.pre.process(question)
        terms = tk.terms
        t1 = time.perf_counter()
        ranked, nb_known = self.classify(terms)
        known = sum(1 for t in terms if t in self.corpus_vocab or t in self.nb.vocab)
        t2 = time.perf_counter()
        forced = category in CATEGORY_BY_CODE
        pred, conf = ranked[0]
        cat = category if forced else pred
        result = {
            "question": question,
            "tokens": tk.tokens,
            "expanded": tk.expanded,
            "synonym_hits": tk.hits,
            "known_terms": known,
            "nb_known_terms": nb_known,
            "probabilities": [{"category": c, "name": CATEGORY_BY_CODE[c].name, "p": round(p, 6)} for c, p in ranked],
            "predicted": pred,
            "category": cat,
            "category_name": CATEGORY_BY_CODE[cat].name,
            "confidence": round(dict(ranked)[cat], 6),
            "forced_category": forced,
            "threshold": cfg["threshold"],
            "scope_size": len(self.scope[cat]),
            "articles": [],
            "best_score": 0.0,
            "matched_terms": [],
            "low_confidence": False,
            "alternatives": [],
        }
        result["domain_terms"] = tk.domain
        if (known == 0 or not tk.domain) and not forced:
            # 领域判断：问题中没有任何法律术语或法律口语说法，判为非法律问题，不进入检索
            result["status"] = "rejected"
        else:
            hits, qvec = self.retrieve(terms, cat, top_k)
            result["query_vector"] = sorted(((t, round(w, 4)) for t, w in qvec.items()), key=lambda x: -x[1])
            result["best_score"] = round(hits[0][1], 6) if hits else 0.0
            kept = [(i, s) for i, s in hits if s >= cfg["threshold"]]
            result["status"] = "ok" if kept else "insufficient"
            matched = Counter()
            for i, s in kept:
                a = self.by_id[i]
                contrib = self.indexes[cat].explain(terms, i, self.query_weights(terms, cat))
                matched.update(t for t, _ in contrib[:5])
                result["articles"].append({
                    "id": i, "law": a["law"], "law_short": a["law_short"], "article_no": a["article_no"],
                    "num": a["num"], "chapter": a["chapter"], "text": a["text"], "score": round(s, 6),
                    "contrib": [(t, round(v, 4)) for t, v in contrib[:6]],
                })
            # 同一部法律的条文放在一起，组内按相似度从高到低
            order = {}
            for a in result["articles"]:
                order.setdefault(a["law"], len(order))
            result["articles"].sort(key=lambda a: (order[a["law"]], -a["score"]))
            result["matched_terms"] = [t for t, _ in matched.most_common(8)]
            if not forced and conf < cfg["low_confidence"]:
                result["low_confidence"] = True
                result["alternatives"] = [c for c, _ in ranked[1:3]]
        t3 = time.perf_counter()
        result["answer"] = build_answer(result)
        result["polished"] = False
        if polish and polisher is not None and result["status"] == "ok":
            text, ok, err = polisher.polish(result["answer"]["markdown"], [b["citation"] for b in result["answer"]["basis"]])
            result["polished"] = ok
            result["polish_error"] = err
            if ok:
                result["answer"]["markdown_template"] = result["answer"]["markdown"]
                result["answer"]["markdown"] = text
        t4 = time.perf_counter()
        result["timings_ms"] = {
            "preprocess": round((t1 - t0) * 1000, 3), "classify": round((t2 - t1) * 1000, 3),
            "retrieve": round((t3 - t2) * 1000, 3), "assemble": round((t4 - t3) * 1000, 3),
            "total": round((t4 - t0) * 1000, 3),
        }
        return result

    # ---------- 对照方法（评估用） ----------
    def baselines(self):
        """全库（1706 条）上的 TF-IDF、BM25、关键词匹配索引，以及类内 BM25 索引。首次使用时构建。"""
        if self._baselines is None:
            ids = [a["id"] for a in self.articles]
            docs = [self.doc_terms[i] for i in ids]
            self._baselines = {
                "tfidf_all": TfidfIndex(docs, ids),
                "bm25_all": BM25Index(docs, ids),
                "keyword_all": KeywordIndex(docs, ids),
                "bm25_class": {c: BM25Index([self.doc_terms[i] for i in s], s) for c, s in self.scope.items() if s},
            }
        return self._baselines

    def info(self):
        nb = self.nb
        return {
            "corpus_size": len(self.articles),
            "laws": sorted({a["law"] for a in self.articles}),
            "categories": [
                {"code": c.code, "name": c.name, "desc": c.desc, "scope_size": len(self.scope[c.code]),
                 "train_samples": self.train_size.get(c.code, 0),
                 "prior": round(math.exp(nb.log_prior[c.code]), 4) if c.code in nb.log_prior else None,
                 "top_words": [w for w, _ in nb.top_words(c.code, 12)] if c.code in nb.log_prior else []}
                for c in CATEGORIES
            ],
            "vocab_size": len(nb.vocab),
            "train_questions": len(self.questions),
            "config": self.config,
            "legal_terms": len(self.pre.legal_terms),
            "stopwords": len(self.pre.stopwords),
            "synonyms": len(self.pre.synonyms),
            "updated_at": self.updated_at,
            "build_ms": round(self.build_ms, 1),
        }
