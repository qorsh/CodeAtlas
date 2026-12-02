import Foundation

/// 화면에 보여 줄 금액 · 시각 문자열을 만든다.
enum Formatters {
    // MARK: - 금액

    private static let decimal: NumberFormatter = {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.locale = Locale(identifier: "ko_KR")
        return formatter
    }()

    // 6500 → "6,500원"
    static func won(_ amount: Int) -> String {
        "\(grouped(amount))원"
    }

    // 할인 금액. 1000 → "-1,000원", 0 → "0원"
    static func discount(_ amount: Int) -> String {
        amount > 0 ? "-\(won(amount))" : won(0)
    }

    // 1200 → "1,200P"
    static func points(_ points: Int) -> String {
        "\(grouped(points))P"
    }

    private static func grouped(_ value: Int) -> String {
        decimal.string(from: NSNumber(value: value)) ?? "\(value)"
    }

    // MARK: - 시각

    private static let dateTimeFormatter = makeDateFormatter("M월 d일 HH:mm")
    private static let dayFormatter = makeDateFormatter("yyyy.MM.dd")

    // "12월 2일 11:42"
    static func dateTime(_ date: Date) -> String {
        dateTimeFormatter.string(from: date)
    }

    // "2026.12.31"
    static func day(_ date: Date) -> String {
        dayFormatter.string(from: date)
    }

    // "방금 전", "5분 전" 처럼 지금과의 차이로 보여 준다. 하루가 넘으면 날짜로 보여 준다.
    static func relative(_ date: Date, now: Date = Date()) -> String {
        let seconds = now.timeIntervalSince(date)
        if seconds < 60 {
            return "방금 전"
        }
        if seconds < 60 * 60 {
            return "\(Int(seconds / 60))분 전"
        }
        if seconds < 24 * 60 * 60 {
            return "\(Int(seconds / 3600))시간 전"
        }
        return dateTime(date)
    }

    // 자정부터 센 분을 서버가 쓰는 "12:10" 꼴로 바꾼다.
    static func clock(minutes: Int) -> String {
        String(format: "%02d:%02d", minutes / 60, minutes % 60)
    }

    private static func makeDateFormatter(_ format: String) -> DateFormatter {
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.locale = Locale(identifier: "ko_KR")
        // 서버가 준 시각을 그대로 보여 주려고 서버 시간대로 맞춘다.
        formatter.timeZone = AppConfig.serverTimeZone
        formatter.dateFormat = format
        return formatter
    }
}
