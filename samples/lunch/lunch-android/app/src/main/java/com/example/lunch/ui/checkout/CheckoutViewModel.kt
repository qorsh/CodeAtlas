package com.example.lunch.ui.checkout

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.R
import com.example.lunch.data.model.Cart
import com.example.lunch.data.model.Coupon
import com.example.lunch.data.model.PayMethod
import com.example.lunch.data.remote.ApiException
import com.example.lunch.data.remote.ErrorCode
import com.example.lunch.data.repository.CartRepository
import com.example.lunch.data.repository.CouponRepository
import com.example.lunch.data.repository.OrderRepository
import com.example.lunch.data.repository.StoreRepository
import com.example.lunch.ui.common.toMessageRes
import java.io.IOException
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class CheckoutUiState(
    val loading: Boolean = true,
    val cart: Cart? = null,
    // 이 주문에 쓸 수 있는 쿠폰만 담는다.
    val coupons: List<Coupon> = emptyList(),
    val selectedCouponId: Long? = null,
    val payMethod: PayMethod = PayMethod.CARD,
    val pickupTimes: List<String> = emptyList(),
    val pickupTime: String? = null,
    val submitting: Boolean = false,
    // 결제가 실패(PAYMENT_FAILED)해 같은 내용으로 다시 해 볼 수 있는 상태.
    val paymentFailed: Boolean = false,
    // 품절 · 빈 장바구니처럼 장바구니부터 다시 봐야 하는 상태.
    val cartNeedsReview: Boolean = false,
    // 주문이 되면 채워진다. 화면이 이것을 보고 주문 상세로 옮긴다.
    val completedOrderId: Long? = null,
    @StringRes val loadErrorRes: Int? = null,
    @StringRes val submitErrorRes: Int? = null,
) {
    val totalPrice: Int
        get() = cart?.totalPrice ?: 0

    val discount: Int
        get() {
            val coupon = coupons.firstOrNull { it.id == selectedCouponId } ?: return 0
            return minOf(coupon.discount, totalPrice)
        }

    // 미리 보이는 금액이다. 실제 결제 금액은 서버가 돌려준 주문의 paidAmount 다.
    val payAmount: Int
        get() = totalPrice - discount

    val canSubmit: Boolean
        get() = cart?.items?.isNotEmpty() == true &&
            pickupTime != null &&
            !submitting &&
            !cartNeedsReview &&
            completedOrderId == null
}

