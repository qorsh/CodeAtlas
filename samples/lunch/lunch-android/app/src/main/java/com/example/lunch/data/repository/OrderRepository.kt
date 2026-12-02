package com.example.lunch.data.repository

import com.example.lunch.data.model.Order
import com.example.lunch.data.model.OrderSummary
import com.example.lunch.data.model.PayMethod
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.CreateOrderRequest
import com.example.lunch.data.remote.LunchApi

/** 주문하기 · 주문 내역 · 취소 · 수령. */
class OrderRepository(
    private val api: LunchApi,
    private val errors: ApiErrorConverter,
) {
    // 장바구니에 담긴 것이 그대로 주문이 된다. 결제까지 서버가 한 번에 한다.
    suspend fun createOrder(payMethod: PayMethod, couponId: Long?, pickupTime: String): Order =
        errors.call { api.createOrder(CreateOrderRequest(payMethod, couponId, pickupTime)) }

    suspend fun getOrders(): List<OrderSummary> =
        errors.call { api.getOrders() }

    suspend fun getOrder(orderId: Long): Order =
        errors.call { api.getOrder(orderId) }

    suspend fun cancelOrder(orderId: Long): Order =
        errors.call { api.cancelOrder(orderId) }

    suspend fun pickupOrder(orderId: Long): Order =
        errors.call { api.pickupOrder(orderId) }
}
