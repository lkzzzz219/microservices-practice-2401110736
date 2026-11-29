# Week 10 Nacos Config 配置中心

项目：CampusTrade 校园二手交易平台。仓库：<https://github.com/lkzzzz219/microservices-practice-2401110736>。

本周在用户、商品、订单与网关工程中接入 Nacos Config。实际运行截图保存在 `screenshots/`，原始日志保存在 Git 忽略的 `.artifacts/`。

## 配置中心

四个服务通过现有 Alibaba BOM 管理的 Config Starter 接入 Nacos，显式使用 `spring.config.import` 导入配置，没有增加 Bootstrap Starter 或覆盖 Nacos Client 版本。集中管理公告、远端环境标记与订单创建开关，并迁入商品和订单服务原有的 HTTP 超时参数；密码、JWT 私钥和 Nacos Token 密钥不进入配置示例或公开仓库。

启动前先初始化 Nacos 管理员，再发布四个服务的 dev/test/prod 配置。控制台为 <http://localhost:18080/>，本机网关入口为 http://localhost:8086/（8080 已被课堂选课项目占用），配置命名空间默认 public，Group 为 PERSONAL_CONFIG，完整 12 个 Data ID 见 [配置说明](../../configuration.md)。

```bash
python -m pip install -r scripts/requirements-auth.txt -r scripts/requirements-config.txt
python scripts/config-env.py
docker compose up -d nacos
python scripts/nacos-admin.py init
python scripts/config-admin.py init
docker compose up -d --build
python scripts/config-admin.py list
```

已有数据库卷的密码需继续使用初始化卷时的值，详见配置说明的迁移步骤。不要删除数据卷来解决口令不匹配。

## 多环境配置

dev 用于本地开发，test 用于自动或课堂演示，prod 提供配置模板和部署边界。每个环境使用四个独立的 `<服务名>-<环境>.yaml`，例如 `order-service-dev.yaml` 与 `order-service-test.yaml`。Compose 的 `APP_PROFILE` 决定实际激活环境；每个部署只启用一个环境。

Data ID 隔离防止 dev 导入 test 的配置；并行部署还必须隔离发现分组、数据库卷、Nacos 卷与端口，不能只切换配置文件却共用生产数据。测试栈使用独立项目名和 `.env.test` 的命令见配置说明。源码测试默认使用 unit，关闭 Nacos，不依赖真实 MySQL。

```bash
bash scripts/config-test.sh --profile dev
# 若该部署切到 test，则使用：
bash scripts/config-test.sh --profile test
```

验证脚本修改非活动环境的订单公告，并确认当前环境公告不变；结束后恢复原配置内容。

## 动态配置验证

`BusinessSettings` 使用 `@RefreshScope`，配置变更后由 Nacos 监听刷新。四个管理员配置接口返回白名单 JSON，能看到真实读取的 Data ID、环境、公告、开关和启动标识。商品两个实例读取同一 Data ID，脚本必须采样到两个实例的新值。

```bash
bash scripts/config-test.sh --profile dev
echo $?
```

PowerShell 使用：

```powershell
& 'C:\Program Files\Git\bin\bash.exe' scripts/config-test.sh --profile dev
$LASTEXITCODE
```

脚本依次验证配置接口 401/403、四服务读取、公告刷新、环境隔离、订单开关与恢复。关闭开关时，用有效买家和新在售商品请求下单，预期 503 且 detail 明确来自配置开关，订单数量不变、商品仍在售；打开后同一参数下单预期 201，订单数增加一。配置变更前后 startupId/startedAt 相同，证明没有重启应用或重新打包。正常结束会取消测试订单，并恢复原始配置、等待读回原值；任一断言或恢复失败均退出非零。

测试商品和已取消订单保留用于核对，不伪装成完全无写入。脚本不可与控制台对同一 Data ID 的手动编辑同时运行；强制终止后需自行检查配置是否恢复。

## 安全配置

