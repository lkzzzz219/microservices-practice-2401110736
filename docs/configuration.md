# CampusTrade 配置中心与环境隔离

第 10 周在现有四个 Spring Boot 工程接入 Nacos Config，继续保留 Discovery、网关鉴权、Feign 和数据库归属。Nacos 仍为 `nacos/nacos-server:v3.2.4`，控制台本机地址为 <http://localhost:18080/>；容器内访问 `nacos:8848`，SDK 使用 9848。宿主机映射的服务端端口为 18849，gRPC 为 19849。

## Data ID 和 Group

默认命名空间为 `public`。发现分组继续为 `PERSONAL_GROUP`；配置分组使用 `PERSONAL_CONFIG`，由 `NACOS_CONFIG_GROUP` 覆盖。命名空间也可通过 `NACOS_NAMESPACE` 指向事先建立的实际 Namespace ID。

| Data ID | Group | 环境 | 用途 |
| --- | --- | --- | --- |
| user-service-dev.yaml | PERSONAL_CONFIG | dev | 用户服务开发公告与环境标记 |
| product-service-dev.yaml | PERSONAL_CONFIG | dev | 商品服务开发公告与环境标记，两个实例读取同一配置 |
| order-service-dev.yaml | PERSONAL_CONFIG | dev | 订单服务开发公告、创建订单开关 |
| gateway-service-dev.yaml | PERSONAL_CONFIG | dev | 网关开发公告与环境标记 |
| user-service-test.yaml | PERSONAL_CONFIG | test | 用户服务自动验证或演示公告 |
| product-service-test.yaml | PERSONAL_CONFIG | test | 商品服务演示公告，两个实例读取同一配置 |
| order-service-test.yaml | PERSONAL_CONFIG | test | 订单演示环境创建订单开关 |
| gateway-service-test.yaml | PERSONAL_CONFIG | test | 网关演示公告 |
| user-service-prod.yaml | PERSONAL_CONFIG | prod | 生产配置命名示例和环境标记 |
| product-service-prod.yaml | PERSONAL_CONFIG | prod | 生产商品公告示例 |
| order-service-prod.yaml | PERSONAL_CONFIG | prod | 生产订单开关示例 |
| gateway-service-prod.yaml | PERSONAL_CONFIG | prod | 生产网关公告示例 |

生产条目只提供部署设计与非敏感模板，不声称已进行生产上线或生产动态验证。

仓库模板位于 `config/nacos/<环境>/`。初始化工具默认保留已存在的配置，`--force` 才覆盖成仓库模板；不要在已有自定义配置时随意使用该选项。

## 导入和刷新

四个服务的 Config 与 Discovery Starter 都由现有 Alibaba BOM 2025.1.0.0 管理，没有单独覆盖 Nacos Client。各自的 `application-dev.yml`、`application-test.yml`、`application-prod.yml` 显式导入对应 Data ID，例如：

```yaml
spring:
  config:
    import:
      - "nacos:order-service-dev.yaml?group=${NACOS_CONFIG_GROUP:PERSONAL_CONFIG}&refreshEnabled=true"
```

正式运行不使用 `optional:`，配置无法加载时应明确启动失败，不能把本地默认值误认为远端加载成功。使用 `spring.config.import`，不增加 `bootstrap.yml`。Nacos 必须完成初始化且发布配置后，才启动业务服务。

Compose 启动时会检查 Nacos 的 8848 HTTP 接口和 9848 gRPC 端口。两个检查均通过后，应用才会启动。已经初始化过且保留了配置卷的环境，可以直接执行 `docker compose up -d --wait --wait-timeout 180`。

非敏感参数：

```yaml
campustrade:
  environment: dev
  notice: "CampusTrade order-service dev"
  accepting-orders: true
```

