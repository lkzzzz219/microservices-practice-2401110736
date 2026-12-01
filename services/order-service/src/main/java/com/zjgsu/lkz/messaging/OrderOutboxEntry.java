package com.zjgsu.lkz.messaging;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import java.time.Instant;

@Entity
@Table(name = "order_event_outbox", indexes = @Index(columnList = "published_at, next_attempt_at"))
class OrderOutboxEntry {
    @Id
    @Column(length = 36)
    private String eventId;
    @Column(nullable = false, unique = true, length = 36)
    private String orderId;
    @Column(nullable = false, length = 2048)
    private String payload;
    @Column(name = "next_attempt_at", nullable = false)
    private Instant nextAttemptAt;
    @Column(name = "published_at")
    private Instant publishedAt;
    @Column(nullable = false)
    private int attempts;

    protected OrderOutboxEntry() {}

    OrderOutboxEntry(OrderCreatedEvent event, String payload) {
        this.eventId = event.eventId();
        this.orderId = event.orderId();
        this.payload = payload;
        this.nextAttemptAt = Instant.now();
    }

    String eventId() { return eventId; }
    String orderId() { return orderId; }
    String payload() { return payload; }
    int attempts() { return attempts; }

    void markPublished() { publishedAt = Instant.now(); }

    void defer() {
        attempts++;
        nextAttemptAt = Instant.now().plusSeconds(1L << Math.min(attempts, 6));
    }
}
