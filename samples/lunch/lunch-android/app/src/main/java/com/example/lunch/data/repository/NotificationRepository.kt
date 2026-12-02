package com.example.lunch.data.repository

import com.example.lunch.data.model.AppNotification
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.LunchApi

/** 알림 목록과 읽음 표시. */
class NotificationRepository(
    private val api: LunchApi,
    private val errors: ApiErrorConverter,
) {
    suspend fun getNotifications(): List<AppNotification> =
        errors.call { api.getNotifications() }

    suspend fun markRead(notificationId: Long) {
        val response = errors.call { api.markNotificationRead(notificationId) }
        if (!response.isSuccessful) throw errors.convert(response)
    }
}
