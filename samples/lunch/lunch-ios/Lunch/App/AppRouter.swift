import SwiftUI

/// 탭과 화면 이동 상태. 다른 탭의 화면을 열어야 할 때(알림 → 주문 상세 등) 여기를 거친다.
@MainActor
final class AppRouter: ObservableObject {
    enum Tab: Hashable {
        case stores, orders, coupons, notifications
    }

    /// 매장 탭 안에서 이동하는 화면.
    enum StoreRoute: Hashable {
        case menuList(Store)
        case menuDetail(menuId: Int)
    }

    /// 주문 내역 탭 안에서 이동하는 화면.
    enum OrderRoute: Hashable {
        case detail(orderId: Int)
    }

    @Published var selectedTab: Tab = .stores
    @Published var storePath: [StoreRoute] = []
    @Published var orderPath: [OrderRoute] = []
    @Published var isCartPresented = false

    func showCart() {
        isCartPresented = true
    }

    // 주문 내역 탭으로 옮겨 그 주문의 상세를 연다.
    func showOrder(_ orderId: Int) {
        isCartPresented = false
        selectedTab = .orders
        orderPath = [.detail(orderId: orderId)]
    }

    func showCoupons() {
        selectedTab = .coupons
    }

    // 로그아웃했을 때 처음 상태로 돌린다.
    func reset() {
        isCartPresented = false
        selectedTab = .stores
        storePath = []
        orderPath = []
    }
}
