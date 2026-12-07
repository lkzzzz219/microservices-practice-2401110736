# Week 12 商品服务扩容

本次实验在 CampusTrade 校园二手交易平台上执行。[公开 GitHub 仓库](https://github.com/lkzzzz219/microservices-practice-2401110736)

## 扩容方案

选择已有的 `product-service`，负责发布商品、查询商品详情和查询在售列表。发布使用 `POST /api/items`，成功返回 HTTP 201。按 ID 查询使用 `GET /api/items/{id}`，成功返回 HTTP 200。两种请求均从同一个 Gateway 入口发出，验证脚本通过现有管理员登录接口获取 JWT、查询卖家 ID，再调用商品接口。

本机 Gateway 使用 `http://127.0.0.1:8086`，实际端口取本地 `.env` 的 `GATEWAY_PORT`，默认值为 8080。网关商品路由为 `lb://product-service`。Gateway 通过 Nacos 发现该服务的可用地址，商品数据持久化在 Compose 网络内 `products-db:3306/campustrade_products` 的 `items` 表。

| 阶段 | Compose 商品服务 | 可用实例 |
| --- | --- | --- |
| 单实例基线 | `product-service` | 原实例 `product-a` |
| 双实例 | `product-service`、`product-service-2` | `product-a`、`product-b` |
| 停止原实例 | `product-service` 停止，`product-service-2` 运行 | `product-b` |
| 恢复并缩容 | 启动原 `product-service`，确认两实例就绪后停止 `product-service-2` | `product-a` |

```mermaid
flowchart LR
    Client[客户端] --> Gateway[Gateway]
    Gateway -->|发现实例| Registry[Nacos]
    Gateway --> A[product-a]
    Gateway --> B[product-b]
    A -. 注册 product-service .-> Registry
    B -. 注册 product-service .-> Registry
    A --> DB[(products-db / campustrade_products)]
    B --> DB
```

请求可能被转到任一实例，因此两个实例需要访问同一份商品数据。这样在 A 创建的 ID 能由 B 读取，在 B 写入的商品也能在恢复 A 后读回。每个应用实例各有自己的数据库连接池。在每池上限相同的条件下，两个实例的合计连接池上限约是单实例的两倍。实际连接数取决于最小空闲连接、负载和连接池配置，扩容前需要结合 MySQL 的连接容量评估。

## 多实例配置

复用根目录 [compose.yaml](../../../compose.yaml) 的 `product-service` 与 `product-service-2`。第二个 Compose 服务通过 YAML 锚点继承同一镜像、数据库地址、Nacos 配置和健康检查，覆盖 `INSTANCE_ID` 为 `product-b`，原服务的值是 `product-a`。两个容器都监听内部端口 8082，由 Compose 分配容器名和网络地址，商品端口无需映射到宿主机。

Spring 应用名称在 [商品服务 application.yml](../../../services/product-service/src/main/resources/application.yml) 中统一设置为 `product-service`。两个实例注册到同一 Nacos 命名空间与分组，默认是 `public` 与 `PERSONAL_GROUP`。网关路由以服务名发现实例。商品服务的 [InstanceHeaderFilter](../../../services/product-service/src/main/java/com/zjgsu/lkz/web/InstanceHeaderFilter.java) 将各自标识写入 `X-Instance-Id`，并记录 `INSTANCE product-a GET /api/items/{id}` 或 `INSTANCE product-b GET /api/items/{id}`。同时核对响应的 `X-Gateway-Route: product-service`、`X-Instance-Id` 和实例日志，即可从网关请求关联到具体容器。

已有第 11 周本地配置和镜像时，可在仓库根目录运行本周脚本。新环境先按 README 初始化 Nacos 和 RabbitMQ 并构建镜像，再运行验证。也可以用以下命令单独启动并查看第二个实例。[README](../../../README.md)

```powershell
docker compose up -d --no-build --wait --wait-timeout 180 --no-deps product-service-2
docker compose ps --all --no-trunc product-service product-service-2
```

如果 Docker 刚启动且 Nacos 冷启动较慢，可以先执行 `docker compose up -d --no-build nacos`，用 `docker compose ps nacos` 等待 `healthy`，再运行验证脚本。启动阶段退出后再次运行会进入一轮新的实验。

双实例阶段打开 Nacos 控制台，进入服务管理的服务列表，选中本项目命名空间和分组，再打开 `product-service` 的详情。核对同一服务名下两条健康实例的 IP 和 8082 端口。Windows 可用以下命令将 Nacos 的 IP 与 Compose 容器对应起来。[Nacos 控制台](http://127.0.0.1:18080/)

```powershell
"product-service", "product-service-2" | ForEach-Object {
    $containerId = docker compose ps -q $_
    docker inspect --format '{{.Name}} {{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $containerId
}
python scripts/nacos-admin.py list
```

![Compose 中两个商品容器均为 healthy](screenshots/01-compose-dual.png)

![Nacos 中 product-service 的两个健康实例及其地址](screenshots/02-nacos-dual.png)

## 扩容验证

验证脚本需要 Docker Compose 和 Python 3.8 或更高版本。它以同一网关完成四个阶段，使用随机实验编号为两件商品命名。原商品标题为 `Week12-<实验编号>-baseline`，价格为 12.50 元。停止 A 后，新建商品标题为 `Week12-<实验编号>-replica-write`，价格为 23.75 元。每次读回均按 ID 核对标题、描述、卖家、价格和 `ON_SALE` 状态，实验商品会保留在商品库中以供复核。[scripts/scaling-test.sh](../../../scripts/scaling-test.sh)

| 步骤 | 关键 Compose 命令 | 业务验证 |
| --- | --- | --- |
| 1 | `docker compose stop --timeout 15 product-service-2`，等待 Gateway 和 A 就绪 | 经 A 发布基线商品，保存 ID、关键字段和原容器 ID，再经 A 读回 |
| 2 | `docker compose up -d --no-build --wait --wait-timeout 180 --no-deps product-service-2` | 用同一 GET 路径连续查询，直到同时看见 A、B 对同一商品 ID 返回 HTTP 200 |
| 3 | `docker compose stop --timeout 15 product-service`，核对停止的是原容器 ID | 经 B 读回基线商品 → 经 B 创建第二件商品 → 经 B 读回第二件商品 |
| 4 | `docker compose start --wait --wait-timeout 180 product-service`，确认原容器恢复后运行 `docker compose stop --timeout 15 product-service-2` | 确认 A、B 恢复后都能查询，缩容后只经 A 读回两件商品，ID 与字段均一致 |

脚本默认对 Compose 就绪等待最多 180 秒，对每个 Nacos 注册检查和网关读取检查分别等待最多 120 秒。它核对 Nacos 同名服务的健康实例数量和地址，并将地址对应到当前健康的 Compose 容器。网关刷新期间，对连接失败和可恢复的 5xx 重试 GET，单实例阶段要求连续三次由目标实例正确响应。写请求只发送一次，避免写入结果不明时重复发布商品。输出包含实际命令、容器 ID 和内部地址、HTTP 状态、商品字段、响应实例和等待统计。关键检查失败返回非零，成功输出 `PASS scaling-test` 并留下原实例 A。

IDEA 的 PowerShell 终端可以直接运行。日志存入仓库忽略的 `.artifacts/`，`--hold-dual 180` 在两个实例均已返回业务请求后留出 180 秒拍摄 Compose 和 Nacos 截图。

```powershell
New-Item -ItemType Directory -Force .artifacts | Out-Null
$log = '.artifacts/week12-scaling-screenshot.log'
& 'C:\Program Files\Git\bin\bash.exe' scripts/scaling-test.sh --compose-timeout 240 --hold-dual 180 2>&1 |
    Tee-Object -FilePath $log
$exitCode = $LASTEXITCODE
"脚本退出码 = $exitCode" | Tee-Object -FilePath $log -Append
```

在 Git Bash 可用 `bash scripts/scaling-test.sh --compose-timeout 240 --hold-dual 180`。脚本到达 `HOLD` 后，在另一个终端查看双实例状态，并拍摄 Nacos 实例详情。验证结束后，用本次日志中的两个商品 ID 筛选实例日志。

```powershell
$baseline = '替换为本次基线商品ID'
$replicaWrite = '替换为本次第二件商品ID'
docker compose logs --no-color --since 30m product-service product-service-2 |
    Select-String -SimpleMatch -Pattern $baseline,$replicaWrite
```

### 实际运行记录

2026 年 12 月 7 日在仓库根目录运行 `bash scripts/scaling-test.sh --compose-timeout 240 --hold-dual 180`。实验编号为 `4a89307a9e96`，网关入口为 `http://127.0.0.1:8086`。双实例阶段在 Nacos 的 `public` 命名空间、`PERSONAL_GROUP` 分组下确认同名 `product-service` 有以下两个健康实例。

| 实例 | Compose 容器 ID | 双实例时的注册地址 |
| --- | --- | --- |
| `product-a`（原实例） | `38c648bbbd47b6ae0a8b05fa364c96af45c7cb58f8a8fda25ba8652a0b8b0a8e` | `172.20.0.8:8082` |
| `product-b`（新增实例） | `c051ba863a8594cb9fad2c20ea53a4ccc8db56e02340cdeb73409c39e07428fe` | `172.20.0.11:8082` |

| 商品 | ID | 标题 | 价格（元） | 状态 |
| --- | --- | --- | --- | --- |
| 基线商品 | `58807296-1625-438b-9cb4-8a54179fc12a` | `Week12-4a89307a9e96-baseline` | 12.50 | `ON_SALE` |
| B 单独运行时发布的商品 | `958a3073-04f1-4c58-bc0d-198f157e55ed` | `Week12-4a89307a9e96-replica-write` | 23.75 | `ON_SALE` |

| 阶段 | Nacos 健康实例 | 网关请求和结果 |
| --- | --- | --- |
| 单实例基线 | A | A 发布基线商品返回 HTTP 201，随后 3 次 GET 都返回 HTTP 200 |
| 双实例 | A、B | 3.7 秒内发起 7 次 GET，确认 A 和 B 都对同一个基线商品 ID 返回 HTTP 200 |
| 停止原实例 | B | B 在 1.1 秒内连续 3 次读回基线商品，均返回 HTTP 200。经 B 新建第二件商品返回 HTTP 201，读回返回 HTTP 200 |
| 恢复并缩容 | 先 A、B，最终 A | 恢复同一容器 ID 的 A，14.0 秒内确认 A 和 B 都读回第二件商品。停止 B 后，基线读取遇到 4 次连接不可用，最终在 24.8 秒内确认 A 连续 3 次返回 HTTP 200。A 也读回了第二件商品，两个 ID 和关键字段均一致 |

双实例阶段截取的容器日志使用 UTC 时间，两个实例记录了同一个基线商品的读取路径。

```text
product-service-1    | 2026-12-07T14:11:32.585Z | INSTANCE product-a GET /api/items/58807296-1625-438b-9cb4-8a54179fc12a
product-service-2-1  | 2026-12-07T14:11:36.030Z | INSTANCE product-b GET /api/items/58807296-1625-438b-9cb4-8a54179fc12a
```

脚本输出 `PASS scaling-test`，退出码为 `0`。脚本最后确认 A 健康运行，B 已停止。

### 实验截图

![单实例创建基线商品，扩容后 A 和 B 读取同一商品](screenshots/03-baseline-and-scale-up.png)

![停止原实例后 B 读写商品，随后恢复原容器](screenshots/04-stop-original-and-restore.png)

![缩容后 A 读回两件商品，脚本通过且退出码为 0](screenshots/05-scale-down-and-exit-zero.png)

## 复盘说明

B 对基线商品返回了与 A 相同的 ID、标题、描述、卖家、价格和状态，说明新实例能读取扩容前的数据。恢复原容器再缩容后，A 能读回 B 写入的商品，验证了同一个 MySQL 商品库在实例切换期间持续保存了业务数据。

A 停止后，B 仍有同一商品库的连接，并能访问发布商品所依赖的用户服务。Gateway 继续运行，且能从 Nacos 刷新到可用实例，因此可通过同一个入口继续读写。Compose 健康检查只能确认应用自身可用，请求验证还需要等待 Nacos 注册、注销与 Gateway 实例列表刷新。切换过程中允许短暂旧地址或连接失败，以就绪后读取原记录和新建读回的结果为准。

如果 MySQL 已成为连接、锁或 I/O 瓶颈，增加商品实例可能让数据库压力进一步增加。如果共享数据库不可用，两个商品实例都会失去数据源。应用扩容可以提高应用层容量和部分故障时的可用性，数据库容量与高可用需要独立处理。

本次停止 B 后，Nacos 的首次查询已经只看到 A，随后网关对基线商品的读取仍遇到 4 次连接不可用。脚本在 24.8 秒内完成 10 次尝试，最后连续 3 次由 A 返回 HTTP 200。这次结果表明还需要通过网关实际请求确认路由已经收敛。

## 作业系统文字描述

1. **确定扩容对象与方案** 我选择 CampusTrade 的商品服务，使用已有网关发布和查询商品。商品实例由 `product-a` 扩到 `product-a` 与 `product-b`，随后停止原实例、恢复并缩回 `product-a`。两个实例通过 Nacos 同名注册，共用 `campustrade_products` 数据库，实验全程以同一商品 ID 核对记录。
2. **完成多实例配置** 我复用 Compose 的商品服务模板运行 `product-a`、`product-b` 两个容器。两个实例连接同一个商品库，均在 Nacos 的 `PERSONAL_GROUP` 中以 `product-service` 健康注册，且有不同的地址。
3. **验证扩容、实例停止与缩容** 我通过网关发布基线商品。响应头 `X-Instance-Id` 与实例日志显示 A 和 B 都成功读取同一商品 ID。停掉 A 后，B 读回旧商品并发布、读回第二件商品。恢复同一容器并缩容后，A 仍能核对两条商品记录，脚本退出码为 0。
4. **复盘说明** B 能读取扩容前的同一条商品，因为两个实例共享 MySQL 商品库。缩容后 Nacos 已经只看到 A，网关读取短暂遇到连接失败，重试成功。实例切换需要等待发现刷新，并保证剩余实例与数据库可用。增加应用实例会提高潜在数据库连接数，数据库容量不足或不可用时需要单独处理。
