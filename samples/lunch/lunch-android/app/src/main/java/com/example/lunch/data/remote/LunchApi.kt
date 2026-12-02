package com.example.lunch.data.remote

import com.example.lunch.data.model.AppNotification
import com.example.lunch.data.model.Cart
import com.example.lunch.data.model.Coupon
import com.example.lunch.data.model.Member
import com.example.lunch.data.model.MenuItem
import com.example.lunch.data.model.Order
import com.example.lunch.data.model.OrderSummary
import com.example.lunch.data.model.Store
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Headers
import retrofit2.http.POST
import retrofit2.http.Path

/** 주문 서버의 API 가운데 앱이 부르는 1~17번. 번호는 API.md 의 표를 따른다. */
interface LunchApi {

    // 1. 로그인. 토큰 없이 부른다.
    @Headers(AuthInterceptor.NO_AUTH_HEADER)
    @POST("/api/auth/login")
    suspend fun login(@Body request: LoginRequest): LoginResponse

    // 2. 내 정보
    @GET("/api/me")
    suspend fun getMe(): Member

    // 3. 매장 목록
    @GET("/api/stores")
    suspend fun getStores(): List<Store>

    // 4. 매장의 메뉴 목록
    @GET("/api/stores/{storeId}/menus")
    suspend fun getStoreMenus(@Path("storeId") storeId: Long): List<MenuItem>

    // 5. 메뉴 상세
    @GET("/api/menus/{menuId}")
    suspend fun getMenu(@Path("menuId") menuId: Long): MenuItem

    // 6. 장바구니 보기
    @GET("/api/cart")
    suspend fun getCart(): Cart

    // 7. 장바구니에 담기
    @POST("/api/cart/items")
    suspend fun addCartItem(@Body request: AddCartItemRequest): Cart

    // 8. 장바구니에서 빼기
    @DELETE("/api/cart/items/{itemId}")
    suspend fun removeCartItem(@Path("itemId") itemId: Long): Cart

    // 9. 주문하기. 장바구니에 담긴 것이 주문이 된다.
    @POST("/api/orders")
    suspend fun createOrder(@Body request: CreateOrderRequest): Order

    // 10. 주문 내역 (새것부터)
    @GET("/api/orders")
    suspend fun getOrders(): List<OrderSummary>

    // 11. 주문 상세
    @GET("/api/orders/{orderId}")
    suspend fun getOrder(@Path("orderId") orderId: Long): Order

    // 12. 주문 취소
    @POST("/api/orders/{orderId}/cancel")
    suspend fun cancelOrder(@Path("orderId") orderId: Long): Order

    // 13. 수령 완료
    @POST("/api/orders/{orderId}/pickup")
    suspend fun pickupOrder(@Path("orderId") orderId: Long): Order

    // 14. 내 쿠폰
    @GET("/api/coupons")
    suspend fun getCoupons(): List<Coupon>

    // 15. 쿠폰 코드 등록
    @POST("/api/coupons/redeem")
    suspend fun redeemCoupon(@Body request: RedeemCouponRequest): Coupon

    // 16. 알림 목록 (새것부터)
    @GET("/api/notifications")
    suspend fun getNotifications(): List<AppNotification>

    // 17. 알림 읽음 표시. 본문 없이 204 가 온다.
    @POST("/api/notifications/{notificationId}/read")
    suspend fun markNotificationRead(@Path("notificationId") notificationId: Long): Response<Unit>
}
