package com.example.lunch.ui.notifications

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
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.AppNotification
import com.example.lunch.data.model.NotificationType
import com.example.lunch.ui.common.EmptyBox
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.Formatters
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.SnackbarMessageEffect
import com.example.lunch.ui.common.labelRes

@Composable
fun NotificationListScreen(
    viewModel: NotificationsViewModel,
    onOpenOrder: (Long) -> Unit,
    onOpenCoupons: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(Unit) { viewModel.load() }
    SnackbarMessageEffect(state.messageRes, snackbarHostState, viewModel::messageShown)

    Scaffold(
        topBar = {
            val title = if (state.unreadCount > 0) {
                stringResource(R.string.notifications_title_unread, state.unreadCount)
            } else {
                stringResource(R.string.notifications_title)
            }
            LunchTopBar(title = title)
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        val errorRes = state.errorRes
        when {
            state.notifications.isEmpty() && state.loading -> LoadingBox(Modifier.padding(padding))

            state.notifications.isEmpty() && errorRes != null ->
                ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            state.notifications.isEmpty() ->
                EmptyBox(R.string.notifications_empty, Modifier.padding(padding))

            else -> LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(state.notifications, key = { it.id }) { notification ->
                    NotificationCard(
                        notification = notification,
                        onClick = {
                            viewModel.markRead(notification)
                            // 주문 알림은 그 주문으로, 쿠폰 알림은 쿠폰 화면으로 간다.
                            val orderId = notification.orderId
                            when {
                                orderId != null -> onOpenOrder(orderId)
                                notification.type == NotificationType.COUPON_ISSUED -> onOpenCoupons()
                            }
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun NotificationCard(notification: AppNotification, onClick: () -> Unit) {
    val unread = !notification.read
    val containerColor = if (unread) {
        MaterialTheme.colorScheme.primaryContainer
    } else {
        MaterialTheme.colorScheme.surfaceVariant
    }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        colors = CardDefaults.cardColors(containerColor = containerColor),
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = stringResource(notification.type.labelRes()),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                )
                Text(
                    text = Formatters.dateTime(notification.createdAt),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Text(
                text = notification.title,
                modifier = Modifier.padding(top = 4.dp),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = if (unread) FontWeight.Bold else FontWeight.Normal,
            )
            Text(text = notification.body, style = MaterialTheme.typography.bodyMedium)
        }
    }
}
