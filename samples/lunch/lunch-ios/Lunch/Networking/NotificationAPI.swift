import Foundation

/// 알림 조회와 읽음 처리.
struct NotificationAPI {
    let client: APIClient

    // 새것부터 온다.
    func fetchNotifications() async throws -> [AppNotification] {
        try await client.get("/api/notifications")
    }

    func markRead(notificationId: Int) async throws {
        try await client.post("/api/notifications/\(notificationId)/read")
    }
}
