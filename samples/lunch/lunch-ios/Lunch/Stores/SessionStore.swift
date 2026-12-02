import SwiftUI

/// 로그인 상태와 지금 로그인한 사원을 들고 있다.
@MainActor
final class SessionStore: ObservableObject {
    enum Phase: Equatable {
        // 앱이 막 떠서 보관해 둔 토큰을 확인하는 중.
        case launching
        case loggedOut
        case loggedIn
        // 토큰은 있는데 서버에 닿지 못했다.
        case unreachable
    }

    @Published private(set) var phase: Phase = .launching
    @Published private(set) var member: Member?
    // 로그인 화면에 보여 줄 안내 (세션 만료 등).
    @Published var notice: String?

    private let authAPI: AuthAPI
    private let tokenStore: TokenStore

    init(authAPI: AuthAPI, tokenStore: TokenStore) {
        self.authAPI = authAPI
        self.tokenStore = tokenStore
    }

    var isLoggedIn: Bool {
        phase == .loggedIn
    }

    // 앱이 뜰 때 한 번 부른다. 보관해 둔 토큰이 아직 유효한지 내 정보를 읽어 확인한다.
    func restore() async {
        guard tokenStore.token != nil else {
            phase = .loggedOut
            return
        }
        phase = .launching
        do {
            member = try await authAPI.fetchMe()
            phase = .loggedIn
        } catch {
            // 401 이었다면 expire() 가 이미 로그아웃 상태로 바꿔 놓았다.
            if phase == .launching {
                phase = .unreachable
            }
        }
    }

    func login(employeeNo: String, pin: String) async throws {
        let response = try await authAPI.login(employeeNo: employeeNo, pin: pin)
        tokenStore.save(token: response.token, expiresAt: response.expiresAt)
        member = response.member
        notice = nil
        phase = .loggedIn
    }

    // 포인트처럼 바뀔 수 있는 내 정보를 다시 읽는다. 실패해도 화면은 그대로 둔다.
    func refreshMember() async {
        guard isLoggedIn else { return }
        if let fresh = try? await authAPI.fetchMe() {
            member = fresh
        }
    }

    func logout() {
        tokenStore.clear()
        member = nil
        phase = .loggedOut
    }

    // 서버가 401 을 돌려줬을 때. 토큰을 버리고 로그인 화면으로 보낸다.
    func expire() {
        guard phase != .loggedOut else { return }
        logout()
        notice = "로그인이 만료되었습니다. 다시 로그인해 주세요."
    }
}
