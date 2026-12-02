package com.example.lunch.data.repository

import com.example.lunch.data.local.SessionState
import com.example.lunch.data.local.TokenStore
import com.example.lunch.data.model.Member
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.LoginRequest
import com.example.lunch.data.remote.LunchApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** 로그인 · 내 정보 · 로그아웃. 토큰은 [TokenStore] 에 둔다. */
class AuthRepository(
    private val api: LunchApi,
    private val tokenStore: TokenStore,
    private val errors: ApiErrorConverter,
) {
    // 로그아웃하거나 401 로 토큰이 지워지면 바뀐다. 내비게이션이 이것을 보고 로그인 화면으로 보낸다.
    val sessionState: StateFlow<SessionState> = tokenStore.sessionState

    private val _member = MutableStateFlow<Member?>(null)
    val member: StateFlow<Member?> = _member.asStateFlow()

    suspend fun login(employeeNo: String, pin: String): Member {
        val response = errors.call { api.login(LoginRequest(employeeNo, pin)) }
        _member.value = response.member
        tokenStore.save(response.token, response.expiresAt)
        return response.member
    }

    suspend fun fetchMe(): Member {
        val me = errors.call { api.getMe() }
        _member.value = me
        return me
    }

    // 서버에 로그아웃 API 는 없다. 토큰만 지운다.
    fun logout() {
        _member.value = null
        tokenStore.clear()
    }
}
