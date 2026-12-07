# CampusTrade 校园二手交易平台

## Week 12 商品服务扩容

使用现有 Compose 的 `product-service` 与 `product-service-2`，共用商品库 `campustrade_products`。脚本通过现有网关测试单实例写入、双实例读取、停止原实例后读写，以及恢复原实例并缩容后的数据核对。

已有本地环境和镜像时，从仓库根目录运行 `bash scripts/scaling-test.sh`。加 `--hold-dual 90` 可在两实例都通过检查后留出 90 秒拍摄 Compose 和 Nacos 截图。验证结束后保留原商品实例运行。需要为第 10 周复验恢复双实例时，执行 `docker compose up -d --no-build --wait product-service-2`。启动前提、实测记录和截图步骤见 [Week 12 作业说明](docs/homework/week-12/index.md)。

## Week 11 RabbitMQ 异步订单通知

订单服务在下单事务中写入待发送事件，后台发布 `ORDER_CREATED`。用户服务消费事件并保存站内通知。通过网关访问 `GET /api/orders/{orderId}/notification`，买家本人或管理员可查看。

已完成第 10 周初始化的环境从仓库根目录运行：

```bash
python scripts/message-env.py
docker compose up -d --build --wait --wait-timeout 240
bash scripts/message-test.sh
```

全新环境的初始化顺序：

```bash
python -m pip install -r scripts/requirements-auth.txt -r scripts/requirements-config.txt
python scripts/config-env.py
python scripts/message-env.py
docker compose up -d nacos
python scripts/nacos-admin.py init
python scripts/config-admin.py init
docker compose up -d --build --wait --wait-timeout 240
```

RabbitMQ 控制台默认为 <http://localhost:15673/>，使用本地 `.env` 的 RabbitMQ 用户名和密码。事件结构与可靠性处理见 [消息设计](docs/messaging.md)，实测记录、截图步骤和作业系统文字见 [Week 11](docs/homework/week-11/index.md)。

## Week 10 Nacos Config 配置中心

四个现有服务已加入 Nacos Config。公告、环境标记与订单创建开关按 dev/test/prod Data ID 隔离；默认 dev，配置 Group 为 PERSONAL_CONFIG。服务启动前先初始化并发布配置，业务 JWT 保护继续保留。配置端点仅允许管理员访问，不返回密码或密钥。

```bash
python -m pip install -r scripts/requirements-auth.txt -r scripts/requirements-config.txt
python scripts/config-env.py
docker compose up -d nacos
python scripts/nacos-admin.py init
python scripts/config-admin.py init
docker compose up -d --build
bash scripts/config-test.sh --profile dev
```

控制台：http://localhost:18080/；网关端口由 `.env` 的 `GATEWAY_PORT` 决定，模板默认 8080。本机为避免与课堂项目冲突，实际使用 http://localhost:8086/。`config-env.py` 把本地凭据写入忽略的 `.env`，有效的已有值保留；`.env.example` 仅含占位模板。已有数据卷必须先在 `.env` 补齐初始化时的数据库密码，新生成的密码不会自动修改旧 MySQL 账号。IDEA 单独运行需要在 Environment variables 中设置对应环境变量，应用不会自动读取根 `.env`。

`python scripts/config-admin.py list` 查看 12 个 Data ID 是否存在；`python scripts/nacos-admin.py list` 查看发现实例。`config-test.sh` 修改并恢复配置，验证四服务读值、双商品实例刷新、环境隔离、订单开关 503/201、数据变化和相同进程启动标识；失败返回非零。PowerShell 可用 Git Bash 的 bash.exe 执行，并紧接着查看 `$LASTEXITCODE`。

测试命令：依次进入 `services/user-service/`、`services/product-service/`、`services/order-service/`、`services/gateway-service/` 执行 `mvn test`；或从根目录使用 `mvn -f services/<服务名>/pom.xml test`。测试默认使用 unit 配置、关闭 Nacos，业务测试沿用 H2 和模拟远程依赖。真实 Nacos 的 test 环境与源码测试的 unit profile 分开。

