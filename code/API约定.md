# 接口约定（v2，2026-12-27）

系统由三部分组成：前端（Vue，端口 5180）→ 业务后端（Spring Boot，端口 8080）→ 问答算法服务（FastAPI，端口 8090）。
浏览器只访问后端；后端通过 HTTP 调用算法服务，算法服务不对浏览器开放（只监听 127.0.0.1）。

- 后端统一前缀 `/api`；前端开发服务器 5180，Vite 代理 `/api` → `http://localhost:8080`。
- 统一响应：`{ "code": 200, "msg": "success", "data": ... }`。业务错误时 code ≠ 200，msg 为中文提示。未登录返回 HTTP 401，权限不足返回 HTTP 403。
- 鉴权：请求头 `Authorization: Bearer <jwt>`。JWT 载荷包含 `uid`、`role`，有效期 24 小时。
- 角色：`USER`（咨询用户）/ `LAWYER`（律师）/ `ADMIN`（管理员）。路径规则：
  - `/api/admin/**` 只允许 ADMIN；
  - `/api/lawyer/**` 只允许 LAWYER；
  - `/api/auth/**` 以及 GET 方式的 `/api/public/**` 不需要登录；
  - 其余接口登录后即可访问。
- 分页参数：`page`（从 1 开始）、`size`。分页返回：`{ "records": [], "total": n }`。
- 类别 code：`labor` 劳动、`consumer` 消费、`contract` 合同借贷、`traffic` 交通事故、`family` 婚姻家庭。

## 一、业务后端（8080）

### 认证
| 方法 | 路径 | 请求 | 返回 data |
|---|---|---|---|
| POST | /api/auth/register | {username, password, nickname, phone, role: USER\|LAWYER} | null |
| POST | /api/auth/login | {username, password} | {token, user:{id,username,nickname,role}} |
| GET | /api/user/me | - | 用户信息 |
| PUT | /api/user/me | {nickname, phone, email} | null |
| PUT | /api/user/password | {oldPassword, newPassword} | null |

### 智能咨询
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/consult/options | {polishEnabled, categories:{code:名称}}，前端据此决定是否显示“大模型润色”开关 |
| GET | /api/consult/sessions | 当前用户的会话列表（含最近一次答复的类别），按 update_time 倒序 |
| POST | /api/consult/sessions | 新建会话 → {id, title} |
| PUT | /api/consult/sessions/{id} | {title} 重命名会话 |
| DELETE | /api/consult/sessions/{id} | 删除会话（级联删除消息） |
| GET | /api/consult/sessions/{id}/messages | 消息列表（按时间正序）；系统答复带 status、category、confidence、citations、resultJson、responseMs、algoMs、myScore |
| POST | /api/consult/sessions/{id}/ask | 提问，见下 |

`POST /api/consult/sessions/{id}/ask` 请求体：`{content, category?, polish?}`。
- `content` 1~500 字；`category` 为空时由分类器判断，低置信度时前端让用户选定类别后带上它重新提问；`polish` 仅在后端开启润色时生效。
- 返回：`{userMessageId, messageId, responseMs, result}`，`result` 即算法服务 `/qa/ask` 的返回（见第二节）。
- 同一会话上一条问题未处理完时返回“上一条问题还在处理，请稍候”；算法服务不可用时返回 503“问答服务暂不可用，请确认算法服务已启动”，此时不保存提问。
- 会话首次提问时，用问题前 20 个字作为会话标题。

### 收藏与评价
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/consult/messages/{id}/favorite | 收藏（重复收藏直接忽略） |
| DELETE | /api/consult/messages/{id}/favorite | 取消收藏 |
| GET | /api/consult/favorites | 收藏列表：{messageId, content, sessionId, createTime} |
| POST | /api/consult/messages/{id}/feedback | {score:1-5, comment}；只能评价系统答复 |

### 公开接口
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/public/laws?keyword=&lawName=&category=&page=&size= | 法条分页（可按类别筛选） |
| GET | /api/public/laws/names | 法律名称列表 |
| GET | /api/public/categories | 五个类别及名称 |
| GET | /api/public/notices | 公告列表 |
| GET | /api/public/lawyers?specialty=&page=&size= | 审核通过的律师列表 |

### 律师预约（用户）
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/appointments | {lawyerId, question, appointTime?, sessionId?}；sessionId 为要一并转交的咨询会话，必须是本人的会话 |
| GET | /api/appointments/my | 我的预约列表（含律师姓名、转交会话标题、律师回复） |

