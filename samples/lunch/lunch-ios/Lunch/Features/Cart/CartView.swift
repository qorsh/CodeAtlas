import SwiftUI

/// 장바구니 화면. 담은 메뉴를 확인하고 주문하기로 넘어간다.
struct CartView: View {
    private let dependencies: AppDependencies

    @Environment(\.dismiss) private var dismiss
    @EnvironmentObject private var cartStore: CartStore
    @StateObject private var viewModel: CartViewModel
    @State private var isCheckingOut = false

    init(dependencies: AppDependencies) {
        self.dependencies = dependencies
        _viewModel = StateObject(wrappedValue: CartViewModel(cartStore: dependencies.cartStore))
    }

    var body: some View {
        List {
            if !cartStore.cart.isEmpty {
                Section("담은 메뉴") {
                    ForEach(cartStore.cart.items) { item in
                        CartItemRow(item: item, isRemoving: viewModel.removingItemIds.contains(item.id)) {
                            Task { await viewModel.remove(item) }
                        }
                    }
                }
                Section {
                    LabeledContent("합계") {
                        Text(Formatters.won(cartStore.cart.totalPrice))
                            .bold()
                            .monospacedDigit()
                    }
                    Button {
                        isCheckingOut = true
                    } label: {
                        Text("주문하기")
                            .bold()
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                }
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if cartStore.cart.isEmpty {
                EmptyStateView(
                    systemImage: "cart",
                    title: "장바구니가 비어 있습니다",
                    message: "매장에서 메뉴를 골라 담아 주세요."
                )
            }
        }
        .navigationTitle("장바구니")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .toolbar {
            ToolbarItem(placement: .cancellationAction) {
                Button("닫기") { dismiss() }
            }
        }
        // 주문이 끝나 장바구니가 비어도 완료 안내가 남도록, 이동을 목록 바깥에 건다.
        .navigationDestination(isPresented: $isCheckingOut) {
            CheckoutView(dependencies: dependencies)
        }
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
    }
}

/// 장바구니의 메뉴 한 줄.
private struct CartItemRow: View {
    let item: CartItem
    let isRemoving: Bool
    let onRemove: () -> Void

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                Text(item.menuName)
                Text("\(Formatters.won(item.unitPrice)) × \(item.quantity)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .monospacedDigit()
            }
            Spacer()
            Text(Formatters.won(item.linePrice))
                .monospacedDigit()
            if isRemoving {
                ProgressView()
            } else {
                Button(role: .destructive, action: onRemove) {
                    Image(systemName: "trash")
                }
                .buttonStyle(.borderless)
                .accessibilityLabel("\(item.menuName) 빼기")
            }
        }
    }
}

/// 툴바에 두는 장바구니 버튼. 담긴 수량을 함께 보여 준다.
struct CartToolbarButton: View {
    @EnvironmentObject private var cartStore: CartStore
    @EnvironmentObject private var router: AppRouter

    var body: some View {
        Button {
            router.showCart()
        } label: {
            HStack(spacing: 2) {
                Image(systemName: cartStore.cart.isEmpty ? "cart" : "cart.fill")
                if !cartStore.cart.isEmpty {
                    Text("\(cartStore.cart.totalQuantity)")
                        .font(.footnote.bold())
                        .monospacedDigit()
                }
            }
        }
        .accessibilityLabel("장바구니, \(cartStore.cart.totalQuantity)개 담김")
    }
}