完整 Data ID、环境隔离、启动变量和刷新机制见 [配置说明](docs/configuration.md)，本周结果与截图见 [Week 10](docs/homework/week-10/index.md)。当前完整栈启动见上面的 Week 11 步骤。


> **课程**：微服务开发与实践
> **姓名**：林昆泽
> **学号**：2401110736
> **仓库用途**：本课程唯一项目仓库，用于记录从需求分析、单体开发到微服务拆分、测试、部署与文档整理的全过程，每周作业见 [`docs/homework/`](docs/homework/)。

## Week 09 API Gateway 与 JWT 认证授权

独立网关 `services/gateway-service/` 统一提供 `8080` 入口，按服务名转发用户、商品、订单接口。登录、密码哈希与 RSA JWT 签发均位于 user-service；网关及下游独立验签，管理接口校验 ADMIN。业务下游不发布宿主机端口，身份头由网关覆盖，Feign 与 RestTemplate 透传经认证的 Bearer Token。

根 `compose.yaml` 同时提供网关启动配置和三条服务名路由（`SPRING_APPLICATION_JSON`），网关 application.yml 保留相同的独立启动默认路由。

| 测试账号 | 角色 | 测试密码来源 |
| --- | --- | --- |
| `student` | USER | 本机忽略的 `.env` 中 `AUTH_USER_PASSWORD` |
| `admin` | ADMIN | 本机忽略的 `.env` 中 `AUTH_ADMIN_PASSWORD` |

密码由 `python scripts/auth-env.py` 随机生成，哈希后种入用户数据库；已有账号不会被启动脚本重置。真实密码、JWT 和私钥不提交。安装工具依赖并初始化配置：`python -m pip install -r scripts/requirements-auth.txt`、`python scripts/nacos-admin.py prepare`、`python scripts/auth-env.py`。之后单独启动 Nacos 并 init，执行 `docker compose up -d --build`。完整命令和截图归档步骤见 [第九周作业](docs/homework/week-09/index.md)，认证流程与权限表见 [安全设计](docs/security.md)。

测试入口：`bash scripts/auth-test.sh`（Windows 使用 Git Bash），或 `python scripts/auth-test.py`。输出明确 PASS/FAIL 和 HTTP 状态，不显示密码和 Token；任一检查失败退出码非零。覆盖三条路由、401/403、两种角色、签名/过期/签发者、伪造身份头、下游防绕过与真实 Feign 下单取消。Week 09 起下游端口不对宿主机发布；旧周次文档中的直接访问端口命令用于其历史版本，当前运行以本节和第九周文档为准。

## Week 08 服务通信与负载均衡

本周沿用三个工程，订单服务使用 OpenFeign 按 product-service 服务名预订、释放与售出商品，商品服务运行 product-a、product-b 两个实例，共用其自有数据库。实例分别发布 8082、8084，订单入口仍为 8083。实际响应中的 X-Product-Instance 和端到端统计证明两个实例都收到调用。

- [调用链、接口与错误处理](docs/service-communication.md)
- [第八周说明与截图步骤](docs/homework/week-08/index.md)

首次初始化和启动按以下顺序；已有管理员时 init 验证现有凭据，不重置密码：

```bash
python scripts/nacos-admin.py prepare
docker compose up -d nacos
python scripts/nacos-admin.py init
docker compose up -d --build
# 如果冷启动时业务应用先于 Nacos SDK 就绪退出，待 init 成功后：
docker compose start user-service product-service product-service-2 order-service
python scripts/nacos-admin.py list
bash scripts/e2e-test.sh
```

e2e 会创建独立测试数据、统计十二次真实预订的实例标识，验证取消/成交、404/409、停止两个商品实例后的 503 与订单数不变，再恢复并下单。依赖停止期间商品接口暂不可用。检查失败返回非零，finally 恢复停止的实例。控制台仍为 http://localhost:18080/，public / PERSONAL_GROUP；真实凭据只在本地 .env。

