import SwiftUI

/// 런치 앱의 시작점. 공용 객체를 만들어 화면에 내려보낸다.
@main
struct LunchApp: App {
    private let dependencies: AppDependencies
    @StateObject private var router = AppRouter()

    init() {
        dependencies = AppDependencies()
    }

    var body: some Scene {
        WindowGroup {
            RootView(dependencies: dependencies)
                .environmentObject(dependencies.sessionStore)
                .environmentObject(dependencies.cartStore)
                .environmentObject(router)
        }
    }
}
