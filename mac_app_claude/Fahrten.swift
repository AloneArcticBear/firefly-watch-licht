//#claude  Fahrten-Liste: wann, wie lange mit Licht, wie viel Akku (ab Firmware 14)
import SwiftUI

/// Merkmal 0005 nach Befehl 0x35 4 bis 9: "RID1", Seite, Anzahl, je Seite, 0, dann je 8 Bytes wie ride_t in firefly_v14/main.c
struct Ride: Identifiable, Equatable {
    static let pages = 6, perPage = 11
    let id: Int                       // 0 = neueste
    var day: Int?, minute = 0         // Tag seit 1.1.2024, nil = Zeit unbekannt
    var minutes: Int, load: Double, watch: Bool, dimmed: Bool
    static func parse(_ d: [UInt8]) -> (page: Int, rides: [Ride])? {
        guard d.count == 96, Array(d[0..<4]) == Array("RID1".utf8), Int(d[4]) < pages, Int(d[6]) == perPage else { return nil }
        func w(_ i: Int) -> Int { Int(d[i]) | Int(d[i + 1]) << 8 }
        let p = Int(d[4])
        return (p, (0..<perPage).compactMap { k in
            let i = 8 + 8 * k, at = w(i + 2), n = w(i + 4)
            guard n > 0 else { return nil }
            let known = w(i) > 0 && at & 0x2000 == 0 && at & 0x7FF < 1440
            return Ride(id: p * perPage + k, day: known ? w(i) : nil, minute: known ? at & 0x7FF : 0, minutes: n, load: Double(w(i + 6)) / 10, watch: at & 0x800 != 0, dimmed: at & 0x1000 != 0)
        })
    }
    var date: Date? { lampDate(day, minute) }
}
/// Beginn in Ortszeit: Tag seit 1.1.2024 und Minute des Tages, wie die Lampe sie speichert
func lampDate(_ day: Int?, _ minute: Int) -> Date? {
    guard let day else { return nil }
    let c = Calendar(identifier: .gregorian)
    return c.date(byAdding: .day, value: day, to: c.date(from: DateComponents(year: 2024, month: 1, day: 1))!).flatMap { c.date(bySettingHour: minute / 60, minute: minute % 60, second: 0, of: $0) }
}

extension Lamp {
    var hasRides: Bool { (status?.firmware ?? 0) >= 14 }
    func readRides() { if hasRides { if usage == nil { readUsage() }; for k in 0..<Ride.pages { ask(UInt8(4 + k)) } } }
    /// Akku einer Fahrt in Prozent, mit dem gelernten Verbrauch der Lampe
    func cost(_ r: [Ride]) -> Int? { usage.map { $0.percent(r.reduce(0) { $0 + $1.load }) } }
    func lastWeek(_ now: Date = Date()) -> [Ride] {
        let c = Calendar(identifier: .gregorian), from = c.date(byAdding: .day, value: -6, to: c.startOfDay(for: now))!
        return rides.filter { $0.date.map { $0 >= from && $0 <= now.addingTimeInterval(86400) } == true }
    }
}

struct RidesView: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String) -> some View { Text(t).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    private func text(_ d: Date, _ f: String) -> String { let x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = f; return x.string(from: d) }
    private func week(_ r: [Ride]) -> some View {
        let m = r.reduce(0) { $0 + $1.minutes }
        return VStack(alignment: .leading, spacing: 4) {
            Text(tr("In den letzten 7 Tagen")).font(.callout).foregroundStyle(.secondary)
            Text(r.count == 1 ? tr("1 Fahrt") : tr("{0} Fahrten", r.count)).font(.system(size: 28, weight: .semibold)).monospacedDigit()
            if !r.isEmpty { Text(lamp.cost(r).map { tr("{0} mit Licht, zusammen etwa {1} % Akku", duration(m), $0) } ?? tr("{0} mit Licht", duration(m))) }
        }.padding(12).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(tr("Fahrten")).font(.title2.bold())
            if lamp.rides.isEmpty {
                Text(tr("Noch keine Fahrt")).font(.title3)
                note(tr("Nach der nächsten Fahrt mit Licht steht sie hier."))
            } else {
                week(lamp.lastWeek())
                Grid(alignment: .leading, horizontalSpacing: 14, verticalSpacing: 8) {
                    GridRow { Text(tr("Tag")); Text(tr("Beginn")); Text(tr("Mit Licht")); Text(tr("Akku")); Text(tr("Eingeschaltet")); Text("") }.font(.callout).foregroundStyle(.secondary)
                    Divider()
                    ForEach(lamp.rides) { r in
                        GridRow {
                            if let d = r.date { Text(text(d, Lang.dayFormat)); Text(text(d, "HH:mm")) } else { Text(tr("Zeit unbekannt")).foregroundStyle(.secondary).gridCellColumns(2) }
                            Text(duration(r.minutes))
                            Text(lamp.cost([r]).map { tr("etwa {0} %", $0) } ?? "–")
                            Text(r.watch ? tr("Uhr") : tr("Taste oder iPhone")).foregroundStyle(.secondary).fixedSize()
                            Text(r.dimmed ? tr("gedimmt") : "").foregroundStyle(.orange).fixedSize()
                        }
                    }
                }.monospacedDigit()
                if lamp.rides.contains(where: { $0.dimmed }) { note(tr("„Gedimmt“ heißt: Der Akku wurde knapp und die Akku-Reserve hat das Licht dunkler gemacht.")) }
                if lamp.rides.contains(where: { $0.day == nil }) { note(tr("Nach einem Neustart kennt die Lampe die Uhrzeit erst wieder, wenn sie sich mit der App verbindet. Fahrten davor können ohne Zeit bleiben.")) }
            }
            Divider()
            note(tr("Die Lampe merkt sich die letzten 66 Fahrten. Pausen bis 5 Minuten zählen zur selben Fahrt. Unter 3 Minuten Licht zählt nicht als Fahrt."))
        }.onAppear { lamp.readRides() }
    }
}
