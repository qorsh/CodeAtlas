import Foundation

/// 장바구니에 담는 요청의 본문.
struct AddCartItemRequest: Encodable {
    let menuId: Int
    let quantity: Int
}

/// 장바구니 조회와 담기 · 빼기. 바꾸는 요청은 바뀐 뒤의 장바구니를 돌려준다.
struct CartAPI {
    let client: APIClient

    func fetchCart() async throws -> Cart {
        try await client.get("/api/cart")
    }

    func addItem(menuId: Int, quantity: Int) async throws -> Cart {
        try await client.post("/api/cart/items", body: AddCartItemRequest(menuId: menuId, quantity: quantity))
    }

    func removeItem(itemId: Int) async throws -> Cart {
        try await client.delete("/api/cart/items/\(itemId)")
    }
}
