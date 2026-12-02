package com.example.lunch.data.local

import android.content.Context
import android.content.SharedPreferences
import java.time.LocalDateTime
import java.time.format.DateTimeParseException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** 로그인 상태. EXPIRED 는 토큰이 만료돼(401) 지워진 경우다. */
enum class SessionState {
    LOGGED_OUT,
    LOGGED_IN,
    EXPIRED,
}

/** 로그인 토큰을 SharedPreferences 에 보관한다. */
class TokenStore(context: Context) {

    private val prefs: SharedPreferences =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    private val _sessionState = MutableStateFlow(initialState())
    val sessionState: StateFlow<SessionState> = _sessionState.asStateFlow()

    val token: String?
        get() = prefs.getString(KEY_TOKEN, null)

    fun save(token: String, expiresAt: String) {
        prefs.edit()
            .putString(KEY_TOKEN, token)
            .putString(KEY_EXPIRES_AT, expiresAt)
            .apply()
        _sessionState.value = SessionState.LOGGED_IN
    }

    fun clear(expired: Boolean = false) {
        prefs.edit().clear().apply()
        _sessionState.value = if (expired) SessionState.EXPIRED else SessionState.LOGGED_OUT
    }

    // 저장해 둔 만료 시각이 이미 지났으면 시작할 때 지운다.
    private fun initialState(): SessionState {
        if (!prefs.contains(KEY_TOKEN)) return SessionState.LOGGED_OUT
        val expiresAt = prefs.getString(KEY_EXPIRES_AT, null)
        val expired = try {
            expiresAt != null && LocalDateTime.parse(expiresAt).isBefore(LocalDateTime.now())
        } catch (e: DateTimeParseException) {
            false
        }
        if (expired) {
            prefs.edit().clear().apply()
            return SessionState.EXPIRED
        }
        return SessionState.LOGGED_IN
    }

    private companion object {
        const val PREFS_NAME = "lunch_session"
        const val KEY_TOKEN = "token"
        const val KEY_EXPIRES_AT = "expires_at"
    }
}
