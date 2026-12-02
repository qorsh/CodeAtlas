package com.example.lunch.ui.orders

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.Order
import com.example.lunch.data.model.OrderStatus
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.Formatters
import com.example.lunch.ui.common.LabelValueRow
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.SnackbarMessageEffect
import com.example.lunch.ui.common.labelRes
import com.example.lunch.ui.common.wonText

@Composable
fun OrderDetailScreen(
    viewModel: OrderDetailViewModel,
    onBack: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    var showCancelDialog by rememberSaveable { mutableStateOf(false) }

    SnackbarMessageEffect(state.messageRes, snackbarHostState, viewModel::messageShown)

    Scaffold(
        topBar = {
            LunchTopBar(
                title = stringResource(R.string.order_detail_title),
                onBack = onBack,
                actions = {
                    IconButton(onClick = viewModel::load) {
                        Icon(
                            imageVector = Icons.Filled.Refresh,
                            contentDescription = stringResource(R.string.action_refresh),
                        )
                    }
                },
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        val order = state.order
        val errorRes = state.errorRes
        when {
            order != null -> OrderDetailContent(
                order = order,
                canCancel = state.canCancel,
                canPickup = state.canPickup,
                working = state.working,
                onCancel = { showCancelDialog = true },
                onPickup = viewModel::pickup,
                modifier = Modifier.padding(padding),
            )

            errorRes != null -> ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            else -> LoadingBox(Modifier.padding(padding))
        }
    }

    if (showCancelDialog) {
        AlertDialog(
            onDismissRequest = { showCancelDialog = false },
            title = { Text(stringResource(R.string.order_cancel_confirm_title)) },
            text = { Text(stringResource(R.string.order_cancel_confirm_body)) },
            confirmButton = {
                TextButton(
                    onClick = {
                        showCancelDialog = false
                        viewModel.cancel()
                    },
                ) {
                    Text(stringResource(R.string.order_cancel))
                }
            },
            dismissButton = {
                TextButton(onClick = { showCancelDialog = false }) {
                    Text(stringResource(R.string.action_close))
                }
            },
        )
    }
}

@Composable
private fun OrderDetailContent(
    order: Order,
    canCancel: Boolean,
    canPickup: Boolean,
    working: Boolean,
    onCancel: () -> Unit,
    onPickup: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (working) {
            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
        }

        // 수령할 때 매장에 보여 주는 부분.
        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(20.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text(
                    text = stringResource(order.status.labelRes()),
                    style = MaterialTheme.typography.titleMedium,
                    color = statusColor(order.status),
                )
                Text(
                    text = stringResource(R.string.order_pickup_number),
                    style = MaterialTheme.typography.labelLarge,
                )
                Text(text = order.pickupNumber, style = MaterialTheme.typography.displaySmall)
                Text(
                    text = stringResource(R.string.order_pickup_time, order.pickupTime),
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        Text(
            text = order.storeName,
            modifier = Modifier.padding(top = 8.dp),
            style = MaterialTheme.typography.titleMedium,
        )
        order.items.forEach { item ->
            LabelValueRow(
                label = stringResource(R.string.cart_item_line, item.menuName, item.quantity),
                value = wonText(item.linePrice),
            )
        }
        HorizontalDivider()

        LabelValueRow(
            label = stringResource(R.string.checkout_total_price),
            value = wonText(order.totalPrice),
        )
        LabelValueRow(
            label = stringResource(R.string.checkout_discount),
            value = stringResource(R.string.checkout_discount_value, wonText(order.discount)),
        )
        LabelValueRow(
            label = stringResource(R.string.checkout_pay_amount),
            value = wonText(order.paidAmount),
            emphasized = true,
        )
        HorizontalDivider()

        LabelValueRow(
            label = stringResource(R.string.order_pay_method),
            value = stringResource(order.payMethod.labelRes()),
        )
        LabelValueRow(
            label = stringResource(R.string.order_payment_id),
            value = order.paymentId,
        )
        LabelValueRow(
            label = stringResource(R.string.order_ordered_at),
            value = Formatters.dateTime(order.orderedAt),
        )

        // 상태에 맞는 단추만 보인다. 서버가 거절하면(409) 뷰모델이 문구를 보이고 다시 받는다.
        if (order.status == OrderStatus.PAID) {
            OutlinedButton(
                onClick = onCancel,
                modifier = Modifier.fillMaxWidth(),
                enabled = canCancel,
            ) {
                Text(stringResource(R.string.order_cancel))
            }
        }
        if (order.status == OrderStatus.READY) {
            Button(
                onClick = onPickup,
                modifier = Modifier.fillMaxWidth(),
                enabled = canPickup,
            ) {
                Text(stringResource(R.string.order_pickup))
            }
        }
    }
}
