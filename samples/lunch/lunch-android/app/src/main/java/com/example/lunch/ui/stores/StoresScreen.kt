package com.example.lunch.ui.stores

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
import androidx.compose.material.icons.automirrored.filled.ExitToApp
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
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
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.Member
import com.example.lunch.data.model.Store
import com.example.lunch.ui.common.CartAction
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.Formatters
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar

@Composable
fun StoresScreen(
    viewModel: StoresViewModel,
    onStoreClick: (Long) -> Unit,
    onCartClick: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) { viewModel.load() }

    Scaffold(
        topBar = {
            LunchTopBar(
                title = stringResource(R.string.stores_title),
                actions = {
                    CartAction(count = state.cartCount, onClick = onCartClick)
                    IconButton(onClick = viewModel::logout) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ExitToApp,
                            contentDescription = stringResource(R.string.action_logout),
                        )
                    }
                },
            )
        },
    ) { padding ->
        val errorRes = state.errorRes
        when {
            state.stores.isEmpty() && state.loading -> LoadingBox(Modifier.padding(padding))

            state.stores.isEmpty() && errorRes != null ->
                ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            else -> LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                state.member?.let { member ->
                    item(key = "member") { MemberCard(member) }
                }
                if (errorRes != null) {
                    item(key = "error") {
                        Text(
                            text = stringResource(errorRes),
                            color = MaterialTheme.colorScheme.error,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                }
                if (state.stores.isEmpty()) {
                    item(key = "empty") {
                        Text(
                            text = stringResource(R.string.stores_empty),
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            style = MaterialTheme.typography.bodyLarge,
                        )
                    }
                }
                items(state.stores, key = { it.id }) { store ->
                    StoreCard(store = store, onClick = { onStoreClick(store.id) })
                }
            }
        }
    }
}

@Composable
private fun MemberCard(member: Member) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(
                text = stringResource(R.string.stores_greeting, member.name),
                style = MaterialTheme.typography.titleMedium,
            )
            Text(
                text = stringResource(R.string.stores_member_info, member.department, member.employeeNo),
                style = MaterialTheme.typography.bodyMedium,
            )
            Text(
                text = stringResource(R.string.stores_points, Formatters.number(member.points)),
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}

@Composable
private fun StoreCard(store: Store, onClick: () -> Unit) {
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
                Text(text = store.name, style = MaterialTheme.typography.titleMedium)
                Text(text = store.location, style = MaterialTheme.typography.bodyMedium)
                Text(
                    text = stringResource(R.string.stores_closes_at, store.closesAt),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Text(
                text = stringResource(if (store.open) R.string.stores_open else R.string.stores_closed),
                style = MaterialTheme.typography.labelLarge,
                color = if (store.open) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error,
            )
        }
    }
}
