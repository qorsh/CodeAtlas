package com.example.lunch.ui.checkout

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ElevatedFilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.Cart
import com.example.lunch.data.model.PayMethod
import com.example.lunch.ui.common.EmptyBox
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.LabelValueRow
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.labelRes
import com.example.lunch.ui.common.wonText

@Composable
fun CheckoutScreen(
    viewModel: CheckoutViewModel,
    onBack: () -> Unit,
    onOrderCompleted: (Long) -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()

    // 주문이 되면 주문 상세로 옮긴다.
    val completedOrderId = state.completedOrderId
    LaunchedEffect(completedOrderId) {
        if (completedOrderId != null) onOrderCompleted(completedOrderId)
    }

    Scaffold(
        topBar = {
            LunchTopBar(title = stringResource(R.string.checkout_title), onBack = onBack)
        },
    ) { padding ->
        val cart = state.cart
        val loadErrorRes = state.loadErrorRes
        when {
            cart == null && loadErrorRes != null ->
                ErrorBox(loadErrorRes, Modifier.padding(padding), onRetry = viewModel::load)

            cart == null -> LoadingBox(Modifier.padding(padding))

            cart.items.isEmpty() -> EmptyBox(R.string.cart_empty, Modifier.padding(padding))

            else -> CheckoutContent(
                cart = cart,
                state = state,
                onPayMethodSelect = viewModel::selectPayMethod,
                onCouponSelect = viewModel::selectCoupon,
                onPickupTimeSelect = viewModel::selectPickupTime,
                onSubmit = viewModel::submitOrder,
                onBackToCart = onBack,
                modifier = Modifier.padding(padding),
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CheckoutContent(
    cart: Cart,
    state: CheckoutUiState,
    onPayMethodSelect: (PayMethod) -> Unit,
    onCouponSelect: (Long?) -> Unit,
    onPickupTimeSelect: (String) -> Unit,
    onSubmit: () -> Unit,
    onBackToCart: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val editable = !state.submitting

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        SectionTitle(R.string.checkout_section_items)
        cart.items.forEach { item ->
            LabelValueRow(
                label = stringResource(R.string.cart_item_line, item.menuName, item.quantity),
                value = wonText(item.linePrice),
            )
        }
        HorizontalDivider()

        SectionTitle(R.string.checkout_section_pay_method)
        PayMethod.entries.forEach { method ->
            RadioRow(
                label = stringResource(method.labelRes()),
                selected = state.payMethod == method,
                enabled = editable,
                onClick = { onPayMethodSelect(method) },
            )
        }
        HorizontalDivider()

        SectionTitle(R.string.checkout_section_coupon)
        RadioRow(
            label = stringResource(R.string.checkout_no_coupon),
            selected = state.selectedCouponId == null,
            enabled = editable,
            onClick = { onCouponSelect(null) },
        )
        state.coupons.forEach { coupon ->
            RadioRow(
                label = stringResource(R.string.checkout_coupon_line, coupon.name, wonText(coupon.discount)),
                selected = state.selectedCouponId == coupon.id,
                enabled = editable,
                onClick = { onCouponSelect(coupon.id) },
            )
        }
        if (state.coupons.isEmpty()) {
            Text(
                text = stringResource(R.string.checkout_no_usable_coupon),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        HorizontalDivider()

        SectionTitle(R.string.checkout_section_pickup_time)
        if (state.pickupTimes.isEmpty()) {
            Text(
                text = stringResource(R.string.checkout_no_pickup_time),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
            )
        } else {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(state.pickupTimes) { time ->
                    ElevatedFilterChip(
                        selected = state.pickupTime == time,
                        onClick = { onPickupTimeSelect(time) },
                        label = { Text(time) },
                        enabled = editable,
                    )
                }
            }
        }
        HorizontalDivider()

        LabelValueRow(
            label = stringResource(R.string.checkout_total_price),
            value = wonText(state.totalPrice),
        )
        LabelValueRow(
            label = stringResource(R.string.checkout_discount),
            value = stringResource(R.string.checkout_discount_value, wonText(state.discount)),
        )
        LabelValueRow(
            label = stringResource(R.string.checkout_pay_amount),
            value = wonText(state.payAmount),
            emphasized = true,
        )

        state.submitErrorRes?.let { errorRes ->
            Text(
                text = stringResource(errorRes),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
            )
        }
        if (state.cartNeedsReview) {
            OutlinedButton(onClick = onBackToCart, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.checkout_back_to_cart))
            }
        }

        Button(
            onClick = onSubmit,
            modifier = Modifier.fillMaxWidth(),
            enabled = state.canSubmit,
        ) {
            when {
                state.submitting ->
                    CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)

                // 결제 실패 뒤에는 같은 내용으로 다시 해 보라고 문구를 바꾼다.
                state.paymentFailed -> Text(stringResource(R.string.checkout_retry))

                else -> Text(stringResource(R.string.checkout_submit, wonText(state.payAmount)))
            }
        }
    }
}

@Composable
private fun SectionTitle(@StringRes titleRes: Int) {
    Text(
        text = stringResource(titleRes),
        modifier = Modifier.padding(top = 8.dp),
        style = MaterialTheme.typography.titleMedium,
    )
}

@Composable
private fun RadioRow(
    label: String,
    selected: Boolean,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .selectable(
                selected = selected,
                enabled = enabled,
                role = Role.RadioButton,
                onClick = onClick,
            )
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = selected, onClick = null, enabled = enabled)
        Text(
            text = label,
            modifier = Modifier.padding(start = 12.dp),
            style = MaterialTheme.typography.bodyLarge,
        )
    }
}
