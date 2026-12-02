package com.example.lunch.config

import com.example.lunch.BuildConfig

/** 주문 서버의 주소와 통신 설정. */
object ApiConfig {
    // 에뮬레이터에서 본 개발 PC 의 8080 포트.
    const val BASE_URL_DEV = "http://10.0.2.2:8080"
    const val BASE_URL_PROD = "https://lunch-api.example.com"

    const val CONNECT_TIMEOUT_SECONDS = 10L
    const val READ_TIMEOUT_SECONDS = 20L

    val baseUrl: String
        get() = if (BuildConfig.DEBUG) BASE_URL_DEV else BASE_URL_PROD
}
