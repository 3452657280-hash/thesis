"""演示数据：用演示账号把测试集里的问题问一遍，生成会话、预约和转交记录，便于演示和截图。

dev 配置用的是 H2 内存数据库，后端每次重启数据都会清空；答辩演示前启动系统后运行一次即可。
脚本只通过接口操作（与在页面上操作等价），不直接写数据库；不生成评分（评分应由真实使用者给出）。

用法（在 code/qa-engine 的虚拟环境里运行）：python 测试/演示数据.py
"""
import csv
import os

import requests

BASE = os.getenv("API_BASE", "http://127.0.0.1:8080/api")
HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.join(HERE, "..", "code", "qa-engine", "eval")
http = requests.Session()


def call(method, path, token=None, **kw):
    headers = {"Authorization": "Bearer " + token} if token else {}
    j = http.request(method, BASE + path, headers=headers, timeout=60, **kw).json()
    if j.get("code") != 200:
        raise RuntimeError(f"{method} {path} 失败：{j}")
    return j.get("data")


def login(username, password):
    return call("POST", "/auth/login", json={"username": username, "password": password})["token"]


def new_session(token):
    return call("POST", "/consult/sessions", token)["id"]


def ask(token, sid, question, category=None):
    body = {"content": question}
    if category:
        body["category"] = category
    return call("POST", f"/consult/sessions/{sid}/ask", token, json=body)["result"]


def main():
    with open(os.path.join(EVAL, "testset.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with open(os.path.join(EVAL, "nonlegal_test.csv"), encoding="utf-8") as f:
        nonlegal = [r["question"] for r in csv.DictReader(f)]
    ut = login("user1", "123456")
    sessions = {}
    # 每类 8 题，按顺序两题一组放进同一个会话，模拟"先问一个问题再追问"
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r["question"])
    for cat, qs in by_cat.items():
        for i in range(0, len(qs), 2):
            sid = new_session(ut)
            for q in qs[i:i + 2]:
                r = ask(ut, sid, q)
                print(f"[{r['category_name']}] {r['status']:<12} {q}")
            sessions.setdefault(cat, []).append(sid)
    # 非法律问题
    sid = new_session(ut)
    for q in nonlegal[:3]:
        r = ask(ut, sid, q)
        print(f"[-] {r['status']:<12} {q}")
    # 低置信度问题：先由系统判断，再由用户指定类别重新检索
    sid = new_session(ut)
    r = ask(ut, sid, "快递丢了怎么赔")
    print(f"[{r['category_name']}] 置信度 {r['confidence']:.3f}，候选 {r.get('alternatives')}")
    r = ask(ut, sid, "快递丢了怎么赔", category="consumer")
    print(f"[{r['category_name']}] 用户指定类别后重新检索")
    # 条文库没有依据的问题
    sid = new_session(ut)
    r = ask(ut, sid, "公司不给交住房公积金怎么办？")
    print(f"[{r['category_name']}] {r['status']}")

    # 预约律师并转交咨询记录：一条已被律师接受并回复，一条待处理
    lawyers = call("GET", "/public/lawyers", params={"size": 50})["records"]
    lawyer_id = next(x["id"] for x in lawyers if x["realName"].startswith("张律师"))
    call("POST", "/appointments", ut, json={"lawyerId": lawyer_id, "sessionId": sessions["labor"][0],
                                           "question": "公司三个月没发工资，想申请劳动仲裁，希望律师帮忙看看需要准备哪些材料。"})
    call("POST", "/appointments", ut, json={"lawyerId": lawyer_id, "sessionId": sessions["traffic"][0],
                                           "question": "被车撞伤后对方保险公司赔偿太少，想请律师评估能否起诉。"})
    lt = login("lawyer1", "123456")
    received = call("GET", "/lawyer/appointments", lt)
    received = received["records"] if isinstance(received, dict) else received
    first = min(received, key=lambda a: a["id"])
    call("PUT", f"/lawyer/appointments/{first['id']}", lt,
         json={"status": 1, "reply": "已看过您转交的咨询记录。请准备劳动合同、工资流水和考勤记录，我们约时间详细沟通。"})
    print("预约 2 条（1 条已接受并回复，1 条待处理）")


if __name__ == "__main__":
    main()
