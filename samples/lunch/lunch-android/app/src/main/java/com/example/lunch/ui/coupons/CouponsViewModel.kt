package com.example.lunch.ui.coupons

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.R
import com.example.lunch.data.model.Coupon
import com.example.lunch.data.repository.CouponRepository
import com.example.lunch.ui.common.toMessageRes
import java.io.IOException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class CouponsUiState(
    val loading: Boolean = true,
    val coupons: List<Coupon> = emptyList(),
    // 등록하려고 적은 쿠폰 코드.
    val code: String = "",
    val redeeming: Boolean = false,
    @StringRes val errorRes: Int? = null,
    // 코드 등록이 거절됐을 때 입력란 아래에 보인다.
    @StringRes val redeemErrorRes: Int? = null,
    @StringRes val messageRes: Int? = null,
) {
    val canRedeem: Boolean
        get() = code.isNotBlank() && !redeeming
}

/** 내 쿠폰 목록과 쿠폰 코드 등록. */
class CouponsViewModel(
    private val couponRepository: CouponRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(CouponsUiState())
    val uiState: StateFlow<CouponsUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    // 화면에 들어올 때마다 부른다. 주문에 쓴 쿠폰은 그사이 사용 완료가 된다.
    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                val coupons = couponRepository.getCoupons()
                _uiState.update { it.copy(loading = false, coupons = coupons) }
            } catch (e: IOException) {
                _uiState.update { it.copy(loading = false, errorRes = e.toMessageRes()) }
            }
        }
    }

    fun onCodeChange(value: String) {
        _uiState.update { it.copy(code = value.trim(), redeemErrorRes = null) }
    }

    fun redeem() {
        val state = _uiState.value
        if (!state.canRedeem) return
        viewModelScope.launch {
            _uiState.update { it.copy(redeeming = true, redeemErrorRes = null) }
            try {
                val coupon = couponRepository.redeem(state.code)
                _uiState.update { current ->
                    current.copy(
                        redeeming = false,
                        code = "",
                        // 새로 받은 쿠폰을 맨 위에 둔다.
                        coupons = listOf(coupon) + current.coupons.filterNot { it.id == coupon.id },
                        messageRes = R.string.coupons_redeemed,
                    )
                }
            } catch (e: IOException) {
                // COUPON_CODE_NOT_FOUND · COUPON_ALREADY_REDEEMED 가 여기로 온다.
                _uiState.update { it.copy(redeeming = false, redeemErrorRes = e.toMessageRes()) }
            }
        }
    }

    fun messageShown() {
        _uiState.update { it.copy(messageRes = null) }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { CouponsViewModel(container.couponRepository) }
        }
    }
}
