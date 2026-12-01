# CampusTrade 异步订单通知

当买家成功下单后，用户服务异步生成一条「订单已创建」站内通知记录。商品预订仍是下单的同步业务条件。订单创建与通知处理分别使用各自的数据库，订单接口无需等待用户服务消费事件即可返回 HTTP 201。

| 项目 | 实际名称 |
| --- | --- |
| 领域事件 | `ORDER_CREATED`，版本 1 |
| 生产者 | `order-service`，订单写入后登记待发送事件 |
| 消费者 | `user-service`，保存订单通知到用户数据库 |
| Exchange | `campustrade.orders.events`，持久化 Direct Exchange |
| Routing Key | `order.created.v1` |
| Queue | `campustrade.notifications.order-created.v1`，持久化 |
| 失败队列 | `campustrade.notifications.order-created.dead.v1` |
| 读取 API | `GET /api/orders/{orderId}/notification`，网关路由到用户服务，限买家本人或管理员 |

```mermaid
sequenceDiagram
    participant B as 买家
    participant O as 订单服务
    participant D as 订单数据库
    participant R as RabbitMQ
    participant U as 用户服务
    participant UD as 用户数据库
    B->>O: POST /api/orders
    O->>D: 同一事务保存订单和待发送事件
    D-->>O: 提交
    O-->>B: 201 CREATED
    O->>R: 后台发布 ORDER_CREATED
    R-->>O: Publisher Confirm
    R->>U: 消费站内通知队列
    U->>UD: 保存通知
    UD-->>U: 提交
    U-->>R: ACK
    B->>U: 网关转发 GET /api/orders/{orderId}/notification
    U-->>B: 200 与通知 JSON
```

时序图表示请求不等待 RabbitMQ，后台任务可能在 HTTP 响应抵达客户端前完成。本地测试可以看到先 404 后 200，也可能第一次查询已经是 200。截图以实际执行结果为准。

消息使用 UTF-8 JSON，AMQP `content-type` 为 `application/json`，`message-id` 等于 `eventId`。下面是格式示例：

```json
{
  "eventId": "97911b73-3ac5-4e25-bb68-6075eb941ada",
  "type": "ORDER_CREATED",
  "version": 1,
  "orderId": "02156c57-b8a3-4a07-b3f4-a3d7e71c5e64",
  "buyerId": "2b7e6b3d-2200-4870-ae4d-5315cad2432c",
  "itemId": "36e394ad-dcb8-4b08-b79b-a3604cdab0f9",
  "amount": 12.50,
  "occurredAt": "2026-12-01T08:10:15Z"
}
```

买家和商品使用现有 UUID 标识。金额是订单价格快照，时间为 UTC ISO 8601。消息不携带密码、Token、联系方式或地址。该事件只描述「已创建」，后续取消订单不会删除这条历史通知。

## 可靠性与排查

- 订单服务在订单事务内保存 `order_event_outbox`。本地事务回滚时，订单和事件一起回滚。后台轮询已提交记录，使用行锁避免多个发送任务并行领取同一待发送记录。
- 生产者使用 RabbitMQ publisher confirms、mandatory 和 returns。收到 ACK 且没有被退回时，才记录 `ORDER_EVENT_SENT` 并标记已发送。超时、连接失败、NACK 或无法路由时，保留同一 eventId 并按退避间隔再试，日志为 `ORDER_EVENT_RETRY`。 [RabbitMQ 确认与退回机制](https://www.rabbitmq.com/docs/confirms)
- 确认后、本地标记提交前发生故障仍可能导致重复投递。用户服务使用订单主键和唯一事件标识防止重复通知，事务成功后由容器确认消息。消费失败记录错误并拒绝重入主队列，异常消息可在死信队列排查。队列持久化和持久消息配合 RabbitMQ 命名卷。
- 订单通知失败时可先用 orderId 对照生产者、消费者日志。出现重试时检查连接与队列绑定。出现死信时先诊断消息或数据库错误，再按业务规则决定是否重放。RabbitMQ 故障不会阻塞订单接口等待消息发出。原有商品预订与订单保存之间仍有跨服务事务窗口。

## 启动与验证

已有第 10 周本机配置和数据库卷时，在仓库根目录运行：

```bash
python scripts/message-env.py
docker compose up -d --build --wait --wait-timeout 240
bash scripts/message-test.sh
```

新环境先安装 `scripts/requirements-auth.txt` 的依赖，执行 `python scripts/config-env.py`、`python scripts/message-env.py`，再启动 Nacos、初始化管理员和发布配置。完整初始化命令见 README。使用独立的 `.env.test` 时，运行 `python scripts/message-env.py --env-file .env.test`，用对应 env file 与 Compose 项目名部署。

RabbitMQ 管理界面默认在 <http://localhost:15673/>，使用本地 `.env` 的 `RABBITMQ_USERNAME`、`RABBITMQ_PASSWORD` 登录。宿主机仅映射环回管理端口。服务在 Compose 网络内访问 `rabbitmq:5672`。RabbitMQ 持久卷沿用首次初始化的用户和密码，正常重启保留原本地值。

脚本读取本地配置并登录现有演示账号。它发布一个新商品、下单、轮询通知，校验订单 ID、买家 ID、事件类型和事件 ID。成功后取消这次演示订单并释放商品，历史通知留作验证。输出中的订单 ID 可用来筛选同一次发送与消费日志：

```bash
docker compose logs --no-color --since 10m order-service user-service
docker compose exec -T rabbitmq gosu rabbitmq rabbitmqctl -q list_queues name messages_ready messages_unacknowledged consumers
```

应用接入使用 Spring Boot 4.0 的 Spring AMQP。 [Spring Boot 4.0 AMQP](https://docs.spring.io/spring-boot/4.0/reference/messaging/amqp.html)
