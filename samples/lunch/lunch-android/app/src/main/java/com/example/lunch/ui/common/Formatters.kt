package com.example.lunch.ui.common

import androidx.annotation.StringRes
import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import com.example.lunch.R
import com.example.lunch.data.model.NotificationType
import com.example.lunch.data.model.OrderStatus
import com.example.lunch.data.model.PayMethod
import java.text.NumberFormat
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import java.util.Locale

/** 서버가 준 금액 · 시각 · 날짜를 화면에 보일 꼴로 바꾼다. 읽지 못한 값은 그대로 돌려준다. */
object Formatters {
    private val displayDateTime = DateTimeFormatter.ofPattern("M'월' d'일' HH:mm", Locale.KOREA)
    private val displayDate = DateTimeFormatter.ofPattern("yyyy.MM.dd", Locale.KOREA)

    // 6500 → "6,500"
    fun number(value: Int): String =
        NumberFormat.getNumberInstance(Locale.KOREA).format(value.toLong())

    // "2026-12-02T11:42:10" → "12월 2일 11:42"
    fun dateTime(value: String): String =
        try {
            LocalDateTime.parse(value).format(displayDateTime)
        } catch (e: DateTimeParseException) {
            value
        }

    // "2026-12-31" → "2026.12.31"
    fun date(value: String): String =
        try {
            LocalDate.parse(value).format(displayDate)
        } catch (e: DateTimeParseException) {
            value
        }
}

// 6500 → "6,500원"
@Composable
fun wonText(amount: Int): String = stringResource(R.string.price_won, Formatters.number(amount))

@StringRes
fun OrderStatus.labelRes(): Int = when (this) {
    OrderStatus.PAID -> R.string.order_status_paid
    OrderStatus.PREPARING -> R.string.order_status_preparing
    OrderStatus.READY -> R.string.order_status_ready
    OrderStatus.PICKED_UP -> R.string.order_status_picked_up
    OrderStatus.CANCELLED -> R.string.order_status_cancelled
}

@StringRes
fun PayMethod.labelRes(): Int = when (this) {
    PayMethod.CARD -> R.string.pay_method_card
    PayMethod.PAYROLL -> R.string.pay_method_payroll
}

@StringRes
fun NotificationType.labelRes(): Int = when (this) {
    NotificationType.ORDER_PAID -> R.string.notification_type_order_paid
    NotificationType.ORDER_READY -> R.string.notification_type_order_ready
    NotificationType.ORDER_CANCELLED -> R.string.notification_type_order_cancelled
    NotificationType.COUPON_ISSUED -> R.string.notification_type_coupon_issued
}
