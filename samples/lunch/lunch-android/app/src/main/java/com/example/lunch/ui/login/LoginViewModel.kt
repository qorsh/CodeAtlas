package com.example.lunch.ui.login

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.data.local.SessionState
import com.example.lunch.data.repository.AuthRepository
import com.example.lunch.ui.common.toMessageRes
import java.io.IOException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class LoginUiState(
    val employeeNo: String = "",
    val pin: String = "",
    val submitting: Boolean = false,
    // 토큰이 만료돼 이 화면으로 돌아온 경우.
    val sessionExpired: Boolean = false,
    @StringRes val errorRes: Int? = null,
) {
    val canSubmit: Boolean
        get() = employeeNo.isNotBlank() && pin.length >= LoginViewModel.PIN_MIN_LENGTH && !submitting
}

/** 사번과 PIN 으로 로그인한다. 성공하면 세션 상태가 바뀌고, 화면 전환은 내비게이션이 한다. */
class LoginViewModel(
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(
        LoginUiState(sessionExpired = authRepository.sessionState.value == SessionState.EXPIRED),
    )
    val uiState: StateFlow<LoginUiState> = _uiState.asStateFlow()

    fun onEmployeeNoChange(value: String) {
        _uiState.update { it.copy(employeeNo = value.trim().uppercase(), errorRes = null) }
    }

    fun onPinChange(value: String) {
        val digits = value.filter { it.isDigit() }.take(PIN_MAX_LENGTH)
        _uiState.update { it.copy(pin = digits, errorRes = null) }
    }

    fun login() {
        val state = _uiState.value
        if (!state.canSubmit) return
        viewModelScope.launch {
            _uiState.update { it.copy(submitting = true, errorRes = null, sessionExpired = false) }
            try {
                authRepository.login(state.employeeNo, state.pin)
            } catch (e: IOException) {
                // LOGIN_FAILED 도 여기로 온다. PIN 은 다시 넣게 비운다.
                _uiState.update { it.copy(submitting = false, pin = "", errorRes = e.toMessageRes()) }
            }
        }
    }

    companion object {
        const val PIN_MIN_LENGTH = 4
        const val PIN_MAX_LENGTH = 6

        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { LoginViewModel(container.authRepository) }
        }
    }
}
