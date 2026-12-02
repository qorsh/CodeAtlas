package com.example.lunch.data.remote

import java.io.IOException
import kotlinx.serialization.Serializable

/** 오류 응답의 본문. 늘 `{"code": "SOLD_OUT", "message": "품절된 메뉴입니다."}` 꼴이다. */
@Serializable
data class ApiError(
    val code: String,
    val message: String = "",
)

/** 서버가 2xx 가 아닌 응답을 돌려줬을 때 던진다. 화면 문구는 [code] 로 정한다. */
class ApiException(
    val status: Int,
    val code: String,
    val serverMessage: String,
) : IOException("HTTP $status $code") {

    // 로그인 실패도 401 이지만 그건 토큰 문제가 아니다.
    val isUnauthorized: Boolean
        get() = status == 401 && code != ErrorCode.LOGIN_FAILED
}

/** API.md 에 적힌 오류 code 가운데 앱이 부르는 1~17번에서 올 수 있는 것. */
object ErrorCode {
    const val LOGIN_FAILED = "LOGIN_FAILED"
    const val STORE_NOT_FOUND = "STORE_NOT_FOUND"
    const val MENU_NOT_FOUND = "MENU_NOT_FOUND"
    const val INVALID_QUANTITY = "INVALID_QUANTITY"
    const val SOLD_OUT = "SOLD_OUT"
    const val CART_ITEM_NOT_FOUND = "CART_ITEM_NOT_FOUND"
    const val EMPTY_CART = "EMPTY_CART"
    const val COUPON_NOT_USABLE = "COUPON_NOT_USABLE"
    const val PAYMENT_FAILED = "PAYMENT_FAILED"
    const val ORDER_NOT_FOUND = "ORDER_NOT_FOUND"
    const val ORDER_NOT_CANCELLABLE = "ORDER_NOT_CANCELLABLE"
    const val ORDER_NOT_READY = "ORDER_NOT_READY"
    const val COUPON_CODE_NOT_FOUND = "COUPON_CODE_NOT_FOUND"
    const val COUPON_ALREADY_REDEEMED = "COUPON_ALREADY_REDEEMED"
    const val NOTIFICATION_NOT_FOUND = "NOTIFICATION_NOT_FOUND"

    // 본문이 없거나 읽을 수 없을 때 앱이 대신 쓰는 값. 서버가 보내는 code 가 아니다.
    const val UNKNOWN = "UNKNOWN"
}
