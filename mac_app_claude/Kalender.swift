//#claude  Zeitplan aus der Kalender-App: Die Lampe hoert nur rund um den Schulweg zu
import EventKit

struct PlanRule: Codable, Equatable {
    var on = false, calendar = "", title = ""
    var before = 60, after = 60       // Minuten; after 0 = bis 22 Uhr
    var freeDays = true               // an Tagen ohne Termine von 7 bis 22 Uhr zuhoeren
}
struct CalendarInfo: Identifiable, Equatable { let id: String, title: String, account: String }

/// Kalender-App oder Testkalender
protocol CalendarSource: AnyObject {
    var allowed: Bool? { get }        // nil = noch nicht gefragt
    func request(_ done: @escaping () -> Void)
    func calendars() -> [CalendarInfo]
    func events(_ id: String, _ from: Date, _ to: Date) -> [DateInterval]
}

struct Plan: Equatable {
    struct Day: Equatable { let date: Date, school: Bool, listen: [DateInterval] }
    static let length = 42            // Tage
    let days: [Day], end: Date

    init(_ events: [DateInterval], _ r: PlanRule, now: Date, cal: Calendar) {
        let first = cal.startOfDay(for: now)
        func at(_ d: Date, _ h: Int) -> Date { cal.date(bySettingHour: h, minute: 0, second: 0, of: d)! }
        days = (0..<Plan.length).map { i in
            let d = cal.date(byAdding: .day, value: i, to: first)!, next = cal.date(byAdding: .day, value: 1, to: d)!
            let e = events.filter { $0.start >= d && $0.start < next }
            guard let a = e.map(\.start).min(), let b = e.map(\.end).max() else {
                return Day(date: d, school: false, listen: r.freeDays ? [DateInterval(start: at(d, 7), end: at(d, 22))] : [])
            }
            // etwas Luft: auch wer zu spaet kommt oder frueher frei hat, wird noch erkannt
            let go = DateInterval(start: a - Double(r.before) * 60, end: a + 900)
            let home = DateInterval(start: b - 900, end: r.after > 0 ? b + Double(r.after) * 60 : max(at(d, 22), b + 1800))
            return Day(date: d, school: true, listen: go.end >= home.start ? [DateInterval(start: min(go.start, home.start), end: max(go.end, home.end))] : [go, home])
        }
        end = cal.date(byAdding: .day, value: Plan.length, to: first)!
    }
    /// Minuten ab jetzt, sortiert und ohne Ueberschneidung
    func minutes(_ now: Date) -> [(Int, Int)] {
        let len = Int(end.timeIntervalSince(now) / 60)
        var out: [(Int, Int)] = []
        for w in days.flatMap(\.listen).sorted(by: { $0.start < $1.start }) {
            let a = max(0, Int((w.start.timeIntervalSince(now) / 60).rounded())), b = min(len, Int((w.end.timeIntervalSince(now) / 60).rounded()))
            if a >= b { continue }
            if let l = out.last, a <= l.1 { out[out.count - 1].1 = max(l.1, b) } else { out.append((a, b)) }
        }
        return out
    }
    /// Befehle fuer die Lampe: Zeiten zu je 4 Paaren, dann Anfang, Laenge und Pruefsumme
    func packets(_ now: Date, _ cal: Calendar) -> [[UInt8]] {
        let b = minutes(now).prefix(128).flatMap { [UInt8($0.0 & 255), UInt8($0.0 >> 8), UInt8($0.1 & 255), UInt8($0.1 >> 8)] }
        let t = localSeconds(now, cal), len = Int(end.timeIntervalSince(now) / 60), c = crc16(b)
        return stride(from: 0, to: b.count, by: 16).map { [0x32, UInt8($0 / 4)] + b[$0..<min($0 + 16, b.count)] }
            + [[0x33, UInt8(b.count / 4)] + (0..<4).map { UInt8(t >> (8 * $0) & 255) } + [UInt8(len & 255), UInt8(len >> 8), UInt8(c & 255), UInt8(c >> 8)]]
    }
    static let clear: [UInt8] = [0x33, 0, 0, 0, 0, 0, 0, 0, 255, 255]
}

/// Ortszeit in Sekunden seit Montag, 1.1.2024, 0 Uhr (so zaehlt die Lampe)
func localSeconds(_ d: Date, _ cal: Calendar) -> Int {
    let ref = cal.date(from: DateComponents(year: 2024, month: 1, day: 1))!
    let c = cal.dateComponents([.hour, .minute, .second], from: d)
    return cal.dateComponents([.day], from: ref, to: cal.startOfDay(for: d)).day! * 86400 + c.hour! * 3600 + c.minute! * 60 + c.second!
}
func crc16(_ b: [UInt8]) -> UInt16 {
    var c: UInt16 = 0xFFFF
    for x in b { c ^= UInt16(x) << 8; for _ in 0..<8 { c = c & 0x8000 != 0 ? (c << 1) ^ 0x1021 : c << 1 } }
    return c
}

/// Liest nur, aendert nichts am Kalender. Fragt erst um Erlaubnis, wenn der Kalender wirklich gebraucht wird.
final class AppleCalendar: CalendarSource {
    private lazy var store = EKEventStore()
    var allowed: Bool? {
        switch EKEventStore.authorizationStatus(for: .event) {
        case .fullAccess: return true
        case .notDetermined: return nil
        default: return false
        }
    }
    func request(_ done: @escaping () -> Void) {
        store.requestFullAccessToEvents { [weak self] _, _ in DispatchQueue.main.async { self?.store.reset(); done() } }
    }
    func calendars() -> [CalendarInfo] {
        store.calendars(for: .event).map { CalendarInfo(id: $0.calendarIdentifier, title: $0.title, account: $0.source?.title ?? "") }
            .sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending }
    }
    func events(_ id: String, _ from: Date, _ to: Date) -> [DateInterval] {
        guard let c = store.calendar(withIdentifier: id) else { return [] }
        return store.events(matching: store.predicateForEvents(withStart: from, end: to, calendars: [c])).compactMap { e in
            guard !e.isAllDay, e.status != .canceled, let a = e.startDate, let b = e.endDate, b >= a, b.timeIntervalSince(a) < 20 * 3600 else { return nil }
            return DateInterval(start: a, end: b)
        }
    }
}
