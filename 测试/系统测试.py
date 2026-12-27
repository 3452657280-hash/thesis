"""系统功能测试与性能测试（论文第 6 章 6.1、6.4 使用）。

运行前先启动算法服务（8090）和后端（8080，dev 配置：H2 内存库，自带 admin / user1 / lawyer1 演示账号）。
测试会注册新的测试账号、新建会话、新增并删除一条测试条文，只作用于本机的内存数据库。

用法（在 code/qa-engine 的虚拟环境里运行，需要 requests）：
  python 测试/系统测试.py              功能测试 + 性能测试
  python 测试/系统测试.py --outage     只测"算法服务不可用"一项，运行前先停掉算法服务
结果写入 测试/系统测试结果.md 和 测试/系统测试结果.json（--outage 的结果追加到 json 的 outage 字段）。
"""
import argparse
import concurrent.futures as cf
import csv
import json
import os
import platform
import statistics
import subprocess
import threading
import time

import requests

BASE = os.getenv("API_BASE", "http://127.0.0.1:8080/api")
QA = os.getenv("QA_BASE", "http://127.0.0.1:8090")
HERE = os.path.dirname(os.path.abspath(__file__))
TESTSET = os.path.join(HERE, "..", "code", "qa-engine", "eval", "testset.csv")
SFX = time.strftime("%H%M%S")
S = {}          # 用例之间共享的状态（令牌、会话 id 等）
CASES = []


_local = threading.local()


def http():
    """每个线程一个保持连接的会话（与浏览器复用连接的情况一致，避免把建连时间算进响应时间）。"""
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
    return _local.s


def call(method, path, token=None, **kw):
    headers = {"Authorization": "Bearer " + token} if token else {}
    r = http().request(method, BASE + path, headers=headers, timeout=60, **kw)
    try:
        j = r.json()
    except ValueError:
        j = {"raw": r.text[:200]}
    if not isinstance(j, dict):
        j = {"data": j}
    j["http"] = r.status_code
    return j


def ok(j):
    return j.get("code") == 200


def login(username, password):
    j = call("POST", "/auth/login", json={"username": username, "password": password})
    return j["data"]["token"] if ok(j) else None


def ask(token, sid, content, category=None):
    body = {"content": content}
    if category:
        body["category"] = category
    return call("POST", f"/consult/sessions/{sid}/ask", token, json=body)


def case(cid, module, name, expected):
    def deco(fn):
        CASES.append({"id": cid, "module": module, "name": name, "expected": expected, "fn": fn})
        return fn
    return deco


# ---------------------------------------------------------------- 用户与权限
@case("F01", "用户与权限", "新用户注册并登录", "注册成功；登录返回 JWT 令牌，角色为普通用户")
def f01():
    S["user"] = f"t_user_{SFX}"
    j = call("POST", "/auth/register", json={"username": S["user"], "password": "123456", "nickname": "测试用户"})
    S["ut"] = login(S["user"], "123456")
    role = (call("GET", "/user/me", S["ut"]).get("data") or {}).get("role") if S["ut"] else None
    return ok(j) and S["ut"] and role == "USER", f"注册返回 {j.get('code')}；登录{'成功' if S['ut'] else '失败'}；角色 {role}"


@case("F02", "用户与权限", "重复用户名注册", "注册被拒绝，提示用户名已存在")
def f02():
    j = call("POST", "/auth/register", json={"username": S["user"], "password": "123456", "nickname": "重复"})
    return not ok(j), f"返回 {j.get('code')}：{j.get('msg')}"


@case("F03", "用户与权限", "错误密码登录", "登录失败，不返回令牌")
def f03():
    j = call("POST", "/auth/login", json={"username": S["user"], "password": "wrong-pass"})
    return not ok(j) and not j.get("data"), f"返回 {j.get('code')}：{j.get('msg')}"


@case("F04", "用户与权限", "未登录访问咨询接口", "返回 401，要求先登录")
def f04():
    j = call("GET", "/consult/sessions")
    return j.get("code") == 401 or j["http"] == 401, f"HTTP {j['http']}，code {j.get('code')}：{j.get('msg')}"


