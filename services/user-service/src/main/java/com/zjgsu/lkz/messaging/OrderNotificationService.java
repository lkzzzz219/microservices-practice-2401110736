package com.zjgsu.lkz.messaging;

import java.util.Optional;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class OrderNotificationService {
    private final OrderNotificationRepository notifications;

    OrderNotificationService(OrderNotificationRepository notifications) {
        this.notifications = notifications;
    }

    @Transactional
    public boolean record(OrderCreatedEvent event) {
        var existing = notifications.findById(event.orderId());
        if (existing.isPresent()) {
            if (!existing.get().matches(event)) {
                throw new IllegalArgumentException("Order already has a different notification event");
            }
            return false;
        }
        notifications.saveAndFlush(new OrderNotification(event));
        return true;
    }

    @Transactional(readOnly = true)
    public boolean hasMatchingEvent(OrderCreatedEvent event) {
        return notifications.findById(event.orderId()).filter(row -> row.matches(event)).isPresent();
    }

    @Transactional(readOnly = true)
    public Optional<OrderNotification.NotificationResponse> find(String orderId) {
        return notifications.findById(orderId).map(OrderNotification::response);
    }
}
