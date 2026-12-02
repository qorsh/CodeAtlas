import SwiftUI

/// 주문 내역 목록.
struct OrderListView: View {
    @EnvironmentObject private var router: AppRouter
    @StateObject private var viewModel: OrderListViewModel

    init(dependencies: AppDependencies) {
        _viewModel = StateObject(wrappedValue: OrderListViewModel(orderAPI: dependencies.orderAPI))
    }

    var body: some View {
        List {
            if !viewModel.activeOrders.isEmpty {
                Section("진행 중") {
                    rows(viewModel.activeOrders)
                }
            }
            if !viewModel.pastOrders.isEmpty {
                Section("지난 주문") {
                    rows(viewModel.pastOrders)
                }
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if viewModel.orders.isEmpty {
                VStack(spacing: 4) {
                    EmptyStateView(
                        systemImage: "list.bullet.rectangle",
                        title: "주문 내역이 없습니다",
                        message: "오늘 점심을 미리 주문해 보세요."
                    )
                    Button("매장 보러 가기") {
                        router.selectedTab = .stores
                    }
                }
            }
        }
        .navigationTitle("주문 내역")
        .refreshable { await viewModel.load() }
        // 상세에서 취소하거나 수령하고 돌아오면 다시 읽는다.
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
    }

    private func rows(_ orders: [OrderSummary]) -> some View {
        ForEach(orders) { order in
            NavigationLink(value: AppRouter.OrderRoute.detail(orderId: order.id)) {
                OrderSummaryRow(order: order)
            }
        }
    }
}

/// 주문 내역의 한 줄.
private struct OrderSummaryRow: View {
    let order: OrderSummary

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 6) {
                    Text(order.storeName)
                        .font(.headline)
                    OrderStatusBadge(status: order.status)
                }
                Text("\(Formatters.dateTime(order.orderedAt)) · 수령 번호 \(order.pickupNumber)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            Text(Formatters.won(order.paidAmount))
                .monospacedDigit()
        }
        .padding(.vertical, 2)
    }
}

/// 주문 상태를 색이 있는 꼬리표로 보여 준다. 목록과 상세가 함께 쓴다.
struct OrderStatusBadge: View {
    let status: OrderStatus

    var body: some View {
        Text(status.label)
            .font(.caption.bold())
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .foregroundStyle(color)
            .background(color.opacity(0.15), in: Capsule())
    }

    private var color: Color {
        switch status {
        case .paid: return .blue
        case .preparing: return .orange
        case .ready: return .green
        case .pickedUp: return .gray
        case .cancelled: return .red
        }
    }
}
