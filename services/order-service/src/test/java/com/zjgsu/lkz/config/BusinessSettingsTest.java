package com.zjgsu.lkz.config;

import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.cloud.context.scope.refresh.RefreshScope;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.core.env.MapPropertySource;
import static org.junit.jupiter.api.Assertions.*;

class BusinessSettingsTest {
    @Test void refreshedValuesKeepTheSameApplicationInstance() {
        Map<String,Object> values = new HashMap<>(Map.of("campustrade.notice", "before",
                "campustrade.environment", "dev", "campustrade.accepting-orders", "true"));
        try (var context = new AnnotationConfigApplicationContext()) {
            context.getEnvironment().getPropertySources().addFirst(new MapPropertySource("fixture", values));
            context.register(RefreshScope.class, BusinessSettings.class, ConfigController.class);
            context.refresh();
            var controller = context.getBean(ConfigController.class);
            var before = controller.current();
            assertEquals("before", before.get("notice"));
            assertEquals(true, before.get("acceptingOrders"));
            values.put("campustrade.notice", "after");
            values.put("campustrade.accepting-orders", "false");
            context.getBean(RefreshScope.class).refreshAll();
            var after = controller.current();
            assertEquals("after", after.get("notice"));
            assertEquals(false, after.get("acceptingOrders"));
            assertEquals(before.get("startupId"), after.get("startupId"));
            assertEquals(before.get("startedAt"), after.get("startedAt"));
            assertFalse(after.containsKey("password"));
        }
    }
}
