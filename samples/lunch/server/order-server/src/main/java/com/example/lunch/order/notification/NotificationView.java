package com.example.lunch.order.notification;

import java.time.LocalDateTime;

public record NotificationView(Long id, String type, String title, String body, Long orderId, boolean read, LocalDateTime createdAt) {
    public static NotificationView of(Notification n) {
        return new NotificationView(n.getId(), n.getType(), n.getTitle(), n.getBody(), n.getOrderId(), n.isRead(), n.getCreatedAt());
    }
}
