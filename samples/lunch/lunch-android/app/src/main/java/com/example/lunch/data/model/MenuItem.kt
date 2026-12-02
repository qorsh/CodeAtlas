package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 매장의 메뉴 하나. 목록과 상세가 같은 모양을 쓴다. */
@Serializable
data class MenuItem(
    val id: Long,
    val storeId: Long,
    val name: String,
    val category: String,
    val price: Int,
    val soldOut: Boolean,
    val remaining: Int,
    // 아래 둘은 상세 응답에만 온다.
    val description: String? = null,
    val calories: Int? = null,
) {
    val orderable: Boolean
        get() = !soldOut && remaining > 0
}
