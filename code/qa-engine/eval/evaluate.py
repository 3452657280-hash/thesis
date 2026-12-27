"""算法评估：分类准确率、检索 Top-k 命中率、条号引用正确率、响应时间，以及与对照方法的比较。

方法：
    nb_tfidf     本文方法：朴素贝叶斯分类 + 类内 TF-IDF 余弦相似度（相似度低于阈值的不引用）
    oracle_tfidf 用标注的正确类别代替分类结果，再做类内 TF-IDF（衡量分类错误带来的损失）
    tfidf_all    不分类，直接在全部 1706 条上做 TF-IDF（衡量"先分类"的作用）
    nb_bm25      朴素贝叶斯分类 + 类内 BM25
    bm25_all     对照：全库 BM25
    keyword_all  对照：全库关键词匹配
用法：
    python eval/evaluate.py --set dev            在开发集上评估（调参只看这个）
    python eval/evaluate.py --set test --save    在测试集上评估并保存结果到 eval/results/
"""
import argparse
import csv
import json
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from qa.categories import CATEGORY_BY_CODE, CODES  # noqa: E402
from qa.engine import QAEngine  # noqa: E402

SETS = {
    "dev": os.path.join(ROOT, "data", "dev", "dev_retrieval.csv"),
    "dev2": os.path.join(ROOT, "data", "dev", "dev2_narrative.csv"),
    "dev3": os.path.join(ROOT, "data", "dev", "dev3_colloquial.csv"),
    "test": os.path.join(HERE, "testset.csv"),
}
METHODS = ["nb_tfidf", "oracle_tfidf", "tfidf_all", "nb_bm25", "bm25_all", "keyword_all"]
NAMES = {
    "nb_tfidf": "本文方法（朴素贝叶斯+类内TF-IDF）",
    "oracle_tfidf": "正确类别+类内TF-IDF（上限参考）",
    "tfidf_all": "不分类，全库TF-IDF",
    "nb_bm25": "朴素贝叶斯+类内BM25",
    "bm25_all": "全库BM25",
    "keyword_all": "全库关键词匹配",
}


def load_set(name):
    path = SETS.get(name, name)
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for r in rows:
        r["expected"] = [x for x in r["expected"].split(";") if x]
    return rows


def run_method(engine, method, row, top_k=5):
    """返回 (预测类别或 None, 排序后的 [(条文id, 得分)], 实际引用的条文id列表, 耗时ms)。"""
    t0 = time.perf_counter()
    terms = engine.pre.terms(row["question"])
    th = engine.config["threshold"]
    pred = None
    if method == "nb_tfidf":
        r = engine.ask(row["question"], top_k=top_k)
        pred = r["predicted"]
        hits, _ = engine.retrieve(terms, pred, top_k)
        cited = [a["id"] for a in r["articles"]]
    elif method == "oracle_tfidf":
        hits, _ = engine.retrieve(terms, row["category"], top_k)
        cited = [i for i, s in hits if s >= th]
    elif method == "tfidf_all":
        hits, _ = engine.baselines()["tfidf_all"].search(terms, top_k)
        cited = [i for i, s in hits if s >= th]
    elif method == "nb_bm25":
        pred = engine.classify(terms)[0][0][0]
        hits = engine.baselines()["bm25_class"][pred].search(terms, top_k)
        cited = [i for i, _ in hits]
    elif method == "bm25_all":
        hits = engine.baselines()["bm25_all"].search(terms, top_k)
        cited = [i for i, _ in hits]
    elif method == "keyword_all":
        hits = engine.baselines()["keyword_all"].search(terms, top_k)
        cited = [i for i, _ in hits]
    else:
        raise ValueError(method)
    return pred, hits, cited, (time.perf_counter() - t0) * 1000


def hit_at(hits, expected, k):
    return any(i in expected for i, _ in hits[:k])


