package com.example.lunch.data.repository

import com.example.lunch.data.model.Cart
import com.example.lunch.data.remote.AddCartItemRequest
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.LunchApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** 장바구니. 서버가 돌려준 마지막 모습을 [cart] 로 여러 화면이 함께 본다. */
class CartRepository(
    private val api: LunchApi,
    private val errors: ApiErrorConverter,
) {
    private val _cart = MutableStateFlow<Cart?>(null)
    val cart: StateFlow<Cart?> = _cart.asStateFlow()

    suspend fun getCart(): Cart {
        val latest = errors.call { api.getCart() }
        _cart.value = latest
        return latest
    }

    suspend fun addItem(menuId: Long, quantity: Int): Cart {
        val latest = errors.call { api.addCartItem(AddCartItemRequest(menuId, quantity)) }
        _cart.value = latest
        return latest
    }

    suspend fun removeItem(itemId: Long): Cart {
        val latest = errors.call { api.removeCartItem(itemId) }
        _cart.value = latest
        return latest
    }

    // 주문이 되면 서버가 장바구니를 비운다. 다시 묻지 않고 앱 쪽도 비워 둔다.
    fun markEmptied() {
        _cart.value = Cart(items = emptyList(), totalPrice = 0)
    }
}
