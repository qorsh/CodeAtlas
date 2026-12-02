import SwiftUI

/// 첫 화면. 내 정보와 오늘 주문할 수 있는 매장을 보여 준다.
struct StoreListView: View {
    @EnvironmentObject private var sessionStore: SessionStore
    @StateObject private var viewModel: StoreListViewModel
    @State private var isConfirmingLogout = false

    init(dependencies: AppDependencies) {
        _viewModel = StateObject(wrappedValue: StoreListViewModel(
            storeAPI: dependencies.storeAPI,
            sessionStore: dependencies.sessionStore
        ))
    }

    var body: some View {
        List {
            if let member = sessionStore.member {
                Section {
                    MemberHeader(member: member)
                }
            }
            Section("매장") {
                ForEach(viewModel.sortedStores) { store in
                    NavigationLink(value: AppRouter.StoreRoute.menuList(store)) {
                        StoreRow(store: store)
                    }
                    .disabled(!store.open)
                }
            }
        }
        .overlay {
            if viewModel.isLoading {
                ProgressView()
            } else if viewModel.stores.isEmpty {
                EmptyStateView(systemImage: "fork.knife", title: "지금 주문할 수 있는 매장이 없습니다")
            }
        }
        .navigationTitle("런치")
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                CartToolbarButton()
            }
            ToolbarItem(placement: .automatic) {
                Menu {
                    Button("로그아웃", role: .destructive) {
                        isConfirmingLogout = true
                    }
                } label: {
                    Label("내 계정", systemImage: "person.crop.circle")
                }
            }
        }
        .refreshable { await viewModel.refresh() }
        .task { await viewModel.load() }
        .errorAlert($viewModel.errorMessage)
        .confirmationDialog("로그아웃할까요?", isPresented: $isConfirmingLogout, titleVisibility: .visible) {
            Button("로그아웃", role: .destructive) {
                sessionStore.logout()
            }
            Button("취소", role: .cancel) {}
        }
    }
}

/// 목록 맨 위에 두는 인사말과 포인트.
private struct MemberHeader: View {
    let member: Member

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 4) {
                Text("\(member.name) 님, 맛있는 점심 되세요")
                    .font(.headline)
                Text("\(member.department) · \(member.employeeNo)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 4) {
                Text("포인트")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Text(Formatters.points(member.points))
                    .font(.subheadline.bold())
                    .monospacedDigit()
            }
        }
        .padding(.vertical, 4)
    }
}

/// 매장 한 줄. 영업이 끝난 매장은 흐리게 보여 준다.
private struct StoreRow: View {
    let store: Store

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                Text(store.name)
                    .font(.headline)
                Text(store.location)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            if store.open {
                Text("\(store.closesAt) 마감")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            } else {
                Text("영업 종료")
                    .font(.caption.bold())
                    .foregroundStyle(.red)
            }
        }
        .padding(.vertical, 4)
        .opacity(store.open ? 1 : 0.5)
    }
}
