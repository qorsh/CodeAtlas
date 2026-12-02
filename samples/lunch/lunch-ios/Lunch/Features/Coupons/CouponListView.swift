import SwiftUI

/// 쿠폰함. 가진 쿠폰을 보고, 코드를 넣어 새 쿠폰을 등록한다.
struct CouponListView: View {
    @StateObject private var viewModel: CouponListViewModel

    init(dependencies: AppDependencies) {
        _viewModel = StateObject(wrappedValue: CouponListViewModel(couponAPI: dependencies.couponAPI))
    }

    var body: some View {
        List {
            redeemSection
            if !viewModel.availableCoupons.isEmpty {
                Section("쓸 수 있는 쿠폰") {
                    ForEach(viewModel.availableCoupons) { coupon in
                        CouponRow(coupon: coupon)
                    }
                }
            }
            if !viewModel.unavailableCoupons.isEmpty {
                Section("사용했거나 기한이 지난 쿠폰") {
                    ForEach(viewModel.unavailableCoupons) { coupon in
                        CouponRow(coupon: coupon)
                    }
                }
            }
            if viewModel.coupons.isEmpty && !viewModel.isLoading {
                Section {
                    Text("가진 쿠폰이 없습니다.")
                        .foregroundStyle(.secondary)
                }
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            }
        }
        .navigationTitle("쿠폰")
        .refreshable { await viewModel.load() }
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
        .errorAlert($viewModel.successMessage, title: "쿠폰 등록")
    }

    private var redeemSection: some View {
        Section {
            HStack {
                TextField("쿠폰 코드", text: $viewModel.code)
                    .autocorrectionDisabled()
                    #if os(iOS)
                    .textInputAutocapitalization(.characters)
                    #endif
                    .submitLabel(.done)
                    .onSubmit(redeem)
                if viewModel.isRedeeming {
                    ProgressView()
                } else {
                    Button("등록", action: redeem)
                        .buttonStyle(.borderless)
                        .disabled(!viewModel.canRedeem)
                }
            }
        } header: {
            Text("쿠폰 등록")
        } footer: {
            Text("사내 행사 등에서 받은 코드를 넣어 주세요.")
        }
    }

    private func redeem() {
        Task { await viewModel.redeem() }
    }
}

/// 쿠폰 한 장. 쓸 수 없는 쿠폰은 흐리게 보여 준다.
private struct CouponRow: View {
    let coupon: Coupon

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                Text(coupon.name)
                    .font(.headline)
                Text("\(Formatters.won(coupon.minOrderPrice)) 이상 주문 시 · \(Formatters.day(coupon.expiresOn))까지")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 4) {
                Text("\(Formatters.won(coupon.discount)) 할인")
                    .font(.subheadline.bold())
                    .monospacedDigit()
                if let state = stateLabel {
                    Text(state)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .padding(.vertical, 2)
        .opacity(coupon.isAvailable ? 1 : 0.5)
    }

    private var stateLabel: String? {
        if coupon.used {
            return "사용 완료"
        }
        return coupon.isExpired ? "기간 만료" : nil
    }
}
