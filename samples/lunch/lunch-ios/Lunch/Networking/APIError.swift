import Foundation

/// 서버가 오류 본문의 code 로 내려 주는 값. 앱이 부르는 API 에서 나올 수 있는 것만 둔다.
enum APIErrorCode: String, CaseIterable {
    case loginFailed = "LOGIN_FAILED"
    case storeNotFound = "STORE_NOT_FOUND"
    case menuNotFound = "MENU_NOT_FOUND"
    case invalidQuantity = "INVALID_QUANTITY"
    case soldOut = "SOLD_OUT"
    case cartItemNotFound = "CART_ITEM_NOT_FOUND"
    case emptyCart = "EMPTY_CART"
    case couponNotUsable = "COUPON_NOT_USABLE"
    case paymentFailed = "PAYMENT_FAILED"
    case orderNotFound = "ORDER_NOT_FOUND"
    case orderNotCancellable = "ORDER_NOT_CANCELLABLE"
    case orderNotReady = "ORDER_NOT_READY"
    case couponCodeNotFound = "COUPON_CODE_NOT_FOUND"
    case couponAlreadyRedeemed = "COUPON_ALREADY_REDEEMED"
    case notificationNotFound = "NOTIFICATION_NOT_FOUND"
}

/// API 호출이 실패한 이유.
enum APIError: Error {
    // 서버가 2xx 가 아닌 응답을 돌려줬다. 본문이 규약과 다르면 code 와 message 는 없다.
    case server(status: Int, code: String?, message: String?)
    // 서버에 닿지 못했다 (오프라인, 시간 초과 등).
    case network(URLError)
    // 응답 본문을 해석하지 못했다.
    case decoding(Error)
    case invalidRequest
    case invalidResponse

    var status: Int? {
        if case .server(let status, _, _) = self { return status }
        return nil
    }

    // 앱이 알고 있는 오류 코드면 그 값.
    var code: APIErrorCode? {
        if case .server(_, let code?, _) = self { return APIErrorCode(rawValue: code) }
        return nil
    }
}

/// 오류 응답의 본문. 늘 {"code", "message"} 꼴이다.
struct APIErrorBody: Decodable {
    let code: String
    let message: String
}

extension Error {
    // 서버가 주어진 code 로 거절한 오류인지.
    func isAPIError(_ code: APIErrorCode) -> Bool {
        (self as? APIError)?.code == code
    }
}
