"""四段式答复组装：问题分析、法律依据、处理建议、风险提示。

答复只用检索到的条文原文和预先写好的类别模板拼接，不生成条文以外的法律依据，
因此答复中出现的每一个条号都能在条文库中查到。
"""
from .categories import CATEGORY_BY_CODE

DISCLAIMER = "以上内容由系统根据法律条文自动整理，仅供参考，不构成法律意见；情况复杂的，建议预约律师并把本次咨询记录转交律师处理。"


def _pct(p):
    return f"{p * 100:.1f}%"


def hit_label(key):
    """同义词命中的说明文字：低频短语拆分的命中记作"被车撞(撞)"，展示为“被车撞”中的“撞”。"""
    if key.endswith(")") and "(" in key:
        word, trigger = key[:-1].split("(", 1)
        return f"“{word}”中的“{trigger}”"
    return f"“{key}”"


def build_answer(result: dict) -> dict:
    """result 由 QAEngine.ask 组装，包含 status/category/proba/articles/terms 等字段。返回四段文本和 Markdown 全文。"""
    status = result["status"]
    if status == "rejected":
        text = ("您的问题没有识别到与劳动、消费、合同借贷、交通事故、婚姻家庭相关的法律内容，系统暂时无法给出法律依据。"
                "本系统只解答这五类常见法律纠纷，请用一两句话描述您遇到的具体法律问题，例如“公司拖欠工资怎么办”。")
        return {"analysis": text, "basis": [], "advice": "", "risk": DISCLAIMER, "markdown": text + "\n\n" + DISCLAIMER}

    cat = CATEGORY_BY_CODE[result["category"]]
    conf = result["confidence"]
    terms = result["matched_terms"]
    lines = [f"您的问题被归入“{cat.name}”类纠纷（分类置信度 {_pct(conf)}），该类主要涉及{cat.desc}。"]
    if result.get("forced_category"):
        lines = [f"按您选择的“{cat.name}”类进行检索，该类主要涉及{cat.desc}。"]
    if result.get("synonym_hits"):
        pairs = "；".join(f"{hit_label(k)}对应“{'、'.join(v)}”" for k, v in list(result["synonym_hits"].items())[:4])
        lines.append(f"问题中的口语说法已换成条文用语再检索：{pairs}。")
    if status == "ok":
        lines.append(f"系统在该类 {result['scope_size']} 条条文中检索，找到 {len(result['articles'])} 条关联度较高的条文"
                     + (f"，共同涉及“{'、'.join(terms[:6])}”等要点。" if terms else "。"))
    else:
        lines.append(f"系统在该类 {result['scope_size']} 条条文中检索，最高相似度为 {result['best_score']:.3f}，"
                     f"低于设定阈值 {result['threshold']:.2f}，没有找到能直接对应的条文，依据不足，不作推测。")
    if result.get("low_confidence"):
        alt = "、".join(CATEGORY_BY_CODE[c].name for c in result["alternatives"])
        lines.append(f"系统对类别的判断把握不大，您的问题也可能属于“{alt}”，可以补充细节或手动选择类别重新检索。")
    analysis = "".join(lines)

    basis = []
    for i, a in enumerate(result["articles"], 1):
        basis.append({
            "index": i,
            "citation": f"《{a['law']}》{a['article_no']}",
            "text": a["text"],
            "score": a["score"],
        })

    if status == "ok":
        advice_lines = list(cat.advice)
        first = basis[0]["citation"]
        advice_lines.insert(0, f"建议先对照{first}等条文原文，确认自己的情况是否符合条文规定的条件。")
        advice = "".join(f"{i}. {s}" + ("\n" if i < len(advice_lines) else "") for i, s in enumerate(advice_lines, 1))
    else:
        advice = ("1. 请补充更具体的事实，例如双方身份、发生时间、金额、已经采取的措施等，再重新提问。\n"
                  "2. 也可以在“法条查询”中按关键词检索相关条文，或直接预约律师。")
    risk = "".join(cat.risk) + DISCLAIMER

    md = ["### 问题分析", analysis, "", "### 法律依据"]
    if basis:
        for b in basis:
            body = b["text"].replace("\n", " ")
            md.append(f"{b['index']}. {b['citation']}：{body}")
    else:
        md.append("未检索到可以直接引用的条文。")
    md += ["", "### 处理建议", advice, "", "### 风险提示", risk]
    return {"analysis": analysis, "basis": basis, "advice": advice, "risk": risk, "markdown": "\n".join(md)}
