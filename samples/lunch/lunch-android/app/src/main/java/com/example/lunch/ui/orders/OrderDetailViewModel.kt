package com.example.lunch.ui.orders

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.R
import com.example.lunch.data.model.Order
import com.example.lunch.data.model.OrderStatus
import com.example.lunch.data.remote.ApiException
import com.example.lunch.data.remote.ErrorCode
import com.example.lunch.data.repository.OrderRepository
import com.example.lunch.ui.common.toMessageRes
import java.io.IOException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class OrderDetailUiState(
    val loading: Boolean = true,
    val order: Order? = null,
    // 취소나 수령을 서버에 보내는 중.
    val working: Boolean = false,
    @StringRes val errorRes: Int? = null,
    @StringRes val messageRes: Int? = null,
) {
    // 취소는 결제됨(PAID)에서만, 수령은 수령 대기(READY)에서만 된다.
    val canCancel: Boolean
        get() = order?.status == OrderStatus.PAID && !working

    val canPickup: Boolean
        get() = order?.status == OrderStatus.READY && !working
}

/** 주문 상세. 취소와 수령 완료를 여기서 한다. */
class OrderDetailViewModel(
    private val orderId: Long,
    private val orderRepository: OrderRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(OrderDetailUiState())
    val uiState: StateFlow<OrderDetailUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        load()
    }

    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                val order = orderRepository.getOrder(orderId)
                _uiState.update { it.copy(loading = false, order = order) }
            } catch (e: IOException) {
                val res = e.toMessageRes()
                _uiState.update {
                    if (it.order == null) {
                        it.copy(loading = false, errorRes = res)
                    } else {
                        it.copy(loading = false, messageRes = res)
                    }
                }
            }
        }
    }

    fun cancel() {
        if (!_uiState.value.canCancel) return
        viewModelScope.launch {
            _uiState.update { it.copy(working = true) }
            try {
                val order = orderRepository.cancelOrder(orderId)
                _uiState.update { it.copy(working = false, order = order, messageRes = R.string.order_cancelled) }
            } catch (e: IOException) {
                _uiState.update { it.copy(working = false, messageRes = e.toMessageRes()) }
                // 그사이 조리가 시작됐다(ORDER_NOT_CANCELLABLE). 지금 상태를 다시 받아 단추를 맞춘다.
                // PAYMENT_FAILED 는 결제 취소가 안 된 것이라 주문은 그대로다. 문구만 보인다.
                if ((e as? ApiException)?.code == ErrorCode.ORDER_NOT_CANCELLABLE) load()
            }
        }
    }

    fun pickup() {
        if (!_uiState.value.canPickup) return
        viewModelScope.launch {
            _uiState.update { it.copy(working = true) }
            try {
                val order = orderRepository.pickupOrder(orderId)
                _uiState.update { it.copy(working = false, order = order, messageRes = R.string.order_picked_up) }
            } catch (e: IOException) {
                _uiState.update { it.copy(working = false, messageRes = e.toMessageRes()) }
                // 아직 수령 대기가 아니다(ORDER_NOT_READY). 화면이 낡았으니 다시 받는다.
                if ((e as? ApiException)?.code == ErrorCode.ORDER_NOT_READY) load()
            }
        }
    }

    fun messageShown() {
        _uiState.update { it.copy(messageRes = null) }
    }

    companion object {
        fun factory(container: AppContainer, orderId: Long): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                OrderDetailViewModel(
                    orderId = orderId,
                    orderRepository = container.orderRepository,
                )
            }
        }
    }
}