本地测试不需要 Nacos/MySQL：分别进入 services/user-service、services/product-service、services/order-service 后运行 ./mvnw test（PowerShell 为 .\mvnw.cmd test），或在根目录执行 mvn -f services/<服务名>/pom.xml test。需要 JDK 25。H2、模拟 DiscoveryClient、测试实例 supplier 和本机 HTTP fixture 隔离外部资源。写超时可能已在远端提交，禁用自动重试，不能将超时视为未执行或业务成功。

## 第七周启动说明（保留）

继续使用 Week 06 原有的三个服务，统一在 Nacos 3.2.4 的 public 命名空间、`PERSONAL_GROUP` 分组注册；商品发布和下单流程已改用 DiscoveryClient 获取实例 URI 后发送 HTTP 请求。服务名和数据归属保持不变。

- [Week 07 作业、运行记录与截图清单](docs/homework/week-07/index.md)
- [服务边界与架构](docs/microservices-design.md)

从仓库根目录依次执行（Docker Desktop、Python 3）：

```bash
# 生成被忽略的 .env 中缺失的私密值，保留已有值，不打印密码或 Token
python scripts/nacos-admin.py prepare
# 首次只启动 Nacos；等待初始化及登录验证成功，再启动业务服务
docker compose up -d nacos
python scripts/nacos-admin.py init
docker compose up -d --build
python scripts/nacos-admin.py list
docker compose ps
# Windows 用 Git Bash；需要 curl、Python 3
bash scripts/smoke-test.sh
bash scripts/smoke-test.sh --with-outage
```

