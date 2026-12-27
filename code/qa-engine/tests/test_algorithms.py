"""算法模块单元测试：用可手算的小例子核对公式实现，再对整条流程做冒烟测试。

运行：.venv\\Scripts\\python -m pytest -q tests
"""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qa.cn_num import article_label, cn2int, int2cn  # noqa: E402
from qa.nb import MultinomialNB  # noqa: E402
from qa.polish import Polisher  # noqa: E402
from qa.retrieval import BM25Index, KeywordIndex, TfidfIndex  # noqa: E402


# ---------- 中文条号 ----------
@pytest.mark.parametrize("n,s", [(1, "一"), (10, "十"), (11, "十一"), (20, "二十"), (101, "一百零一"),
                                 (110, "一百一十"), (1063, "一千零六十三"), (1260, "一千二百六十")])
def test_cn_num_roundtrip(n, s):
    assert int2cn(n) == s
    assert cn2int(s) == n


def test_article_label():
    assert article_label(82) == "第八十二条"


# ---------- 朴素贝叶斯 ----------
def test_nb_matches_hand_calculation():
    # 两类各一篇文档，词表 {a,b,c}，α=1
    docs = [["a", "a", "b"], ["c"]]
    nb = MultinomialNB(alpha=1.0).fit(docs, ["x", "y"])
    # P(a|x) = (2+1)/(3+3) = 0.5，P(a|y) = (0+1)/(1+3) = 0.25，先验各 0.5
    assert math.isclose(math.exp(nb.log_cond["x"]["a"]), 0.5)
    assert math.isclose(math.exp(nb.log_unseen["y"]), 0.25)
    proba, known = nb.predict_proba(["a"])
    assert known == 1
    assert math.isclose(proba["x"], 0.5 / (0.5 + 0.25))
    assert nb.predict(["a"]) == "x"
    assert nb.predict(["c"]) == "y"


def test_nb_ignores_unknown_words_and_uses_prior():
    nb = MultinomialNB().fit([["a"], ["a"], ["b"]], ["x", "x", "y"])
    proba, known = nb.predict_proba(["没见过的词"])
    assert known == 0
    assert math.isclose(proba["x"], 2 / 3)


def test_nb_uniform_prior():
    nb = MultinomialNB(prior="uniform").fit([["a"], ["a"], ["b"]], ["x", "x", "y"])
    proba, _ = nb.predict_proba([])
    assert math.isclose(proba["x"], 0.5)


def test_nb_rejects_bad_input():
    with pytest.raises(ValueError):
        MultinomialNB(alpha=0)
    with pytest.raises(ValueError):
        MultinomialNB().fit([], [])


# ---------- TF-IDF ----------
def test_tfidf_cosine_matches_hand_calculation():
    docs = [["a", "b"], ["b", "c"]]
    idx = TfidfIndex(docs, ["d1", "d2"])
    idf_a = math.log(3 / 2) + 1   # a 只出现在 1 篇
    idf_b = math.log(3 / 3) + 1   # b 出现在 2 篇
    assert math.isclose(idx.idf["a"], idf_a)
    assert math.isclose(idx.idf["b"], idf_b)
    hits, q = idx.search(["a"], 2)
    # 查询只有 a：与 d1 的余弦 = w(a,d1)/|d1|，与 d2 无交集
    expect = idf_a / math.sqrt(idf_a ** 2 + idf_b ** 2)
    assert hits[0][0] == "d1" and math.isclose(hits[0][1], expect)
    assert len(hits) == 1


def test_tfidf_vectors_are_unit_length():
    idx = TfidfIndex([["a", "a", "b"], ["c"]], [1, 2])
    for v in idx.vectors:
        assert math.isclose(math.sqrt(sum(x * x for x in v.values())), 1.0)


def test_tfidf_explain_sums_to_score():
    idx = TfidfIndex([["a", "b", "c"], ["b"]], ["d1", "d2"])
    hits, _ = idx.search(["a", "b"], 1)
    contrib = idx.explain(["a", "b"], "d1")
    assert math.isclose(sum(v for _, v in contrib), hits[0][1])


# ---------- BM25 与关键词匹配 ----------
def test_bm25_prefers_rarer_term():
    idx = BM25Index([["a", "x"], ["b", "x"], ["b", "y"]], [1, 2, 3])
    assert idx.search(["a"], 1)[0][0] == 1
    assert idx.idf["a"] > idx.idf["b"]


def test_keyword_counts_overlap():
    idx = KeywordIndex([["a", "b"], ["a"], ["c"]], [1, 2, 3])
    res = idx.search(["a", "b"], 3)
    assert res[0] == (1, 2.0)
    assert [i for i, _ in res] == [1, 2]


# ---------- 润色结果检查 ----------
def test_polish_check_rejects_changed_citations():
    tpl = "### 问题分析\n…\n### 法律依据\n1.《中华人民共和国劳动合同法》第十条：……\n### 处理建议\n…\n### 风险提示\n…"
    ok, _ = Polisher.check(tpl, tpl.replace("…", "通顺的句子"))
    assert ok
    ok, why = Polisher.check(tpl, tpl.replace("第十条", "第十一条"))
    assert not ok and "第十" in why


def test_polisher_without_config_returns_template():
    p = Polisher(base_url="", model="", api_key="")
    text, used, err = p.polish("模板答复")
    assert text == "模板答复" and not used and err


# ---------- 整条流程（用真实条文库） ----------
@pytest.fixture(scope="module")
def engine():
    from qa.engine import QAEngine
    return QAEngine()