`.env`、`.env.*` 和 `.artifacts/` 被 Git 忽略，`.env.example` 仅为占位模板。四个服务读取 Nacos 凭据和自己的数据库环境变量；私钥只传给用户服务，其他服务只接收公钥。Compose 不再在活动配置中提供公开的数据库默认口令，缺失本地变量时明确报错。

配置读取接口统一要求 ADMIN，无 JWT 返回 401，普通 USER 返回 403；没有开放 Actuator env/configprops。脚本仅打印非敏感配置和业务结果，不打印密码、JWT 或 Nacos 登录 Token。Nacos 与网关发布端口绑定 127.0.0.1，业务服务和数据库没有额外公网端口。

```bash
git check-ignore .env .env.test
git ls-files .env
docker compose config --quiet
```

第二条预期无输出。不要把完整 `.env`、Nacos 登录响应、登录接口响应或展开后的 Compose 环境截图上传。

## 源码测试和实际结果

四个服务分别在目录内运行 `mvn test`；也可从根目录运行：

```bash
mvn -f services/user-service/pom.xml test
mvn -f services/product-service/pom.xml test
mvn -f services/order-service/pom.xml test
mvn -f services/gateway-service/pom.xml test
```

新增独立刷新测试不启动 Nacos、数据库或 HTTP 服务，验证配置对象重建、读取新值和 Controller 启动标识不变。订单服务还测试开关关闭时不调用 DiscoveryClient、不发送商品请求、不写订单。原有鉴权与业务测试保留。本机源码测试全部通过：用户 7 项、商品 5 项、订单 14 项、网关 1 项，共 27 项，Failures/Errors 均为 0。测试使用 Java 25；dev 真实配置测试已通过，退出码为 0；四个服务和两个商品实例公告刷新，startupId/startedAt 不变；修改 test Data ID 不影响 dev；开关关闭返回 503，订单数量 4→4，商品仍为 ON_SALE；恢复后返回 201，订单数量 4→5，随后取消该验证订单并恢复配置。独立 test 部署也通过，退出码为 0，关闭时订单 0→0、商品在售，恢复时返回 201、订单 0→1；两个环境均验证双商品实例刷新及另一环境 Data ID 不影响当前值。故意将网关地址指向未监听端口时，脚本返回 1，没有报告成功。

## 2026 年 11 月 24 日实际验证记录

| 检查 | dev 部署 | 独立 test 部署 |
| --- | --- | --- |
| Compose 项目 | campustrade-microservices | campustrade-test |
| 网关地址 | http://localhost:8086/ | http://localhost:8085/ |
| Nacos 控制台 | http://localhost:18080/ | http://localhost:18081/ |
| 服务发现 Group | PERSONAL_GROUP | PERSONAL_GROUP_TEST |
| Config Group | PERSONAL_CONFIG | PERSONAL_CONFIG |
| 配置读取接口 | ADMIN 200，无 JWT 401，USER 403 | ADMIN 200，无 JWT 401，USER 403 |
| 公告变更 | 四服务与两个商品实例读回新值 | 四服务与两个商品实例读回新值 |
| 下单开关关闭 | POST /api/orders 返回 503，订单 4→4 | POST /api/orders 返回 503，订单 0→0 |
| 关闭期间商品 | GET /api/items/{id} 返回 200，ON_SALE | GET /api/items/{id} 返回 200，ON_SALE |
| 开关重新打开 | POST /api/orders 返回 201，订单 4→5 | POST /api/orders 返回 201，订单 0→1 |
| 无需重启证据 | 同实例 startupId 与 startedAt 保持一致 | 同实例 startupId 与 startedAt 保持一致 |
| 配置恢复 | 原文发布并等待读回，退出码 0 | 原文发布并等待读回，退出码 0 |

请求体为有效买家和新商品的 ID：`{"buyerId":"本轮买家ID","itemId":"本轮商品ID"}`。503 响应的 detail 为 `New orders are temporarily disabled by configuration`，不把其他故障的 503 当作开关证据。成功订单随后通过正常取消接口取消，保留记录用于核对。

