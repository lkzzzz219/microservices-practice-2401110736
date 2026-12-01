package com.zjgsu.lkz.messaging;

import org.springframework.data.jpa.repository.JpaRepository;

interface OrderNotificationRepository extends JpaRepository<OrderNotification, String> {}
