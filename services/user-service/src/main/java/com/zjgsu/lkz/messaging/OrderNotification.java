package com.zjgsu.lkz.messaging;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.Version;
import java.math.BigDecimal;
import java.time.Instant;

@Entity
@Table(name = "order_notifications")
class OrderNotification {
    @Id
    @Column(name = "order_id", length = 36, nullable = false)
    private String orderId;

    @Column(name = "event_id", length = 36, nullable = false, unique = true)
    private String eventId;

    @Column(length = 36, nullable = false)
    private String buyerId;

    @Column(length = 36, nullable = false)
    private String itemId;

    @Column(length = 32, nullable = false)
    private String type;

    @Column(precision = 10, scale = 2, nullable = false)
    private BigDecimal amount;

    @Column(nullable = false)
    private Instant occurredAt;

    @Column(nullable = false)
    private Instant createdAt;

    @Version
    private Long rowVersion;

    protected OrderNotification() {}

    OrderNotification(OrderCreatedEvent event) {
        orderId = event.orderId();
        eventId = event.eventId();
        buyerId = event.buyerId();
        itemId = event.itemId();
        type = event.type();
        amount = event.amount();
        occurredAt = event.occurredAt();
        createdAt = Instant.now();
    }

    boolean matches(OrderCreatedEvent event) {
        return eventId.equals(event.eventId()) && buyerId.equals(event.buyerId())
                && itemId.equals(event.itemId()) && amount.compareTo(event.amount()) == 0;
    }

    NotificationResponse response() {
        return new NotificationResponse(eventId, orderId, buyerId, itemId, type, amount, occurredAt,
                createdAt, "订单已创建");
    }

    record NotificationResponse(String eventId, String orderId, String buyerId, String itemId,
                                String type, BigDecimal amount, Instant occurredAt, Instant createdAt,
                                String message) {}
}