@case("F05", "用户与权限", "普通用户访问管理员接口", "返回 403，无权访问")
def f05():
    j = call("GET", "/admin/stats", S["ut"])
    return j.get("code") == 403 or j["http"] == 403, f"HTTP {j['http']}，code {j.get('code')}：{j.get('msg')}"


@case("F06", "用户与权限", "律师注册、提交资料并经管理员审核",
      "审核前律师不出现在公开列表；管理员审核通过后出现在律师列表中")
def f06():
    S["at"] = login("admin", "admin123")
    S["lawyer2"] = f"t_lawyer_{SFX}"
    call("POST", "/auth/register", json={"username": S["lawyer2"], "password": "123456", "nickname": "测试律师",
                                          "role": "LAWYER"})
    S["lt2"] = login(S["lawyer2"], "123456")
    name = f"测试律师{SFX}"
    p = call("POST", "/lawyer/profile", S["lt2"], json={"realName": name, "licenseNo": f"TEST-{SFX}",
                                                        "lawFirm": "测试律师事务所", "specialty": "劳动纠纷",
                                                        "years": 3, "intro": "系统测试数据"})

    def public_names():
        d = call("GET", "/public/lawyers", params={"size": 100}).get("data") or {}
        return {x["realName"] for x in d.get("records", [])}
    before = name in public_names()
    pending = call("GET", "/admin/lawyers", S["at"], params={"auditStatus": 0}).get("data") or []
    mine = next((x for x in pending if x.get("realName") == name), None)
    a = call("PUT", f"/admin/lawyers/{mine['id']}/audit", S["at"],
             json={"auditStatus": 1, "auditRemark": "测试通过"}) if mine else {}
    after = name in public_names()
    return ok(p) and mine and ok(a) and not before and after, \
        f"提交资料 {p.get('code')}；待审核列表{'有' if mine else '无'}该律师；审核前公开列表{'有' if before else '无'}，审核后{'有' if after else '无'}"


# ---------------------------------------------------------------- 智能咨询
@case("F07", "智能咨询", "提问劳动类问题", "分类为劳动；返回问题分析、法律依据、处理建议、风险提示四段答复，引用条文带法律名称和条号")
def f07():
    S["sid"] = call("POST", "/consult/sessions", S["ut"])["data"]["id"]
    j = ask(S["ut"], S["sid"], "公司已经三个月没发工资了，我该怎么办？")
    r = j["data"]["result"]
    md = r["answer"]["markdown"]
    sections = all(s in md for s in ("问题分析", "法律依据", "处理建议", "风险提示"))
    cites = [b["citation"] for b in r["answer"]["basis"]]
    S["msg_id"] = j["data"]["messageId"]
    return r["category"] == "labor" and r["status"] == "ok" and sections and cites and all("》第" in c for c in cites), \
        f"分类 {r['category_name']}（置信度 {r['confidence']:.3f}）；四段齐全={sections}；引用 {len(cites)} 条，首条 {cites[0] if cites else '无'}"


@case("F08", "智能咨询", "口语化提问（同义词扩展）", "“被车撞”等口语说法扩展为“交通事故”“机动车”等条文用语，分类为交通事故")
def f08():
    r = ask(S["ut"], S["sid"], "我骑电动车被车撞了，对方全责，能要求赔哪些钱？")["data"]["result"]
    exp = r.get("expanded", [])
    return r["category"] == "traffic" and "交通事故" in exp, \
        f"分类 {r['category_name']}；扩展词 {'、'.join(exp[:6])}；首条 {r['articles'][0]['law_short']}{r['articles'][0]['article_no'] if r['articles'] else ''}"


@case("F09", "智能咨询", "提问非法律问题", "判为超出解答范围，不引用任何条文，提示本系统解答的五类纠纷")
def f09():
    r = ask(S["ut"], S["sid"], "今天天气怎么样？")["data"]["result"]
    return r["status"] == "rejected" and not r["articles"], f"状态 {r['status']}；引用 {len(r['articles'])} 条"


@case("F10", "智能咨询", "条文库中没有依据的问题", "判为依据不足，不硬凑条文，建议咨询律师或查阅专门规定")
def f10():
    r = ask(S["ut"], S["sid"], "公司不给交住房公积金怎么办？")["data"]["result"]
    return r["status"] == "insufficient" and not r["articles"], \
        f"分类 {r['category_name']}；状态 {r['status']}；最高相似度 {r.get('best_score')}（阈值 {r.get('threshold')}）"