控制台：[http://localhost:18080/](http://localhost:18080/)，使用本地 .env 的 NACOS_USERNAME / NACOS_PASSWORD 登录，在 public 中查询 PERSONAL_GROUP 并打开实例详情。HTTP 管理端口映射 18849:8848，SDK gRPC 映射 19849:9848；控制台 18080:8080，三者用途不同。Nacos 端口仅发布到 127.0.0.1。配置模板见 [.env.example](.env.example)，真实 Token、身份密钥和密码只放 .env；不要截图 .env 或原始登录响应。

Nacos 的 nacos-data / nacos-logs 与三个数据库卷分别持久化；`docker compose down` 保留数据，再执行 `docker compose up -d` 即可重启。已有管理员密码不会随 .env 修改自动重置；不要删除数据卷来解决密码不一致。宿主机原生运行服务时设置 NACOS_SERVER_ADDR=localhost:18849；Compose 内为 nacos:8848。NACOS_GROUP 默认 PERSONAL_GROUP，NACOS_NAMESPACE 默认空（public），地址、用户名、密码和隔离值都能由环境变量覆盖；自定义命名空间需先创建并填写真实 ID。

下单依次发现 user-service 和 product-service，空实例或旧地址连接失败返回 503、资源不存在返回 404，失败不新增订单。连接/读取超时仍由 HTTP_CONNECT_TIMEOUT_MS / HTTP_READ_TIMEOUT_MS 配置。旧固定业务地址 USER_SERVICE_URL / PRODUCT_SERVICE_URL 已移除。响应 X-Discovery-* 和业务日志可核对实际实例 IP / 端口。

三个服务的测试均不依赖真实 Nacos 或 MySQL。分别进入对应目录运行：

```bash
cd services/user-service
./mvnw test
# 在另一个仓库根目录终端：
cd services/product-service
./mvnw test
# 在另一个仓库根目录终端：
cd services/order-service
./mvnw test
```

PowerShell 使用 `.\mvnw.cmd test`。也可在根目录执行 `mvn -f services/<服务名>/pom.xml test`。测试使用 H2、模拟 DiscoveryClient 和 loopback HTTP 响应，并关闭 Nacos 自动注册；用户 2、商品 4、订单 8 个测试全部通过，包含空实例与每次操作重新发现的断言。

## Week 06 微服务基础（保留说明；当前启动请使用上方 Week 07 步骤）

第 6 周已完成用户、商品、订单三个独立 Spring Boot 服务，使用独立数据库和账号，通过 RestTemplate 进行 HTTP 协作。原 `monolith/` 保留，新增服务位于 `services/`，基础包为 `com.zjgsu.lkz`。

- [第 6 周作业：实现过程、验证结果与四张实际运行截图](docs/homework/week-06/index.md)
- [服务边界设计与 Mermaid 架构图](docs/microservices-design.md)
- [微服务运行、配置与接口说明](services/README.md)

| 服务 | 端口 | 数据库 | 数据表 |
| --- | --- | --- | --- |
| user-service | 8081 | campustrade_users | users |
| product-service | 8082 | campustrade_products | items |
| order-service | 8083 | campustrade_orders | trade_orders |

商品发布前通过 HTTP 校验卖家；下单先校验买家，再请求商品服务锁定商品，最后保存订单。各服务只读写自己的数据库，跨服务保存 ID，不直接访问其他服务的 Repository。依赖资源不存在返回 404，业务冲突返回 409，依赖不可用或超时返回 503；校验失败不新增订单。

### 启动与验证（仓库根目录）

启动需要运行中的 Docker Desktop；镜像内完成编译，无需本机安装 Java 或 Maven。本地教学默认配置可直接启动，密码覆盖变量见 [services/.env.example](services/.env.example)。

```bash
docker compose up -d --build
docker compose ps
# 以下命令需要 Bash、curl、Python 3；Windows 可在 Git Bash 中执行
bash scripts/smoke-test.sh
# 额外验证依赖停机：短暂停止商品服务，检查 503 和订单数不变，退出时恢复
bash scripts/smoke-test.sh --with-outage
docker compose down  # 保留三个数据库的命名数据卷
```

三个服务均提供 `GET /actuator/health`。已实测六个容器全部 healthy、下单/取消/成交成功、404/409/503 失败场景和数据库容器重建后数据保留。远端成功但本地写入失败仍存在一致性窗口，分析见设计文档；本周未实现跨服务原子事务或自动补偿。

### 运行测试（仓库根目录）

本机需要 JDK 25 和 Maven；测试使用 H2，不依赖 MySQL 或 Docker。

```bash
mvn -f services/user-service/pom.xml test
mvn -f services/product-service/pom.xml test
mvn -f services/order-service/pom.xml test
mvn -f monolith/pom.xml test
```

三个微服务分别有 2、3、5 个测试，共 10 个全部通过；保留的单体另有 28 个回归测试通过。未安装 Maven 时，进入对应工程目录执行 `./mvnw test`，PowerShell 使用 `.\mvnw.cmd test`。

## 单体版本运行方式（Week 04 / Week 05，保留对照）

### 方式一：Docker 一键启动（推荐，Week 05）

**环境要求**：安装 Docker Desktop 并处于运行状态（`docker --version`、`docker compose version` 可正常输出）。无需本机安装 JDK 或 Maven——镜像构建全部在容器内完成。

#### 1. 准备环境变量

```bash
cp .env.example .env        # Windows PowerShell 用：copy .env.example .env
# 用记事本/编辑器打开 .env，把两处 choose-... 占位符改成真实密码
```

`.env` 已被 `.gitignore` 忽略，不会提交；真实密码只存在于本机。

#### 2. 构建镜像并一键启动

```bash
docker build -t campustrade:week05 ./monolith   # 多阶段构建，生成可运行镜像
docker compose -f compose.monolith.yaml up -d --build                    # 一键启动 app + mysql（compose 自动完成构建）
docker compose -f compose.monolith.yaml ps                               # 查看状态：app 应为 running，mysql 应为 healthy
docker compose -f compose.monolith.yaml logs -f app                      # 需要时查看应用日志，Ctrl+C 退出
```

#### 3. 停止与清理

```bash
docker compose -f compose.monolith.yaml down          # 停止并删除容器，命名数据卷 mysql-data 保留（数据不丢）
docker compose -f compose.monolith.yaml up -d         # 再次启动，数据原样恢复
docker compose -f compose.monolith.yaml down -v       # ⚠️ 连同数据卷一起删除，会丢失全部数据，仅在需要重置时使用
```

#### 4. 调用接口验证（容器化）

```bash
# 健康检查（200，{"status":"UP"}）
curl -i http://localhost:8080/actuator/health

# ① 创建商品（201）
curl -i -X POST http://localhost:8080/api/items \
  -H 'Content-Type: application/json' \
  -d '{"sellerId":"u-seller","title":"九成新自行车","description":"毕业转让","price":120.00}'

# ② 查询在售商品列表（200）
curl -i http://localhost:8080/api/items

# ③ 下单：把 ITEM_ID 换成 ① 返回的商品 id（201）
curl -i -X POST http://localhost:8080/api/orders \
  -H 'Content-Type: application/json' \
  -d '{"itemId":"ITEM_ID","buyerId":"u-buyer"}'

# ④ 查询订单详情：把 ORDER_ID 换成 ③ 返回的订单 id（200）
curl -i http://localhost:8080/api/orders/ORDER_ID
```

### 方式二：本地开发（Week 04 方式，仍然可用）

**环境要求**：JDK 25（`java --version` 验证），Maven 无需预装（工程自带 Maven Wrapper，自动下载 Maven 3.9.16）。本地运行需要 MySQL 8.4；**运行测试不需要 MySQL**（测试使用 H2 内存库，自动准备数据）。

### 1. 准备本地 MySQL（首次）

安装并启动 MySQL 8.4 后，在 MySQL 客户端执行：

```sql
CREATE DATABASE IF NOT EXISTS campustrade;
CREATE USER IF NOT EXISTS 'campustrade'@'localhost' IDENTIFIED BY '自己设一个密码';
GRANT ALL PRIVILEGES ON campustrade.* TO 'campustrade'@'localhost';
```

应用通过环境变量读取连接信息（`monolith/src/main/resources/application.yml`）：

- `DB_URL`（默认 `jdbc:mysql://localhost:3306/campustrade`）
- `DB_USER`（默认 `campustrade`）
- `DB_PASSWORD`（**无默认值，必须设置**）

### 2. 运行测试（不需要 MySQL）

```bash
cd monolith
./mvnw test               # Windows PowerShell 用 .\mvnw.cmd test；28 个测试应全部通过
```

### 3. 启动应用

```bash
# Linux / macOS：
export DB_PASSWORD='自己设的密码'
# Windows PowerShell：
#   $env:DB_PASSWORD = '自己设的密码'
./mvnw spring-boot:run    # 启动应用，默认端口 8080
```

### 4. 调用接口验证

```bash
# ① 发布商品（201）
curl -i -X POST http://localhost:8080/api/items \
  -H 'Content-Type: application/json' \
  -d '{"sellerId":"u-seller","title":"九成新自行车","description":"毕业转让","price":120.00}'

# ② 浏览在售商品列表（200）
curl -i http://localhost:8080/api/items

# ③ 下单：把 ITEM_ID 换成 ① 返回的商品 id（201；商品随即被锁定 RESERVED）
curl -i -X POST http://localhost:8080/api/orders \
  -H 'Content-Type: application/json' \
  -d '{"itemId":"ITEM_ID","buyerId":"u-buyer"}'

# ④ 取消订单：把 ORDER_ID 换成 ③ 返回的订单 id（200；商品回到在售）
curl -i -X POST http://localhost:8080/api/orders/ORDER_ID/cancel
```

主要接口一览：

| 接口 | 方法 | 成功状态 | 说明 |
| --- | --- | --- | --- |
| `/api/items` | POST | 201 | 发布商品（价格必须大于 0，否则 400） |
| `/api/items` | GET | 200 | 在售商品列表 |
| `/api/items/{id}` | GET | 200 / 404 | 商品详情 |
| `/api/orders` | POST | 201 / 400 / 404 / 409 | 下单（商品须在售、非卖家本人、无进行中订单） |
| `/api/orders/{id}` | GET | 200 / 404 | 订单详情 |
| `/api/orders?buyerId=xx` | GET | 200 | 某买家的订单列表 |
| `/api/orders/{id}/cancel` | POST | 200 / 404 / 409 | 取消订单，商品回到在售 |
| `/api/orders/{id}/complete` | POST | 200 / 404 / 409 | 确认成交，商品标记售出 |
| `/api/hello` | GET | 200 | 工程起步时的运行状态验证接口（保留） |
| `/actuator/health` | GET | 200 | 健康检查 |

**单体版本已实现的业务能力（Week 04 / Week 05）**：商品发布与在售列表查询、下单/取消/确认成交的完整订单流程（含「不能买自己的商品、不能重复下单」等业务规则）、MySQL 持久化、Docker 多阶段镜像构建与 Compose 一键编排（含数据卷持久化）。尚未实现：用户注册登录、消息沟通、搜索、评价等，规划见 [docs/project-proposal.md](docs/project-proposal.md)；表结构设计见 [docs/database.md](docs/database.md)。

## 目录

- [项目简介](#项目简介)
- [业务背景](#业务背景)
- [目标用户与角色](#目标用户与角色)
- [项目目标与适用场景](#项目目标与适用场景)
- [功能模块划分](#功能模块划分)
- [核心业务流程](#核心业务流程)
- [当前范围与暂不实现的内容](#当前范围与暂不实现的内容)
- [后续演进方向](#后续演进方向)
- [仓库结构](#仓库结构)
- [文档导航](#文档导航)

## 项目简介

CampusTrade 是一个面向高校校园的二手闲置物品交易平台。学生可以在平台上发布自己不再使用的教材、数码产品、生活用品等闲置物品，其他学生可以浏览、搜索、下单购买，并通过平台内置的消息功能与卖家沟通，完成线下或线上的交易闭环。

本项目是本学期《微服务开发与实践》课程的唯一课程项目，将按照课程节奏从单体应用起步，逐步演进为基于 Spring Cloud 的微服务架构。

## 业务背景

每年毕业季和开学季，高校学生都会产生大量的闲置物品：教材教辅、台灯、自行车、数码配件、收纳用品等。这些物品往往还有很高的使用价值，但缺乏高效的流转渠道，最后大多被低价卖给回收站或直接丢弃，造成浪费。同时，新生和在校生又常常需要以较低的价格购置这些物品。

现有的通用二手交易平台（如闲鱼）面向全社会，存在交易对象不确定、信任成本高、线下交付不便（跨城邮寄）等问题，校园内的面对面交付反而被弱化。一个**限定校园范围、以面交为主**的二手交易平台，能够显著降低信任成本和交易成本，具有明确的实际价值。

## 目标用户与角色

| 角色 | 描述 | 核心需求 |
| --- | --- | --- |
| **游客** | 未登录的访客 | 浏览商品列表与详情，了解平台内容，注册成为用户 |
| **学生（买家）** | 已认证的在校学生 | 按分类/关键词搜索商品，查看商品详情与卖家信息，下单购买，与卖家沟通，查看订单状态，对交易进行评价 |
| **学生（卖家）** | 已认证的在校学生 | 发布/编辑/下架闲置商品，管理自己发布的商品，处理订单（确认/拒绝），与买家沟通，查看交易收入 |
| **管理员** | 平台运营人员（教师/助教模拟） | 用户认证审核，违规商品与信息管理，类目维护，处理举报，平台数据概览 |

> 买家和卖家是同一类用户的两种状态，一个学生账号既可以买东西也可以卖东西，这是二手平台的典型特征。

## 项目目标与适用场景

**项目目标**

- 为校园内的二手闲置物品提供一个发布、发现、交易的闭环平台；
- 以本平台为载体，完成课程要求的微服务完整生命周期实践：需求分析 → 单体实现 → 服务拆分 → 服务治理 → 容器化部署。

**适用场景**

- 毕业季：毕业生批量处理带不走的物品；
- 开学季：新生低价购置教材和生活用品；
- 日常：学生随时处置闲置、淘换物品；
- 交易以**校内面对面交付**为主，平台不处理真实支付（详见「当前范围」）。

## 功能模块划分

```mermaid
mindmap
  root((CampusTrade))
    用户模块
      注册与登录
      个人信息管理
      实名/校园认证
    商品模块
      发布与编辑商品
      商品分类与标签
      商品上下架
      图片上传
    交易模块
      下单与订单状态流转
      订单确认与取消
      交易评价
    消息模块
      买卖双方会话
      站内通知
    搜索模块
      关键词搜索
      分类与条件筛选
    后台管理
      用户与认证审核
      商品与内容管理
      举报处理
```

| 模块 | 具体功能 | 优先级 |
| --- | --- | --- |
| 用户模块 | 注册、登录、个人资料管理、校园邮箱认证 | P0 |
| 商品模块 | 发布商品（标题、描述、价格、分类、图片）、编辑、上架/下架、删除 | P0 |
| 交易模块 | 创建订单、订单状态机（待确认 → 已确认 → 已成交/已取消）、双方互评 | P0 |
| 消息模块 | 买卖双方的站内会话、订单相关系统通知 | P1 |
| 搜索模块 | 关键词搜索、按分类/价格/发布时间筛选 | P1 |
| 后台管理 | 用户认证审核、违规商品下架、举报处理、基础数据统计 | P1 |

## 核心业务流程

以「买家下单到交易完成」为例的完整流程：

```mermaid
sequenceDiagram
    autonumber
    participant B as 买家(学生)
    participant P as 平台系统
    participant S as 卖家(学生)
    B->>P: 浏览/搜索商品
    P-->>B: 返回商品列表与详情
    B->>P: 发起会话，与卖家沟通（价格、面交时间地点）
    S-->>B: 回复消息
    B->>P: 提交订单（商品、数量、备注）
    P->>P: 校验商品状态（在售/未锁定）
    P->>S: 发送订单待确认通知
    alt 卖家确认订单
        S->>P: 确认订单
        P->>P: 订单状态 → 已确认，商品临时锁定
        B->>P: 线下当面交易完成，标记已成交
        S->>P: 确认收款/交付
        P->>P: 订单状态 → 已成交，商品自动下架
        B->>P: 双方互评
    else 卖家拒绝或超时
        S->>P: 拒绝订单（或 24h 超时自动取消）
        P->>P: 订单状态 → 已取消，商品恢复在售
        P-->>B: 通知买家订单已取消
    end
```

关键规则说明：

- **不接入真实支付**：校园场景以当面交付为主，交易确认由双方线下完成后在平台上标记，避免支付合规与资金安全问题。
- **商品锁定**：订单被卖家确认后商品进入锁定状态，防止一单多卖；订单取消或成交后自动解锁/下架。
- **状态机驱动**：订单状态变化只允许沿预设路径流转，保证流程可追踪、可测试。

## 当前范围与暂不实现的内容

**本期（学期内）范围**

- Web 端（浏览器访问）的学生端功能：注册登录、商品发布与管理、搜索、下单、消息、评价；
- 简单的管理员后台：认证审核、违规处理；
- 单机/容器化部署，支撑课程演示与验收。

**暂不实现**

- 真实在线支付与资金托管（使用「线下交付 + 平台标记」替代）；
- 移动端 App / 小程序；
- 物流与快递相关功能；
- 基于大数据的个性化推荐与比价；
- 多学校/多校区加盟运营。

暂不实现的原因：课程重点考察微服务的**设计、拆分与部署能力**，而非业务功能的堆叠；以上功能对本学期目标不是必需的，且会显著扩大边界。

## 后续演进方向

按照课程技术栈（Spring Cloud + Docker），平台将按以下方向逐步演进：

| 方向 | 计划 |
| --- | --- |
| **认证** | 引入 Spring Security + JWT 实现无状态登录；管理员与学生角色权限分离 |
| **服务拆分** | Week 06 已完成用户、商品、订单三个服务及独立数据库；后续扩展 API 网关（Spring Cloud Gateway）和消息服务 |
| **服务治理** | Nacos 实现服务发现与配置中心；OpenFeign 声明式服务调用；LoadBalancer 负载均衡；Resilience4j 断路器与容错 |
| **消息** | 引入消息队列（RabbitMQ），实现订单事件异步通知（如订单状态变更通知消息服务），服务间解耦 |
| **分布式事务** | 对「下单锁库存 + 创建订单」等多服务写操作，用 Seata 或最终一致性方案保证数据一致 |
| **可观测性** | Micrometer Tracing + Zipkin 分布式链路追踪；日志聚合；关键指标监控告警 |
| **部署** | 先用 Docker Compose 编排全栈服务，条件允许时迁移到 Kubernetes，实现滚动更新与弹性伸缩 |

## 仓库结构

```text
.
├── README.md                  # 项目总览（本文件）
├── compose.yaml               # Week 06：三个微服务 + 三个独立 MySQL
├── compose.monolith.yaml      # Week 05 单体编排备份
├── services/                  # 用户、商品、订单独立工程及微服务 README
├── scripts/smoke-test.sh       # 健康检查、跨服务业务与失败场景验证
├── .env.example               # 环境变量模板（复制为 .env 使用，真实密码不入库）
├── monolith/                  # 保留的单体工程（Week 03—Week 05）
│   ├── Dockerfile             # 多阶段构建：Maven 构建 + JRE 运行（Week 05）
│   ├── .dockerignore          # 镜像构建忽略规则（Week 05）
│   ├── pom.xml                # Maven 工程（Spring Boot 4.0.x / Java 25）
│   ├── mvnw                   # Maven Wrapper
│   └── src/                   # 启动类、配置、接口与测试
├── docs/
│   ├── project-proposal.md    # 项目选题说明（业务场景、核心模型与业务流程）
│   ├── database.md            # 数据库设计（Week 04）
│   ├── microservices-design.md # 服务边界、数据归属与架构图（Week 06）
│   └── homework/              # 每周作业记录
│       ├── week-01/           # 开发环境与个人仓库
│       ├── week-02/           # 项目选题与功能规划
│       ├── week-03/           # Spring Boot 工程起步
│       ├── week-04/           # 单体业务与数据库持久化
│       ├── week-05/           # Docker 容器化
│       └── week-06/           # 微服务拆分、编排、验证与截图
└── src/                       # （预留，后续按课程要求调整使用）
```

## 文档导航

- [Week 01：开发环境与个人仓库](docs/homework/week-01/index.md)
- [Week 02：项目选题与功能规划](docs/homework/week-02/index.md)
- [Week 03：Spring Boot 工程起步](docs/homework/week-03/index.md)
- [Week 04：单体应用与数据库持久化](docs/homework/week-04/index.md)
- [Week 05：Docker 容器化](docs/homework/week-05/index.md)

- [Week 06：微服务拆分、HTTP 协作与本地编排](docs/homework/week-06/index.md)
- [微服务设计与架构图](docs/microservices-design.md)
- [微服务运行与测试说明](services/README.md)

- [Week 07：Nacos 服务注册与发现](docs/homework/week-07/index.md)
