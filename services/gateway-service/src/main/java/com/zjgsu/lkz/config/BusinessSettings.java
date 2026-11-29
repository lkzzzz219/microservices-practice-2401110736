package com.zjgsu.lkz.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.context.config.annotation.RefreshScope;
import org.springframework.stereotype.Component;

/** Only non-secret business configuration is eligible for refresh. */
@Component
@RefreshScope
public class BusinessSettings {
    private final String notice;
    private final String environment;
    private final boolean acceptingOrders;

    public BusinessSettings(@Value("${campustrade.notice:Local configuration}") String notice,
            @Value("${campustrade.environment:unit}") String environment,
            @Value("${campustrade.accepting-orders:true}") boolean acceptingOrders) {
        this.notice = notice;
        this.environment = environment;
        this.acceptingOrders = acceptingOrders;
    }
    public String notice() { return notice; }
    public String environment() { return environment; }
    public boolean acceptingOrders() { return acceptingOrders; }
}
