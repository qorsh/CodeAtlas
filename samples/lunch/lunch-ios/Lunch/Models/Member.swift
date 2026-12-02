import Foundation

/// 로그인한 사원.
struct Member: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let employeeNo: String
    let department: String
    let points: Int
}
