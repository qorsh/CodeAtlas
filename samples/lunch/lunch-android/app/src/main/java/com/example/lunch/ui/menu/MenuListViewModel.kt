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
import com.example.lunch.data.model.Store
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

data class MenuListUiState(
    val loading: Boolean = true,
    val store: Store? = null,
    val menus: List<MenuItem> = emptyList(),
    // null 이면 전체를 보인다.
    val selectedCategory: String? = null,
    val cartCount: Int = 0,
    // 지금 담는 중인 메뉴. 같은 단추를 두 번 누르지 못하게 한다.
    val addingMenuId: Long? = null,
    @StringRes val errorRes: Int? = null,
    @StringRes val messageRes: Int? = null,
) {
    val categories: List<String>
        get() = menus.map { it.category }.distinct()

    val visibleMenus: List<MenuItem>
        get() = if (selectedCategory == null) menus else menus.filter { it.category == selectedCategory }
}

/** 매장 하나의 메뉴 목록. 목록에서 바로 하나씩 담을 수 있다. */
class MenuListViewModel(
    private val storeId: Long,
    private val storeRepository: StoreRepository,
    private val cartRepository: CartRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(MenuListUiState())
    val uiState: StateFlow<MenuListUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        viewModelScope.launch {
            cartRepository.cart.collect { cart ->
                _uiState.update { it.copy(cartCount = cart?.itemCount ?: 0) }
            }
        }
        // 상세 · 장바구니 · 결제 화면에서 품절을 알게 되면 목록을 다시 받는다.
        viewModelScope.launch {
            storeRepository.menuInvalidations.collect { load() }
        }
        load()
    }

    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                val store = storeRepository.getStore(storeId)
                val menus = storeRepository.getMenus(storeId)
                _uiState.update { state ->
                    val categoryStillThere = menus.any { it.category == state.selectedCategory }
                    state.copy(
                        loading = false,
                        store = store,
                        menus = menus,
                        selectedCategory = if (categoryStillThere) state.selectedCategory else null,
                    )
                }
            } catch (e: IOException) {
                _uiState.update { it.copy(loading = false, errorRes = e.toMessageRes()) }
            }
        }
    }

    fun selectCategory(category: String?) {
        _uiState.update { it.copy(selectedCategory = category) }
    }

    // 목록의 "담기". 한 개를 담는다.
    fun quickAdd(menuId: Long) {
        if (_uiState.value.addingMenuId != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(addingMenuId = menuId) }
            try {
                cartRepository.addItem(menuId, quantity = 1)
                _uiState.update { it.copy(addingMenuId = null, messageRes = R.string.menu_added) }
            } catch (e: IOException) {
                _uiState.update { it.copy(addingMenuId = null, messageRes = e.toMessageRes()) }
                // 품절됐거나 없어진 메뉴다. 보고 있는 목록이 낡았으니 다시 받는다.
                val code = (e as? ApiException)?.code
                if (code == ErrorCode.SOLD_OUT || code == ErrorCode.MENU_NOT_FOUND) load()
            }
        }
    }

    fun messageShown() {
        _uiState.update { it.copy(messageRes = null) }
    }

    companion object {
        fun factory(container: AppContainer, storeId: Long): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                MenuListViewModel(
                    storeId = storeId,
                    storeRepository = container.storeRepository,
                    cartRepository = container.cartRepository,
                )
            }
        }
    }
}
