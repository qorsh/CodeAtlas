import Foundation

/// 주문 서버와 JSON 을 주고받는다. 토큰을 붙이고, 2xx 가 아닌 응답은 APIError 로 바꾼다.
final class APIClient {
    private let baseURL: URL
    private let tokenStore: TokenStore
    private let session: URLSession
    private let encoder = JSONEncoder()
    private let decoder: JSONDecoder

    // 토큰을 붙여 보낸 요청이 401 을 받으면 불린다. 로그인 화면으로 돌려보내는 데 쓴다.
    var onUnauthorized: (@MainActor () -> Void)?

    init(baseURL: URL, tokenStore: TokenStore, session: URLSession = .shared) {
        self.baseURL = baseURL
        self.tokenStore = tokenStore
        self.session = session
        decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            try ServerDateFormat.decode(from: decoder)
        }
    }

    // MARK: - 요청

    func get<Response: Decodable>(_ path: String) async throws -> Response {
        let data = try await send("GET", path)
        return try decode(data)
    }

    func post<Body: Encodable, Response: Decodable>(
        _ path: String,
        body: Body,
        authenticated: Bool = true
    ) async throws -> Response {
        let payload = try encoder.encode(body)
        let data = try await send("POST", path, body: payload, authenticated: authenticated)
        return try decode(data)
    }

    // 요청 본문 없이 보내고 응답 본문을 받는 POST.
    func post<Response: Decodable>(_ path: String) async throws -> Response {
        let data = try await send("POST", path)
        return try decode(data)
    }

    // 요청 본문도 응답 본문도 없는 POST (204).
    func post(_ path: String) async throws {
        _ = try await send("POST", path)
    }

    func delete<Response: Decodable>(_ path: String) async throws -> Response {
        let data = try await send("DELETE", path)
        return try decode(data)
    }

    // MARK: - 내부

    private func send(
        _ method: String,
        _ path: String,
        body: Data? = nil,
        authenticated: Bool = true
    ) async throws -> Data {
        guard let url = URL(string: baseURL.absoluteString + path) else {
            throw APIError.invalidRequest
        }
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.timeoutInterval = AppConfig.requestTimeout
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        if authenticated, let token = tokenStore.token {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let error as URLError where error.code == .cancelled {
            // 화면이 사라져 취소된 요청은 실패로 알리지 않는다.
            throw CancellationError()
        } catch let error as URLError {
            throw APIError.network(error)
        }

        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200..<300).contains(http.statusCode) else {
            // 로그인 요청의 401(LOGIN_FAILED)은 세션 만료가 아니다.
            if http.statusCode == 401, authenticated {
                await onUnauthorized?()
            }
            throw serverError(status: http.statusCode, data: data)
        }
        return data
    }

    private func decode<Response: Decodable>(_ data: Data) throws -> Response {
        do {
            return try decoder.decode(Response.self, from: data)
        } catch {
            throw APIError.decoding(error)
        }
    }

    private func serverError(status: Int, data: Data) -> APIError {
        // 게이트웨이 오류처럼 본문이 규약과 다를 수 있다. 그때는 상태 코드만 남긴다.
        let body = try? decoder.decode(APIErrorBody.self, from: data)
        return .server(status: status, code: body?.code, message: body?.message)
    }
}

/// 서버가 쓰는 날짜 · 시각 표기. "2026-12-02T11:42:10" 또는 "2026-12-31".
private enum ServerDateFormat {
    private static let dateTime = makeFormatter("yyyy-MM-dd'T'HH:mm:ss")
    private static let dateOnly = makeFormatter("yyyy-MM-dd")

    static func decode(from decoder: Decoder) throws -> Date {
        let container = try decoder.singleValueContainer()
        let text = try container.decode(String.self)
        if let date = dateTime.date(from: text) ?? dateOnly.date(from: text) {
            return date
        }
        throw DecodingError.dataCorruptedError(
            in: container,
            debugDescription: "날짜 형식이 규약과 다릅니다: \(text)"
        )
    }

    private static func makeFormatter(_ format: String) -> DateFormatter {
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = AppConfig.serverTimeZone
        formatter.dateFormat = format
        return formatter
    }
}
