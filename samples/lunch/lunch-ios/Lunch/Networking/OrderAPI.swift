import Foundation

/// 주문하기 요청의 본문. 담긴 메뉴는 서버가 장바구니에서 읽는다.
struct CreateOrderRequest: Encodable {
    let payMethod: PayMethod
    let couponId: Int?
    let pickupTime: String

    enum CodingKeys: String, CodingKey {
        case payMethod, couponId, pickupTime
    }

    // 쿠폰을 쓰지 않을 때도 "couponId": null 을 보내야 해서 직접 쓴다.
    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(payMethod, forKey: .payMethod)
        try container.encode(couponId, forKey: .couponId)
        try container.encode(pickupTime, forKey: .pickupTime)
    }
}

/// 주문하기, 주문 내역, 취소와 수령.
struct OrderAPI {
    let client: APIClient

    // 장바구니에 담긴 것을 주문으로 만든다. 서버가 결제까지 마친 뒤 응답한다.
    func placeOrder(payMethod: PayMethod, couponId: Int?, pickupTime: String) async throws -> Order {
        try await client.post(
            "/api/orders",
            body: CreateOrderRequest(payMethod: payMethod, couponId: couponId, pickupTime: pickupTime)
        )
    }

    // 새것부터 온다.
    func fetchOrders() async throws -> [OrderSummary] {
        try await client.get("/api/orders")
    }

    func fetchOrder(orderId: Int) async throws -> Order {
        try await client.get("/api/orders/\(orderId)")
    }

    func cancelOrder(orderId: Int) async throws -> Order {
        try await client.post("/api/orders/\(orderId)/cancel")
    }

    func pickUpOrder(orderId: Int) async throws -> Order {
        try await client.post("/api/orders/\(orderId)/pickup")
    }
}
