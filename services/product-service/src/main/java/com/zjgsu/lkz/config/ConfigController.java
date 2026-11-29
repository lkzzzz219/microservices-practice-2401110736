package com.zjgsu.lkz.config;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import org.springframework.core.env.Environment;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** Whitelisted, ADMIN-only view. This singleton is not refresh scoped. */
@RestController
public class ConfigController {
    private final BusinessSettings settings;
    private final Environment env;
    private final String startupId = UUID.randomUUID().toString();
    private final String startedAt = Instant.now().toString();
    public ConfigController(BusinessSettings settings, Environment env) {
        this.settings = settings;
        this.env = env;
    }
    @GetMapping("/api/items/config")
    public Map<String, Object> current() {
        String profile = env.getActiveProfiles().length > 0
                ? env.getActiveProfiles()[0] : env.getDefaultProfiles()[0];
        return Map.of("service", "product-service", "profile", profile,
                "dataId", "product-service-" + profile + ".yaml",
                "group", env.getProperty("spring.cloud.nacos.config.group", "PERSONAL_CONFIG"),
                "environment", settings.environment(), "notice", settings.notice(),
                "acceptingOrders", settings.acceptingOrders(),
                "startupId", startupId, "startedAt", startedAt,
                "instance", env.getProperty("INSTANCE_ID", "product-service"));
    }
}
