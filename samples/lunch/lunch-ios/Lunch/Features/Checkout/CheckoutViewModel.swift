import SwiftUI

/// 주문하기 화면. 결제 수단 · 쿠폰 · 수령 시간을 골라 장바구니를 주문으로 만든다.
@MainActor
final class CheckoutViewModel: ObservableObject {
    @Published var payMethod: PayMethod = .card
    @Published var selectedCouponId: Int?
    @Published var pickupTime: String
    // 이 주문 금액에 쓸 수 있는 쿠폰만 담는다.
    @Published private(set) var coupons: [Coupon] = []
    @Published private(set) var isPlacing = false
    // 주문이 끝나면 들어온다. 화면이 완료 안내로 바뀐다.
    @Published private(set) var placedOrder: Order?
    @Published var errorMessage: String?
    // 결제 실패처럼 같은 내용으로 다시 시도해 볼 만한 오류였는지.
    @Published private(set) var canRetry = false

    let pickupSlots: [String]

    private let orderAPI: OrderAPI
    private let couponAPI: CouponAPI
    private let cartStore: CartStore
    private let sessionStore: SessionStore

    init(orderAPI: OrderAPI, couponAPI: CouponAPI, cartStore: CartStore, sessionStore: SessionStore) {
        self.orderAPI = orderAPI
        self.couponAPI = couponAPI
        self.cartStore = cartStore
        self.sessionStore = sessionStore
        pickupSlots = Self.makePickupSlots(now: Date())
        pickupTime = pickupSlots.first ?? ""
    }

    var totalPrice: Int {
        cartStore.cart.totalPrice
    }

    var selectedCoupon: Coupon? {
        coupons.first { $0.id == selectedCouponId }
    }

    // 쿠폰 할인은 주문 금액을 넘지 않는다. 실제 결제 금액은 서버가 정한다.
    var discount: Int {
        min(selectedCoupon?.discount ?? 0, totalPrice)
    }

    var payAmount: Int {
        totalPrice - discount
    }

    var canPlaceOrder: Bool {
        !isPlacing && !cartStore.cart.isEmpty && !pickupTime.isEmpty
    }

    func loadCoupons() async {
        do {
            let all = try await couponAPI.fetchCoupons()
            coupons = all.filter { $0.canApply(toOrderPrice: totalPrice) }
            if selectedCoupon == nil {
                selectedCouponId = nil
            }
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    func placeOrder() async {
        guard canPlaceOrder else { return }
        isPlacing = true
        defer { isPlacing = false }
        canRetry = false
        do {
            let order = try await orderAPI.placeOrder(
                payMethod: payMethod,
                couponId: selectedCouponId,
                pickupTime: pickupTime
            )
            cartStore.orderPlaced()
            placedOrder = order
            // 주문으로 포인트가 바뀌었을 수 있다.
            await sessionStore.refreshMember()
        } catch {
            errorMessage = ErrorMessages.message(for: error)
            await recover(from: error)
        }
    }

    // 주문이 거절된 이유에 따라 화면을 서버와 다시 맞춘다.
    private func recover(from error: Error) async {
        if error.isAPIError(.soldOut) {
            // 메뉴 목록과 장바구니가 품절을 반영하도록 다시 읽게 한다.
            await cartStore.stockChanged()
        } else if error.isAPIError(.emptyCart) {
            try? await cartStore.refresh()
        } else if error.isAPIError(.couponNotUsable) {
            selectedCouponId = nil
            await loadCoupons()
        } else if error.isAPIError(.paymentFailed) {
            // 결제 서버 쪽 문제다. 장바구니는 그대로이므로 다시 시도할 수 있다.
            canRetry = true
        }
    }

    // 준비 시간을 둔 뒤부터 마감까지, 정해진 간격으로 고를 수 있는 수령 시간.
    static func makePickupSlots(now: Date) -> [String] {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = AppConfig.serverTimeZone
        let parts = calendar.dateComponents([.hour, .minute], from: now)
        let nowMinutes = (parts.hour ?? 0) * 60 + (parts.minute ?? 0)
        let earliest = nowMinutes + AppConfig.minimumPrepMinutes

        return stride(
            from: AppConfig.pickupOpensAtMinutes,
            through: AppConfig.pickupClosesAtMinutes,
            by: AppConfig.pickupSlotMinutes
        )
        .filter { $0 >= earliest }
        .map { Formatters.clock(minutes: $0) }
    }
}
