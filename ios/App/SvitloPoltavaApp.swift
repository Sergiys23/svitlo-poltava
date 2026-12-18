import SwiftUI
import WidgetKit

@main
struct SvitloPoltavaApp: App {
    var body: some Scene {
        WindowGroup { HomeView() }
    }
}

@MainActor
final class ScheduleModel: ObservableObject {
    @Published var document: ScheduleDocument?
    @Published var message = "Завантаження графіка…"
    @Published var isLoading = false
    @AppStorage("selectedQueue", store: UserDefaults(suiteName: ScheduleService.appGroup))
    var selectedQueue = "1.1"

    func refresh() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        do {
            let fresh = try await ScheduleService.load()
            document = fresh
            message = "Оновлено: " + fresh.fetchedAt
            if let data = try? JSONEncoder().encode(fresh) {
                UserDefaults(suiteName: ScheduleService.appGroup)?.set(data, forKey: "schedule")
            }
            WidgetCenter.shared.reloadAllTimelines()
        } catch {
            if document == nil,
               let data = UserDefaults(suiteName: ScheduleService.appGroup)?.data(forKey: "schedule"),
               let cached = try? JSONDecoder().decode(ScheduleDocument.self, from: data) {
                document = cached
                message = "Показано останній збережений графік. Перевірте актуальність."
            } else {
                message = "Немає свіжих підтверджених даних. " + error.localizedDescription
            }
        }
    }
}

struct HomeView: View {
    @StateObject private var model = ScheduleModel()
    private let queues = (1...6).flatMap { group in [ "\(group).1", "\(group).2" ] }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 18) {
                    VStack(spacing: 6) {
                        Text("⚡ СВІТЛО ПОЛТАВА").font(.system(size: 28, weight: .black, design: .rounded))
                        Text("POLTAVA / POWER CONTROL").font(.caption2.weight(.bold)).tracking(3).foregroundStyle(.orange)
                    }.padding(.top, 20)
                    Picker("Моя черга", selection: $model.selectedQueue) {
                        ForEach(queues, id: \.self) { Text($0).tag($0) }
                    }.pickerStyle(.menu).padding().background(.thinMaterial, in: RoundedRectangle(cornerRadius: 18))
                    statusCard
                    VStack(alignment: .leading, spacing: 10) {
                        Text("ГОДИНИ ВІДКЛЮЧЕНЬ").font(.headline)
                        if let item = model.document?.queues[model.selectedQueue], item.confirmed {
                            ForEach(item.outages, id: \.self) { interval in
                                HStack {
                                    Text("ВІДКЛЮЧЕННЯ")
                                    Spacer()
                                    Text("\(time(interval.start)) – \(time(interval.end))").monospacedDigit().bold()
                                }.padding(12).background(.thinMaterial, in: RoundedRectangle(cornerRadius: 12))
                            }
                        } else {
                            Text("Немає підтверджених інтервалів для цієї черги.").foregroundStyle(.secondary)
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading).padding().background(.thinMaterial, in: RoundedRectangle(cornerRadius: 20))
                    Text(model.message).font(.footnote).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading)
                    Button { Task { await model.refresh() } } label: {
                        Label("ОНОВИТИ ГРАФІК", systemImage: "arrow.clockwise").frame(maxWidth: .infinity).padding()
                    }.buttonStyle(.borderedProminent).tint(.orange)
                }.padding()
            }
            .background(Color(red: 0.055, green: 0.075, blue: 0.12).ignoresSafeArea())
            .foregroundStyle(.white)
            .task { await model.refresh() }
            .onChange(of: model.selectedQueue) { _, _ in WidgetCenter.shared.reloadAllTimelines() }
            .navigationBarHidden(true)
        }.preferredColorScheme(.dark)
    }

    @ViewBuilder private var statusCard: some View {
        VStack(spacing: 12) {
            if let document = model.document {
                switch ScheduleService.state(for: model.selectedQueue, in: document) {
                case .on(let next):
                    Text("🟢 Є СВІТЛО").font(.system(size: 26, weight: .heavy))
                    Text("ВІДКЛЮЧЕННЯ").font(.caption.weight(.bold)).foregroundStyle(.teal)
                    Text(next, style: .time).font(.system(size: 32, weight: .black, design: .rounded))
                    Text(next, style: .timer).font(.system(size: 25, weight: .bold, design: .rounded)).monospacedDigit().foregroundStyle(.orange)
                case .off(let next):
                    Text("🔴 НЕМАЄ СВІТЛА").font(.system(size: 25, weight: .heavy))
                    Text("ВКЛЮЧЕННЯ").font(.caption.weight(.bold)).foregroundStyle(.teal)
                    Text(next, style: .time).font(.system(size: 32, weight: .black, design: .rounded))
                    Text(next, style: .timer).font(.system(size: 25, weight: .bold, design: .rounded)).monospacedDigit().foregroundStyle(.orange)
                case .unavailable(let reason):
                    Text("СТАН НЕ ПІДТВЕРДЖЕНО").font(.headline)
                    Text(reason).font(.footnote).foregroundStyle(.secondary)
                }
            } else {
                ProgressView().tint(.orange)
                Text("Очікуємо графік")
            }
        }.frame(maxWidth: .infinity).padding(22).background(LinearGradient(colors: [.init(red: 0.12, green: 0.17, blue: 0.25), .init(red: 0.08, green: 0.11, blue: 0.18)], startPoint: .topLeading, endPoint: .bottomTrailing), in: RoundedRectangle(cornerRadius: 22))
    }

    private func time(_ minute: Int) -> String {
        String(format: "%02d:%02d", minute / 60 % 24, minute % 60)
    }
}
