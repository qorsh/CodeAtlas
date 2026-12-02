package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 알림의 종류. */
@Serializable
enum class NotificationType {
    ORDER_PAID,
    ORDER_READY,
    ORDER_CANCELLED,
    COUPON_ISSUED,
}

/** 서버가 만든 알림(API 의 Notification). 주문과 상관없는 알림은 [orderId] 가 null 이다. */
@Serializable
data class AppNotification(
    val id: Long,
    val type: NotificationType,
    val title: String,
    val body: String,
    val orderId: Long? = null,
    val read: Boolean,
    val createdAt: String,
)
