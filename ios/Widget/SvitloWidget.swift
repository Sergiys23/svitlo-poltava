import WidgetKit
import SwiftUI

struct PowerEntry: TimelineEntry {
    let date: Date
    let queue: String
    let state: ScheduleState
}

struct PowerProvider: TimelineProvider {
    func placeholder(in context: Context) -> PowerEntry {
        PowerEntry(date: .now, queue: "1.1", state: .unavailable("Очікуємо графік"))
    }
    func getSnapshot(in context: Context, completion: @escaping (PowerEntry) -> Void) {
        completion(loadCached())
    }
    func getTimeline(in context: Context, completion: @escaping (Timeline<PowerEntry>) -> Void) {
        Task {
            let defaults = UserDefaults(suiteName: ScheduleService.appGroup)
            let queue = defaults?.string(forKey: "selectedQueue") ?? "1.1"
            var doc: ScheduleDocument?
            if let data = try? await URLSession.shared.data(from: ScheduleService.url).0 {
                doc = try? JSONDecoder().decode(ScheduleDocument.self, from: data)
                if let doc, let encoded = try? JSONEncoder().encode(doc) {
                    defaults?.set(encoded, forKey: "schedule")
                }
            }
            if doc == nil, let data = defaults?.data(forKey: "schedule") {
                doc = try? JSONDecoder().decode(ScheduleDocument.self, from: data)
            }
            let state = doc.map { ScheduleService.state(for: queue, in: $0) } ?? .unavailable("Немає підтвердженого графіка")
            let entry = PowerEntry(date: .now, queue: queue, state: state)
            completion(Timeline(entries: [entry], policy: .after(Calendar.current.date(byAdding: .minute, value: 15, to: .now)!)))
        }
    }
    private func loadCached() -> PowerEntry {
        let defaults = UserDefaults(suiteName: ScheduleService.appGroup)
        let queue = defaults?.string(forKey: "selectedQueue") ?? "1.1"
        if let data = defaults?.data(forKey: "schedule"),
           let doc = try? JSONDecoder().decode(ScheduleDocument.self, from: data) {
            return PowerEntry(date: .now, queue: queue, state: ScheduleService.state(for: queue, in: doc))
        }
        return PowerEntry(date: .now, queue: queue, state: .unavailable("Немає підтверджених даних"))
    }
}

struct SvitloWidgetView: View {
    let entry: PowerEntry
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text("ЧЕРГА \(entry.queue)").font(.system(size: 16, weight: .black, design: .rounded)).foregroundStyle(.orange)
            switch entry.state {
            case .on(let next):
                Text("🟢 Є СВІТЛО").font(.system(size: 18, weight: .heavy))
                event("ВІДКЛЮЧЕННЯ", at: next)
            case .off(let next):
                Text("🔴 НЕМАЄ СВІТЛА").font(.system(size: 18, weight: .heavy))
                event("ВКЛЮЧЕННЯ", at: next)
            case .unavailable(let reason):
                Text("СТАН НЕ ПІДТВЕРДЖЕНО").font(.system(size: 14, weight: .bold))
                Text(reason).font(.caption2).lineLimit(2).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
            Text("СВІТЛО ПОЛТАВА").font(.system(size: 9, weight: .bold)).tracking(1).foregroundStyle(.secondary)
        }.padding().containerBackground(.background, for: .widget)
    }
    @ViewBuilder private func event(_ title: String, at date: Date) -> some View {
        Text(title).font(.caption2.weight(.bold)).foregroundStyle(.teal)
        Text(date, style: .time).font(.system(size: 25, weight: .black, design: .rounded)).monospacedDigit()
        Text(date, style: .timer).font(.system(size: 20, weight: .bold, design: .rounded)).monospacedDigit().foregroundStyle(.orange)
    }
}

@main
struct SvitloWidget: Widget {
    let kind = "SvitloPoltavaWidget"
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: PowerProvider()) { entry in
            SvitloWidgetView(entry: entry)
        }
        .configurationDisplayName("Світло Полтава")
        .description("Черга, стан світла, наступна подія та таймер.")
        .supportedFamilies([.systemMedium])
    }
}
