"""大模型润色模块（可选，默认关闭）。

只做一件事：把四段式模板答复改写得更通顺。为防止模型改动法律依据，润色结果要通过两项检查：
    1. 模板答复里的每一个"《法律名称》第X条"在润色结果中都还在；
    2. 润色结果没有出现模板答复之外的新条号。
任何一项不通过、接口超时或报错，都直接返回模板答复，不影响主流程。

接口采用 OpenAI 兼容的 Chat Completions 格式，地址、模型和密钥从环境变量读取：
    LLM_BASE_URL  例如 https://api.deepseek.com/v1
    LLM_MODEL     例如 deepseek-chat
    LLM_API_KEY   密钥（不要写进代码和文档）
"""
import json
import os
import re
import urllib.error
import urllib.request

CITE = re.compile(r"《[^》]{2,40}》第[一二三四五六七八九十百千零〇]+条")

PROMPT = (
    "你是法律咨询答复的文字编辑。下面是一份按“问题分析、法律依据、处理建议、风险提示”四段生成的答复。"
    "请只调整语句使其通顺自然，必须保留四个小标题和全部条文引用（书名号里的法律名称与条号一字不改），"
    "不得增加新的法律依据、条号、金额、期限或结论，不得删除风险提示和免责声明。直接输出改写后的答复。"
)


class Polisher:
    def __init__(self, base_url=None, model=None, api_key=None, timeout=20):
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", "")).rstrip("/")
        self.model = model or os.getenv("LLM_MODEL", "")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.timeout = timeout

    @property
    def available(self):
        return bool(self.base_url and self.model and self.api_key)

    def chat(self, system, user):
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.2,
        }).encode("utf-8")
        req = urllib.request.Request(self.base_url + "/chat/completions", data=body, method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()

    @staticmethod
    def check(template: str, polished: str):
        """返回 (是否通过, 原因)。"""
        before = set(CITE.findall(template))
        after = set(CITE.findall(polished))
        missing = before - after
        extra = after - before
        if missing:
            return False, f"润色结果丢失了条文引用：{'、'.join(sorted(missing))}"
        if extra:
            return False, f"润色结果出现了模板之外的条号：{'、'.join(sorted(extra))}"
        for head in ("问题分析", "法律依据", "处理建议", "风险提示"):
            if head not in polished:
                return False, f"润色结果缺少“{head}”部分"
        return True, ""

    def polish(self, template: str, citations=None):
        """返回 (文本, 是否采用润色结果, 错误信息)。失败时文本为模板原文。"""
        if not self.available:
            return template, False, "未配置大模型接口"
        try:
            text = self.chat(PROMPT, template)
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as e:
            return template, False, f"大模型接口调用失败：{type(e).__name__}"
        ok, why = self.check(template, text)
        return (text, True, "") if ok else (template, False, why)
