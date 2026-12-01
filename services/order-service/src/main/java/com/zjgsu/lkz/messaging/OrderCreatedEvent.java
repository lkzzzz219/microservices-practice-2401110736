package com.zjgsu.lkz.messaging;

import com.zjgsu.lkz.model.TradeOrder;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public record OrderCreatedEvent(String eventId, String type, int version, String orderId,
                                String buyerId, String itemId, BigDecimal amount, String occurredAt) {
    public static OrderCreatedEvent from(TradeOrder order) {
        return new OrderCreatedEvent(UUID.randomUUID().toString(), "ORDER_CREATED", 1,
                order.getId(), order.getBuyerId(), order.getItemId(), order.getAmount(), Instant.now().toString());
    }
}
