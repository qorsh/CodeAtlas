import Foundation

/// 알림의 종류.
enum NotificationType: String, Codable, Hashable {
    case orderPaid = "ORDER_PAID"
    case orderReady = "ORDER_READY"
    case orderCancelled = "ORDER_CANCELLED"
    case couponIssued = "COUPON_ISSUED"
}

/// 서버가 만들어 둔 알림. Foundation 의 Notification 과 겹치지 않게 이름을 달리했다.
struct AppNotification: Codable, Identifiable, Hashable {
    let id: Int
    let type: NotificationType
    let title: String
    let body: String
    // 주문과 관계없는 알림(쿠폰 발급)에는 없다.
    let orderId: Int?
    var read: Bool
    let createdAt: Date
}
