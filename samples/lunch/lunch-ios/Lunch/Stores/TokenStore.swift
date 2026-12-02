import Foundation

/// 로그인 토큰을 기기에 보관한다. 샘플이라 UserDefaults 에 두지만, 배포하는 앱이라면 키체인에 둬야 한다.
final class TokenStore {
    private let defaults: UserDefaults
    private let tokenKey = "lunch.auth.token"
    private let expiresAtKey = "lunch.auth.expiresAt"

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    // 보관 중인 토큰. 만료 시각이 지났으면 없는 것으로 본다.
    var token: String? {
        guard let token = defaults.string(forKey: tokenKey) else { return nil }
        if let expiresAt, expiresAt <= Date() { return nil }
        return token
    }

    var expiresAt: Date? {
        defaults.object(forKey: expiresAtKey) as? Date
    }

    func save(token: String, expiresAt: Date) {
        defaults.set(token, forKey: tokenKey)
        defaults.set(expiresAt, forKey: expiresAtKey)
    }

    func clear() {
        defaults.removeObject(forKey: tokenKey)
        defaults.removeObject(forKey: expiresAtKey)
    }
}
