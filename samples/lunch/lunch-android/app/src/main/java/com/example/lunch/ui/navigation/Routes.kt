package com.example.lunch.ui.navigation

/** 화면의 경로. 서버의 API 경로와는 상관없는, 앱 안의 이름이다. */
object Routes {
    const val LOGIN = "login"

    // 아래 넷은 아래쪽 막대의 탭이다.
    const val STORES = "stores"
    const val ORDERS = "orders"
    const val COUPONS = "coupons"
    const val NOTIFICATIONS = "notifications"

    const val CART = "cart"
    const val CHECKOUT = "checkout"

    const val ARG_STORE_ID = "storeId"
    const val ARG_MENU_ID = "menuId"
    const val ARG_ORDER_ID = "orderId"

    const val MENU_LIST = "menuList/{$ARG_STORE_ID}"
    const val MENU_DETAIL = "menuDetail/{$ARG_MENU_ID}"
    const val ORDER_DETAIL = "orderDetail/{$ARG_ORDER_ID}"

    fun menuList(storeId: Long): String = "menuList/$storeId"

    fun menuDetail(menuId: Long): String = "menuDetail/$menuId"

    fun orderDetail(orderId: Long): String = "orderDetail/$orderId"
}
