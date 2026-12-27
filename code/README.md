# 基于TF-IDF与朴素贝叶斯的法律咨询系统：启动与使用说明

## 组成

| 部分 | 目录 | 技术 | 端口 |
|---|---|---|---|
| 问答算法服务 | `qa-engine` | Python 3.10、jieba、FastAPI；分类与检索算法自行实现 | 8090（只监听本机） |
| 业务后端 | `legal-consult-server` | Spring Boot 3.3、MyBatis-Plus、Spring Security/JWT；dev 用 H2 内存库，可切换 MySQL | 8080 |
| 前端 | `legal-consult-web` | Vue 3、Element Plus、ECharts | 5180 |

浏览器只访问前端和后端；后端调用算法服务完成问答。接口见 `API约定.md`，各部分细节见各自目录下的 README。

## 需要的软件

| 软件 | 版本 | 检查方法 |
|---|---|---|
| JDK | 17 及以上 | `java -version` |
| Python | 3.10 及以上 | `python --version` |
| Node.js | 18 及以上 | `node -v` |

如果 `java -version` 没有输出或报错（例如 PATH 里残留了失效的 Oracle `javapath`），把环境变量 `JAVA_HOME` 设为 JDK 所在目录即可。

## 启动

### 一键启动

双击 `一键启动.bat`。它依次打开三个窗口：算法服务（8090）、后端（8080）、前端（5180），约 25 秒后打开 http://localhost:5180 。
首次运行会自动创建 Python 虚拟环境并安装依赖、打包后端、安装前端依赖，时间较长，需要联网。关闭三个窗口即停止系统。

### 手动启动（三个命令行窗口，按顺序）

```bat
cd code\qa-engine
.venv\Scripts\python -m uvicorn service.app:app --host 127.0.0.1 --port 8090
```

```bat
cd code\legal-consult-server
java -jar target\legal-consult-server.jar
```

```bat
cd code\legal-consult-web
npm run dev
```

看到 `Uvicorn running on http://127.0.0.1:8090`、`Started LegalConsultApplication`、`Local: http://localhost:5180/` 即启动完成。

## 账号（dev 环境）

| 账号 | 密码 | 角色 |
|---|---|---|
| user1 | 123456 | 咨询用户 |
| lawyer1 | 123456 | 律师（演示资质） |
| admin | admin123 | 管理员 |

dev 环境使用 H2 内存库，后端重启后咨询记录会清空。需要演示数据时，在系统启动后运行：

```bat
code\qa-engine\.venv\Scripts\python 测试\演示数据.py
```

它用 user1 把测试集的 40 个问题和几个非法律问题问一遍，并创建两条转交给 lawyer1 的预约（不生成评分）。

## 主要功能

- 咨询用户：提问后得到四段式答复（问题分析、法律依据、处理建议、风险提示），引用条文带法律名称和条号，可展开“算法分析过程”查看分词、各类后验概率和检索得分；分类把握不大时可自己选择类别重新检索；可把咨询记录转交律师；法条查询、收藏、评价。
- 律师：提交资质、处理预约、查看用户转交的咨询记录。
- 管理员：数据看板、用户与律师管理、法条维护（保存后自动重建问答索引）、算法管理（问答调试、模型参数、评估报告、手动重建）、公告、咨询记录。

## 测试

| 内容 | 命令 |
|---|---|
| 算法单元测试 | `cd code\qa-engine && .venv\Scripts\python -m pytest -q tests` |
| 后端单元测试 | `cd code\legal-consult-server && mvnw.cmd test` |
| 算法评估（测试集） | `cd code\qa-engine && .venv\Scripts\python eval\final_report.py` |
| 接口功能测试与性能测试 | 三部分都启动后：`code\qa-engine\.venv\Scripts\python 测试\系统测试.py`，结果写入 `测试\系统测试结果.md` |
