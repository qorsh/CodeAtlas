package com.example.lunch.ui.navigation

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.example.lunch.AppContainer
import com.example.lunch.R
import com.example.lunch.data.local.SessionState
import com.example.lunch.ui.cart.CartScreen
import com.example.lunch.ui.cart.CartViewModel
import com.example.lunch.ui.checkout.CheckoutScreen
import com.example.lunch.ui.checkout.CheckoutViewModel
import com.example.lunch.ui.coupons.CouponsScreen
import com.example.lunch.ui.coupons.CouponsViewModel
import com.example.lunch.ui.login.LoginScreen
import com.example.lunch.ui.login.LoginViewModel
import com.example.lunch.ui.menu.MenuDetailScreen
import com.example.lunch.ui.menu.MenuDetailViewModel
import com.example.lunch.ui.menu.MenuListScreen
import com.example.lunch.ui.menu.MenuListViewModel
import com.example.lunch.ui.notifications.NotificationListScreen
import com.example.lunch.ui.notifications.NotificationsViewModel
import com.example.lunch.ui.orders.OrderDetailScreen
import com.example.lunch.ui.orders.OrderDetailViewModel
import com.example.lunch.ui.orders.OrderListScreen
import com.example.lunch.ui.orders.OrderListViewModel
import com.example.lunch.ui.stores.StoresScreen
import com.example.lunch.ui.stores.StoresViewModel

private data class TopLevelTab(
    val route: String,
    @StringRes val labelRes: Int,
    val icon: ImageVector,
)

private val TOP_LEVEL_TABS = listOf(
    TopLevelTab(Routes.STORES, R.string.tab_stores, Icons.Filled.Home),
    TopLevelTab(Routes.ORDERS, R.string.tab_orders, Icons.AutoMirrored.Filled.List),
    TopLevelTab(Routes.COUPONS, R.string.tab_coupons, Icons.Filled.Star),
    TopLevelTab(Routes.NOTIFICATIONS, R.string.tab_notifications, Icons.Filled.Notifications),
)

