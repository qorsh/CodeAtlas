package com.example.lunch

import android.app.Application
import android.content.Context
import com.example.lunch.data.local.TokenStore
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.LunchApi
import com.example.lunch.data.remote.NetworkModule
import com.example.lunch.data.repository.AuthRepository
import com.example.lunch.data.repository.CartRepository
import com.example.lunch.data.repository.CouponRepository
import com.example.lunch.data.repository.NotificationRepository
import com.example.lunch.data.repository.OrderRepository
import com.example.lunch.data.repository.StoreRepository

/** 앱이 떠 있는 동안 하나뿐인 [AppContainer] 를 들고 있다. */
class LunchApplication : Application() {

    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}

/** 손으로 엮은 의존성 묶음. DI 프레임워크 대신 쓴다. */
class AppContainer(context: Context) {

    private val tokenStore = TokenStore(context.applicationContext)
    private val okHttpClient = NetworkModule.provideOkHttpClient(tokenStore)
    private val retrofit = NetworkModule.provideRetrofit(okHttpClient)
    private val api: LunchApi = NetworkModule.provideLunchApi(retrofit)
    private val errorConverter = ApiErrorConverter(NetworkModule.json)

    val authRepository = AuthRepository(api, tokenStore, errorConverter)
    val storeRepository = StoreRepository(api, errorConverter)
    val cartRepository = CartRepository(api, errorConverter)
    val orderRepository = OrderRepository(api, errorConverter)
    val couponRepository = CouponRepository(api, errorConverter)
    val notificationRepository = NotificationRepository(api, errorConverter)
}
