import Foundation

/// 오류를 사용자에게 보여 줄 문장으로 바꾼다.
enum ErrorMessages {
    // 서버의 오류 code 마다 정해 둔 문구.
    static func message(for code: APIErrorCode) -> String {
        switch code {
        case .loginFailed:
            return "사번 또는 PIN 이 올바르지 않습니다."
        case .storeNotFound:
            return "매장을 찾을 수 없습니다."
        case .menuNotFound:
            return "메뉴를 찾을 수 없습니다. 판매가 끝났을 수 있습니다."
        case .invalidQuantity:
            return "수량을 다시 확인해 주세요."
        case .soldOut:
            return "품절된 메뉴가 있습니다. 다른 메뉴를 골라 주세요."
        case .cartItemNotFound:
            return "이미 장바구니에서 빠진 메뉴입니다."
        case .emptyCart:
            return "장바구니가 비어 있습니다. 메뉴를 먼저 담아 주세요."
        case .couponNotUsable:
            return "이 주문에는 쓸 수 없는 쿠폰입니다."
        case .paymentFailed:
            return "결제 처리에 실패했습니다. 잠시 후 다시 시도해 주세요."
        case .orderNotFound:
            return "주문을 찾을 수 없습니다."
        case .orderNotCancellable:
            return "지금은 취소할 수 없는 주문입니다. 조리가 시작되기 전에만 취소할 수 있습니다."
        case .orderNotReady:
            return "아직 수령할 수 없습니다. 준비가 끝나면 알림으로 알려 드립니다."
        case .couponCodeNotFound:
            return "쿠폰 코드를 다시 확인해 주세요."
        case .couponAlreadyRedeemed:
            return "이미 등록한 쿠폰입니다."
        case .notificationNotFound:
            return "알림을 찾을 수 없습니다."
        }
    }

    // 화면에 띄울 문구. 따로 알릴 필요가 없는 오류(취소된 요청, 로그인 만료)는 nil.
    static func message(for error: Error) -> String? {
        if error is CancellationError {
            return nil
        }
        guard let apiError = error as? APIError else {
            return unknown
        }
        switch apiError {
        case .server(let status, _, _):
            if let code = apiError.code {
                return message(for: code)
            }
            // 로그인 만료는 로그인 화면에서 따로 안내한다.
            if status == 401 {
                return nil
            }
            return status >= 500 ? serverTrouble : unknown
        case .network:
            return "네트워크 연결을 확인해 주세요."
        case .decoding, .invalidRequest, .invalidResponse:
            return "서버 응답을 읽지 못했습니다. 앱을 최신 버전으로 업데이트해 주세요."
        }
    }

    private static let serverTrouble = "서버에 문제가 생겼습니다. 잠시 후 다시 시도해 주세요."
    private static let unknown = "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요."
}
