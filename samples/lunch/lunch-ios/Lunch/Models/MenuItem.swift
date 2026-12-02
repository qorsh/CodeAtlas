import Foundation

/// 매장의 메뉴. description 과 calories 는 상세 응답에만 들어 있다.
struct MenuItem: Codable, Identifiable, Hashable {
    let id: Int
    let storeId: Int
    let name: String
    let category: String
    let price: Int
    let soldOut: Bool
    let remaining: Int
    let description: String?
    let calories: Int?

    // 지금 장바구니에 담을 수 있는지.
    var isAvailable: Bool {
        !soldOut && remaining > 0
    }
}