def evaluate(engine, rows, methods=METHODS, top_k=5):
    summary, details = {}, []
    for m in methods:
        n = len(rows)
        acc = top1 = top3 = top5 = cite_ok = rr = 0
        prec_num = prec_den = 0
        times = []
        per_cat = {c: [0, 0] for c in CODES}
        for row in rows:
            pred, hits, cited, ms = run_method(engine, m, row, top_k)
            exp = set(row["expected"])
            h1, h3, h5 = hit_at(hits, exp, 1), hit_at(hits, exp, 3), hit_at(hits, exp, 5)
            ok = bool(set(cited) & exp)
            rank = next((k for k, (i, _) in enumerate(hits, 1) if i in exp), None)
            acc += pred == row["category"] if pred else 0
            top1 += h1
            top3 += h3
            top5 += h5
            cite_ok += ok
            rr += 1 / rank if rank else 0
            prec_num += len(set(cited) & exp)
            prec_den += len(cited)
            times.append(ms)
            per_cat[row["category"]][0] += h3
            per_cat[row["category"]][1] += 1
            details.append({
                "method": m, "id": row.get("id", ""), "category": row["category"], "question": row["question"],
                "predicted": pred or "", "expected": ";".join(row["expected"]),
                "top5": ";".join(f"{i}:{s:.3f}" for i, s in hits[:5]), "cited": ";".join(cited),
                "hit1": int(h1), "hit3": int(h3), "hit5": int(h5), "cite_ok": int(ok), "rank": rank or "",
                "ms": round(ms, 3),
            })
        summary[m] = {
            "name": NAMES[m], "n": n,
            "acc": acc / n if m in ("nb_tfidf", "nb_bm25") else None,
            "top1": top1 / n, "top3": top3 / n, "top5": top5 / n, "mrr": rr / n,
            "cite_ok": cite_ok / n, "cite_precision": prec_num / prec_den if prec_den else 0.0,
            "avg_cited": prec_den / n,
            "ms_avg": statistics.mean(times), "ms_p90": sorted(times)[int(0.9 * (n - 1))],
            "top3_by_cat": {c: v[0] / v[1] for c, v in per_cat.items() if v[1]},
        }
    return summary, details


def confusion(engine, rows):
    mat = {c: {d: 0 for d in CODES} for c in CODES}
    for row in rows:
        pred = engine.classify(engine.pre.terms(row["question"]))[0][0][0]
        mat[row["category"]][pred] += 1
    return mat


def fmt(summary):
    lines = [f"{'方法':<28}{'分类准确率':>8}{'Top1':>8}{'Top3':>8}{'Top5':>8}{'MRR':>8}{'引用正确':>8}{'引用精确':>8}{'平均ms':>8}"]
    for m, s in summary.items():
        acc = f"{s['acc']:.3f}" if s["acc"] is not None else "-"
        lines.append(f"{s['name']:<28}{acc:>10}{s['top1']:>8.3f}{s['top3']:>8.3f}{s['top5']:>8.3f}{s['mrr']:>8.3f}"
                     f"{s['cite_ok']:>10.3f}{s['cite_precision']:>10.3f}{s['ms_avg']:>9.3f}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--config", default="{}", help="覆盖默认参数的 JSON，例如 '{\"threshold\":0.1}'")
    args = ap.parse_args()
    engine = QAEngine(config=json.loads(args.config))
    rows = load_set(args.set)
    summary, details = evaluate(engine, rows)
    print(f"数据集 {args.set}：{len(rows)} 题；参数 {json.dumps(engine.config, ensure_ascii=False)}")
    print(fmt(summary))
    mat = confusion(engine, rows)
    print("混淆矩阵（行=标注类别，列=预测类别）：", [CATEGORY_BY_CODE[c].name for c in CODES])
    for c in CODES:
        print(f"  {CATEGORY_BY_CODE[c].name:<6}", [mat[c][d] for d in CODES])
    if args.save:
        out = os.path.join(HERE, "results")
        os.makedirs(out, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        with open(os.path.join(out, f"{args.set}_summary_{stamp}.json"), "w", encoding="utf-8") as f:
            json.dump({"set": args.set, "n": len(rows), "config": engine.config, "summary": summary,
                       "confusion": mat, "time": stamp}, f, ensure_ascii=False, indent=1)
        with open(os.path.join(out, f"{args.set}_details_{stamp}.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, list(details[0].keys()))
            w.writeheader()
            w.writerows(details)
        print("已保存到", out)


if __name__ == "__main__":
    main()
