# legal-consult-server

法律咨询系统的业务后端（Spring Boot 3.3 + MyBatis-Plus + Spring Security/JWT）。
负责用户与权限、咨询会话、律师预约与咨询记录转交、法条库维护、统计；问答本身由独立的算法服务 `../qa-engine` 完成，后端通过 HTTP 调用它（`qa/QaEngineClient.java`）。接口见 `../API约定.md`。

## 环境

- JDK 17 及以上
- 不需要单独安装 Maven，使用项目自带的 Maven Wrapper（`mvnw.cmd` / `mvnw`）
- 运行前先启动算法服务（默认 `http://localhost:8090`），否则提问会返回“问答服务暂不可用”

## 运行

### 1. dev（默认，H2 内存库）

```powershell
cd code\legal-consult-server
.\mvnw.cmd -DskipTests package
java -jar target\legal-consult-server.jar
```

- 默认 profile 为 `dev`，H2 内存库（MODE=MySQL），启动时执行 `db/schema-h2.sql`、`db/data-h2.sql`、`db/data-laws.sql`（六部法律 1706 条现行原文），重启后数据清空。
- 端口 8080，前端开发服务器 `http://localhost:5180` 已在 CORS 白名单中。

### 2. mysql

1. 执行 `code/sql/schema.sql` 建库建表（库名 `legal_consult`），再执行 `code/sql/law_article_data.sql` 导入条文。
2. 启动：

```powershell
$env:DB_USERNAME="root"; $env:DB_PASSWORD="root"   # 可选，默认均为 root
java -jar target\legal-consult-server.jar --spring.profiles.active=mysql
```

可选环境变量：`DB_HOST`（默认 localhost）、`DB_PORT`（默认 3306）、`JWT_SECRET`。mysql profile 不执行初始化 SQL，首次启动只自动创建管理员账号。
条文数据由 `qa-engine/scripts/build_corpus.py` 从国家法律法规数据库下载的官方 Word 原文生成。

## 算法服务配置（application.yml 中的 `qa`）

| 配置项 | 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| qa.base-url | QA_BASE_URL | http://localhost:8090 | 算法服务地址 |
| qa.token | QA_SERVICE_TOKEN | 空 | 与算法服务的 `QA_SERVICE_TOKEN` 一致时才能调用 |
| qa.connect-timeout-ms / read-timeout-ms | - | 3000 / 30000 | 调用超时 |
| qa.polish-enabled | QA_POLISH_ENABLED | false | 是否允许前端请求大模型润色（还需算法服务端同时开启） |

法条新增、修改、删除后，后端在后台线程把全部条文推送给算法服务重建索引（`AdminServiceImpl.rebuildLater`），管理端“算法管理”页也可以手动重建。

## 默认账号

| 账号 | 密码 | 角色 | 说明 |
|---|---|---|---|
| admin | admin123 | ADMIN | 所有 profile，库中无管理员时自动创建 |
| user1 | 123456 | USER | 仅 dev |
| lawyer1 | 123456 | LAWYER | 仅 dev，附带已审核通过的演示资质（非真实律师） |

管理端“重置密码”会把密码重置为 `123456`。

## 测试

```powershell
.\mvnw.cmd test          # 单元测试（条号转换、类别判定）
```

接口功能测试和性能测试脚本在仓库根目录 `测试/系统测试.py`，需要后端和算法服务都在运行。

## 说明

- `pom.xml` 把 H2 升级到 2.3.232：Spring Boot 3.3.5 默认带的 2.2.224 在并发压测时偶发自增主键重复。
- 法条为国家法律法规数据库（flk.npc.gov.cn）下载的现行有效原文。
