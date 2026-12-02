import Foundation

/// 주문의 진행 상태. PAID → PREPARING → READY → PICKED_UP 순서로 가고, 취소는 PAID 에서만 된다.
enum OrderStatus: String, Codable, Hashable {
    case paid = "PAID"
    case preparing = "PREPARING"
    case ready = "READY"
    case pickedUp = "PICKED_UP"
    case cancelled = "CANCELLED"

    var label: String {
        switch self {
        case .paid: return "결제 완료"
        case .preparing: return "조리 중"
        case .ready: return "수령 대기"
        case .pickedUp: return "수령 완료"
        case .cancelled: return "취소됨"
        }
    }

    // 아직 끝나지 않은 주문인지.
    var isActive: Bool {
        switch self {
        case .paid, .preparing, .ready: return true
        case .pickedUp, .cancelled: return false
        }
    }
}

/// 결제 수단.
enum PayMethod: String, Codable, CaseIterable, Identifiable {
    case card = "CARD"
    case payroll = "PAYROLL"

    var id: String { rawValue }

    var label: String {
        switch self {
        case .card: return "사원증 카드"
        case .payroll: return "급여공제"
        }
    }
}

/// 주문에 들어 있는 메뉴 한 줄.
struct OrderItem: Codable, Identifiable, Hashable {
    let menuId: Int
    let menuName: String
    let unitPrice: Int
    let quantity: Int

    var id: Int { menuId }

    var linePrice: Int {
        unitPrice * quantity
    }
}

/// 주문 한 건의 전체 내용.
struct Order: Codable, Identifiable, Hashable {
    let id: Int
    let status: OrderStatus
    let storeName: String
    let items: [OrderItem]
    let totalPrice: Int
    let discount: Int
    let paidAmount: Int
    let payMethod: PayMethod
    let paymentId: String
    let pickupNumber: String
    // 수령하기로 한 시간. "12:10" 꼴.
    let pickupTime: String
    let orderedAt: Date
}

/// 주문 내역 목록에 쓰는 요약.
struct OrderSummary: Codable, Identifiable, Hashable {
    let id: Int
    let status: OrderStatus
    let storeName: String
    let paidAmount: Int
    let pickupNumber: String
    let orderedAt: Date
}
