import SwiftUI

/// 메뉴 상세. 수량을 골라 장바구니에 담는다.
struct MenuDetailView: View {
    @EnvironmentObject private var router: AppRouter
    @StateObject private var viewModel: MenuDetailViewModel

    init(dependencies: AppDependencies, menuId: Int) {
        _viewModel = StateObject(wrappedValue: MenuDetailViewModel(
            menuId: menuId,
            storeAPI: dependencies.storeAPI,
            cartStore: dependencies.cartStore
        ))
    }

    var body: some View {
        List {
            if let menu = viewModel.menu {
                summarySection(menu)
                if menu.isAvailable {
                    orderSection(menu)
                } else {
                    Section {
                        Label("오늘 준비한 수량이 모두 팔렸습니다.", systemImage: "exclamationmark.circle")
                            .foregroundStyle(.red)
                    }
                }
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if viewModel.menu == nil {
                EmptyStateView(systemImage: "questionmark.circle", title: "메뉴를 불러오지 못했습니다")
            }
        }
        .navigationTitle(viewModel.menu?.name ?? "메뉴")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                CartToolbarButton()
            }
        }
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
        .alert("장바구니에 담았습니다", isPresented: $viewModel.didAddToCart) {
            Button("장바구니 보기") {
                router.showCart()
            }
            Button("계속 둘러보기", role: .cancel) {}
        }
    }

    private func summarySection(_ menu: MenuItem) -> some View {
        Section {
            VStack(alignment: .leading, spacing: 8) {
                Text(menu.category)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Text(menu.name)
                    .font(.title2.bold())
                Text(Formatters.won(menu.price))
                    .font(.title3)
                    .monospacedDigit()
                if let description = menu.description, !description.isEmpty {
                    Text(description)
                        .foregroundStyle(.secondary)
                }
            }
            .padding(.vertical, 4)

            if let calories = menu.calories {
                LabeledContent("열량", value: "\(calories) kcal")
            }
            LabeledContent("남은 수량", value: "\(menu.remaining)개")
        }
    }

    private func orderSection(_ menu: MenuItem) -> some View {
        Section {
            Stepper(value: $viewModel.quantity, in: 1...viewModel.maxQuantity) {
                LabeledContent("수량", value: "\(viewModel.quantity)개")
            }
            Button {
                Task { await viewModel.addToCart() }
            } label: {
                HStack {
                    if viewModel.isAdding {
                        ProgressView()
                    }
                    Text("\(Formatters.won(viewModel.linePrice)) 담기")
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .disabled(!viewModel.canAdd)
        }
    }
}
