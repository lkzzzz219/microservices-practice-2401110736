package com.zjgsu.lkz.messaging;

import com.zjgsu.lkz.exception.ResourceNotFoundException;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
class OrderNotificationController {
    private final OrderNotificationService notifications;

    OrderNotificationController(OrderNotificationService notifications) {
        this.notifications = notifications;
    }

    @GetMapping("/api/orders/{orderId}/notification")
    OrderNotification.NotificationResponse get(@PathVariable String orderId, JwtAuthenticationToken auth) {
        if (auth == null) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        }
        var notification = notifications.find(orderId)
                .orElseThrow(() -> new ResourceNotFoundException("订单通知尚未生成"));
        if (!notification.buyerId().equals(auth.getToken().getSubject())
                && auth.getAuthorities().stream().noneMatch(role -> role.getAuthority().equals("ROLE_ADMIN"))) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "只能查看自己的订单通知");
        }
        return notification;
    }
}
