package com.example.lunch.ui.cart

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
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.CartItem
import com.example.lunch.ui.common.EmptyBox
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.SnackbarMessageEffect
import com.example.lunch.ui.common.wonText

@Composable
fun CartScreen(
    viewModel: CartViewModel,
    onBack: () -> Unit,
    onCheckout: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    val cart = state.cart

    LaunchedEffect(Unit) { viewModel.load() }
    SnackbarMessageEffect(state.messageRes, snackbarHostState, viewModel::messageShown)

    Scaffold(
        topBar = {
            LunchTopBar(title = stringResource(R.string.cart_title), onBack = onBack)
        },
        bottomBar = {
            if (cart != null && cart.items.isNotEmpty()) {
                CartSummaryBar(totalPrice = cart.totalPrice, onCheckout = onCheckout)
            }
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        val errorRes = state.errorRes
        when {
            cart == null && errorRes != null ->
                ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            cart == null -> LoadingBox(Modifier.padding(padding))

            cart.items.isEmpty() -> EmptyBox(R.string.cart_empty, Modifier.padding(padding))

            else -> LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(cart.items, key = { it.id }) { item ->
                    CartItemRow(
                        item = item,
                        enabled = state.busyItemId == null,
                        onAddOne = { viewModel.addOneMore(item) },
                        onRemove = { viewModel.removeItem(item.id) },
                    )
                }
            }
        }
    }
}

@Composable
private fun CartItemRow(
    item: CartItem,
    enabled: Boolean,
    onAddOne: () -> Unit,
    onRemove: () -> Unit,
) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = stringResource(R.string.cart_item_line, item.menuName, item.quantity),
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(text = wonText(item.linePrice), style = MaterialTheme.typography.bodyLarge)
            }
            OutlinedButton(onClick = onAddOne, enabled = enabled) {
                Text(stringResource(R.string.cart_add_one))
            }
            IconButton(onClick = onRemove, enabled = enabled) {
                Icon(
                    imageVector = Icons.Filled.Delete,
                    contentDescription = stringResource(R.string.cart_remove),
                )
            }
        }
    }
}

@Composable
private fun CartSummaryBar(totalPrice: Int, onCheckout: () -> Unit) {
    Surface(tonalElevation = 3.dp) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = stringResource(R.string.cart_total),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text(text = wonText(totalPrice), style = MaterialTheme.typography.titleLarge)
            }
            Button(onClick = onCheckout) {
                Text(stringResource(R.string.cart_checkout))
            }
        }
    }
}
