import SwiftUI

/// 주문 상세를 불러오고, 취소와 수령 확인을 처리한다.
@MainActor
final class OrderDetailViewModel: ObservableObject {
    @Published private(set) var order: Order?
    @Published private(set) var isLoading = false
    // 취소나 수령 요청이 진행 중인지.
    @Published private(set) var isWorking = false
    @Published var errorMessage: String?

    private let orderId: Int
    private let orderAPI: OrderAPI

    init(orderId: Int, orderAPI: OrderAPI) {
        self.orderId = orderId
        self.orderAPI = orderAPI
    }

    // 취소는 조리가 시작되기 전(PAID)에만 된다.
    var canCancel: Bool {
        order?.status == .paid && !isWorking
    }

    var canPickUp: Bool {
        order?.status == .ready && !isWorking
    }

    func load() async {
        isLoading = order == nil
        defer { isLoading = false }
        do {
            order = try await orderAPI.fetchOrder(orderId: orderId)
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    func cancel() async {
        guard canCancel else { return }
        isWorking = true
        defer { isWorking = false }
        do {
            order = try await orderAPI.cancelOrder(orderId: orderId)
        } catch {
            errorMessage = ErrorMessages.message(for: error)
            if error.isAPIError(.orderNotCancellable) {
                // 그사이 조리가 시작됐다. 최신 상태를 읽어 취소 버튼을 내린다.
                await load()
            }
            // PAYMENT_FAILED 면 결제 취소가 안 된 것이라 주문은 그대로다. 문구만 보여 준다.
        }
    }

    func confirmPickup() async {
        guard canPickUp else { return }
        isWorking = true
        defer { isWorking = false }
        do {
            order = try await orderAPI.pickUpOrder(orderId: orderId)
        } catch {
            errorMessage = ErrorMessages.message(for: error)
            if error.isAPIError(.orderNotReady) {
                // 화면이 서버보다 앞서 있었다. 최신 상태로 되돌린다.
                await load()
            }
        }
    }
}
