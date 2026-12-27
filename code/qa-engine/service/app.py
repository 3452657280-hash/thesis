"""问答算法服务（FastAPI）。业务系统（Spring Boot）通过这些内部接口调用算法模块。

启动：  .venv\\Scripts\\python -m uvicorn service.app:app --port 8090
接口：
    GET  /health                 健康检查
    POST /qa/ask                 问答：分类 + 检索 + 四段式答复
    POST /qa/classify            只做分类，返回各类别后验概率（后台调试用）
    GET  /model/info             模型信息：条文数、词表大小、各类训练样本数与先验、区分度最高的词
    POST /model/rebuild          用业务库中的最新条文重建索引并重新训练（法条维护后调用）
    GET  /eval/latest            最近一次测试集评估结果（后台"算法评估"页展示）
"""
import glob
import json
import os
import sys
import threading
import time
from typing import List, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from qa.categories import CATEGORY_BY_CODE, article_from_row  # noqa: E402
from qa.engine import QAEngine  # noqa: E402
from qa.polish import Polisher  # noqa: E402

TOKEN = os.getenv("QA_SERVICE_TOKEN", "")  # 设置后，调用方须在请求头 X-Service-Token 中携带
POLISH_ENABLED = os.getenv("QA_POLISH_ENABLED", "false").lower() == "true"

app = FastAPI(title="法律问答算法服务", version="1.0")
engine = QAEngine()
polisher = Polisher()
lock = threading.RLock()


def auth(token: Optional[str]):
    if TOKEN and token != TOKEN:
        raise HTTPException(status_code=401, detail="服务令牌无效")


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    category: Optional[str] = Field(None, description="用户手动指定的类别 code；为空时由分类器判断")
    top_k: int = Field(5, ge=1, le=10)
    polish: bool = Field(False, description="是否调用大模型润色（还需服务端开启 QA_POLISH_ENABLED）")


class ArticleIn(BaseModel):
    law: str
    article_no: str
    num: int
    chapter: str = ""
    text: str
    category: Optional[str] = None


class RebuildRequest(BaseModel):
    articles: List[ArticleIn]


@app.get("/health")
def health():
    return {"status": "UP", "corpus_size": len(engine.articles), "updated_at": engine.updated_at,
            "polish_available": POLISH_ENABLED and polisher.available}


@app.post("/qa/ask")
def ask(req: AskRequest, x_service_token: Optional[str] = Header(None)):
    auth(x_service_token)
    if req.category and req.category not in CATEGORY_BY_CODE:
        raise HTTPException(status_code=400, detail=f"未知类别：{req.category}")
    with lock:
        use = POLISH_ENABLED and req.polish
        return engine.ask(req.question.strip(), category=req.category, top_k=req.top_k,
                          polish=use, polisher=polisher if use else None)


@app.post("/qa/classify")
def classify(req: AskRequest, x_service_token: Optional[str] = Header(None)):
    auth(x_service_token)
    with lock:
        tk = engine.pre.process(req.question)
        ranked, known = engine.classify(tk.terms)
    return {"tokens": tk.tokens, "expanded": tk.expanded, "domain_terms": tk.domain, "known_terms": known,
            "probabilities": [{"category": c, "name": CATEGORY_BY_CODE[c].name, "p": p} for c, p in ranked]}


@app.get("/model/info")
def info(x_service_token: Optional[str] = Header(None)):
    auth(x_service_token)
    with lock:
        return engine.info()


@app.post("/model/rebuild")
def rebuild(req: RebuildRequest, x_service_token: Optional[str] = Header(None)):
    """业务系统把 law_article 表的全部条文推送过来，拆回编、分编、章、节（缺类别时按规则补标签）后重建。"""
    auth(x_service_token)
    if not req.articles:
        raise HTTPException(status_code=400, detail="条文列表为空")
    arts = [article_from_row(a.law, a.article_no, a.num, a.chapter, a.text, a.category) for a in req.articles]
    t0 = time.perf_counter()
    with lock:
        engine.build(arts)
    return {"corpus_size": len(arts), "vocab_size": len(engine.nb.vocab), "updated_at": engine.updated_at,
            "rebuild_ms": round((time.perf_counter() - t0) * 1000, 1)}


@app.get("/eval/latest")
def latest_eval(x_service_token: Optional[str] = Header(None)):
    auth(x_service_token)
    files = sorted(glob.glob(os.path.join(ROOT, "eval", "results", "test_report*.json")))
    if not files:
        raise HTTPException(status_code=404, detail="还没有评估结果，请先运行 eval/final_report.py")
    with open(files[-1], encoding="utf-8") as f:
        return json.load(f)
