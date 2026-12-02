package com.example.lunch.data.remote

import com.example.lunch.data.model.Member
import com.example.lunch.data.model.PayMethod
import kotlinx.serialization.Serializable

/** 1번 로그인의 요청. [pin] 은 0 으로 시작할 수 있어 문자열로 보낸다. */
@Serializable
data class LoginRequest(
    val employeeNo: String,
    val pin: String,
)

/** 1번 로그인의 응답. [expiresAt] 은 "2026-12-02T11:42:10" 꼴이다. */
@Serializable
data class LoginResponse(
    val token: String,
    val expiresAt: String,
    val member: Member,
)

/** 7번 장바구니에 담기의 요청. */
@Serializable
data class AddCartItemRequest(
    val menuId: Long,
    val quantity: Int,
)

/** 9번 주문하기의 요청. 쿠폰을 안 쓰면 [couponId] 를 null 로 보낸다(기본값을 두면 본문에서 빠진다). */
@Serializable
data class CreateOrderRequest(
    val payMethod: PayMethod,
    val couponId: Long?,
    val pickupTime: String,
)

/** 15번 쿠폰 코드 등록의 요청. */
@Serializable
data class RedeemCouponRequest(
    val code: String,
)
