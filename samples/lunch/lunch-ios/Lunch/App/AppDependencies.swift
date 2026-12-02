import Foundation

/// 앱이 뜰 때 한 번 만드는 객체 모음. 화면은 여기서 필요한 것을 꺼내 뷰 모델에 넘긴다.
@MainActor
final class AppDependencies {
    let tokenStore: TokenStore
    let client: APIClient

    let authAPI: AuthAPI
    let storeAPI: StoreAPI
    let cartAPI: CartAPI
    let orderAPI: OrderAPI
    let couponAPI: CouponAPI
    let notificationAPI: NotificationAPI

    let sessionStore: SessionStore
    let cartStore: CartStore

    init() {
        let tokenStore = TokenStore()
        let client = APIClient(baseURL: AppConfig.baseURL, tokenStore: tokenStore)
        let authAPI = AuthAPI(client: client)
        let cartAPI = CartAPI(client: client)
        let sessionStore = SessionStore(authAPI: authAPI, tokenStore: tokenStore)

        self.tokenStore = tokenStore
        self.client = client
        self.authAPI = authAPI
        self.storeAPI = StoreAPI(client: client)
        self.cartAPI = cartAPI
        self.orderAPI = OrderAPI(client: client)
        self.couponAPI = CouponAPI(client: client)
        self.notificationAPI = NotificationAPI(client: client)
        self.sessionStore = sessionStore
        self.cartStore = CartStore(cartAPI: cartAPI)

        // 어느 화면에서든 401 을 받으면 로그인 화면으로 돌아간다.
        client.onUnauthorized = { [weak sessionStore] in
            sessionStore?.expire()
        }
    }
}
