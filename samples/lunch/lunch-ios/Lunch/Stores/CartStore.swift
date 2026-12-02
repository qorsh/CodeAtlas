import SwiftUI

/// 장바구니. 여러 화면이 같은 내용을 보도록 한곳에서 들고 있다.
@MainActor
final class CartStore: ObservableObject {
    @Published private(set) var cart: Cart = .empty
    // 재고가 바뀐 것을 알게 될 때마다 올린다. 메뉴 목록이 이 값을 보고 다시 읽는다.
    @Published private(set) var stockVersion = 0

    private let cartAPI: CartAPI

    init(cartAPI: CartAPI) {
        self.cartAPI = cartAPI
    }

    func refresh() async throws {
        cart = try await cartAPI.fetchCart()
    }

    func add(menuId: Int, quantity: Int) async throws {
        do {
            cart = try await cartAPI.addItem(menuId: menuId, quantity: quantity)
        } catch {
            // 그사이 품절됐다. 메뉴 목록이 품절 표시를 다시 읽게 한다.
            if error.isAPIError(.soldOut) {
                stockVersion += 1
            }
            throw error
        }
    }

    func remove(itemId: Int) async throws {
        cart = try await cartAPI.removeItem(itemId: itemId)
    }

    // 주문이 끝나면 서버가 장바구니를 비운다. 화면도 거기에 맞춘다.
    func orderPlaced() {
        cart = .empty
        stockVersion += 1
    }

    // 주문하려던 메뉴가 품절이었을 때. 메뉴 목록과 장바구니를 다시 읽게 한다.
    func stockChanged() async {
        stockVersion += 1
        try? await refresh()
    }

    // 로그아웃하면 앞사람의 장바구니가 남지 않게 비운다.
    func reset() {
        cart = .empty
    }
}
