import SwiftUI

/// 한 매장의 메뉴 목록.
struct MenuListView: View {
    @EnvironmentObject private var cartStore: CartStore
    @StateObject private var viewModel: MenuListViewModel

    init(dependencies: AppDependencies, store: Store) {
        _viewModel = StateObject(wrappedValue: MenuListViewModel(
            store: store,
            storeAPI: dependencies.storeAPI
        ))
    }

    var body: some View {
        List {
            Section {
                Toggle("품절 메뉴 숨기기", isOn: $viewModel.hidesSoldOut)
            } footer: {
                Text("\(viewModel.store.location) · \(viewModel.store.closesAt) 주문 마감")
            }
            ForEach(viewModel.sections) { section in
                Section(section.category) {
                    ForEach(section.items) { menu in
                        NavigationLink(value: AppRouter.StoreRoute.menuDetail(menuId: menu.id)) {
                            MenuRow(menu: menu)
                        }
                    }
                }
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if viewModel.menus.isEmpty {
                EmptyStateView(systemImage: "takeoutbag.and.cup.and.straw", title: "준비된 메뉴가 없습니다")
            }
        }
        .navigationTitle(viewModel.store.name)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                CartToolbarButton()
            }
        }
        .refreshable { await viewModel.load() }
        // 품절이나 주문으로 재고가 바뀌면 다시 읽는다.
        .task(id: cartStore.stockVersion) { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
    }
}

/// 메뉴 한 줄. 품절이거나 얼마 남지 않았으면 표시한다.
private struct MenuRow: View {
    let menu: MenuItem

    // 이 수량 이하로 남으면 남은 수량을 보여 준다.
    private let lowStockThreshold = 5

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                Text(menu.name)
                    .font(.body)
                Text(Formatters.won(menu.price))
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .monospacedDigit()
            }
            Spacer()
            if !menu.isAvailable {
                Text("품절")
                    .font(.caption.bold())
                    .foregroundStyle(.red)
            } else if menu.remaining <= lowStockThreshold {
                Text("\(menu.remaining)개 남음")
                    .font(.caption)
                    .foregroundStyle(.orange)
            }
        }
        .padding(.vertical, 2)
        .opacity(menu.isAvailable ? 1 : 0.5)
    }
}