商品与订单服务原有的 `clients.connect-timeout-ms`、`clients.read-timeout-ms` 也迁入各自远端配置，主配置不再提供这两个值。dev/prod 为 2000/3000ms，test 为 1000/2000ms。客户端在启动时构建，因此本次不宣称这两个超时参数可热更新；更改后需重启相应应用，单元测试和 local 离线配置仍显式提供测试值。动态验证选择下面的业务开关和公告。

`notice` 是可观察公告，`environment` 是远端环境标记；`accepting-orders` 仅在订单服务中控制新建订单。模板在各服务中提供相同字段便于核验，但其他服务不执行订单规则。业务设置对象使用 `@RefreshScope` 和构造参数 `@Value`，Nacos 配置事件刷新后由后续请求读取新对象。Controller 是普通单例，`startupId` 和 `startedAt` 在进程启动时产生，不随配置刷新变化。

关闭开关后，`OrderService.placeOrder` 在任何用户查询、商品预订和本地写入之前返回 503，detail 为 `New orders are temporarily disabled by configuration`。取消、完成已有订单仍按原业务规则执行。重新打开后可恢复正常下单。开关不解决请求并发期间已经开始的交易，也不是分布式事务或支付控制。

## 查看服务实际读取值

| 入口 | 响应服务 | 权限 |
| --- | --- | --- |
| GET /api/config | gateway-service | ADMIN |
| GET /api/users/config | user-service | ADMIN |
| GET /api/items/config | product-service，可能为 product-a 或 product-b | ADMIN |
| GET /api/orders/config | order-service | ADMIN |

统一从网关本机端口访问，模板默认 8080。本机课堂项目已占用 8080，所以本轮 CampusTrade 使用 `.env` 中 `GATEWAY_PORT=8086`，实际入口为 http://localhost:8086/。所有配置接口没有 JWT 返回 401，USER 返回 403；响应只含服务名、profile、Data ID、Group、环境标记、公告、开关、启动标识和实例标识。接口不返回环境变量全集、数据库连接信息、密码、密钥或 JWT。Actuator 仍只暴露原有 health/info，不开放 env、configprops 或 refresh 管理接口。

## 启动与本地安全配置

首次空环境在根目录执行，PowerShell 与 Git Bash 中的 Python/Docker 命令相同：

```bash
python -m pip install -r scripts/requirements-auth.txt -r scripts/requirements-config.txt
python scripts/config-env.py
python scripts/message-env.py
docker compose up -d nacos
python scripts/nacos-admin.py init
python scripts/config-admin.py init
docker compose up -d --build
bash scripts/config-test.sh --profile dev
```

`config-env.py` 生成本地 `.env` 中缺失或占位的凭据，保留已有有效值；JWT 私钥只传给用户服务，其他服务仅获得验签公钥。数据库口令、Nacos 管理密码、Token 签名密钥和 Server identity 留在被 Git 忽略的 `.env`，不发布到 Nacos。脚本不打印登录 Token 或密码。`.env.example` 只包含占位值。

已有第 9 周数据卷必须继续使用初始化该卷时的数据库凭据。在 `.env` 补齐对应的 `USERS_DB_PASSWORD`、`USERS_ROOT_PASSWORD`、`PRODUCTS_DB_PASSWORD`、`PRODUCTS_ROOT_PASSWORD`、`ORDERS_DB_PASSWORD`、`ORDERS_ROOT_PASSWORD`；不要直接给旧卷生成新密码后期待 MySQL 自动修改账号。本次本机迁移保留原卷及原凭据，没有删除历史数据。新建环境则由工具生成独立随机凭据。

本机 JVM 启动前需要显式设置 `SPRING_PROFILES_ACTIVE=dev`、数据库环境变量和 Nacos 凭据。PowerShell 形式为 `$env:变量名='本地值'`，Git Bash 为 `export 变量名='本地值'`。IDEA 在运行配置的 Environment variables 中设置；应用不会自行解析根 `.env`，Compose 会读取它。终端不要输出真实环境变量值或对包含凭据的 Compose 展开结果截图。

## dev test prod 的边界

