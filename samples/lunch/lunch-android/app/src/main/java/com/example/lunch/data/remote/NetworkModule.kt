package com.example.lunch.data.remote

import com.example.lunch.BuildConfig
import com.example.lunch.config.ApiConfig
import com.example.lunch.data.local.TokenStore
import java.util.concurrent.TimeUnit
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory

/** OkHttp 와 Retrofit 을 만든다. */
object NetworkModule {

    // 서버가 필드를 더해도 앱이 깨지지 않게 모르는 이름은 넘긴다.
    val json: Json = Json {
        ignoreUnknownKeys = true
    }

    fun provideOkHttpClient(tokenStore: TokenStore): OkHttpClient {
        val builder = OkHttpClient.Builder()
            .connectTimeout(ApiConfig.CONNECT_TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .readTimeout(ApiConfig.READ_TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .addInterceptor(AuthInterceptor(tokenStore))
        if (BuildConfig.DEBUG) {
            // BASIC 은 요청 줄과 상태 코드만 찍는다. 토큰이 든 머리말은 찍지 않는다.
            val logging = HttpLoggingInterceptor()
            logging.level = HttpLoggingInterceptor.Level.BASIC
            builder.addInterceptor(logging)
        }
        return builder.build()
    }

    fun provideRetrofit(client: OkHttpClient): Retrofit =
        Retrofit.Builder()
            .baseUrl(ApiConfig.baseUrl)
            .client(client)
            .addConverterFactory(json.asConverterFactory("application/json; charset=UTF-8".toMediaType()))
            .build()

    fun provideLunchApi(retrofit: Retrofit): LunchApi = retrofit.create(LunchApi::class.java)
}
