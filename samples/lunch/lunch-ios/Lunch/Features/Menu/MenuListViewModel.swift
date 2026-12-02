import SwiftUI

/// 같은 분류의 메뉴 묶음.
struct MenuSection: Identifiable {
    let category: String
    let items: [MenuItem]

    var id: String { category }
}

/// 한 매장의 메뉴를 불러와 분류별로 묶는다.
@MainActor
final class MenuListViewModel: ObservableObject {
    @Published private(set) var menus: [MenuItem] = []
    @Published private(set) var isLoading = false
    @Published var hidesSoldOut = false
    @Published var errorMessage: String?

    let store: Store
    private let storeAPI: StoreAPI

    init(store: Store, storeAPI: StoreAPI) {
        self.store = store
        self.storeAPI = storeAPI
    }

    // 서버가 준 순서를 지키면서 분류별로 묶는다.
    var sections: [MenuSection] {
        let visible = hidesSoldOut ? menus.filter(\.isAvailable) : menus
        var categories: [String] = []
        var itemsByCategory: [String: [MenuItem]] = [:]
        for menu in visible {
            if itemsByCategory[menu.category] == nil {
                categories.append(menu.category)
            }
            itemsByCategory[menu.category, default: []].append(menu)
        }
        return categories.map { MenuSection(category: $0, items: itemsByCategory[$0] ?? []) }
    }

    func load() async {
        isLoading = menus.isEmpty
        defer { isLoading = false }
        do {
            menus = try await storeAPI.fetchMenus(storeId: store.id)
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }
}
