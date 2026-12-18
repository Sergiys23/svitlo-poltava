import Foundation

struct Interval: Codable, Hashable {
    let start: Int
    let end: Int
}

struct QueueSchedule: Codable {
    let confirmed: Bool
    let outages: [Interval]
}

struct ScheduleDocument: Codable {
    let schemaVersion: Int
    let region: String
    let date: String
    let source: String
    let sourceType: String?
    let officialNoticeSeen: Bool?
    let fetchedAt: String
    let confirmed: Bool
    let queues: [String: QueueSchedule]
}

enum ScheduleState {
    case unavailable(String)
    case on(next: Date)
    case off(next: Date)
}

enum ScheduleService {
    static let url = URL(string: "https://raw.githubusercontent.com/Sergiys23/svitlo-poltava/main/app/src/main/assets/schedule.json")!
    static let appGroup = "group.ua.svitlopoltava.shared"

    static func load() async throws -> ScheduleDocument {
        var request = URLRequest(url: url)
        request.timeoutInterval = 15
        request.cachePolicy = .reloadIgnoringLocalCacheData
        let (data, response) = try await URLSession.shared.data(for: request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else {
            throw URLError(.badServerResponse)
        }
        let document = try JSONDecoder().decode(ScheduleDocument.self, from: data)
        guard document.schemaVersion >= 2,
              let fetched = parseTimestamp(document.fetchedAt),
              Date().timeIntervalSince(fetched) >= -300,
              Date().timeIntervalSince(fetched) <= 3 * 60 * 60 else {
            throw URLError(.cannotParseResponse)
        }
        return document
    }

    static func parseTimestamp(_ value: String) -> Date? {
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = fractional.date(from: value) { return date }
        let standard = ISO8601DateFormatter()
        standard.formatOptions = [.withInternetDateTime]
        return standard.date(from: value)
    }

    static func state(for queue: String, in document: ScheduleDocument, now: Date = .now) -> ScheduleState {
        guard let fetched = parseTimestamp(document.fetchedAt),
              now.timeIntervalSince(fetched) >= -300,
              now.timeIntervalSince(fetched) <= 3 * 60 * 60 else {
            return .unavailable("Графік застарів або час його оновлення некоректний")
        }
        guard document.date == Self.day.string(from: now),
              let item = document.queues[queue], item.confirmed else {
            return .unavailable("Немає підтвердженого графіка для цієї черги")
        }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Europe/Kyiv")!
        let midnight = calendar.startOfDay(for: now)
        let minute = calendar.component(.hour, from: now) * 60 + calendar.component(.minute, from: now)
        let intervals = item.outages.sorted { $0.start < $1.start }
        let isOff = intervals.contains { minute >= $0.start && minute < $0.end }
        let boundaries = intervals.flatMap { [$0.start, $0.end] }.filter { $0 > minute }
        guard let nextMinute = boundaries.min() else {
            return isOff ? .unavailable("Наступне включення не опубліковане") : .unavailable("Подальших змін за опублікованим графіком немає")
        }
        let next = midnight.addingTimeInterval(TimeInterval(nextMinute * 60))
        return isOff ? .off(next: next) : .on(next: next)
    }

    static let day: DateFormatter = {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.timeZone = TimeZone(identifier: "Europe/Kyiv")
        f.dateFormat = "yyyy-MM-dd"
        return f
    }()
}
