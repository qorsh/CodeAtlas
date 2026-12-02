import SwiftUI

/// 장바구니 화면의 불러오기와 빼기. 내용 자체는 CartStore 가 들고 있다.
@MainActor
final class CartViewModel: ObservableObject {
    @Published private(set) var isLoading = false
    // 빼는 요청이 진행 중인 항목. 같은 항목을 두 번 누르지 못하게 한다.
    @Published private(set) var removingItemIds: Set<Int> = []
    @Published var errorMessage: String?

    private let cartStore: CartStore

    init(cartStore: CartStore) {
        self.cartStore = cartStore
    }

    func load() async {
        isLoading = cartStore.cart.isEmpty
        defer { isLoading = false }
        do {
            try await cartStore.refresh()
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    func remove(_ item: CartItem) async {
        guard !removingItemIds.contains(item.id) else { return }
        removingItemIds.insert(item.id)
        defer { removingItemIds.remove(item.id) }
        do {
            try await cartStore.remove(itemId: item.id)
        } catch {
            errorMessage = ErrorMessages.message(for: error)
            if error.isAPIError(.cartItemNotFound) {
                // 다른 기기에서 이미 뺀 항목이다. 서버의 장바구니와 다시 맞춘다.
                try? await cartStore.refresh()
            }
        }
    }
}
