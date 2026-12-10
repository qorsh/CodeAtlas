import Foundation

/// 빌드 구성에 따라 달라지는 값과 앱 전체에서 쓰는 상수.
enum AppConfig {
    // 개발용 주문 서버 (개발자 PC 에서 띄운다).
    static let developmentBaseURL = "http://localhost:8080"
    // 운영 주문 서버.
    static let productionBaseURL = "https://lunch-api.example.com"

    static var baseURL: URL {
        #if DEBUG
        return URL(string: developmentBaseURL)!
        #else
        return URL(string: productionBaseURL)!
        #endif
    }

    static let requestTimeout: TimeInterval = 15

    // 서버는 시간대 없이 시각을 내려 준다. 이 시간대의 시각으로 읽는다.
    static let serverTimeZone = TimeZone(identifier: "Asia/Seoul") ?? .current

    // 수령 시간으로 고를 수 있는 범위. 자정부터 센 분.
    static let pickupOpensAtMinutes = 11 * 60 + 30
    #if DEBUG
    // 디버그 빌드는 밤까지 받는다. 점심 시간이 지난 뒤에도 주문해 볼 수 있게.
    static let pickupClosesAtMinutes = 23 * 60 + 50
    #else
    static let pickupClosesAtMinutes = 13 * 60 + 30
    #endif
    static let pickupSlotMinutes = 10
    // 주문하고 나서 수령까지 최소로 두는 준비 시간(분).
    static let minimumPrepMinutes = 10

    // 한 번에 담을 수 있는 메뉴별 최대 수량.
    static let maxQuantityPerMenu = 9

    static var appVersion: String {
        Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.4.0"
    }
}
