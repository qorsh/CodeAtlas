import SwiftUI

/// 매장 목록을 불러온다.
@MainActor
final class StoreListViewModel: ObservableObject {
    @Published private(set) var stores: [Store] = []
    @Published private(set) var isLoading = false
    @Published var errorMessage: String?

    private let storeAPI: StoreAPI
    private let sessionStore: SessionStore

    init(storeAPI: StoreAPI, sessionStore: SessionStore) {
        self.storeAPI = storeAPI
        self.sessionStore = sessionStore
    }

    // 영업 중인 매장을 앞에 둔다.
    var sortedStores: [Store] {
        stores.filter(\.open) + stores.filter { !$0.open }
    }

    func load() async {
        // 이미 보여 주는 목록이 있으면 로딩 표시 없이 조용히 바꾼다.
        isLoading = stores.isEmpty
        defer { isLoading = false }
        do {
            stores = try await storeAPI.fetchStores()
        } catch {
            errorMessage = ErrorMessages.message(for: error)
        }
    }

    // 당겨서 새로 고칠 때. 포인트가 바뀌었을 수 있으니 내 정보도 다시 읽는다.
    func refresh() async {
        await load()
        await sessionStore.refreshMember()
    }
}
