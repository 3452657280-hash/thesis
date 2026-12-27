"""测试集评估（迭代中运行过多次，论文用参数确定后的最后一次，见论文6.1.2节），结果写入 eval/results/test_report_<时间>.json 和 .md。

内容：
    1. 本文方法与对照方法的检索指标（Top-1/Top-3/Top-5、MRR、条号引用正确率、引用精确率、耗时）
    2. 消融：不加载法律术语词典、不做同义词扩展、不先分类
    3. 分类准确率与混淆矩阵、各类别精确率召回率
    4. 非法律问题拒答测试（10 题）
    5. 与大模型直接回答的对照（使用开题阶段 2026-11-03 在扣子平台对同一批题目的实测记录与逐题评判结果）
    6. 算法响应时间（每题重复 20 次取平均）
用法：python eval/final_report.py
"""
import csv
import json
import os
import re
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(ROOT))
sys.path.insert(0, ROOT)

from eval.evaluate import METHODS, NAMES, evaluate, load_set  # noqa: E402
from qa.categories import CATEGORY_BY_CODE, CODES  # noqa: E402
from qa.cn_num import cn2int  # noqa: E402
from qa.engine import QAEngine  # noqa: E402

OLD_BASELINE = os.path.join(REPO, "测试", "results_baseline_all_judged.csv")
OLD_KB = os.path.join(REPO, "测试", "results_kb_20261103_153932_judged.csv")
SIX = {"劳动法", "劳动合同法", "劳动争议调解仲裁法", "消费者权益保护法", "道路交通安全法", "民法典"}
CITE = re.compile(r"《中华人民共和国(.+?)》第([一二三四五六七八九十百千零〇]+)条")
# 大模型回答的引用：法律名称可带或不带“中华人民共和国”（如《劳动合同法》第三十八条）；
# 书名号内是文书或附表名称、没有条号的（如《道路交通事故认定书》）不算引用条文
LLM_CITE = re.compile(r"《(?:中华人民共和国)?(.+?)》第([一二三四五六七八九十百千零〇]+)条")
ANY_CITE = re.compile(r"《([^》]+)》第[一二三四五六七八九十百千零〇]+条")


def llm_rows(path, rows, corpus_ids):
    """读取开题阶段的大模型回答记录，计算与本文相同口径的指标。"""
    old = {r["id"]: r for r in csv.DictReader(open(path, encoding="utf-8-sig"))}
    n = hit = judged = ext_q = ext_n = cited_n = exist_n = six_n = 0
    times = []
    for r in rows:
        o = old[r["id"]]
        cites = [c for c in o["citations"].split(";") if c]
        ids, external = set(), set()   # 同一回答里同一条文只计一次（全称、简称各写一遍的算一条）
        for c in cites:
            m = LLM_CITE.match(c)
            if not m:
                continue
            key = f"{m.group(1)}-{cn2int(m.group(2))}"
            (ids if m.group(1) in SIX else external).add(key)
        n += 1
        hit += bool(ids & set(r["expected"]))
        judged += int(o["judge_law_correct"] or 0)
        ext_q += bool(external)
        ext_n += len(external)
        cited_n += len(ids) + len(external)
        six_n += len(ids)
        exist_n += sum(i in corpus_ids for i in ids)
        if o["client_total_ms"]:
            times.append(float(o["client_total_ms"]))
    return {
        "n": n, "cite_ok": hit / n, "human_correct": judged / n, "avg_cited": cited_n / n,
        "external_questions": ext_q, "external_citations": ext_n, "six_law_citations": six_n,
        "six_law_citations_exist": exist_n, "ms_avg": statistics.mean(times), "ms_p90": percentile(times, 0.9),
    }


def percentile(values, p):
    """线性插值的百分位数，与 测试/系统测试.py 的 pct() 相同（论文表6-14同一行的本文方法 P90 来自该脚本）。"""
    v = sorted(values)
    k = (len(v) - 1) * p
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def class_metrics(engine, rows):
    mat = {c: {d: 0 for d in CODES} for c in CODES}
    for r in rows:
        pred = engine.classify(engine.pre.terms(r["question"]))[0][0][0]
        mat[r["category"]][pred] += 1
    per = {}
    for c in CODES:
        tp = mat[c][c]
        fp = sum(mat[o][c] for o in CODES if o != c)
        fn = sum(mat[c][o] for o in CODES if o != c)
        p = tp / (tp + fp) if tp + fp else 0
        rc = tp / (tp + fn) if tp + fn else 0
        per[c] = {"precision": p, "recall": rc, "f1": 2 * p * rc / (p + rc) if p + rc else 0}
    acc = sum(mat[c][c] for c in CODES) / len(rows)
    return acc, mat, per


def timing(engine, rows, repeat=20):
    per_q = []
    stages = {"preprocess": [], "classify": [], "retrieve": [], "assemble": [], "total": []}
    for r in rows:
        ts = []
        for _ in range(repeat):
            res = engine.ask(r["question"])
            ts.append(res["timings_ms"]["total"])
            for k in stages:
                stages[k].append(res["timings_ms"][k])
        per_q.append(statistics.mean(ts))
    return {"avg_ms": statistics.mean(per_q), "max_ms": max(per_q), "p90_ms": sorted(per_q)[int(0.9 * (len(per_q) - 1))],
            "stages_avg_ms": {k: statistics.mean(v) for k, v in stages.items()}, "repeat": repeat}


