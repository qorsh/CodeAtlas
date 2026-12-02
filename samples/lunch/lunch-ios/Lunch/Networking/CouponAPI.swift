import Foundation

/// 쿠폰 등록 요청의 본문.
struct RedeemCouponRequest: Encodable {
    let code: String
}

/// 내 쿠폰 조회와 코드로 등록하기.
struct CouponAPI {
    let client: APIClient

    func fetchCoupons() async throws -> [Coupon] {
        try await client.get("/api/coupons")
    }

    func redeem(code: String) async throws -> Coupon {
        try await client.post("/api/coupons/redeem", body: RedeemCouponRequest(code: code))
    }
}
