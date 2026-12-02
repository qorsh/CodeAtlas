import SwiftUI

/// 내 쿠폰을 불러오고, 코드로 새 쿠폰을 등록한다.
@MainActor
final class CouponListViewModel: ObservableObject {
    @Published private(set) var coupons: [Coupon] = []
    @Published var code = ""
    @Published private(set) var isLoading = false
    @Published private(set) var isRedeeming = false
    @Published var errorMessage: String?
    // 등록에 성공했을 때 보여 줄 안내.
    @Published var successMessage: String?

    private let couponAPI: CouponAPI

    init(couponAPI: CouponAPI) {
        self.couponAPI = couponAPI
    }

    var availableCoupons: [Coupon] {
        coupons.filter(\.isAvailable)
    }

    // 이미 썼거나 기한이 지난 쿠폰.
    var unavailableCoupons: [Coupon] {
        coupons.filter { !$0.isAvailable }
    }

    var canRedeem: Bool {
        !normalizedCode.isEmpty && !isRedeeming
    }

    private var normalizedCode: String {
        code.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
    }

    func load() async {
        isLoading = coupons.isEmpty
        defer { isLoading = false }
        do {
            coupons = try await couponAPI.fetchCoupons()
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    func redeem() async {
        guard canRedeem else { return }
        isRedeeming = true
        defer { isRedeeming = false }
        do {
            let coupon = try await couponAPI.redeem(code: normalizedCode)
            // 목록을 다시 읽지 않고, 받은 쿠폰을 맨 위에 넣는다.
            coupons.removeAll { $0.id == coupon.id }
            coupons.insert(coupon, at: 0)
            code = ""
            successMessage = "'\(coupon.name)' 쿠폰을 등록했습니다."
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }
}
