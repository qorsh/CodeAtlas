import Foundation

/// 로그인 요청의 본문.
struct LoginRequest: Encodable {
    let employeeNo: String
    let pin: String
}

/// 로그인 응답. 토큰과 로그인한 사원이 함께 온다.
struct LoginResponse: Decodable {
    let token: String
    let expiresAt: Date
    let member: Member
}

/// 로그인과 내 정보.
struct AuthAPI {
    let client: APIClient

    func login(employeeNo: String, pin: String) async throws -> LoginResponse {
        // 아직 토큰이 없으므로 인증 머리말 없이 보낸다.
        try await client.post(
            "/api/auth/login",
            body: LoginRequest(employeeNo: employeeNo, pin: pin),
            authenticated: false
        )
    }

    func fetchMe() async throws -> Member {
        try await client.get("/api/me")
    }
}
