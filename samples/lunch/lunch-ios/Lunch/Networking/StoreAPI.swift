import Foundation

/// 매장과 메뉴 조회.
struct StoreAPI {
    let client: APIClient

    func fetchStores() async throws -> [Store] {
        try await client.get("/api/stores")
    }

    func fetchMenus(storeId: Int) async throws -> [MenuItem] {
        try await client.get("/api/stores/\(storeId)/menus")
    }

    // 설명과 열량이 들어 있는 메뉴 상세.
    func fetchMenu(menuId: Int) async throws -> MenuItem {
        try await client.get("/api/menus/\(menuId)")
    }
}
