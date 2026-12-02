package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 할인 쿠폰. [discount] 는 깎아 주는 금액(원), [expiresOn] 은 "2026-12-31" 꼴의 날짜다. */
@Serializable
data class Coupon(
    val id: Long,
    val name: String,
    val discount: Int,
    val minOrderPrice: Int,
    val expiresOn: String,
    val used: Boolean,
) {
    // 날짜가 yyyy-MM-dd 꼴이라 문자열로 견줘도 순서가 맞는다. 만료일 당일까지는 쓸 수 있다고 본다.
    fun isExpired(today: String): Boolean = expiresOn < today

    // 화면에서 미리 걸러 보이는 용도다. 마지막 판단은 서버가 한다(COUPON_NOT_USABLE).
    fun isUsableFor(orderPrice: Int, today: String): Boolean =
        !used && !isExpired(today) && orderPrice >= minOrderPrice
}
