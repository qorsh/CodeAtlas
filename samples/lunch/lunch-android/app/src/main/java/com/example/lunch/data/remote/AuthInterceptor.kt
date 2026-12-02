package com.example.lunch.data.remote

import com.example.lunch.data.local.TokenStore
import okhttp3.Interceptor
import okhttp3.Response

/** 요청에 `Authorization: Bearer <토큰>` 을 붙이고, 401 이 오면 토큰을 지워 로그아웃시킨다. */
class AuthInterceptor(private val tokenStore: TokenStore) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val skipAuth = original.header(NO_AUTH) != null
        val token = if (skipAuth) null else tokenStore.token

        val request = original.newBuilder()
            .removeHeader(NO_AUTH)
            .apply { if (token != null) header("Authorization", "Bearer $token") }
            .build()

        val response = chain.proceed(request)

        // 토큰이 만료됐다는 뜻이다. 그사이 다시 로그인해 토큰이 바뀌었다면 건드리지 않는다.
        if (response.code == HTTP_UNAUTHORIZED && token != null && token == tokenStore.token) {
            tokenStore.clear(expired = true)
        }
        return response
    }

    companion object {
        private const val NO_AUTH = "X-Lunch-No-Auth"
        private const val HTTP_UNAUTHORIZED = 401

        // 토큰을 붙이지 않을 요청(로그인)에 다는 표시. 서버로 나가기 전에 뗀다.
        const val NO_AUTH_HEADER = "$NO_AUTH: true"
    }
}
