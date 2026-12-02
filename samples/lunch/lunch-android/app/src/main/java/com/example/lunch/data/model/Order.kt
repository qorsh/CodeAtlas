package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 주문의 상태. PAID → PREPARING → READY → PICKED_UP 순서로 가고, 취소는 PAID 에서만 된다. */
@Serializable
enum class OrderStatus {
    PAID,
    PREPARING,
    READY,
    PICKED_UP,
    CANCELLED,
}

/** 결제 수단. CARD 는 사원증 카드, PAYROLL 은 급여공제다. */
@Serializable
enum class PayMethod {
    CARD,
    PAYROLL,
}

/** 주문에 든 메뉴 한 줄. */
@Serializable
data class OrderItem(
    val menuId: Long,
    val menuName: String,
    val unitPrice: Int,
    val quantity: Int,
) {
    val linePrice: Int
        get() = unitPrice * quantity
}

/** 주문 하나의 전체 내용. */
@Serializable
data class Order(
    val id: Long,
    val status: OrderStatus,
    val storeName: String,
    val items: List<OrderItem>,
    val totalPrice: Int,
    val discount: Int,
    val paidAmount: Int,
    val payMethod: PayMethod,
    val paymentId: String,
    val pickupNumber: String,
    val pickupTime: String,
    val orderedAt: String,
)

/** 주문 내역 목록에 쓰는 요약. */
@Serializable
data class OrderSummary(
    val id: Long,
    val status: OrderStatus,
    val storeName: String,
    val paidAmount: Int,
    val pickupNumber: String,
    val orderedAt: String,
)
