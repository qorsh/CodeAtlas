import SwiftUI

/// 주문 상세. 진행 상태와 결제 내용을 보여 주고, 취소하거나 수령을 확인한다.
struct OrderDetailView: View {
    @StateObject private var viewModel: OrderDetailViewModel
    @State private var isConfirmingCancel = false

    init(dependencies: AppDependencies, orderId: Int) {
        _viewModel = StateObject(wrappedValue: OrderDetailViewModel(
            orderId: orderId,
            orderAPI: dependencies.orderAPI
        ))
    }

    var body: some View {
        List {
            if let order = viewModel.order {
                statusSection(order)
                itemsSection(order)
                paymentSection(order)
                actionSection(order)
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if viewModel.order == nil {
                EmptyStateView(systemImage: "questionmark.circle", title: "주문을 불러오지 못했습니다")
            }
        }
        .navigationTitle("주문 상세")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .refreshable { await viewModel.load() }
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
        .confirmationDialog("주문을 취소할까요?", isPresented: $isConfirmingCancel, titleVisibility: .visible) {
            Button("주문 취소", role: .destructive) {
                Task { await viewModel.cancel() }
            }
            Button("돌아가기", role: .cancel) {}
        } message: {
            Text("결제한 금액은 결제 수단으로 돌려드립니다.")
        }
    }

    private func statusSection(_ order: Order) -> some View {
        Section {
            VStack(spacing: 12) {
                HStack {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(order.storeName)
                            .font(.headline)
                        Text("\(order.pickupTime) 수령")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    OrderStatusBadge(status: order.status)
                }
                VStack(spacing: 2) {
                    Text("수령 번호")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Text(order.pickupNumber)
                        .font(.system(size: 36, weight: .bold, design: .rounded))
                        .monospacedDigit()
                }
                if order.status != .cancelled {
                    OrderProgressView(status: order.status)
                }
            }
            .padding(.vertical, 4)
        }
    }

    private func itemsSection(_ order: Order) -> some View {
        Section("주문 메뉴") {
            ForEach(order.items) { item in
                LabeledContent("\(item.menuName) × \(item.quantity)", value: Formatters.won(item.linePrice))
            }
        }
    }

    private func paymentSection(_ order: Order) -> some View {
        Section("결제") {
            LabeledContent("주문 금액", value: Formatters.won(order.totalPrice))
            LabeledContent("쿠폰 할인", value: Formatters.discount(order.discount))
            LabeledContent("결제 금액") {
                Text(Formatters.won(order.paidAmount))
                    .bold()
                    .monospacedDigit()
            }
            LabeledContent("결제 수단", value: order.payMethod.label)
            LabeledContent("결제 번호", value: order.paymentId)
            LabeledContent("주문 시각", value: Formatters.dateTime(order.orderedAt))
        }
    }

    @ViewBuilder
    private func actionSection(_ order: Order) -> some View {
        if order.status == .ready {
            Section {
                Button {
                    Task { await viewModel.confirmPickup() }
                } label: {
                    Text("수령 완료")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .disabled(!viewModel.canPickUp)
            } footer: {
                Text("음식을 받은 뒤에 눌러 주세요.")
            }
        } else if order.status == .paid {
            Section {
                Button("주문 취소", role: .destructive) {
                    isConfirmingCancel = true
                }
                .disabled(!viewModel.canCancel)
            } footer: {
                Text("조리가 시작되면 취소할 수 없습니다.")
            }
        }
    }
}

/// 결제 완료부터 수령 완료까지 어디까지 왔는지 보여 주는 막대.
private struct OrderProgressView: View {
    let status: OrderStatus

    private let steps: [OrderStatus] = [.paid, .preparing, .ready, .pickedUp]

    var body: some View {
        HStack(alignment: .top, spacing: 4) {
            ForEach(steps, id: \.self) { step in
                VStack(spacing: 4) {
                    Capsule()
                        .fill(isReached(step) ? Color.accentColor : Color.secondary.opacity(0.25))
                        .frame(height: 4)
                    Text(step.label)
                        .font(.caption2)
                        .foregroundStyle(isReached(step) ? Color.primary : Color.secondary)
                }
            }
        }
    }

    private func isReached(_ step: OrderStatus) -> Bool {
        guard let current = steps.firstIndex(of: status), let index = steps.firstIndex(of: step) else {
            return false
        }
        return index <= current
    }
}