测试栈使用独立的三套 MySQL、Nacos 数据卷及网络。为降低本机资源占用，验证时先暂停 dev 业务服务，test 完成后执行 `docker compose --env-file .env.test -p campustrade-test down`（不带 `-v`），再恢复 dev。最终保留 dev 运行供截图，测试卷和 `.env.test` 留在本地，真实凭据不进 Git。prod 只初始化非敏感示例，没有声称进行生产运行验证。

原始日志为忽略目录中的 `.artifacts/week10-config-dev.log`、`.artifacts/week10-config-test.log` 及各服务测试日志，未作为独立测试报告提交。

## 手动截图步骤

1. 第 1 题：打开 Nacos 控制台的配置管理，选择 public，筛选 PERSONAL_CONFIG，截图展示四个 dev Data ID；打开一个配置详情，显示非敏感 YAML。不要显示登录密码或 Token。
2. 第 2 题：不要求额外截图，可选择配置列表同屏显示 dev/test 的不同 Data ID，并按配置说明填写环境边界。
3. 第 3 题：在 IDEA 终端从根目录运行 config-test.sh，截图 READ 的旧值与新值、相同 startupId，以及关闭后 503、订单不变和打开后 201。可分 2 至 3 张，避免终端内容过多而看不清。
4. 第 4 题：如需证据，截图 `.env.example` 的占位模板与 `.gitignore` 规则；不要打开真实 `.env`。
5. 验证结果：另截四个 Maven 测试的数量与 BUILD SUCCESS，以及 config-test 最终 PASS 和紧接的真实退出码。

## 2026 年 11 月 29 日截图记录

**第 1 题 配置中心**

Nacos 配置列表显示 `PERSONAL_CONFIG` 下四个服务的 dev Data ID。订单配置详情显示环境标记、公告、下单开关，以及连接和读取超时。

![Nacos 中四个服务的 dev 配置](screenshots/01-nacos-config-list.png)

![订单服务的 dev YAML 配置](screenshots/02-nacos-order-config.png)

**第 3 题 动态配置验证**

复验时，订单公告从 `CampusTrade order-service dev` 变为 `config-test-444a0f855b`。下单开关经历 `true → false → true`，同一实例的 `startupId` 保持一致。关闭时下单返回 HTTP 503，订单数保持 5，商品仍为 `ON_SALE`。重新打开后下单返回 HTTP 201，订单数由 5 增至 6。脚本完成验证和配置恢复并输出 `PASS config-test`，退出码为 0。

![订单配置变更前后启动标识一致](screenshots/03-order-config-refresh.png)

![关闭和恢复下单开关的请求结果](screenshots/04-order-switch-verification.png)

## 作业系统文字描述

1. 配置中心：在现有用户、商品、订单和网关四个服务中接入 Nacos Config，通过 spring.config.import 加载非敏感参数，迁移 HTTP 超时并集中管理公告与订单开关，已通过真实服务读值验证。
2. 多环境配置：采用 dev、test、prod 三组明确 Data ID，在 PERSONAL_CONFIG 中按服务与环境区分。dev 和独立 test 均已运行验证，测试部署另用发现分组、数据库卷和端口，修改另一环境的配置不会影响当前服务；prod 目前为部署模板。
3. 动态配置验证：通过脚本修改公告和订单开关，四个服务及两个商品实例无需重启即可读到新值。关闭时返回 503 且订单不增加，恢复时返回 201；启动标识保持不变，配置恢复后脚本退出码为 0。
4. 安全配置：真实 Nacos 密码、JWT 私钥和数据库密码只保存在被 Git 忽略的本地环境文件中，公开模板使用占位值。配置接口要求管理员角色，仅返回非敏感白名单字段，不开放环境变量全集，验证脚本不打印密码或 Token。
