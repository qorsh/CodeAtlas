package com.example.lunch.ui.menu

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ElevatedFilterChip
import androidx.compose.material3.MaterialTheme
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
import com.example.lunch.ui.common.EmptyBox
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.SnackbarMessageEffect
import com.example.lunch.ui.common.wonText

@Composable
fun MenuListScreen(
    viewModel: MenuListViewModel,
    onBack: () -> Unit,
    onMenuClick: (Long) -> Unit,
    onCartClick: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    SnackbarMessageEffect(state.messageRes, snackbarHostState, viewModel::messageShown)

    Scaffold(
        topBar = {
            LunchTopBar(
                title = state.store?.name ?: stringResource(R.string.menu_title),
                onBack = onBack,
                actions = { CartAction(count = state.cartCount, onClick = onCartClick) },
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        val errorRes = state.errorRes
        when {
            state.menus.isEmpty() && state.loading -> LoadingBox(Modifier.padding(padding))

            state.menus.isEmpty() && errorRes != null ->
                ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            state.menus.isEmpty() -> EmptyBox(R.string.menu_empty, Modifier.padding(padding))

            else -> MenuListContent(
                state = state,
                onCategorySelect = viewModel::selectCategory,
                onMenuClick = onMenuClick,
                onAdd = viewModel::quickAdd,
                modifier = Modifier.padding(padding),
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun MenuListContent(
    state: MenuListUiState,
    onCategorySelect: (String?) -> Unit,
    onMenuClick: (Long) -> Unit,
    onAdd: (Long) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier = modifier.fillMaxSize()) {
        if (state.store?.open == false) {
            Text(
                text = stringResource(R.string.menu_store_closed),
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
            )
        }

        LazyRow(
            contentPadding = PaddingValues(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            item(key = "all") {
                ElevatedFilterChip(
                    selected = state.selectedCategory == null,
                    onClick = { onCategorySelect(null) },
                    label = { Text(stringResource(R.string.menu_category_all)) },
                )
            }
            items(state.categories) { category ->
                ElevatedFilterChip(
                    selected = state.selectedCategory == category,
                    onClick = { onCategorySelect(category) },
                    label = { Text(category) },
                )
            }
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            items(state.visibleMenus, key = { it.id }) { menu ->
                MenuRow(
                    menu = menu,
                    adding = state.addingMenuId == menu.id,
                    onClick = { onMenuClick(menu.id) },
                    onAdd = { onAdd(menu.id) },
                )
            }
        }
    }
}

@Composable
private fun MenuRow(
    menu: MenuItem,
    adding: Boolean,
    onClick: () -> Unit,
    onAdd: () -> Unit,
) {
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
                Text(text = menu.name, style = MaterialTheme.typography.titleMedium)
                Text(text = wonText(menu.price), style = MaterialTheme.typography.bodyLarge)
                if (menu.orderable) {
                    Text(
                        text = stringResource(R.string.menu_remaining, menu.remaining),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                } else {
                    Text(
                        text = stringResource(R.string.menu_sold_out),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }
            Button(onClick = onAdd, enabled = menu.orderable && !adding) {
                Text(stringResource(R.string.menu_add))
            }
        }
    }
}
