package com.zjgsu.lkz.messaging;

import jakarta.persistence.EntityManager;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.ObjectMapper;

@Component
@ConditionalOnProperty(name = "app.messaging.enabled", havingValue = "true")
class OrderOutboxRecorder {
    private final EntityManager entityManager;
    private final ObjectMapper json;

    OrderOutboxRecorder(EntityManager entityManager, ObjectMapper json) {
        this.entityManager = entityManager;
        this.json = json;
    }

    @EventListener
    @Transactional(propagation = Propagation.MANDATORY)
    public void record(OrderCreatedEvent event) {
        entityManager.persist(new OrderOutboxEntry(event, json.writeValueAsString(event)));
    }
}
