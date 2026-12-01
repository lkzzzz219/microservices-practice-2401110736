package com.zjgsu.lkz.messaging;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

record OrderCreatedEvent(String eventId, String type, int version, String orderId, String buyerId,
                         String itemId, BigDecimal amount, Instant occurredAt) {
    private static final BigDecimal MAX_AMOUNT = new BigDecimal("99999999.99");

    OrderCreatedEvent {
        if (!"ORDER_CREATED".equals(type) || version != 1) {
            throw new IllegalArgumentException("Unsupported order event type or version");
        }
        requireUuid(eventId);
        requireUuid(orderId);
        requireUuid(buyerId);
        requireUuid(itemId);
        if (amount == null || amount.signum() <= 0 || amount.compareTo(MAX_AMOUNT) > 0
                || amount.stripTrailingZeros().scale() > 2 || occurredAt == null) {
            throw new IllegalArgumentException("Invalid amount or occurredAt");
        }
    }

    private static void requireUuid(String value) {
        if (value == null || value.length() != 36 || !UUID.fromString(value).toString().equals(value)) {
            throw new IllegalArgumentException("Expected canonical UUID");
        }
    }
}
