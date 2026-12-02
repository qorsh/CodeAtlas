package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 장바구니. 서버가 들고 있고, 바꿀 때마다 전체를 다시 돌려준다. */
@Serializable
data class Cart(
    val items: List<CartItem>,
    val totalPrice: Int,
) {
    // 담긴 수량의 합. 장바구니 버튼 옆에 보인다.
    val itemCount: Int
        get() = items.sumOf { it.quantity }
}

/** 장바구니에 담긴 메뉴 한 줄. */
@Serializable
data class CartItem(
    val id: Long,
    val menuId: Long,
    val menuName: String,
    val unitPrice: Int,
    val quantity: Int,
) {
    val linePrice: Int
        get() = unitPrice * quantity
}