def test_corpus_complete(engine):
    assert len(engine.articles) == 1706
    by_law = {}
    for a in engine.articles:
        by_law.setdefault(a["law"], []).append(a["num"])
    for nums in by_law.values():
        assert nums == list(range(1, len(nums) + 1))   # 条号从 1 连续


def test_legal_terms_not_split(engine):
    assert "劳动合同" in engine.pre.process("公司不和我签劳动合同").tokens
    assert "经济补偿" in engine.pre.process("能要经济补偿吗").tokens


def test_synonym_expansion(engine):
    tk = engine.pre.process("房东不退押金")
    assert "出租人" in tk.expanded and tk.hits["房东"] == ["出租人"]


def test_ask_legal_question(engine):
    r = engine.ask("入职半年了公司一直不和我签劳动合同")
    assert r["status"] == "ok" and r["predicted"] == "labor"
    assert all(a["text"] == engine.by_id[a["id"]]["text"] for a in r["articles"])  # 引用条文与条文库一致
    assert "### 法律依据" in r["answer"]["markdown"] and "仅供参考" in r["answer"]["markdown"]


def test_ask_non_legal_question(engine):
    r = engine.ask("西红柿炒鸡蛋怎么做")
    assert r["status"] == "rejected" and r["articles"] == []


def test_forced_category(engine):
    r = engine.ask("对方违约了怎么办", category="contract")
    assert r["category"] == "contract" and r["forced_category"]


# ---------- 第三版预处理：搜索引擎模式子词、低频短语拆分、条文库词表领域判断、过采样 ----------
def test_search_mode_subwords(engine):
    # "拖欠工资"在法律术语词典里是一个词，条文里写的是"拖欠……工资"，补充子词后两边才能对上
    tk = engine.pre.process("老板拖欠工资")
    assert "拖欠工资" in tk.tokens and "拖欠" in tk.tokens and "工资" in tk.tokens


def test_lowfreq_phrase_split(engine):
    # jieba 自带词典把"被车撞"收成一个低频词（词频 3），拆开检查后"车""撞"仍能触发交通事故相关扩展
    tk = engine.pre.process("被车撞了")
    assert "交通事故" in tk.expanded and "机动车" in tk.expanded
    # 高频常用词不拆："车间"不应被扩展成"机动车"
    assert "机动车" not in engine.pre.process("我在车间上班").expanded


def test_lowfreq_split_keys_count_as_domain_words(engine):
    # "被车撞"拆出的"车""撞"是同义词表里的口语说法，应计入领域词：这类交通事故问题不能被当成非法律问题拒答
    assert {"车", "撞"} <= set(engine.pre.process("我被车撞了怎么办").domain)
    r = engine.ask("我被车撞了怎么办")
    assert r["status"] != "rejected" and r["predicted"] == "traffic"
    # 与法律无关的问题仍然拒答
    assert engine.ask("今天天气怎么样")["status"] == "rejected"


def test_lowfreq_split_only_for_questions(engine):
    # 条文是书面语，建索引时不做低频短语拆分："催告"里的"告"不应被扩展成"诉讼"
    article = engine.pre.process("债权人可以催告债务人在合理期限内履行", query=False)
    assert "诉讼" not in article.expanded
    # "拖欠工资"收进法律术语词典后不再被拆字，"欠"不会触发借贷类的"债务"
    tk = engine.pre.process("公司拖欠工资三个月")
    assert "债务" not in tk.expanded and "劳动报酬" in tk.expanded


def test_quantity_synonym_kept(engine):
    # 数量词一般过滤掉，但同义词表里的说法（"十七岁"→未成年人相关）要保留并扩展
    assert "十七岁" in engine.pre.process("我十七岁").hits


def test_domain_check_uses_corpus_vocabulary(engine):
    # "定金"所在条文即使没有被抽进分类器训练样本，也在条文库词表里，不能被当成非法律问题拒答
    r = engine.ask("定金和订金有什么区别")
    assert r["status"] != "rejected" and r["predicted"] == "contract"


def test_oversampling_covers_every_article(engine):
    docs, labels = engine.training_set([])
    largest = max(len(v) for v in engine.scope.values())
    for c, ids in engine.scope.items():
        assert labels.count(c) == largest                 # 各类样本数相同（先验均衡）
    assert len(docs) == largest * len(engine.scope)


def test_rebuild_from_database_rows_matches_startup_model(engine):
    # 管理端重建时，业务库把"编·分编·章·节"拼成一个 chapter 字段推送过来；拆回后建出的模型必须与启动时完全一致
    from qa.categories import article_from_row
    from qa.engine import QAEngine
    rows = [article_from_row(a["law"], a["article_no"], a["num"],
                             "·".join(x for x in (a["part"], a["subpart"], a["chapter"], a["section"]) if x),
                             a["text"], a["category"]) for a in engine.articles]
    keys = ("id", "law", "article_no", "num", "part", "subpart", "chapter", "section", "text", "category")
    assert [{k: r[k] for k in keys} for r in rows] == [{k: a[k] for k in keys} for a in engine.articles]
    rebuilt = QAEngine(articles=rows, preprocessor=engine.pre)
    assert len(rebuilt.nb.vocab) == len(engine.nb.vocab)
    for q in ("快递丢了怎么赔", "公司已经连续三个月没发工资了，我该怎么办？"):
        a, b = engine.ask(q), rebuilt.ask(q)
        assert a["confidence"] == b["confidence"]
        assert [(x["id"], x["score"]) for x in a["articles"]] == [(x["id"], x["score"]) for x in b["articles"]]
