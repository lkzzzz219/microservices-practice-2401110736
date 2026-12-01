package com.zjgsu.lkz.messaging;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpException;
import org.springframework.amqp.core.DirectExchange;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.core.MessageProperties;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.data.domain.PageRequest;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
@EnableScheduling
@ConditionalOnProperty(name = "app.messaging.enabled", havingValue = "true")
class OrderMessagePublisher {
    static final String EXCHANGE = "campustrade.orders.events";
    static final String ROUTING_KEY = "order.created.v1";
    private static final Logger log = LoggerFactory.getLogger(OrderMessagePublisher.class);

    private final OrderOutboxRepository outbox;
    private final RabbitTemplate rabbit;

    OrderMessagePublisher(OrderOutboxRepository outbox, RabbitTemplate rabbit) {
        this.outbox = outbox;
        this.rabbit = rabbit;
    }

    @Bean
    DirectExchange ordersExchange() { return new DirectExchange(EXCHANGE, true, false); }

    @Scheduled(fixedDelay = 500)
    @Transactional
    public void dispatch() {
        var pending = outbox.findDue(Instant.now(), PageRequest.of(0, 1));
        if (pending.isEmpty()) {
            return;
        }
        var entry = pending.getFirst();
        var message = MessageBuilder.withBody(entry.payload().getBytes(StandardCharsets.UTF_8))
                .setContentType(MessageProperties.CONTENT_TYPE_JSON)
                .setContentEncoding(StandardCharsets.UTF_8.name())
                .setMessageId(entry.eventId())
                .setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                .build();
        // A retry keeps the event ID but gets a fresh correlation ID for late returns.
        var correlation = new CorrelationData();
        try {
            rabbit.send(EXCHANGE, ROUTING_KEY, message, correlation);
            var confirmation = correlation.getFuture().get(5, TimeUnit.SECONDS);
            if (correlation.getReturned() != null) {
                retry(entry, "unroutable");
            } else if (!confirmation.isAck()) {
                retry(entry, "broker nack");
            } else {
                entry.markPublished();
                log.info("ORDER_EVENT_SENT eventId={} orderId={} exchange={} routingKey={}",
                        entry.eventId(), entry.orderId(), EXCHANGE, ROUTING_KEY);
            }
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Order outbox dispatch interrupted", ex);
        } catch (AmqpException | ExecutionException | TimeoutException ex) {
            retry(entry, ex.getClass().getSimpleName());
        }
    }

    private void retry(OrderOutboxEntry entry, String reason) {
        entry.defer();
        log.warn("ORDER_EVENT_RETRY eventId={} orderId={} attempt={} reason={}",
                entry.eventId(), entry.orderId(), entry.attempts(), reason);
    }
}
