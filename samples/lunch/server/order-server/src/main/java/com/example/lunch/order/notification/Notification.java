package com.example.lunch.order.notification;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;

/** 앱의 알림함에 쌓이는 알림 하나. */
@Entity
@Table(name = "notifications")
public class Notification {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private Long memberId;
    private String type;
    private String title;
    private String body;
    private Long orderId;

    @Column(name = "is_read")
    private boolean read;

    private LocalDateTime createdAt;

    protected Notification() {
    }

    public Notification(Long memberId, String type, String title, String body, Long orderId) {
        this.memberId = memberId;
        this.type = type;
        this.title = title;
        this.body = body;
        this.orderId = orderId;
        this.createdAt = LocalDateTime.now().truncatedTo(ChronoUnit.SECONDS);
    }

    public void markRead() {
        this.read = true;
    }

    public Long getId() {
        return id;
    }

    public String getType() {
        return type;
    }

    public String getTitle() {
        return title;
    }

    public String getBody() {
        return body;
    }

    public Long getOrderId() {
        return orderId;
    }

    public boolean isRead() {
        return read;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }
}
