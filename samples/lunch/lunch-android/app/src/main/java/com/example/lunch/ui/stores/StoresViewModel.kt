package com.example.lunch.ui.stores

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.data.model.Member
import com.example.lunch.data.model.Store
import com.example.lunch.data.repository.AuthRepository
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

data class StoresUiState(
    val loading: Boolean = true,
    val member: Member? = null,
    val stores: List<Store> = emptyList(),
    val cartCount: Int = 0,
    @StringRes val errorRes: Int? = null,
)

/** 첫 화면. 내 정보와 매장 목록을 받고, 장바구니에 담긴 수량도 함께 보인다. */
class StoresViewModel(
    private val authRepository: AuthRepository,
    private val storeRepository: StoreRepository,
    private val cartRepository: CartRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(StoresUiState(member = authRepository.member.value))
    val uiState: StateFlow<StoresUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        viewModelScope.launch {
            cartRepository.cart.collect { cart ->
                _uiState.update { it.copy(cartCount = cart?.itemCount ?: 0) }
            }
        }
    }

    // 화면에 들어올 때마다 부른다. 앞선 요청이 남아 있으면 버린다.
    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                val member = authRepository.fetchMe()
                val stores = storeRepository.getStores()
                cartRepository.getCart()
                _uiState.update { it.copy(loading = false, member = member, stores = stores) }
            } catch (e: IOException) {
                _uiState.update { it.copy(loading = false, errorRes = e.toMessageRes()) }
            }
        }
    }

    fun logout() {
        authRepository.logout()
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                StoresViewModel(
                    authRepository = container.authRepository,
                    storeRepository = container.storeRepository,
                    cartRepository = container.cartRepository,
                )
            }
        }
    }
}
