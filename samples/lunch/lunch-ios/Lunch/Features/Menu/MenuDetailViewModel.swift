import SwiftUI

/// 메뉴 상세를 불러오고, 고른 수량만큼 장바구니에 담는다.
@MainActor
final class MenuDetailViewModel: ObservableObject {
    @Published private(set) var menu: MenuItem?
    @Published var quantity = 1
    @Published private(set) var isLoading = false
    @Published private(set) var isAdding = false
    @Published var errorMessage: String?
    // 담기에 성공하면 켜진다. 장바구니로 갈지 묻는 데 쓴다.
    @Published var didAddToCart = false

    private let menuId: Int
    private let storeAPI: StoreAPI
    private let cartStore: CartStore

    init(menuId: Int, storeAPI: StoreAPI, cartStore: CartStore) {
        self.menuId = menuId
        self.storeAPI = storeAPI
        self.cartStore = cartStore
    }

    // 남은 수량과 앱이 정한 상한 가운데 작은 쪽.
    var maxQuantity: Int {
        guard let menu else { return 1 }
        return max(1, min(menu.remaining, AppConfig.maxQuantityPerMenu))
    }

    var canAdd: Bool {
        menu?.isAvailable == true && !isAdding
    }

    var linePrice: Int {
        (menu?.price ?? 0) * quantity
    }

    func load() async {
        isLoading = menu == nil
        defer { isLoading = false }
        do {
            menu = try await storeAPI.fetchMenu(menuId: menuId)
            quantity = min(quantity, maxQuantity)
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    func addToCart() async {
        guard canAdd else { return }
        isAdding = true
        defer { isAdding = false }
        do {
            try await cartStore.add(menuId: menuId, quantity: quantity)
            quantity = 1
            didAddToCart = true
        } catch {
            errorMessage = ErrorMessages.message(for: error)
            if error.isAPIError(.soldOut) {
                // 품절 표시와 남은 수량을 맞추려고 상세를 다시 읽는다. 목록은 CartStore 가 다시 읽게 한다.
                await load()
            } else if error.isAPIError(.invalidQuantity) {
                quantity = 1
            }
        }
    }
}
