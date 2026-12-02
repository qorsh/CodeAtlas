package com.example.lunch.ui.coupons

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.lunch.R
import com.example.lunch.data.model.Coupon
import com.example.lunch.ui.common.ErrorBox
import com.example.lunch.ui.common.Formatters
import com.example.lunch.ui.common.LoadingBox
import com.example.lunch.ui.common.LunchTopBar
import com.example.lunch.ui.common.SnackbarMessageEffect
import com.example.lunch.ui.common.wonText
import java.time.LocalDate

@Composable
fun CouponsScreen(viewModel: CouponsViewModel) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    val today = remember { LocalDate.now().toString() }

    LaunchedEffect(Unit) { viewModel.load() }
    SnackbarMessageEffect(state.messageRes, snackbarHostState, viewModel::messageShown)

    Scaffold(
        topBar = { LunchTopBar(title = stringResource(R.string.coupons_title)) },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        val errorRes = state.errorRes
        when {
            state.coupons.isEmpty() && state.loading -> LoadingBox(Modifier.padding(padding))

            state.coupons.isEmpty() && errorRes != null ->
                ErrorBox(errorRes, Modifier.padding(padding), onRetry = viewModel::load)

            else -> LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item(key = "redeem") {
                    RedeemBox(
                        state = state,
                        onCodeChange = viewModel::onCodeChange,
                        onRedeem = viewModel::redeem,
                    )
                }
                if (state.coupons.isEmpty()) {
                    item(key = "empty") {
                        Text(
                            text = stringResource(R.string.coupons_empty),
                            style = MaterialTheme.typography.bodyLarge,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
                items(state.coupons, key = { it.id }) { coupon ->
                    CouponCard(coupon = coupon, today = today)
                }
            }
        }
    }
}

@Composable
private fun RedeemBox(
    state: CouponsUiState,
    onCodeChange: (String) -> Unit,
    onRedeem: () -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        OutlinedTextField(
            value = state.code,
            onValueChange = onCodeChange,
            modifier = Modifier.weight(1f),
            enabled = !state.redeeming,
            label = { Text(stringResource(R.string.coupons_code_label)) },
            supportingText = {
                state.redeemErrorRes?.let { errorRes -> Text(stringResource(errorRes)) }
            },
            isError = state.redeemErrorRes != null,
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { onRedeem() }),
        )
        Button(
            onClick = onRedeem,
            modifier = Modifier.padding(start = 12.dp, top = 8.dp),
            enabled = state.canRedeem,
        ) {
            Text(stringResource(R.string.coupons_redeem))
        }
    }
}

@Composable
private fun CouponCard(coupon: Coupon, today: String) {
    val usable = !coupon.used && !coupon.isExpired(today)
    val contentColor = if (usable) {
        MaterialTheme.colorScheme.onSurface
    } else {
        MaterialTheme.colorScheme.onSurfaceVariant
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = coupon.name,
                    style = MaterialTheme.typography.titleMedium,
                    color = contentColor,
                )
                Text(
                    text = stringResource(R.string.coupons_discount, wonText(coupon.discount)),
                    style = MaterialTheme.typography.bodyLarge,
                    color = contentColor,
                )
                Text(
                    text = stringResource(R.string.coupons_min_order, wonText(coupon.minOrderPrice)),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text(
                    text = stringResource(R.string.coupons_expires_on, Formatters.date(coupon.expiresOn)),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            if (!usable) {
                Text(
                    text = stringResource(if (coupon.used) R.string.coupons_used else R.string.coupons_expired),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}
