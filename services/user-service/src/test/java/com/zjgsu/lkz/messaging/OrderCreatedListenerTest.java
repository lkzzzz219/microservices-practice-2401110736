package com.zjgsu.lkz.messaging;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.amqp.AmqpRejectAndDontRequeueException;
import org.springframework.amqp.core.Message;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest
class OrderCreatedListenerTest {
    @Autowired ObjectMapper mapper;
    @Autowired OrderNotificationService service;
    @Autowired OrderNotificationRepository repository;

    @Test
    void compatibleJsonPersistsOneNotificationForRepeatedDelivery() {
        var listener = new OrderCreatedListener(mapper, service);
        String eventId = id();
        String orderId = id();
        String buyerId = id();
        String itemId = id();
        var delivery = message(eventId, orderId, buyerId, itemId);
        assertTrue(service.find(orderId).isEmpty());

        listener.receive(delivery);
        var first = service.find(orderId).orElseThrow();
        listener.receive(delivery);

        assertEquals(first, service.find(orderId).orElseThrow());
        assertEquals(eventId, first.eventId());
        assertEquals(buyerId, first.buyerId());
        assertEquals("ORDER_CREATED", first.type());

        assertThrows(AmqpRejectAndDontRequeueException.class,
                () -> listener.receive(message(id(), orderId, buyerId, itemId)));
        assertEquals(first, service.find(orderId).orElseThrow());

        String otherOrderId = id();
        assertThrows(AmqpRejectAndDontRequeueException.class,
                () -> listener.receive(message(eventId, otherOrderId, buyerId, itemId)));
        assertTrue(service.find(otherOrderId).isEmpty());
    }

    @Test
    void invalidEnvelopeIsRejectedAndWritesNothing() {
        var listener = new OrderCreatedListener(mapper, service);
        long before = repository.count();
        var invalid = new Message("{\"type\":\"ORDER_CREATED\"}".getBytes(StandardCharsets.UTF_8));
        assertThrows(AmqpRejectAndDontRequeueException.class, () -> listener.receive(invalid));
        assertEquals(before, repository.count());
    }

    private static Message message(String eventId, String orderId, String buyerId, String itemId) {
        String json = """
                {"eventId":"%s","type":"ORDER_CREATED","version":1,
                 "orderId":"%s","buyerId":"%s","itemId":"%s","amount":12.50,
                 "occurredAt":"2026-12-01T04:30:45Z"}
                """.formatted(eventId, orderId, buyerId, itemId);
        return new Message(json.getBytes(StandardCharsets.UTF_8));
    }

    private static String id() {
        return UUID.randomUUID().toString();
    }
}
