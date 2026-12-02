package com.example.lunch.ui.cart

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.R
import com.example.lunch.data.model.Cart
import com.example.lunch.data.model.CartItem
import com.example.lunch.data.remote.ApiException
import com.example.lunch.data.remote.ErrorCode
import com.example.lunch.data.repository.CartRepository
import com.example.lunch.data.repository.StoreRepository
import com.example.lunch.ui.common.toMessageRes
import java.io.IOException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class CartUiState(
    val loading: Boolean = true,
    val cart: Cart? = null,
    // 지금 바꾸는 중인 줄. 그 줄의 단추를 잠근다.
    val busyItemId: Long? = null,
    @StringRes val errorRes: Int? = null,
    @StringRes val messageRes: Int? = null,
)

/** 장바구니. 담긴 것을 보고, 하나 더 담거나 뺀다. */
class CartViewModel(
    private val cartRepository: CartRepository,
    private val storeRepository: StoreRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(CartUiState(cart = cartRepository.cart.value))
    val uiState: StateFlow<CartUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        // 장바구니의 내용은 저장소가 들고 있는 것을 그대로 따른다.
        viewModelScope.launch {
            cartRepository.cart.collect { cart ->
                _uiState.update { it.copy(cart = cart) }
            }
        }
    }

    // 화면에 들어올 때마다 부른다.
    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                cartRepository.getCart()
                _uiState.update { it.copy(loading = false) }
            } catch (e: IOException) {
                val res = e.toMessageRes()
                _uiState.update {
                    // 보여 줄 장바구니가 이미 있으면 화면을 덮지 않고 스낵바로만 알린다.
                    if (it.cart == null) {
                        it.copy(loading = false, errorRes = res)
                    } else {
                        it.copy(loading = false, messageRes = res)
                    }
                }
            }
        }
    }

    fun addOneMore(item: CartItem) {
        if (_uiState.value.busyItemId != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(busyItemId = item.id) }
            try {
                cartRepository.addItem(item.menuId, quantity = 1)
                _uiState.update { it.copy(busyItemId = null) }
            } catch (e: IOException) {
                _uiState.update { it.copy(busyItemId = null, messageRes = e.toMessageRes()) }
                // 그사이 품절됐다. 뒤에 있는 메뉴 목록을 다시 받게 한다.
                val code = (e as? ApiException)?.code
                if (code == ErrorCode.SOLD_OUT || code == ErrorCode.MENU_NOT_FOUND) {
                    storeRepository.invalidateMenus()
                }
            }
        }
    }

    fun removeItem(itemId: Long) {
        if (_uiState.value.busyItemId != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(busyItemId = itemId) }
            try {
                cartRepository.removeItem(itemId)
                _uiState.update { it.copy(busyItemId = null, messageRes = R.string.cart_removed) }
            } catch (e: IOException) {
                _uiState.update { it.copy(busyItemId = null, messageRes = e.toMessageRes()) }
                // 이미 빠진 줄이다. 서버의 장바구니로 다시 맞춘다.
                if ((e as? ApiException)?.code == ErrorCode.CART_ITEM_NOT_FOUND) load()
            }
        }
    }

    fun messageShown() {
        _uiState.update { it.copy(messageRes = null) }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                CartViewModel(
                    cartRepository = container.cartRepository,
                    storeRepository = container.storeRepository,
                )
            }
        }
    }
}
