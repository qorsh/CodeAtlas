import SwiftUI

/// 알림 목록. 누르면 읽음으로 바꾸고, 관련된 화면으로 옮겨 간다.
struct NotificationListView: View {
    // 탭 배지와 같은 값을 보도록 탭 화면이 만든 뷰 모델을 받아 쓴다.
    @ObservedObject var viewModel: NotificationListViewModel
    @EnvironmentObject private var router: AppRouter

    var body: some View {
        List(viewModel.notifications) { notification in
            Button {
                open(notification)
            } label: {
                NotificationRow(notification: notification)
            }
            .buttonStyle(.plain)
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if viewModel.notifications.isEmpty {
                EmptyStateView(systemImage: "bell.slash", title: "받은 알림이 없습니다")
            }
        }
        .navigationTitle("알림")
        .refreshable { await viewModel.load() }
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
    }

    private func open(_ notification: AppNotification) {
        Task {
            await viewModel.markRead(notification)
            if let orderId = notification.orderId {
                router.showOrder(orderId)
            } else if notification.type == .couponIssued {
                router.showCoupons()
            }
        }
    }
}

/// 알림 한 줄. 읽지 않은 알림에는 점을 찍는다.
private struct NotificationRow: View {
    let notification: AppNotification

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: iconName)
                .font(.title3)
                .foregroundStyle(.tint)
                .frame(width: 28)
            VStack(alignment: .leading, spacing: 4) {
                Text(notification.title)
                    .font(notification.read ? .body : .body.bold())
                Text(notification.body)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Text(Formatters.relative(notification.createdAt))
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            if !notification.read {
                Circle()
                    .fill(.red)
                    .frame(width: 8, height: 8)
                    .accessibilityLabel("읽지 않음")
            }
        }
        .padding(.vertical, 2)
        .contentShape(Rectangle())
    }

    private var iconName: String {
        switch notification.type {
        case .orderPaid: return "creditcard"
        case .orderReady: return "bag"
        case .orderCancelled: return "xmark.circle"
        case .couponIssued: return "ticket"
        }
    }
}