// 앱의 화면 전부와 그 사이의 이동. 뷰모델은 화면마다 여기서 만들어 넘긴다.
@Composable
fun LunchNavHost(container: AppContainer) {
    val navController = rememberNavController()
    val sessionState by container.authRepository.sessionState.collectAsStateWithLifecycle()
    val startDestination = remember {
        if (container.authRepository.sessionState.value == SessionState.LOGGED_IN) Routes.STORES else Routes.LOGIN
    }
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route
    val goBack: () -> Unit = { navController.popBackStack() }

    // 로그인하면 매장 화면으로, 세션이 끊기면(로그아웃 · 401) 어디에 있든 로그인 화면으로 보낸다.
    LaunchedEffect(sessionState) {
        val loggedIn = sessionState == SessionState.LOGGED_IN
        val onLogin = navController.currentDestination?.route == Routes.LOGIN
        if (loggedIn && onLogin) {
            navController.navigate(Routes.STORES) {
                popUpTo(Routes.LOGIN) { inclusive = true }
            }
        } else if (!loggedIn && !onLogin) {
            navController.navigate(Routes.LOGIN) {
                popUpTo(navController.graph.id) { inclusive = true }
            }
        }
    }

    Scaffold(
        bottomBar = {
            if (TOP_LEVEL_TABS.any { it.route == currentRoute }) {
                LunchBottomBar(
                    currentRoute = currentRoute,
                    onTabClick = { route -> navController.navigateToTab(route) },
                )
            }
        },
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = startDestination,
            modifier = Modifier.padding(innerPadding),
        ) {
            composable(Routes.LOGIN) {
                val viewModel: LoginViewModel = viewModel(factory = LoginViewModel.factory(container))
                LoginScreen(viewModel = viewModel)
            }

            composable(Routes.STORES) {
                val viewModel: StoresViewModel = viewModel(factory = StoresViewModel.factory(container))
                StoresScreen(
                    viewModel = viewModel,
                    onStoreClick = { storeId -> navController.navigate(Routes.menuList(storeId)) },
                    onCartClick = { navController.navigate(Routes.CART) },
                )
            }

            composable(
                route = Routes.MENU_LIST,
                arguments = listOf(navArgument(Routes.ARG_STORE_ID) { type = NavType.LongType }),
            ) { entry ->
                val storeId = requireNotNull(entry.arguments).getLong(Routes.ARG_STORE_ID)
                val viewModel: MenuListViewModel =
                    viewModel(factory = MenuListViewModel.factory(container, storeId))
                MenuListScreen(
                    viewModel = viewModel,
                    onBack = goBack,
                    onMenuClick = { menuId -> navController.navigate(Routes.menuDetail(menuId)) },
                    onCartClick = { navController.navigate(Routes.CART) },
                )
            }

            composable(
                route = Routes.MENU_DETAIL,
                arguments = listOf(navArgument(Routes.ARG_MENU_ID) { type = NavType.LongType }),
            ) { entry ->
                val menuId = requireNotNull(entry.arguments).getLong(Routes.ARG_MENU_ID)
                val viewModel: MenuDetailViewModel =
                    viewModel(factory = MenuDetailViewModel.factory(container, menuId))
                MenuDetailScreen(
                    viewModel = viewModel,
                    onBack = goBack,
                    onCartClick = { navController.navigate(Routes.CART) },
                )
            }

            composable(Routes.CART) {
                val viewModel: CartViewModel = viewModel(factory = CartViewModel.factory(container))
                CartScreen(
                    viewModel = viewModel,
                    onBack = goBack,
                    onCheckout = { navController.navigate(Routes.CHECKOUT) },
                )
            }

            composable(Routes.CHECKOUT) {
                val viewModel: CheckoutViewModel = viewModel(factory = CheckoutViewModel.factory(container))
                CheckoutScreen(
                    viewModel = viewModel,
                    onBack = goBack,
                    onOrderCompleted = { orderId ->
                        // 장바구니와 결제 화면은 걷어 내고 방금 만든 주문을 보인다.
                        navController.navigate(Routes.orderDetail(orderId)) {
                            popUpTo(Routes.STORES)
                        }
                    },
                )
            }

            composable(Routes.ORDERS) {
                val viewModel: OrderListViewModel = viewModel(factory = OrderListViewModel.factory(container))
                OrderListScreen(
                    viewModel = viewModel,
                    onOrderClick = { orderId -> navController.navigate(Routes.orderDetail(orderId)) },
                )
            }

            composable(
                route = Routes.ORDER_DETAIL,
                arguments = listOf(navArgument(Routes.ARG_ORDER_ID) { type = NavType.LongType }),
            ) { entry ->
                val orderId = requireNotNull(entry.arguments).getLong(Routes.ARG_ORDER_ID)
                val viewModel: OrderDetailViewModel =
                    viewModel(factory = OrderDetailViewModel.factory(container, orderId))
                OrderDetailScreen(viewModel = viewModel, onBack = goBack)
            }

            composable(Routes.COUPONS) {
                val viewModel: CouponsViewModel = viewModel(factory = CouponsViewModel.factory(container))
                CouponsScreen(viewModel = viewModel)
            }

            composable(Routes.NOTIFICATIONS) {
                val viewModel: NotificationsViewModel =
                    viewModel(factory = NotificationsViewModel.factory(container))
                NotificationListScreen(
                    viewModel = viewModel,
                    onOpenOrder = { orderId -> navController.navigate(Routes.orderDetail(orderId)) },
                    onOpenCoupons = { navController.navigateToTab(Routes.COUPONS) },
                )
            }
        }
    }
}

@Composable
private fun LunchBottomBar(currentRoute: String?, onTabClick: (String) -> Unit) {
    NavigationBar {
        TOP_LEVEL_TABS.forEach { tab ->
            NavigationBarItem(
                selected = currentRoute == tab.route,
                onClick = { onTabClick(tab.route) },
                icon = { Icon(imageVector = tab.icon, contentDescription = null) },
                label = { Text(stringResource(tab.labelRes)) },
            )
        }
    }
}

// 탭 사이를 오갈 때는 매장 화면 위에 탭 하나만 쌓이게 한다. 탭은 들어올 때마다 새로 받으니 상태는 남기지 않는다.
private fun NavHostController.navigateToTab(route: String) {
    navigate(route) {
        popUpTo(Routes.STORES)
        launchSingleTop = true
    }
}
