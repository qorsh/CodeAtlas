import Foundation

/// 주문 금액에서 정해진 금액을 깎아 주는 쿠폰.
struct Coupon: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let discount: Int
    // 주문 금액이 이 값 이상이어야 쓸 수 있다.
    let minOrderPrice: Int
    let expiresOn: Date
    let used: Bool

    // 만료일 당일까지는 쓸 수 있다.
    var isExpired: Bool {
        Date() >= expiresOn.addingTimeInterval(24 * 60 * 60)
    }

    var isAvailable: Bool {
        !used && !isExpired
    }

    func canApply(toOrderPrice orderPrice: Int) -> Bool {
        isAvailable && orderPrice >= minOrderPrice
    }
}
