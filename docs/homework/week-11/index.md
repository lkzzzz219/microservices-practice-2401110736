# Week 11 RabbitMQ 异步消息

项目 CampusTrade 校园二手交易平台。公开仓库 <https://github.com/lkzzzz219/microservices-practice-2401110736>。

## 设计领域事件

选择下单成功后异步生成站内通知。订单服务保存订单与待发送事件。用户服务消费后保存通知。商品预订继续在下单时同步校验。事件是 `ORDER_CREATED` v1，完整 Exchange、队列、Routing Key 和 JSON 示例见 [异步消息设计](../../messaging.md)。

## 集成 RabbitMQ

根目录 Compose 使用 `rabbitmq:4.3.6-management` 和 RabbitMQ 数据卷。生产者在后台发送持久消息，依靠确认与退回来判断是否发送成功，失败保留事件并在后台重试。消费者事务保存通知，同一订单重复收到事件时保持一条记录。无法消费的消息进入 `campustrade.notifications.order-created.dead.v1`，可结合日志排查。

```powershell
python scripts/message-env.py
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
```

上面适用于已有第 10 周配置及数据库的环境。首启流程见仓库 README。RabbitMQ 管理控制台默认 <http://localhost:15673/>，本机网关沿用 `GATEWAY_PORT`。管理账号和口令从本地 `.env` 获取。

![RabbitMQ 4.3.6 管理界面中的订单通知队列和死信队列](screenshots/01-rabbitmq-queues.png)

![通知队列绑定 Routing Key order.created.v1](screenshots/02-rabbitmq-binding.png)

## 可观察证据

同一次下单可以对照 RabbitMQ 队列、订单生产日志、用户消费日志和通知查询接口。主队列消费完成后 `Ready` 和 `Unacked` 可以为 0，关注队列名、消费者数量，以及同一订单 ID 的日志和通知响应。

1. 第 2 题进入 [RabbitMQ 管理界面](http://localhost:15673/)，选择 **Queues and Streams**，截图包含业务通知队列和死信队列。点击业务队列可截出绑定信息。
2. 第 3 题从下一节脚本输出取得订单 ID，用以下命令筛选。截图应同时显示订单服务的 `ORDER_EVENT_SENT` 和用户服务的 `Consumed ORDER_CREATED`。再截脚本的 `HTTP 201`、通知 `HTTP 200` 和一致的订单 ID。

```powershell
$orderId = '替换为脚本输出的订单ID'
docker compose logs --no-color --since 10m order-service user-service |
    Select-String -SimpleMatch $orderId
```

截图中的订单 `1f7457b3-237d-4b09-8231-a377d3eb6fea` 在下单时返回 HTTP 201。通知首次查询返回 404，第二次查询返回 200。订单服务的发送日志、用户服务的消费日志和通知响应共享同一订单 ID 与事件 ID `0c62fe55-fa96-4b71-a152-ce129c20b133`。

![同一订单事件的发送与消费日志](screenshots/03-order-message-logs.png)

![同一订单下单返回 HTTP 201，通知查询返回 HTTP 200](screenshots/04-message-test-result.png)

## 测试

从仓库根目录运行以下命令。脚本会通过网关创建订单，轮询通知接口，检查事件类型和订单、买家标识。成功后取消演示订单以释放商品。

```powershell
& 'C:\Program Files\Git\bin\bash.exe' scripts/message-test.sh
Write-Host "脚本退出码 = $LASTEXITCODE"
```

第 4 题截图保留 `PASS message-test` 与退出码 0。用 Git Bash 时运行 `bash scripts/message-test.sh` 并紧接着执行 `echo $?`。四题中的截图只拍运行结果和非敏感配置，不拍本地密钥。实际截图由本人采集，存入本周 `screenshots/`。

单独复验时，下单返回 HTTP 201，通知第二次查询返回 HTTP 200，取消演示订单后输出 `PASS message-test`，PowerShell 显示本次脚本的退出码为 0。

![消息验证脚本通过，退出码为 0](screenshots/05-message-test-exit-zero.png)

## 2026 年 12 月 1 日实测

- 用户服务 Maven 测试 9 项全部通过。新增消息测试覆盖 JSON 解析、持久化、重复投递和无效消息拒绝。订单服务已有 14 项测试通过。
- 本机使用 RabbitMQ 4.3.6。通知主队列有 1 个消费者，消费后等待与未确认消息均为 0。死信队列已建立。
- 实际运行 `message-test.sh` 后，下单返回 201。订单 `342fa117-576a-4ab2-99f8-cade161ed63b` 的通知首次查询为 404，第 3 次查询返回 200，事件 ID 为 `9fe10665-901d-42c0-9493-1b5c0e57d7a7`。脚本取消验证订单后输出 `PASS message-test`，退出码为 0。
- 在本机短暂停止 RabbitMQ 后，订单 `909cbbfc-297e-4943-924d-3dcddfa1cf8a` 仍成功创建，通知接口暂时返回 404。订单日志记录 `ORDER_EVENT_RETRY`。恢复 RabbitMQ 后，两个服务分别记录 `ORDER_EVENT_SENT` 和 `Consumed ORDER_CREATED`，事件 ID 均为 `f8228847-3fc5-4847-a448-94b509be25b6`。通知随后返回 200，验证脚本退出码为 0。

## 作业系统文字描述

1. **设计领域事件** 我选择订单创建后生成站内通知作为异步场景。订单服务在同一数据库事务中保存订单和 ORDER_CREATED 事件，随后通过 RabbitMQ 发布。用户服务消费事件并独立保存通知，买家通过网关查询通知。订单创建与通知处理可以分别运行。
2. **集成 RabbitMQ** 我使用 RabbitMQ 4.3.6 配置持久化交换机、订单通知队列和死信队列。订单服务通过后台任务发送并记录确认结果，用户服务消费后保存通知，发送失败会记录并重试。
3. **可观察证据** 我在 RabbitMQ 管理页面查看订单通知队列，并按同一订单 ID 对照订单服务的发送日志、用户服务的消费日志和通知查询结果，确认事件对应本次下单。
4. **测试** 我运行 message-test.sh 创建订单并轮询通知接口，校验订单、买家和事件类型。收到匹配的异步通知后，脚本取消测试订单、输出 PASS，并返回退出码 0。
