import SwiftUI

/// 로그인 화면의 입력값과 로그인 요청.
@MainActor
final class LoginViewModel: ObservableObject {
    @Published var employeeNo = ""
    @Published var pin = ""
    @Published private(set) var isSubmitting = false
    @Published var errorMessage: String?

    private let sessionStore: SessionStore

    init(sessionStore: SessionStore) {
        self.sessionStore = sessionStore
    }

    var canSubmit: Bool {
        !normalizedEmployeeNo.isEmpty && pin.count >= 4 && !isSubmitting
    }

    // 사번은 앞뒤 공백을 떼고 대문자로 보낸다 (e1001 → E1001).
    private var normalizedEmployeeNo: String {
        employeeNo.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
    }

    func submit() async {
        guard canSubmit else { return }
        isSubmitting = true
        defer { isSubmitting = false }
        errorMessage = nil
        do {
            // 성공하면 SessionStore 의 상태가 바뀌어 탭 화면으로 넘어간다.
            try await sessionStore.login(employeeNo: normalizedEmployeeNo, pin: pin)
        } catch {
            pin = ""
            errorMessage = ErrorMessages.message(for: error) ?? "로그인하지 못했습니다. 다시 시도해 주세요."
        }
    }
}
