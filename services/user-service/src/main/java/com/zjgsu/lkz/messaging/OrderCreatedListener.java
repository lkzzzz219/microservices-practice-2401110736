package com.zjgsu.lkz.messaging;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpRejectAndDontRequeueException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Component;
import tools.jackson.databind.ObjectMapper;

@Component
@ConditionalOnProperty(name = "app.messaging.enabled", havingValue = "true")
class OrderCreatedListener {
    private static final Logger log = LoggerFactory.getLogger(OrderCreatedListener.class);
    private final ObjectMapper mapper;
    private final OrderNotificationService notifications;

    OrderCreatedListener(ObjectMapper mapper, OrderNotificationService notifications) {
        this.mapper = mapper;
        this.notifications = notifications;
    }

    @RabbitListener(queues = NotificationTopology.QUEUE)
    public void receive(Message message) {
        OrderCreatedEvent event;
        try {
            event = mapper.readValue(message.getBody(), OrderCreatedEvent.class);
            if (event == null) {
                throw new IllegalArgumentException("Missing event object");
            }
        } catch (RuntimeException exception) {
            log.warn("Rejected order-created message: invalid event, error={}",
                    exception.getClass().getSimpleName());
            throw new AmqpRejectAndDontRequeueException("Invalid order-created event");
        }

        try {
            if (record(event)) {
                log.info("Consumed ORDER_CREATED eventId={} orderId={} notification stored",
                        event.eventId(), event.orderId());
            } else {
                log.info("Ignored duplicate ORDER_CREATED eventId={} orderId={}",
                        event.eventId(), event.orderId());
            }
        } catch (RuntimeException exception) {
            log.error("Rejected ORDER_CREATED eventId={} orderId={} error={} deadLetterQueue={}",
                    event.eventId(), event.orderId(), exception.getClass().getSimpleName(),
                    NotificationTopology.DEAD_QUEUE);
            throw new AmqpRejectAndDontRequeueException("Could not store order notification");
        }
    }

    private boolean record(OrderCreatedEvent event) {
        try {
            return notifications.record(event);
        } catch (DataIntegrityViolationException exception) {
            // A concurrent delivery may have committed after the initial lookup.
            // This read occurs in a fresh transaction after the failed insert rolls back.
            if (notifications.hasMatchingEvent(event)) {
                return false;
            }
            throw exception;
        }
    }
}