### 律师端
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/lawyer/profile | 我的资质信息（可能为空） |
| POST | /api/lawyer/profile | {realName, licenseNo, lawFirm, specialty, years, intro}；提交或修改后 audit_status 置为 0（待审核） |
| GET | /api/lawyer/appointments?status= | 我收到的预约（含转交会话标题） |
| GET | /api/lawyer/appointments/{id}/consult | 该预约转交的咨询记录（问答消息）；只有被预约的律师能查看 |
| PUT | /api/lawyer/appointments/{id} | {status:1 接受\|2 拒绝\|3 完成, reply}；待处理可转为 1/2/3，已接受可转为 3 |

### 管理端
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/admin/users?keyword=&role=&page=&size= | 用户分页 |
| PUT | /api/admin/users/{id}/status | {status:0\|1}，禁用后无法登录 |
| PUT | /api/admin/users/{id}/reset-password | 重置为 123456 |
| GET | /api/admin/lawyers?auditStatus= | 律师资质列表 |
| PUT | /api/admin/lawyers/{id}/audit | {auditStatus:1\|2, auditRemark} |
| GET/POST/PUT/DELETE | /api/admin/laws[/{id}] | 法条增删改查；条号统一保存为中文数字（“第10条”→“第十条”），同一法律条号不能重复；类别按法律名称和编章自动判定；保存或删除后在后台把全部条文推送给算法服务重建索引 |
| GET/POST/PUT/DELETE | /api/admin/notices[/{id}] | 公告增删改查 |
| GET | /api/admin/consults?page=&size= | 全部问答记录：用户、问题、分类结果、答复状态、引用条文、端到端/算法耗时、评分 |
| GET | /api/admin/stats | {userCount, lawyerCount, sessionCount, questionCount, avgScore（无评价时为 null）, avgResponseMs, avgAlgoMs, dailyQuestions 近 14 天, categoryDistribution, statusDistribution, scoreDistribution} |
| GET | /api/admin/qa/health | 算法服务状态 {status, corpus_size, updated_at, polish_available} |
| GET | /api/admin/qa/info | 模型信息：条文数、法律、各类条文数/训练样本数/先验概率/区分度最高的词、词典规模、当前参数、建模耗时 |
| POST | /api/admin/qa/debug | {question, category?} → 与 `/qa/ask` 相同的完整中间结果，供管理员调试 |
| GET | /api/admin/qa/eval | 最近一次测试集评估报告（eval/final_report.py 生成） |
| POST | /api/admin/qa/rebuild | 手动把全部条文推送给算法服务，重建索引并重新训练分类器 |

## 二、问答算法服务（8090，code/qa-engine/service/app.py）

设置环境变量 `QA_SERVICE_TOKEN` 后，调用方须在请求头 `X-Service-Token` 中携带相同令牌（后端配置项 `qa.token`）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /health | {status:"UP", corpus_size, updated_at, polish_available} |
| POST | /qa/ask | {question, category?, top_k=5, polish=false} → 结构化结果，见下 |
| POST | /qa/classify | 只做预处理和分类：{tokens, expanded, domain_terms, known_terms, probabilities} |
| GET | /model/info | 模型信息（同管理端 qa/info） |
| POST | /model/rebuild | {articles:[{law, article_no, num, chapter, text, category?}]} → {corpus_size, vocab_size, updated_at, rebuild_ms} |
| GET | /eval/latest | eval/results 下最新的 test_report_*.json |

`/qa/ask` 返回的主要字段：

| 字段 | 含义 |
|---|---|
| tokens / expanded / synonym_hits | 分词结果（去停用词）、同义词扩展追加的条文用语、口语词 → 规范用语 |
| domain_terms / known_terms | 命中法律词典或同义词表的词、在条文库词表中出现的词数（用于判断是否超出解答范围） |
| probabilities | 五个类别的后验概率 [{category, name, p}]，按概率降序 |
| category / category_name / confidence / forced_category | 最终检索的类别、名称、该类后验概率、是否由用户指定 |
| low_confidence / alternatives | 最高后验概率低于 0.6 时为 true，并给出候选类别 |
| scope_size / threshold / best_score | 类内条文数、相似度阈值（0.15）、最高余弦相似度 |
| articles | 引用条文 [{id, law, law_short, article_no, num, chapter, text, score, contrib:[[词, 贡献]]}] |
| query_vector / matched_terms | 问题的 TF-IDF 向量（词, 权重）、与条文共有的词 |
| status | `ok` 已给出依据；`insufficient` 依据不足（相似度都低于阈值）；`rejected` 超出解答范围 |
| answer | {analysis, basis:[{index, citation, text, score}], advice, risk, markdown} 四段式答复 |
| timings_ms | {preprocess, classify, retrieve, assemble, total} 各阶段耗时 |