/** 결제 화면. 결제 수단 · 쿠폰 · 수령 시간을 골라 주문한다. */
class CheckoutViewModel(
    private val cartRepository: CartRepository,
    private val couponRepository: CouponRepository,
    private val orderRepository: OrderRepository,
    private val storeRepository: StoreRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(CheckoutUiState())
    val uiState: StateFlow<CheckoutUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    init {
        load()
    }

    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, loadErrorRes = null) }
            try {
                val cart = cartRepository.getCart()
                val today = LocalDate.now().toString()
                val coupons = couponRepository.getCoupons().filter { it.isUsableFor(cart.totalPrice, today) }
                val times = pickupSlots(LocalTime.now())
                _uiState.update { state ->
                    val couponStillUsable = coupons.any { it.id == state.selectedCouponId }
                    val timeStillOpen = state.pickupTime != null && state.pickupTime in times
                    state.copy(
                        loading = false,
                        cart = cart,
                        coupons = coupons,
                        selectedCouponId = if (couponStillUsable) state.selectedCouponId else null,
                        pickupTimes = times,
                        pickupTime = if (timeStillOpen) state.pickupTime else times.firstOrNull(),
                    )
                }
            } catch (e: IOException) {
                _uiState.update { it.copy(loading = false, loadErrorRes = e.toMessageRes()) }
            }
        }
    }

    fun selectPayMethod(payMethod: PayMethod) {
        _uiState.update { it.copy(payMethod = payMethod, submitErrorRes = null, paymentFailed = false) }
    }

    fun selectCoupon(couponId: Long?) {
        _uiState.update { it.copy(selectedCouponId = couponId, submitErrorRes = null) }
    }

    fun selectPickupTime(pickupTime: String) {
        _uiState.update { it.copy(pickupTime = pickupTime) }
    }

    fun submitOrder() {
        val state = _uiState.value
        val pickupTime = state.pickupTime ?: return
        if (!state.canSubmit) return
        viewModelScope.launch {
            _uiState.update { it.copy(submitting = true, submitErrorRes = null, paymentFailed = false) }
            try {
                val order = orderRepository.createOrder(state.payMethod, state.selectedCouponId, pickupTime)
                cartRepository.markEmptied()
                _uiState.update { it.copy(submitting = false, completedOrderId = order.id) }
            } catch (e: ApiException) {
                onOrderRejected(e)
            } catch (e: IOException) {
                // 응답을 못 받았을 뿐 주문이 됐을 수도 있다. 같은 주문을 또 넣지 않게 안내만 한다.
                _uiState.update {
                    it.copy(submitting = false, submitErrorRes = R.string.checkout_result_unknown)
                }
            }
        }
    }

    private suspend fun onOrderRejected(e: ApiException) {
        _uiState.update { it.copy(submitting = false, submitErrorRes = e.toMessageRes()) }
        when (e.code) {
            // 결제 서버 쪽 실패다. 주문은 만들어지지 않았으니 그대로 다시 해 볼 수 있다.
            ErrorCode.PAYMENT_FAILED -> _uiState.update { it.copy(paymentFailed = true) }

            // 담아 둔 사이에 품절됐다. 메뉴 목록을 다시 받게 하고 장바구니로 돌려보낸다.
            ErrorCode.SOLD_OUT -> {
                storeRepository.invalidateMenus()
                _uiState.update { it.copy(cartNeedsReview = true) }
            }

            ErrorCode.EMPTY_CART -> {
                cartRepository.markEmptied()
                _uiState.update { it.copy(cartNeedsReview = true) }
            }

            // 쿠폰이 그사이 쓰였거나 만료됐다. 고른 것을 풀고 쿠폰을 다시 받는다.
            ErrorCode.COUPON_NOT_USABLE -> {
                _uiState.update { it.copy(selectedCouponId = null) }
                reloadCoupons()
            }
        }
    }

    private suspend fun reloadCoupons() {
        try {
            val today = LocalDate.now().toString()
            val totalPrice = _uiState.value.totalPrice
            val coupons = couponRepository.getCoupons().filter { it.isUsableFor(totalPrice, today) }
            _uiState.update { it.copy(coupons = coupons) }
        } catch (e: IOException) {
            // 못 받아도 주문은 쿠폰 없이 할 수 있다. 목록만 비운다.
            _uiState.update { it.copy(coupons = emptyList()) }
        }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer {
                CheckoutViewModel(
                    cartRepository = container.cartRepository,
                    couponRepository = container.couponRepository,
                    orderRepository = container.orderRepository,
                    storeRepository = container.storeRepository,
                )
            }
        }
    }
}

private val LUNCH_START: LocalTime = LocalTime.of(11, 30)
private val LUNCH_END: LocalTime = LocalTime.of(13, 30)
private val SLOT_FORMAT: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
private const val SLOT_MINUTES = 10L
private const val PREPARE_MINUTES = 15L

// 지금 고를 수 있는 수령 시간("12:10" 꼴). 점심 시간대 안에서 10분 간격이고, 준비 시간만큼은 띄운다.
internal fun pickupSlots(now: LocalTime): List<String> {
    if (now.isAfter(LUNCH_END)) return emptyList()
    val earliest = now.plusMinutes(PREPARE_MINUTES)
    val slots = mutableListOf<String>()
    var slot = LUNCH_START
    while (!slot.isAfter(LUNCH_END)) {
        if (!slot.isBefore(earliest)) slots += slot.format(SLOT_FORMAT)
        slot = slot.plusMinutes(SLOT_MINUTES)
    }
    return slots
}
