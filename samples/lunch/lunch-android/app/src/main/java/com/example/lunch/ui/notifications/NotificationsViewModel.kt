package com.example.lunch.ui.notifications

import androidx.annotation.StringRes
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.lunch.AppContainer
import com.example.lunch.data.model.AppNotification
import com.example.lunch.data.remote.ApiException
import com.example.lunch.data.remote.ErrorCode
import com.example.lunch.data.repository.NotificationRepository
import com.example.lunch.ui.common.toMessageRes
import java.io.IOException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class NotificationsUiState(
    val loading: Boolean = true,
    val notifications: List<AppNotification> = emptyList(),
    @StringRes val errorRes: Int? = null,
    @StringRes val messageRes: Int? = null,
) {
    val unreadCount: Int
        get() = notifications.count { !it.read }
}

/** 알림 목록. 누른 알림은 읽음으로 바꾼다. */
class NotificationsViewModel(
    private val notificationRepository: NotificationRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(NotificationsUiState())
    val uiState: StateFlow<NotificationsUiState> = _uiState.asStateFlow()

    private var loadJob: Job? = null

    // 화면에 들어올 때마다 부른다.
    fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            _uiState.update { it.copy(loading = true, errorRes = null) }
            try {
                val notifications = notificationRepository.getNotifications()
                _uiState.update { it.copy(loading = false, notifications = notifications) }
            } catch (e: IOException) {
                _uiState.update { it.copy(loading = false, errorRes = e.toMessageRes()) }
            }
        }
    }

    fun markRead(notification: AppNotification) {
        if (notification.read) return
        viewModelScope.launch {
            try {
                notificationRepository.markRead(notification.id)
                _uiState.update { state ->
                    state.copy(
                        notifications = state.notifications.map {
                            if (it.id == notification.id) it.copy(read = true) else it
                        },
                    )
                }
            } catch (e: IOException) {
                _uiState.update { it.copy(messageRes = e.toMessageRes()) }
                // 서버에서 사라진 알림이다. 목록이 낡았으니 다시 받는다.
                if ((e as? ApiException)?.code == ErrorCode.NOTIFICATION_NOT_FOUND) load()
            }
        }
    }

    fun messageShown() {
        _uiState.update { it.copy(messageRes = null) }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { NotificationsViewModel(container.notificationRepository) }
        }
    }
}