@case("F11", "智能咨询", "低置信度问题由用户确认类别", "提示分类把握不大并给出候选类别；用户选定类别后在该类条文中重新检索")
def f11():
    r = ask(S["ut"], S["sid"], "快递丢了怎么赔")["data"]["result"]
    alt = r.get("alternatives", [])
    r2 = ask(S["ut"], S["sid"], "快递丢了怎么赔", category="consumer")["data"]["result"]
    return r["low_confidence"] and "consumer" in alt and r2["category"] == "consumer" and r2["forced_category"], \
        f"首次分类 {r['category_name']} 置信度 {r['confidence']:.3f}，候选 {alt}；指定“消费”后分类 {r2['category_name']}，检索范围 {r2['scope_size']} 条"


@case("F12", "智能咨询", "提问内容校验", "空问题、超过 500 字的问题被拒绝，不调用算法服务")
def f12():
    a = ask(S["ut"], S["sid"], "   ")
    b = ask(S["ut"], S["sid"], "工资" * 251)
    return not ok(a) and not ok(b), f"空问题 {a.get('code')}：{a.get('msg')}；502 字 {b.get('code')}：{b.get('msg')}"


@case("F13", "智能咨询", "会话记录保存、重命名与删除", "问答记录按顺序保存；会话标题可修改；删除后不再出现在会话列表")
def f13():
    msgs = call("GET", f"/consult/sessions/{S['sid']}/messages", S["ut"])["data"]
    tmp = call("POST", "/consult/sessions", S["ut"])["data"]["id"]
    ask(S["ut"], tmp, "离婚后孩子的抚养费怎么算？")
    rn = call("PUT", f"/consult/sessions/{tmp}", S["ut"], json={"title": "抚养费问题"})
    titles = {x["id"]: x["title"] for x in call("GET", "/consult/sessions", S["ut"])["data"]}
    dl = call("DELETE", f"/consult/sessions/{tmp}", S["ut"])
    left = {x["id"] for x in call("GET", "/consult/sessions", S["ut"])["data"]}
    return len(msgs) == 12 and titles.get(tmp) == "抚养费问题" and ok(dl) and tmp not in left, \
        f"会话内保存 {len(msgs)} 条消息（6 问 6 答）；重命名后标题“{titles.get(tmp)}”；删除后列表中{'仍有' if tmp in left else '已无'}该会话"


@case("F14", "智能咨询", "收藏与取消收藏答复", "收藏后出现在我的收藏中，取消后移除")
def f14():
    a = call("POST", f"/consult/messages/{S['msg_id']}/favorite", S["ut"])
    n1 = len(call("GET", "/consult/favorites", S["ut"])["data"])
    b = call("DELETE", f"/consult/messages/{S['msg_id']}/favorite", S["ut"])
    n2 = len(call("GET", "/consult/favorites", S["ut"])["data"])
    return ok(a) and ok(b) and n1 == 1 and n2 == 0, f"收藏后 {n1} 条，取消后 {n2} 条"


@case("F15", "智能咨询", "评价答复", "1~5 分评价成功；超出范围的分数和对用户提问的评价被拒绝")
def f15():
    a = call("POST", f"/consult/messages/{S['msg_id']}/feedback", S["ut"], json={"score": 5, "comment": "引用条文清楚"})
    b = call("POST", f"/consult/messages/{S['msg_id']}/feedback", S["ut"], json={"score": 6})
    user_msg = next(m for m in call("GET", f"/consult/sessions/{S['sid']}/messages", S["ut"])["data"] if m["role"] == "user")
    c = call("POST", f"/consult/messages/{user_msg['id']}/feedback", S["ut"], json={"score": 4})
    return ok(a) and not ok(b) and not ok(c), f"5 分 {a.get('code')}；6 分 {b.get('code')}：{b.get('msg')}；评价提问 {c.get('code')}：{c.get('msg')}"