默认启用 dev；Compose 通过 `.env` 中 `APP_PROFILE` 传递为 `SPRING_PROFILES_ACTIVE`。每次部署只启用一个业务环境。切换到 test 或 prod 是启动级变化，需要重建容器配置；环境内公告和订单开关变更无需重新打包、重启。

同一 Nacos 中不同环境的 Data ID 不同，修改 `order-service-test.yaml` 不会被 dev 实例导入。配置测试会发布一个 test 标记，随后确认 dev 的当前值保持不变，并恢复 test 原文。

如果需要 dev/test 同时运行，必须同时隔离发现分组、数据库卷、Nacos 数据卷与端口。创建一个独立测试目录保存完整的本地环境文件（或复制 `.env` 为被忽略的 `.env.test`，再单独更改其密码和以下非敏感项）：

```dotenv
APP_PROFILE=test
NACOS_GROUP=PERSONAL_GROUP_TEST
NACOS_CONSOLE_PORT=18081
NACOS_SERVER_PORT=18850
NACOS_GRPC_PORT=19850
GATEWAY_PORT=8085
```

使用独立 Compose 项目名，不与 dev 的实例和命名卷混用。工具用 `CONFIG_ENV_FILE` 选择对应凭据文件：

```bash
# Git Bash
export CONFIG_ENV_FILE=.env.test
python scripts/message-env.py --env-file .env.test
docker compose --env-file .env.test -p campustrade-test up -d nacos
python scripts/nacos-admin.py init
```

`nacos-admin.py`、`config-admin.py` 和 `config-test.py` 都支持 `CONFIG_ENV_FILE`，因此会使用测试文件中的端口和凭据，不会混用 dev 的配置。PowerShell 对应设置方式为 `$env:CONFIG_ENV_FILE='.env.test'`。

```bash
python scripts/config-admin.py init
docker compose --env-file .env.test -p campustrade-test up -d --build
bash scripts/config-test.sh --profile test
unset CONFIG_ENV_FILE
```

本机已经用上述独立项目验证 test，完成后暂停并移除了测试容器，保留测试卷；当前恢复 dev 供日常演示，具体结果见本周文档。生产不与开发共用真实数据库与密钥，且需另行评估配置权限、备份与上线流程。

## 验证与测试

`bash scripts/config-test.sh --profile dev` 从任意工作目录调用均会切到仓库根目录，Python 辅助程序执行真实 Nacos 管理 API 和受 JWT 保护的业务 API。它先检查四个服务实际导入的 Data ID、环境标记和启动标识，再改公告、验证双商品实例、修改非活动环境、关闭与恢复订单开关。每个配置变更都轮询等待异步刷新，失败返回非零；finally 恢复已修改配置原文，并等待各服务读回原值。正常验证会留下测试商品和已取消订单，用新 UUID 保证重复运行不冲突。不要与手动编辑同一 Data ID 同时进行；强制中断进程无法保证 finally 执行，此时在控制台按模板或备份恢复。

```bash
bash scripts/config-test.sh --profile dev
echo $?
python scripts/config-admin.py list
```

PowerShell 使用 Git Bash 的 bash.exe 运行脚本，紧接着查看 `$LASTEXITCODE`。源码测试不依赖真实 Nacos 或 MySQL：进入每个 `services/<服务名>/` 执行 `mvn test`。测试资源设置默认 profile 为 unit，禁用 Nacos Config 和 Discovery；不能把 Surefire 测试 profile 和真实 Nacos 的 test Data ID 混为一谈。

四个服务的 `BusinessSettingsTest` 检查刷新前后值变化和单例启动标识稳定；订单测试还检查关闭开关时没有查询依赖和写入订单。原有 JWT、Feign、资源缺失与失败处理测试继续运行。

实现依据：[Spring Cloud Alibaba 配置导入与刷新](https://sca.aliyun.com/docs/2025.x/user-guide/nacos/advanced-guide/)、[Nacos 3.2 配置管理 API](https://www.nacos.io/en/docs/v3.2/manual/admin/admin-api/)。
