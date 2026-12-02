package com.example.lunch.ui.menu

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.R
import com.example.lunch.data.model.MenuItem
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

data class MenuDetailUiState(
    val loading: Boolean = true,
    val menu: MenuItem? = null,
    val quantity: Int = 1,
    val adding: Boolean = false,
    val cartCount: Int = 0,
    @StringRes val errorRes: Int? = null,
    @StringRes val messageRes: Int? = null,
) {
    // 남은 수량과 한 번에 담을 수 있는 수량 가운데 작은 쪽.
    val maxQuantity: Int
        get() = minOf(menu?.remaining ?: 0, MenuDetailViewModel.MAX_QUANTITY_PER_ADD)

    val canAdd: Boolean
        get() = menu?.orderable == true && !adding && quantity in 1..maxQuantity

    val linePrice: Int
        get() = (menu?.price ?: 0) * quantity
}

/** 메뉴 상세. 수량을 골라 장바구니에 담는다. */
class MenuDetailViewModel(
    private val menuId: Long,
    private val storeRepository: StoreRepository,
    private val cartRepository: CartRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(MenuDetailUiState())
    val uiState: StateFlow<MenuDetailUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        viewModelScope.launch {
            cartRepository.cart.collect { cart ->
                _uiState.update { it.copy(cartCount = cart?.itemCount ?: 0) }
            }
        }
        load()
    }

    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                val menu = storeRepository.getMenu(menuId)
                _uiState.update { state ->
                    val max = minOf(menu.remaining, MAX_QUANTITY_PER_ADD)
                    state.copy(
                        loading = false,
                        menu = menu,
                        quantity = state.quantity.coerceIn(1, maxOf(1, max)),
                    )
                }
            } catch (e: IOException) {
                _uiState.update { it.copy(loading = false, errorRes = e.toMessageRes()) }
            }
        }
    }

    fun increaseQuantity() {
        _uiState.update { if (it.quantity < it.maxQuantity) it.copy(quantity = it.quantity + 1) else it }
    }

    fun decreaseQuantity() {
        _uiState.update { if (it.quantity > 1) it.copy(quantity = it.quantity - 1) else it }
    }

    fun addToCart() {
        val state = _uiState.value
        val menu = state.menu ?: return
        if (!state.canAdd) return
        viewModelScope.launch {
            _uiState.update { it.copy(adding = true) }
            try {
                cartRepository.addItem(menu.id, state.quantity)
                _uiState.update { it.copy(adding = false, quantity = 1, messageRes = R.string.menu_added) }
            } catch (e: IOException) {
                _uiState.update { it.copy(adding = false, messageRes = e.toMessageRes()) }
                // 재고가 달라졌다는 뜻이다. 상세를 다시 받고, 뒤에 있는 목록도 다시 받게 한다.
                val code = (e as? ApiException)?.code
                if (code == ErrorCode.SOLD_OUT || code == ErrorCode.INVALID_QUANTITY) {
                    storeRepository.invalidateMenus()
                    load()
                }
            }
        }
    }

    fun messageShown() {
        _uiState.update { it.copy(messageRes = null) }
    }

    companion object {
        const val MAX_QUANTITY_PER_ADD = 9

        fun factory(container: AppContainer, menuId: Long): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                MenuDetailViewModel(
                    menuId = menuId,
                    storeRepository = container.storeRepository,
                    cartRepository = container.cartRepository,
                )
            }
        }
    }
}