# ---------------------------------------------------------------- 律师预约与转交
@case("F16", "律师预约", "预约律师并转交咨询记录", "预约创建成功，状态为待处理，并关联所选咨询会话")
def f16():
    S["lt"] = login("lawyer1", "123456")
    lawyers = call("GET", "/public/lawyers", params={"size": 100})["data"]["records"]
    S["lawyer1_id"] = next(x["id"] for x in lawyers if x["realName"].startswith("张律师"))
    j = call("POST", "/appointments", S["ut"], json={"lawyerId": S["lawyer1_id"], "question": "拖欠工资想申请劳动仲裁，请律师帮忙",
                                                    "sessionId": S["sid"]})
    mine = call("GET", "/appointments/my", S["ut"])["data"]
    a = mine[0] if mine else {}
    return ok(j) and a.get("sessionId") == S["sid"] and a.get("status") == 0, \
        f"预约返回 {j.get('code')}；状态 {a.get('status')}；关联会话“{a.get('sessionTitle')}”"


@case("F17", "律师预约", "转交他人的咨询记录", "被拒绝，提示咨询记录不存在")
def f17():
    other = f"t_other_{SFX}"
    call("POST", "/auth/register", json={"username": other, "password": "123456", "nickname": "其他用户"})
    ot = login(other, "123456")
    j = call("POST", "/appointments", ot, json={"lawyerId": S["lawyer1_id"], "question": "测试转交别人的记录", "sessionId": S["sid"]})
    return not ok(j), f"返回 {j.get('code')}：{j.get('msg')}"


@case("F18", "律师预约", "律师查看预约及转交的咨询记录", "律师端能看到预约，并能读取转交会话中的问答和系统答复")
def f18():
    lst = call("GET", "/lawyer/appointments", S["lt"])["data"]
    lst = lst["records"] if isinstance(lst, dict) else lst
    S["appt"] = next(x for x in lst if x.get("sessionId") == S["sid"])
    msgs = call("GET", f"/lawyer/appointments/{S['appt']['id']}/consult", S["lt"])["data"]
    answers = [m for m in msgs if m["role"] == "assistant"]
    return len(msgs) >= 2 and answers and answers[0].get("status"), \
        f"转交记录 {len(msgs)} 条消息，其中系统答复 {len(answers)} 条（首条状态 {answers[0].get('status') if answers else '-'}）"


@case("F19", "律师预约", "律师处理预约", "可以接受并回复、标记完成；已完成的预约不能再拒绝")
def f19():
    aid = S["appt"]["id"]
    a = call("PUT", f"/lawyer/appointments/{aid}", S["lt"], json={"status": 1, "reply": "已收到，请准备劳动合同和工资流水。"})
    b = call("PUT", f"/lawyer/appointments/{aid}", S["lt"], json={"status": 3, "reply": "已协助提交仲裁申请。"})
    c = call("PUT", f"/lawyer/appointments/{aid}", S["lt"], json={"status": 2})
    st = next(x for x in call("GET", "/appointments/my", S["ut"])["data"] if x["id"] == aid)
    return ok(a) and ok(b) and not ok(c) and st["status"] == 3, \
        f"接受 {a.get('code')}；完成 {b.get('code')}；完成后拒绝 {c.get('code')}：{c.get('msg')}；用户端状态 {st['status']}，回复“{st.get('reply')}”"


@case("F20", "律师预约", "其他律师读取转交记录", "被拒绝，只有被预约的律师能查看")
def f20():
    j = call("GET", f"/lawyer/appointments/{S['appt']['id']}/consult", S["lt2"])
    return not ok(j), f"返回 {j.get('code')}：{j.get('msg')}"


# ---------------------------------------------------------------- 法条库
@case("F21", "法条库", "按类别和关键词检索条文", "劳动类返回 259 条；关键词“试用期”能检索到相关条文")
def f21():
    a = call("GET", "/public/laws", params={"category": "labor", "size": 5})["data"]
    b = call("GET", "/public/laws", params={"keyword": "试用期", "size": 5})["data"]
    return a["total"] == 259 and b["total"] > 0, f"劳动类 {a['total']} 条；“试用期” {b['total']} 条，如 {b['records'][0]['lawName']}{b['records'][0]['articleNo']}"


