import SwiftUI

/// 알림 목록을 불러오고 읽음으로 바꾼다. 읽지 않은 수는 탭 배지에도 쓴다.
@MainActor
final class NotificationListViewModel: ObservableObject {
    @Published private(set) var notifications: [AppNotification] = []
    @Published private(set) var isLoading = false
    @Published var errorMessage: String?

    private let notificationAPI: NotificationAPI

    init(notificationAPI: NotificationAPI) {
        self.notificationAPI = notificationAPI
    }

    var unreadCount: Int {
        notifications.filter { !$0.read }.count
    }

    // showsError 가 false 면 실패해도 알리지 않는다 (배지용으로 미리 읽을 때).
    func load(showsError: Bool = true) async {
        isLoading = notifications.isEmpty
        defer { isLoading = false }
        do {
            notifications = try await notificationAPI.fetchNotifications()
        } catch {
            if showsError {
                errorMessage = ErrorMessages.message(for: error)
            }
        }
    }

    // 화면을 먼저 읽음으로 바꾸고, 서버가 거절하면 되돌린다.
    func markRead(_ notification: AppNotification) async {
        guard !notification.read else { return }
        setRead(true, for: notification)
        do {
            try await notificationAPI.markRead(notificationId: notification.id)
        } catch {
            if error.isAPIError(.notificationNotFound) {
                // 서버에서 지워진 알림이다. 목록에서도 뺀다.
                notifications.removeAll { $0.id == notification.id }
            } else {
                setRead(false, for: notification)
            }
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    // 요청을 기다리는 사이 목록이 바뀌었을 수 있어 매번 id 로 다시 찾는다.
    private func setRead(_ read: Bool, for notification: AppNotification) {
        guard let position = notifications.firstIndex(where: { $0.id == notification.id }) else { return }
        notifications[position].read = read
    }
}
