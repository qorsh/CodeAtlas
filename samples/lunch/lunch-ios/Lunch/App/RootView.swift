import SwiftUI

/// 로그인 상태에 따라 로그인 화면이나 탭 화면을 보여 준다.
struct RootView: View {
    let dependencies: AppDependencies

    @EnvironmentObject private var sessionStore: SessionStore
    @EnvironmentObject private var router: AppRouter

    var body: some View {
        Group {
            switch sessionStore.phase {
            case .launching:
                ProgressView("불러오는 중…")
            case .loggedOut:
                LoginView(dependencies: dependencies)
                    // 로그아웃되면 앞사람의 장바구니와 화면 위치가 남지 않게 한다.
                    .onAppear {
                        dependencies.cartStore.reset()
                        router.reset()
                    }
            case .loggedIn:
                MainTabView(dependencies: dependencies)
            case .unreachable:
                unreachableView
            }
        }
        .task {
            await sessionStore.restore()
        }
    }

    private var unreachableView: some View {
        VStack(spacing: 12) {
            EmptyStateView(
                systemImage: "wifi.exclamationmark",
                title: "서버에 연결하지 못했습니다",
                message: "네트워크 상태를 확인한 뒤 다시 시도해 주세요."
            )
            Button("다시 시도") {
                Task { await sessionStore.restore() }
            }
            .buttonStyle(.borderedProminent)
            Button("다른 사번으로 로그인") {
                sessionStore.logout()
            }
        }
    }
}

/// 로그인한 뒤의 탭 화면. 장바구니는 어느 탭에서든 시트로 연다.
struct MainTabView: View {
    let dependencies: AppDependencies

    @EnvironmentObject private var router: AppRouter
    @EnvironmentObject private var cartStore: CartStore
    // 읽지 않은 알림 수를 탭에 보여 주려고 알림 화면의 뷰 모델을 여기서 만든다.
    @StateObject private var notifications: NotificationListViewModel

    init(dependencies: AppDependencies) {
        self.dependencies = dependencies
        _notifications = StateObject(wrappedValue: NotificationListViewModel(
            notificationAPI: dependencies.notificationAPI
        ))
    }

    var body: some View {
        TabView(selection: $router.selectedTab) {
            NavigationStack(path: $router.storePath) {
                StoreListView(dependencies: dependencies)
                    .navigationDestination(for: AppRouter.StoreRoute.self) { route in
                        switch route {
                        case .menuList(let store):
                            MenuListView(dependencies: dependencies, store: store)
                        case .menuDetail(let menuId):
                            MenuDetailView(dependencies: dependencies, menuId: menuId)
                        }
                    }
            }
            .tabItem { Label("매장", systemImage: "fork.knife") }
            .tag(AppRouter.Tab.stores)

            NavigationStack(path: $router.orderPath) {
                OrderListView(dependencies: dependencies)
                    .navigationDestination(for: AppRouter.OrderRoute.self) { route in
                        switch route {
                        case .detail(let orderId):
                            OrderDetailView(dependencies: dependencies, orderId: orderId)
                        }
                    }
            }
            .tabItem { Label("주문 내역", systemImage: "list.bullet.rectangle") }
            .tag(AppRouter.Tab.orders)

            NavigationStack {
                CouponListView(dependencies: dependencies)
            }
            .tabItem { Label("쿠폰", systemImage: "ticket") }
            .tag(AppRouter.Tab.coupons)

            NavigationStack {
                NotificationListView(viewModel: notifications)
            }
            .tabItem { Label("알림", systemImage: "bell") }
            .badge(notifications.unreadCount)
            .tag(AppRouter.Tab.notifications)
        }
        .sheet(isPresented: $router.isCartPresented) {
            NavigationStack {
                CartView(dependencies: dependencies)
            }
            #if os(macOS)
            .frame(minWidth: 420, minHeight: 560)
            #endif
        }
        .task {
            // 탭 배지와 장바구니 버튼에 쓸 값을 미리 읽어 둔다. 실패해도 조용히 넘어간다.
            await notifications.load(showsError: false)
            try? await cartStore.refresh()
        }
    }
}
