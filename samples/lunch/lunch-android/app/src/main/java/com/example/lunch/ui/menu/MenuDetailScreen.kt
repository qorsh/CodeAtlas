package com.example.lunch.ui.menu

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.MenuItem
import com.example.lunch.ui.common.CartAction
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.SnackbarMessageEffect
import com.example.lunch.ui.common.wonText

@Composable
fun MenuDetailScreen(
    viewModel: MenuDetailViewModel,
    onBack: () -> Unit,
    onCartClick: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    SnackbarMessageEffect(state.messageRes, snackbarHostState, viewModel::messageShown)

    Scaffold(
        topBar = {
            LunchTopBar(
                title = stringResource(R.string.menu_detail_title),
                onBack = onBack,
                actions = { CartAction(count = state.cartCount, onClick = onCartClick) },
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        val menu = state.menu
        val errorRes = state.errorRes
        when {
            menu != null -> MenuDetailContent(
                menu = menu,
                state = state,
                onDecrease = viewModel::decreaseQuantity,
                onIncrease = viewModel::increaseQuantity,
                onAdd = viewModel::addToCart,
                modifier = Modifier.padding(padding),
            )

            errorRes != null -> ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            else -> LoadingBox(Modifier.padding(padding))
        }
    }
}

@Composable
private fun MenuDetailContent(
    menu: MenuItem,
    state: MenuDetailUiState,
    onDecrease: () -> Unit,
    onIncrease: () -> Unit,
    onAdd: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            text = menu.category,
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.primary,
        )
        Text(text = menu.name, style = MaterialTheme.typography.headlineSmall)
        Text(text = wonText(menu.price), style = MaterialTheme.typography.titleLarge)

        menu.description?.let { description ->
            Text(text = description, style = MaterialTheme.typography.bodyLarge)
        }
        menu.calories?.let { calories ->
            Text(
                text = stringResource(R.string.menu_calories, calories),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        if (menu.orderable) {
            Text(
                text = stringResource(R.string.menu_remaining, menu.remaining),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            Text(
                text = stringResource(R.string.menu_sold_out),
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.error,
            )
        }

        HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(R.string.menu_quantity),
                modifier = Modifier.weight(1f),
                style = MaterialTheme.typography.titleMedium,
            )
            OutlinedButton(onClick = onDecrease, enabled = state.quantity > 1) {
                Text(stringResource(R.string.menu_quantity_decrease))
            }
            Text(
                text = state.quantity.toString(),
                modifier = Modifier.padding(horizontal = 16.dp),
                style = MaterialTheme.typography.titleLarge,
            )
            OutlinedButton(onClick = onIncrease, enabled = state.quantity < state.maxQuantity) {
                Text(stringResource(R.string.menu_quantity_increase))
            }
        }

        Spacer(modifier = Modifier.height(16.dp))

        Button(
            onClick = onAdd,
            modifier = Modifier.fillMaxWidth(),
            enabled = state.canAdd,
        ) {
            if (state.adding) {
                CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
            } else {
                Text(stringResource(R.string.menu_add_to_cart, wonText(state.linePrice)))
            }
        }
    }
}