def wait_corpus(size, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        h = call("GET", "/admin/qa/health", S["at"]).get("data") or {}
        if h.get("corpus_size") == size:
            return h
        time.sleep(0.5)
    return None


@case("F22", "法条库", "新增条文后问答索引自动重建",
      "“第100条”统一保存为“第一百条”并自动标为劳动类；后台重建索引后，相关问题能检索到这条新条文")
def f22():
    S["base_size"] = (call("GET", "/admin/qa/health", S["at"])["data"] or {}).get("corpus_size")
    j = call("POST", "/admin/laws", S["at"], json={"lawName": "中华人民共和国劳动合同法", "chapter": "第八章 附则",
                                                   "articleNo": "第100条",
                                                   "content": "（系统测试条文）用人单位安排劳动者从事潜水作业的，应当为劳动者配备合格的潜水装备。"})
    rows = call("GET", "/admin/laws", S["at"], params={"keyword": "潜水装备", "size": 5})["data"]["records"]
    S["law_id"] = rows[0]["id"] if rows else None
    h = wait_corpus(S["base_size"] + 1)
    r = call("POST", "/admin/qa/debug", S["at"], json={"question": "公司让我潜水作业却不给潜水装备怎么办"})["data"]
    top = r["articles"][0] if r.get("articles") else {}
    return ok(j) and rows and rows[0]["articleNo"] == "第一百条" and rows[0]["category"] == "labor" and h \
        and top.get("num") == 100, \
        f"保存为 {rows[0]['articleNo'] if rows else '-'}（类别 {rows[0]['category'] if rows else '-'}）；索引条文数 {S['base_size']}→{h.get('corpus_size') if h else '未更新'}；检索首条 {top.get('law_short')}{top.get('article_no')}（{top.get('score')}）"


@case("F23", "法条库", "条号查重与格式校验", "同一法律重复条号、格式错误或超出范围的条号均被拒绝并给出提示")
def f23():
    def post(no):
        return call("POST", "/admin/laws", S["at"], json={"lawName": "中华人民共和国劳动合同法", "chapter": "第八章 附则",
                                                          "articleNo": no, "content": "校验测试"})
    a, b, c = post("第一百条"), post("第一百A条"), post("第99999999999条")
    return not ok(a) and not ok(b) and c.get("code") == 400, \
        f"重复 {a.get('code')}：{a.get('msg')}；“第一百A条” {b.get('code')}：{b.get('msg')}；“第99999999999条” {c.get('code')}：{c.get('msg')}"


@case("F24", "法条库", "删除条文后索引同步", "删除成功；索引条文数恢复，问题不再检索到该条文")
def f24():
    j = call("DELETE", f"/admin/laws/{S['law_id']}", S["at"])
    h = wait_corpus(S["base_size"])
    r = call("POST", "/admin/qa/debug", S["at"], json={"question": "公司让我潜水作业却不给潜水装备怎么办"})["data"]
    nums = [a.get("num") for a in r.get("articles", [])]
    return ok(j) and h and 100 not in nums, f"删除 {j.get('code')}；索引条文数 {h.get('corpus_size') if h else '未更新'}；检索结果{'仍含' if 100 in nums else '不含'}该条文"


# ---------------------------------------------------------------- 系统管理
@case("F25", "系统管理", "禁用与启用用户", "禁用后该用户无法登录；重新启用后恢复")
def f25():
    users = call("GET", "/admin/users", S["at"], params={"keyword": S["user"]})["data"]["records"]
    uid = users[0]["id"]
    a = call("PUT", f"/admin/users/{uid}/status", S["at"], json={"status": 0})
    bad = call("POST", "/auth/login", json={"username": S["user"], "password": "123456"})
    b = call("PUT", f"/admin/users/{uid}/status", S["at"], json={"status": 1})
    good = login(S["user"], "123456")
    return ok(a) and not ok(bad) and ok(b) and good, f"禁用后登录 {bad.get('code')}：{bad.get('msg')}；启用后登录{'成功' if good else '失败'}"


@case("F26", "系统管理", "发布与删除公告", "发布后首页公告列表可见，删除后消失")
def f26():
    title = f"系统测试公告{SFX}"
    a = call("POST", "/admin/notices", S["at"], json={"title": title, "content": "测试内容"})
    seen = [x for x in call("GET", "/public/notices")["data"] if x["title"] == title]
    d = call("DELETE", f"/admin/notices/{seen[0]['id']}", S["at"]) if seen else {}
    gone = not [x for x in call("GET", "/public/notices")["data"] if x["title"] == title]
    return ok(a) and seen and ok(d) and gone, f"发布 {a.get('code')}；公开列表{'可见' if seen else '不可见'}；删除后{'已消失' if gone else '仍在'}"


@case("F27", "系统管理", "数据统计", "返回用户数、提问数、问题类别分布、答复状态分布和平均耗时")
def f27():
    d = call("GET", "/admin/stats", S["at"])["data"]
    cat = d.get("categoryDistribution")
    st = d.get("statusDistribution")
    return cat and st and d.get("avgAlgoMs") is not None, f"类别分布 {cat}；状态分布 {st}；算法平均耗时 {d.get('avgAlgoMs')} ms"


@case("F28", "系统管理", "查看咨询记录", "列表显示问题、分类结果、答复状态、引用条文和耗时")
def f28():
    rec = call("GET", "/admin/consults", S["at"], params={"size": 5})["data"]["records"]
    r = rec[0] if rec else {}
    keys = ("category", "status", "citations", "algoMs")
    return rec and all(k in r for k in keys), f"共 {len(rec)} 条（第一页）；首条 状态 {r.get('status')}，类别 {r.get('category')}，引用 {r.get('citations')}，算法耗时 {r.get('algoMs')} ms"


@case("F29", "系统管理", "算法调试", "返回分词与扩展结果、各类后验概率、检索得分和每个词的贡献")
def f29():
    r = call("POST", "/admin/qa/debug", S["at"], json={"question": "试用期被辞退有补偿吗"})["data"]
    probs = r.get("probabilities") or []
    a0 = (r.get("articles") or [{}])[0]
    return r.get("tokens") and len(probs) == 5 and a0.get("contrib"), \
        f"分词 {r.get('tokens')}；后验最高 {probs[0]['name']} {probs[0]['p']:.3f}；首条 {a0.get('law_short')}{a0.get('article_no')} 贡献词 {[c[0] for c in a0.get('contrib', [])][:3]}"


@case("F30", "系统管理", "模型信息、评估报告与手动重建", "返回各类条文数和先验概率、最近一次测试集评估结果；手动重建成功")
def f30():
    info = call("GET", "/admin/qa/info", S["at"])["data"]
    ev = call("GET", "/admin/qa/eval", S["at"])["data"]
    t = time.perf_counter()
    rb = call("POST", "/admin/qa/rebuild", S["at"])
    ms = (time.perf_counter() - t) * 1000
    return info and ev and ok(rb), f"模型信息字段 {list(info.keys())[:5]}…；评估报告时间 {ev.get('time')}；手动重建 {rb.get('code')}，耗时 {ms:.0f} ms"


# ---------------------------------------------------------------- 性能测试
def pct(values, p):
    v = sorted(values)
    k = (len(v) - 1) * p
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def summary(values):
    return {"n": len(values), "avg": round(statistics.mean(values), 2), "p50": round(pct(values, 0.5), 2),
            "p90": round(pct(values, 0.9), 2), "max": round(max(values), 2)}


def load_questions():
    with open(TESTSET, encoding="utf-8") as f:
        return [r["question"] for r in csv.DictReader(f)]


def warmup(token, questions, n=400, workers=10):
    """预热：后端刚启动时 JVM 尚未完成即时编译，先提问若干次再计时（预热结果不计入统计）。"""
    sids = [call("POST", "/consult/sessions", token)["data"]["id"] for _ in range(workers)]

    def worker(i):
        for k in range(n // workers):
            ask(token, sids[i], questions[(i * 7 + k) % len(questions)])
    with cf.ThreadPoolExecutor(workers) as ex:
        list(ex.map(worker, range(workers)))


def perf_sequential(token, questions):
    """逐条提问：客户端端到端耗时、后端记录的耗时（含调用算法服务）、算法耗时；另直接调用算法服务对比。"""
    sid = call("POST", "/consult/sessions", token)["data"]["id"]
    client, server, algo, direct = [], [], [], []
    for q in questions:
        t = time.perf_counter()
        j = ask(token, sid, q)
        client.append((time.perf_counter() - t) * 1000)
        server.append(j["data"]["responseMs"])
        algo.append(j["data"]["result"]["timings_ms"]["total"])
    for q in questions:
        t = time.perf_counter()
        http().post(QA + "/qa/ask", json={"question": q}, timeout=30).raise_for_status()
        direct.append((time.perf_counter() - t) * 1000)
    return {"client_ms": summary(client), "backend_ms": summary(server), "qa_http_ms": summary(direct),
            "algo_ms": summary(algo)}


def perf_concurrency(token, questions, levels=(1, 5, 10, 20, 50), per_worker=20):
    """并发提问：每个并发用户使用独立会话连续提问 per_worker 次。"""
    out = []
    for n in levels:
        sids = [call("POST", "/consult/sessions", token)["data"]["id"] for _ in range(n)]

        def worker(i):
            lat, err = [], []
            for k in range(per_worker):
                q = questions[(i * per_worker + k) % len(questions)]
                t = time.perf_counter()
                try:
                    j = ask(token, sids[i], q)
                    if not ok(j):
                        err.append(f"{j.get('code')} {j.get('msg')}")
                except requests.RequestException as e:
                    err.append(f"{type(e).__name__}: {str(e)[:120]}")
                lat.append((time.perf_counter() - t) * 1000)
            return lat, err
        t0 = time.perf_counter()
        with cf.ThreadPoolExecutor(n) as ex:
            res = list(ex.map(worker, range(n)))
        wall = time.perf_counter() - t0
        lat = [x for r in res for x in r[0]]
        err_msgs = [m for r in res for m in r[1]]
        errs = len(err_msgs)
        out.append({"users": n, "requests": len(lat), "errors": errs, "throughput": round(len(lat) / wall, 1),
                    **{k: v for k, v in summary(lat).items() if k != "n"}, "error_samples": sorted(set(err_msgs))[:5]})
        print(f"  并发 {n:>3}：{len(lat)} 次，失败 {errs}，吞吐 {len(lat) / wall:.1f} 次/秒，平均 {statistics.mean(lat):.1f} ms",
              sorted(set(err_msgs))[:3])
    return out


def perf_rebuild(token, times=3):
    ms = []
    for _ in range(times):
        t = time.perf_counter()
        call("POST", "/admin/qa/rebuild", token)
        ms.append((time.perf_counter() - t) * 1000)
    return summary(ms)


def environment():
    def ps(cmd):
        try:
            return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True,
                                  timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    java = ""
    java_bin = os.path.join(os.environ["JAVA_HOME"], "bin", "java") if os.getenv("JAVA_HOME") else "java"
    try:
        java = subprocess.run([java_bin, "-version"], capture_output=True, text=True, timeout=20).stderr.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    return {"os": ps("(Get-CimInstance Win32_OperatingSystem).Caption") or platform.platform(),
            "cpu": ps("(Get-CimInstance Win32_Processor).Name"),
            "cores": ps("(Get-CimInstance Win32_Processor).NumberOfLogicalProcessors"),
            "memory_gb": ps("[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)"),
            "python": platform.python_version(), "java": java}


# ---------------------------------------------------------------- 输出
def write_markdown(res, path):
    lines = [f"# 系统测试结果（{res['time']}）", "", "运行脚本：`测试/系统测试.py`；环境：" +
             f"{res['env']['os']}，{res['env']['cpu']}（{res['env']['cores']} 线程），内存 {res['env']['memory_gb']} GB，"
             f"Python {res['env']['python']}，{res['env']['java']}。后端使用 dev 配置（H2 内存数据库）。", "",
             "## 功能测试", "", "| 编号 | 模块 | 测试内容 | 预期结果 | 实际结果 | 结论 |", "|---|---|---|---|---|---|"]
    for c in res["cases"]:
        lines.append(f"| {c['id']} | {c['module']} | {c['name']} | {c['expected']} | {c['actual']} | {'通过' if c['passed'] else '未通过'} |")
    passed = sum(c["passed"] for c in res["cases"])
    lines += ["", f"共 {len(res['cases'])} 项，通过 {passed} 项。", ""]
    p = res.get("performance")
    if p:
        names = {"client_ms": "客户端端到端（经后端）", "backend_ms": "后端调用算法服务（含 HTTP 与 JSON 解析）",
                 "qa_http_ms": "直接调用算法服务（HTTP）", "algo_ms": "算法本身（预处理+分类+检索+组装）"}
        lines += ["## 响应时间（预热 400 次后，测试集 40 题逐条提问，单位 ms）", "", "| 测量点 | 平均 | 中位数 | P90 | 最大 |", "|---|---|---|---|---|"]
        for k, label in names.items():
            s = p["sequential"][k]
            lines.append(f"| {label} | {s['avg']} | {s['p50']} | {s['p90']} | {s['max']} |")
        lines += ["", "## 并发测试（每个并发用户独立会话，连续提问 20 次）", "",
                  "| 并发用户数 | 请求数 | 失败数 | 吞吐量（次/秒） | 平均（ms） | P90（ms） | 最大（ms） |", "|---|---|---|---|---|---|---|"]
        for r in p["concurrency"]:
            lines.append(f"| {r['users']} | {r['requests']} | {r['errors']} | {r['throughput']} | {r['avg']} | {r['p90']} | {r['max']} |")
        rb = p["rebuild_ms"]
        lines += ["", f"## 索引重建", "", f"全量 {res.get('corpus_size')} 条条文重建（重新分词、训练分类器、建五个类内索引），"
                  f"经后端触发 {rb['n']} 次：平均 {rb['avg']} ms，最大 {rb['max']} ms。", ""]
    if res.get("outage"):
        o = res["outage"]
        lines += ["## 算法服务不可用", "", f"{o['time']} 停止算法服务后提问：返回 {o['code']}，提示“{o['msg']}”；"
                  f"会话中{'没有' if o['saved'] == 0 else '多了'}未答复的提问记录。", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outage", action="store_true", help="只测算法服务不可用（先停掉算法服务）")
    ap.add_argument("--no-perf", action="store_true", help="只做功能测试")
    args = ap.parse_args()
    out_json = os.path.join(HERE, "系统测试结果.json")
    out_md = os.path.join(HERE, "系统测试结果.md")
    if args.outage:
        with open(out_json, encoding="utf-8") as f:
            res = json.load(f)
        name = f"t_outage_{SFX}"
        call("POST", "/auth/register", json={"username": name, "password": "123456", "nickname": "故障测试"})
        ut = login(name, "123456")
        sid = call("POST", "/consult/sessions", ut)["data"]["id"]
        j = ask(ut, sid, "公司拖欠工资怎么办？")
        saved = len(call("GET", f"/consult/sessions/{sid}/messages", ut)["data"])
        res["outage"] = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "code": j.get("code"), "msg": j.get("msg"), "saved": saved}
        print(res["outage"])
    else:
        res = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "env": environment(), "cases": []}
        for c in CASES:
            try:
                passed, actual = c["fn"]()
            except Exception as e:  # 用例内部出错按未通过记录
                passed, actual = False, f"执行出错：{type(e).__name__} {e}"
            res["cases"].append({k: c[k] for k in ("id", "module", "name", "expected")} | {"passed": bool(passed), "actual": actual})
            print(f"{c['id']} {'通过  ' if passed else '未通过'} {c['name']}：{actual}")
        if not args.no_perf:
            print("性能测试……")
            qs = load_questions()
            at = S.get("at") or login("admin", "admin123")
            perf_user = f"t_perf_{SFX}"
            call("POST", "/auth/register", json={"username": perf_user, "password": "123456", "nickname": "性能测试"})
            ut = login(perf_user, "123456")
            res["corpus_size"] = (call("GET", "/admin/qa/health", at)["data"] or {}).get("corpus_size")
            warmup(ut, qs)
            res["performance"] = {"sequential": perf_sequential(ut, qs), "concurrency": perf_concurrency(ut, qs),
                                  "rebuild_ms": perf_rebuild(at)}
            print(json.dumps(res["performance"]["sequential"], ensure_ascii=False))
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    write_markdown(res, out_md)
    print("已写入", out_md)


if __name__ == "__main__":
    main()
