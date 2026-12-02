package com.example.lunch.ui.common

import androidx.annotation.StringRes
import com.example.lunch.R
import com.example.lunch.data.remote.ApiException
import com.example.lunch.data.remote.ErrorCode
import java.io.IOException

/** 서버의 오류 code 를 화면 문구로 바꾸는 한 곳. 문구는 strings.xml 의 error_* 에 있다. */
object ErrorMessages {

    @StringRes
    fun forCode(code: String): Int = when (code) {
        ErrorCode.LOGIN_FAILED -> R.string.error_login_failed
        ErrorCode.STORE_NOT_FOUND -> R.string.error_store_not_found
        ErrorCode.MENU_NOT_FOUND -> R.string.error_menu_not_found
        ErrorCode.INVALID_QUANTITY -> R.string.error_invalid_quantity
        ErrorCode.SOLD_OUT -> R.string.error_sold_out
        ErrorCode.CART_ITEM_NOT_FOUND -> R.string.error_cart_item_not_found
        ErrorCode.EMPTY_CART -> R.string.error_empty_cart
        ErrorCode.COUPON_NOT_USABLE -> R.string.error_coupon_not_usable
        ErrorCode.PAYMENT_FAILED -> R.string.error_payment_failed
        ErrorCode.ORDER_NOT_FOUND -> R.string.error_order_not_found
        ErrorCode.ORDER_NOT_CANCELLABLE -> R.string.error_order_not_cancellable
        ErrorCode.ORDER_NOT_READY -> R.string.error_order_not_ready
        ErrorCode.COUPON_CODE_NOT_FOUND -> R.string.error_coupon_code_not_found
        ErrorCode.COUPON_ALREADY_REDEEMED -> R.string.error_coupon_already_redeemed
        ErrorCode.NOTIFICATION_NOT_FOUND -> R.string.error_notification_not_found
        else -> R.string.error_unknown
    }
}

// 뷰모델이 잡은 예외를 문구로 바꿀 때 쓴다. 401 은 code 와 상관없이 만료 안내를 보인다.
@StringRes
fun Throwable.toMessageRes(): Int = when (this) {
    is ApiException -> if (isUnauthorized) R.string.error_session_expired else ErrorMessages.forCode(code)
    is IOException -> R.string.error_network
    else -> R.string.error_unknown
}
