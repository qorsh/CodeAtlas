import SwiftUI

/// 주문 내역을 불러와 진행 중인 것과 지난 것으로 나눈다.
@MainActor
final class OrderListViewModel: ObservableObject {
    @Published private(set) var orders: [OrderSummary] = []
    @Published private(set) var isLoading = false
    @Published var errorMessage: String?

    private let orderAPI: OrderAPI

    init(orderAPI: OrderAPI) {
        self.orderAPI = orderAPI
    }

    // 아직 수령하지 않은 주문. 서버가 준 순서(새것부터)를 그대로 쓴다.
    var activeOrders: [OrderSummary] {
        orders.filter { $0.status.isActive }
    }

    var pastOrders: [OrderSummary] {
        orders.filter { !$0.status.isActive }
    }

    func load() async {
        isLoading = orders.isEmpty
        defer { isLoading = false }
        do {
            orders = try await orderAPI.fetchOrders()
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }
}
