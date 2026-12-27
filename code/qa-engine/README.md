# qa-engine：法律问答算法模块

本模块是系统的核心：对用户问题做分词与同义词扩展，用多项式朴素贝叶斯判断纠纷类别，在该类条文中用 TF-IDF 余弦相似度检索相关法条，再按“问题分析、法律依据、处理建议、风险提示”组装答复。
IDF、TF-IDF 向量、余弦相似度、朴素贝叶斯（拉普拉斯平滑、对数概率）和 BM25 对照方法都是自己实现的，不依赖 scikit-learn 等机器学习库；第三方库只用了 jieba（分词）和 FastAPI/uvicorn（对外提供 HTTP 接口）。

## 目录

```
qa/
  text.py        预处理：jieba 分词（关闭 HMM）+ 法律术语词典 + 停用词 + 同义词扩展 + 搜索引擎模式子词 + 低频短语拆分
  nb.py          多项式朴素贝叶斯：训练（词频统计、拉普拉斯平滑、先验）与预测（对数后验 → softmax 归一化）
  retrieval.py   TF-IDF（类内 IDF、亚线性词频、枢轴长度归一化）+ 余弦相似度；BM25 与关键词匹配作为对照
  engine.py      整条流程：预处理 → 判断是否超出范围 → 分类 → 类内检索 → 阈值判断 → 组装答复；默认参数 DEFAULT_CONFIG
  answer.py      四段式答复（只使用检索到的条文原文和预先写好的类别模板）
  categories.py  五个类别（劳动、消费、合同借贷、交通事故、婚姻家庭）及条文 → 类别的映射规则
  polish.py      可选的大模型润色（默认关闭），润色后校验条文引用，不通过就退回模板答复
service/app.py   FastAPI 服务：/qa/ask、/qa/classify、/model/info、/model/rebuild、/eval/latest、/health
data/
  raw/           国家法律法规数据库下载的六部法律官方 Word 原文 + 下载记录
  corpus/        整理后的条文库 articles.json（1706 条）及逐条文本
  dict/          legal_terms.txt 法律术语词典、synonyms.txt 口语→条文用语同义词表、stopwords.txt 停用词
  train/         questions.csv 训练问题（五类各 40 题）、nonlegal_dev.csv 非法律问题（开发用）
  dev/           三个开发集（调参只用开发集）
eval/            testset.csv 测试集（40 题）、nonlegal_test.csv（10 题）、评估脚本与结果
scripts/         fetch_laws.py 下载原文、build_corpus.py 生成条文库和 SQL、make_testset.py 抽取测试集
tests/           单元测试（用可手算的小例子核对公式实现）
```

## 运行

```powershell
cd code\qa-engine
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

.venv\Scripts\python -m pytest -q tests                                   # 单元测试
.venv\Scripts\python -m uvicorn service.app:app --host 127.0.0.1 --port 8090   # 启动服务
```

环境变量（都可不设）：`QA_SERVICE_TOKEN` 调用令牌；`QA_POLISH_ENABLED=true` 开启润色，同时需要 `LLM_BASE_URL`、`LLM_MODEL`、`LLM_API_KEY`（密钥不要写进代码和文档）。

## 评估

```powershell
.venv\Scripts\python eval\cv_classify.py          # 分类器 5 折交叉验证（只用训练问题）
.venv\Scripts\python eval\tune.py                 # 开发集上比较检索参数
.venv\Scripts\python eval\tune.py threshold       # 开发集上比较相似度阈值
.venv\Scripts\python eval\evaluate.py --set dev   # 开发集评估（dev / dev2 / dev3）
.venv\Scripts\python eval\final_report.py         # 测试集最终评估，结果写入 eval\results\test_report_<时间>.json
```

测试集只用于最终评估，参数都在开发集上确定。`eval/results/` 下保存了各版本的测试集结果（v1、v2、v3_pre 子目录为历史版本）和开发集表格 `dev_tables_v3.txt`。

## 默认参数（engine.py 的 DEFAULT_CONFIG）

| 参数 | 值 | 含义 |
|---|---|---|
| alpha | 1.0 | 拉普拉斯平滑系数 |
| prior | empirical | 先验概率按训练样本比例 |
| article_samples | max | 每类条文过采样到最大类的条文数（538），每条至少出现一次 |
| question_weight | 4 | 训练问题样本的重复次数 |
| idf_scope | class | IDF 在类内统计 |
| sublinear_tf | true | 词频取 1 + log(tf) |
| pivot_slope | 0.3 | 枢轴长度归一化斜率 |
| threshold | 0.15 | 余弦相似度阈值，低于阈值的条文不引用；全部低于阈值时答复“依据不足” |
| low_confidence | 0.6 | 最高后验概率低于该值时提示用户确认类别 |
| top_k | 5 | 最多引用的条文数 |
| search_mode / subword_min_freq | true / 100 | 三字及以上的词补充词频不低于 100 的二字、三字子词 |
| lowfreq_split | 20 | 问题中 jieba 词频低于 20 的非法律短语逐字检查同义词触发词 |