def nonlegal_test(engine):
    rows = list(csv.DictReader(open(os.path.join(HERE, "nonlegal_test.csv"), encoding="utf-8")))
    out = []
    for r in rows:
        res = engine.ask(r["question"])
        out.append({"id": r["id"], "question": r["question"], "status": res["status"], "tokens": res["tokens"]})
    return {"n": len(out), "rejected": sum(o["status"] != "ok" for o in out), "details": out}


def main():
    rows = load_set("test")
    engine = QAEngine()
    corpus_ids = set(engine.by_id)
    report = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "n": len(rows), "config": engine.config}

    summary, details = evaluate(engine, rows, METHODS)
    report["methods"] = summary

    abl = {}
    for name, kw in [("不加载法律术语词典", {"use_legal_dict": False}),
                     ("不做同义词扩展", {"use_synonyms": False}),
                     ("不用搜索引擎模式子词", {"search_mode": False}),
                     ("不做低频短语拆分", {"lowfreq_split": 0}),
                     ("分类器每类只抽120条条文（v2做法）", {"article_samples": 120, "question_weight": 2})]:
        e = QAEngine(config=kw)
        s, _ = evaluate(e, rows, ["nb_tfidf"])
        acc, _, _ = class_metrics(e, rows)
        abl[name] = {**s["nb_tfidf"], "acc": acc}
    abl["不先分类（全库TF-IDF）"] = {**summary["tfidf_all"]}
    abl["完整方法"] = {**summary["nb_tfidf"]}
    report["ablation"] = abl

    acc, mat, per = class_metrics(engine, rows)
    report["classification"] = {"accuracy": acc, "confusion": mat, "per_class": per,
                                "names": {c: CATEGORY_BY_CODE[c].name for c in CODES}}
    report["nonlegal"] = nonlegal_test(engine)
    report["llm_direct"] = llm_rows(OLD_BASELINE, rows, corpus_ids)
    report["llm_with_kb"] = llm_rows(OLD_KB, rows, corpus_ids)
    report["timing"] = timing(engine, rows)

    # 本文方法的每一条引用都与条文库原文逐字一致（自动核对）
    exact = total = 0
    for r in rows:
        res = engine.ask(r["question"])
        for a in res["articles"]:
            total += 1
            exact += a["text"] == engine.by_id[a["id"]]["text"]
    report["citation_exact"] = {"total": total, "exact": exact}

    out = os.path.join(HERE, "results")
    os.makedirs(out, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    with open(os.path.join(out, f"test_report_{stamp}.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, f"test_details_{stamp}.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, list(details[0].keys()))
        w.writeheader()
        w.writerows(details)
    print_report(report)
    print("已保存：", os.path.join(out, f"test_report_{stamp}.json"))


def print_report(rep):
    print(f"测试集 {rep['n']} 题  {rep['time']}")
    print(f"{'方法':<26}{'分类':>6}{'Top1':>7}{'Top3':>7}{'Top5':>7}{'MRR':>7}{'命中':>7}{'精确':>7}{'ms':>8}")
    for m, s in rep["methods"].items():
        acc = f"{s['acc']:.3f}" if s.get("acc") is not None else "  -  "
        print(f"{s['name']:<26}{acc:>7}{s['top1']:>7.3f}{s['top3']:>7.3f}{s['top5']:>7.3f}{s['mrr']:>7.3f}"
              f"{s['cite_ok']:>7.3f}{s['cite_precision']:>7.3f}{s['ms_avg']:>8.3f}")
    print("消融：")
    for k, s in rep["ablation"].items():
        acc = f"{s['acc']:.3f}" if s.get("acc") is not None else "-"
        print(f"  {k:<20} 分类{acc}  Top1 {s['top1']:.3f}  Top3 {s['top3']:.3f}  命中 {s['cite_ok']:.3f}")
    c = rep["classification"]
    print(f"分类准确率 {c['accuracy']:.3f}；混淆矩阵（行=标注）：")
    for a in CODES:
        print("  ", c["names"][a], [c["confusion"][a][b] for b in CODES])
    nl = rep["nonlegal"]
    print(f"非法律问题拒答 {nl['rejected']}/{nl['n']}")
    for k in ("llm_direct", "llm_with_kb"):
        s = rep[k]
        print(f"{k}: 命中 {s['cite_ok']:.3f} 逐题评判正确 {s['human_correct']:.3f} 库外引用 {s['external_citations']} 条/{s['external_questions']} 题 平均 {s['ms_avg']:.0f}ms")
    t = rep["timing"]
    print(f"算法耗时：平均 {t['avg_ms']:.3f}ms P90 {t['p90_ms']:.3f}ms 最大 {t['max_ms']:.3f}ms 分段 {t['stages_avg_ms']}")
    print(f"引用与原文逐字一致：{rep['citation_exact']['exact']}/{rep['citation_exact']['total']}")


if __name__ == "__main__":
    main()
