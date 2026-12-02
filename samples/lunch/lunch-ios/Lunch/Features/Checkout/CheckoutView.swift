import SwiftUI

/// 주문하기 화면. 주문이 끝나면 같은 자리에서 완료 안내로 바뀐다.
struct CheckoutView: View {
    @EnvironmentObject private var cartStore: CartStore
    @EnvironmentObject private var router: AppRouter
    @StateObject private var viewModel: CheckoutViewModel

    init(dependencies: AppDependencies) {
        _viewModel = StateObject(wrappedValue: CheckoutViewModel(
            orderAPI: dependencies.orderAPI,
            couponAPI: dependencies.couponAPI,
            cartStore: dependencies.cartStore,
            sessionStore: dependencies.sessionStore
        ))
    }

    var body: some View {
        Group {
            if let order = viewModel.placedOrder {
                OrderCompleteView(order: order) {
                    router.showOrder(order.id)
                } onClose: {
                    router.isCartPresented = false
                }
            } else {
                form
            }
        }
        .navigationTitle(viewModel.placedOrder == nil ? "주문하기" : "주문 완료")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .navigationBarBackButtonHidden(viewModel.placedOrder != nil)
        .task { await viewModel.loadCoupons() }
        .alert("주문하지 못했습니다", isPresented: $viewModel.errorMessage.isPresent, presenting: viewModel.errorMessage) { _ in
            if viewModel.canRetry {
                Button("다시 시도") {
                    Task { await viewModel.placeOrder() }
                }
                Button("닫기", role: .cancel) {}
            } else {
                Button("확인", role: .cancel) {}
            }
        } message: { text in
            Text(text)
        }
    }

    private var form: some View {
        Form {
            Section("주문 메뉴") {
                ForEach(cartStore.cart.items) { item in
                    LabeledContent("\(item.menuName) × \(item.quantity)", value: Formatters.won(item.linePrice))
                }
            }

            Section("수령 시간") {
                if viewModel.pickupSlots.isEmpty {
                    Text("오늘은 고를 수 있는 수령 시간이 없습니다.")
                        .foregroundStyle(.secondary)
                } else {
                    Picker("수령 시간", selection: $viewModel.pickupTime) {
                        ForEach(viewModel.pickupSlots, id: \.self) { slot in
                            Text(slot).tag(slot)
                        }
                    }
                }
            }

            Section("결제 수단") {
                Picker("결제 수단", selection: $viewModel.payMethod) {
                    ForEach(PayMethod.allCases) { method in
                        Text(method.label).tag(method)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                if viewModel.payMethod == .payroll {
                    Text("결제 금액이 다음 급여에서 공제됩니다.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }

            Section("쿠폰") {
                if viewModel.coupons.isEmpty {
                    Text("이 주문에 쓸 수 있는 쿠폰이 없습니다.")
                        .foregroundStyle(.secondary)
                } else {
                    Picker("쿠폰", selection: $viewModel.selectedCouponId) {
                        Text("사용 안 함").tag(Int?.none)
                        ForEach(viewModel.coupons) { coupon in
                            Text("\(coupon.name) (\(Formatters.discount(coupon.discount)))")
                                .tag(Int?.some(coupon.id))
                        }
                    }
                }
            }

            Section("결제 금액") {
                LabeledContent("주문 금액", value: Formatters.won(viewModel.totalPrice))
                LabeledContent("쿠폰 할인", value: Formatters.discount(viewModel.discount))
                LabeledContent("결제할 금액") {
                    Text(Formatters.won(viewModel.payAmount))
                        .bold()
                        .monospacedDigit()
                }
            }

            Section {
                Button {
                    Task { await viewModel.placeOrder() }
                } label: {
                    HStack {
                        if viewModel.isPlacing {
                            ProgressView()
                        }
                        Text("\(Formatters.won(viewModel.payAmount)) 결제하기")
                    }
                    .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .disabled(!viewModel.canPlaceOrder)
            }
        }
    }
}

/// 주문이 끝난 뒤 수령 번호를 크게 보여 주는 안내.
private struct OrderCompleteView: View {
    let order: Order
    let onShowOrder: () -> Void
    let onClose: () -> Void

    var body: some View {
        VStack(spacing: 20) {
            Spacer()
            Image(systemName: "checkmark.circle.fill")
                .font(.system(size: 56))
                .foregroundStyle(.green)
            Text("주문이 접수되었습니다")
                .font(.title3.bold())
            VStack(spacing: 4) {
                Text("수령 번호")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Text(order.pickupNumber)
                    .font(.system(size: 44, weight: .bold, design: .rounded))
                    .monospacedDigit()
            }
            Text("\(order.storeName) · \(order.pickupTime) 수령 · \(Formatters.won(order.paidAmount))")
                .font(.subheadline)
                .foregroundStyle(.secondary)
            Spacer()
            Button(action: onShowOrder) {
                Text("주문 내역 보기")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            Button("닫기", action: onClose)
        }
        .padding(24)
    }
}
