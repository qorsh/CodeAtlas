import Foundation

/// 사내 식당의 매장(코너).
struct Store: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let location: String
    let open: Bool
    // 주문을 마감하는 시간. "13:30" 꼴.
    let closesAt: String
}
