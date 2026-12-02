import Foundation

/// 장바구니. 내용은 서버가 들고 있고, 앱은 받은 것을 그대로 보여 준다.
struct Cart: Codable, Equatable {
    let items: [CartItem]
    let totalPrice: Int

    static let empty = Cart(items: [], totalPrice: 0)

    var isEmpty: Bool {
        items.isEmpty
    }

    // 담긴 수량의 합. 장바구니 버튼의 숫자로 쓴다.
    var totalQuantity: Int {
        items.reduce(0) { $0 + $1.quantity }
    }
}

/// 장바구니에 담긴 메뉴 한 줄.
struct CartItem: Codable, Identifiable, Hashable {
    let id: Int
    let menuId: Int
    let menuName: String
    let unitPrice: Int
    let quantity: Int

    var linePrice: Int {
        unitPrice * quantity
    }
}
