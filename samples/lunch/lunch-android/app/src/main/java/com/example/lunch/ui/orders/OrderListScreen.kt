package com.example.lunch.ui.orders

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.OrderStatus
import com.example.lunch.data.model.OrderSummary
import com.example.lunch.ui.common.EmptyBox
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.Formatters
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.labelRes
import com.example.lunch.ui.common.wonText

@Composable
fun OrderListScreen(
    viewModel: OrderListViewModel,
    onOrderClick: (Long) -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) { viewModel.load() }

    Scaffold(
        topBar = {
            LunchTopBar(
                title = stringResource(R.string.orders_title),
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
    ) { padding ->
        val errorRes = state.errorRes
        when {
            state.orders.isEmpty() && state.loading -> LoadingBox(Modifier.padding(padding))

            state.orders.isEmpty() && errorRes != null ->
                ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            state.orders.isEmpty() -> EmptyBox(R.string.orders_empty, Modifier.padding(padding))

            else -> LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(state.orders, key = { it.id }) { order ->
                    OrderSummaryCard(order = order, onClick = { onOrderClick(order.id) })
                }
            }
        }
    }
}

@Composable
private fun OrderSummaryCard(order: OrderSummary, onClick: () -> Unit) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(text = order.storeName, style = MaterialTheme.typography.titleMedium)
                Text(
                    text = stringResource(R.string.orders_pickup_number, order.pickupNumber),
                    style = MaterialTheme.typography.bodyMedium,
                )
                Text(
                    text = Formatters.dateTime(order.orderedAt),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    text = stringResource(order.status.labelRes()),
                    style = MaterialTheme.typography.labelLarge,
                    color = statusColor(order.status),
                )
                Text(text = wonText(order.paidAmount), style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

// 수령 대기는 눈에 띄게, 끝난 주문은 흐리게 보인다.
@Composable
internal fun statusColor(status: OrderStatus): Color = when (status) {
    OrderStatus.READY -> MaterialTheme.colorScheme.primary
    OrderStatus.CANCELLED -> MaterialTheme.colorScheme.error
    OrderStatus.PICKED_UP -> MaterialTheme.colorScheme.onSurfaceVariant
    OrderStatus.PAID, OrderStatus.PREPARING -> MaterialTheme.colorScheme.secondary
}
