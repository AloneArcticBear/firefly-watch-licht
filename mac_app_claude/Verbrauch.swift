//#claude  Verbrauch: wie viel Akku jeder Modus braucht und wann er an war (ab Firmware 1.15)
import SwiftUI

/// Merkmal 0005 nach Befehl 0x35 10: "MOD1", Anzahl, Groesse, 0, 0, dann je 7 Zahlen (id, Tag, Zeit, Minuten, gemessene Minuten, gemessener Verbrauch, 0)
struct ModeStat: Equatable {
    static let count = 6, size = 14
    let id: Int                       // crc16 der 15 Bytes eines Modus, bleibt beim Umsortieren gleich
    var minutes: Int                  // insgesamt an
    var testMinutes: Int, testUse: Int            // davon ausgemessen: Minuten und Akku in 0,1 %
    static func parse(_ d: [UInt8]) -> [ModeStat]? {
        guard d.count == 96, Array(d[0..<4]) == Array("MOD1".utf8), Int(d[4]) == count, Int(d[5]) == size else { return nil }
        return (0..<count).compactMap { k in
            func w(_ i: Int) -> Int { let j = 8 + size * k + 2 * i; return Int(d[j]) | Int(d[j + 1]) << 8 }
            return w(3) > 0 ? ModeStat(id: w(0), minutes: w(3), testMinutes: w(4), testUse: w(5)) : nil
        }
    }
    /// Gemessene Prozent pro Stunde, erst ab 1 h und 5 % Akku
    var perHour: Double? { testMinutes >= 60 && testUse >= 50 ? Double(testUse) * 6 / Double(testMinutes) : nil }
}

/// Merkmal 0005 nach Befehl 0x35 11 bis 16: "SEG1", Seite, Anzahl, je Seite, 0, dann je 8 Bytes: ein Modus, der am Stueck an war
struct ModeRun: Identifiable, Equatable {
    static let pages = 6, perPage = 11
    let id: Int                       // 0 = neueste
    var day: Int?, minute = 0         // Tag seit 1.1.2024, nil = Zeit unbekannt
    var minutes: Int, key: Int, slot: Int, dimmed: Bool                // key = untere 8 Bit der Modus-id
    static func parse(_ d: [UInt8]) -> (page: Int, runs: [ModeRun])? {
        guard d.count == 96, Array(d[0..<4]) == Array("SEG1".utf8), Int(d[4]) < pages, Int(d[5]) == pages * perPage, Int(d[6]) == perPage else { return nil }
        func w(_ i: Int) -> Int { Int(d[i]) | Int(d[i + 1]) << 8 }
        let p = Int(d[4])
        return (p, (0..<perPage).compactMap { k in
            let i = 8 + 8 * k, at = w(i + 2), n = w(i + 4), known = w(i) > 0 && at & 0x2000 == 0 && at & 0x7FF < 1440
            return n > 0 ? ModeRun(id: p * perPage + k, day: known ? w(i) : nil, minute: known ? at & 0x7FF : 0, minutes: n, key: Int(d[i + 6]), slot: Int(d[i + 7]), dimmed: at & 0x1000 != 0) : nil
        })
    }
    var date: Date? { lampDate(day, minute) }
}

/// Voraussichtlicher Verbrauch eines Modus
struct Need: Equatable {
    static let empty = 5.0            // bei etwa 5 % schaltet die Lampe das Licht ab
    let perHour: Double, measured: Bool
    var text: String {
        let p = max(0.1, perHour)
        return tr("etwa {0} % pro Stunde", p < 2.95 ? p.formatted(.number.precision(.fractionLength(1)).locale(Lang.locale)) : "\(Int(p.rounded()))")
    }
    func time(from percent: Double) -> String { Need.about(max(0, percent - Need.empty) / perHour) }
    static func about(_ h: Double) -> String {
        if h > 100 { return tr("über {0}", "100 h") }
        if h >= 3 { return tr("etwa {0}", "\(Int(h.rounded())) h") }
        let m = Int((h * 6).rounded()) * 10
        return m < 10 ? tr("unter {0}", "10 min") : tr("etwa {0}", duration(m))
    }
}

extension Mode {
    var id: Int { Int(crc16(bytes)) }
    /// Mittlere Helligkeit aller LEDs zusammen ueber einen ganzen Durchlauf, Schritt fuer Schritt wie level_now in der Firmware
    var load: Double {
        (0..<5).filter { level[$0] > 0 }.reduce(0) { sum, k in
            let n = max(Mode.fast[fx[k]], speed[k]) * 2
            return sum + Double((0..<n).reduce(0) { $0 + now(k, $1) }) / Double(n)
        }
    }
}

struct ModeRow: Identifiable {
    enum Mark { case least, most }
    let id: Int, mode: Mode, need: Need?, stat: ModeStat?
    var bar = 0.0, mark: Mark?        // Laenge vom Balken, der hoechste Verbrauch ist 1
}

extension Lamp {
    var hasModeUse: Bool { (status?.firmware ?? 0) >= 15 }
    func readModeUse() { if hasModeUse { readUsage(); for k in 0..<ModeRun.pages { ask(UInt8(11 + k)) }; ask(10) } }
    func stat(_ m: Mode) -> ModeStat? { let i = m.id; return modeStats.first { $0.id == i } }
    /// Gemessen, wenn die Lampe genug Daten hat, sonst geschaetzt. nil = noch nicht gelesen oder ein Modus ohne Licht
    func need(_ m: Mode) -> Need? {
        guard m.level.contains(where: { $0 > 0 }) else { return nil }
        if let p = stat(m)?.perHour { return Need(perHour: p, measured: true) }
        return usage.map { Need(perHour: m.load * $0.rate, measured: false) }
    }
    /// Eine Zeile je Modus der Taste, auch mit noch nicht gespeicherten Aenderungen
    var modeRows: [ModeRow] {
        var r = (0..<edited.count).map { ModeRow(id: $0, mode: edited.modes[$0], need: need(edited.modes[$0]), stat: stat(edited.modes[$0])) }
        let n = r.compactMap(\.need)
        guard let low = n.min(by: { $0.perHour < $1.perHour }), let high = n.max(by: { $0.perHour < $1.perHour }) else { return r }
        for i in r.indices {
            guard let x = r[i].need else { continue }
            r[i].bar = x.perHour / high.perHour
            if low.text != high.text { r[i].mark = x.text == low.text ? .least : x.text == high.text ? .most : nil }     // gleiche Zahl, gleiche Marke
        }
        return r
    }
    /// Welcher Modus war das? Der Platz entscheidet, falls zwei Modi zufaellig dieselben 8 Bit haben. nil = frueherer Modus
    func mode(of r: ModeRun) -> (index: Int, mode: Mode)? {
        func find(_ c: Config?) -> Int? {
            guard let c else { return nil }
            let hit = (0..<c.count).filter { c.modes[$0].id & 255 == r.key }
            return hit.contains(r.slot) ? r.slot : hit.first
        }
        if let i = find(edited) { return (i, edited.modes[i]) }
        guard let i = find(saved), let s = saved, i < edited.count, !s.modes[0..<s.count].contains(edited.modes[i]) else { return nil }
        return (i, s.modes[i])                                             // wird gerade bearbeitet, auf der Lampe ist es noch der alte
    }
    func cost(_ r: ModeRun) -> Int? {
        let p = mode(of: r).map { need($0.mode)?.perHour } ?? modeStats.first { $0.id & 255 == r.key }?.perHour
        return p.map { max(1, Int(($0 * Double(r.minutes) / 60 - 0.001).rounded(.up))) }
    }
    /// Noch keine Erfahrung: alles nur aus Helligkeit und Muster
    var roughNeed: Bool { (usage?.learned ?? 100) < 50 && modeRows.contains { $0.need?.measured == false } }
}

struct UsageView: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String) -> some View { Text(t).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    private func text(_ d: Date, _ f: String) -> String { let x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = f; return x.string(from: d) }
    private func mark(_ m: ModeRow.Mark) -> some View {
        HStack(spacing: 4) {
            Image(systemName: m == .least ? "leaf.fill" : "flame.fill").foregroundStyle(m == .least ? .green : .orange)
            Text(m == .least ? tr("am sparsamsten") : tr("braucht am meisten"))
        }.font(.callout).fixedSize()
    }
    private func bar(_ v: Double) -> some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(.quaternary)
                Capsule().fill(Color.blue).frame(width: max(8, g.size.width * v))
            }
        }.frame(height: 8).accessibilityHidden(true)
    }
    private func row(_ r: ModeRow) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Text("\(r.id + 1)").monospacedDigit().foregroundStyle(.secondary).frame(width: 12).padding(.top, 8)
            MiniLamp(mode: r.mode)
            VStack(alignment: .leading, spacing: 2) {
                Text(tr("Modus {0}", r.id + 1))
                Text(tr(r.mode.summary).prefix(1).uppercased() + tr(r.mode.summary).dropFirst()).font(.caption).foregroundStyle(.secondary)
                Text(r.stat.map { tr("insgesamt {0} an", duration($0.minutes)) } ?? tr("noch nicht benutzt")).font(.caption).foregroundStyle(.secondary)
            }.fixedSize(horizontal: false, vertical: true).frame(width: 138, alignment: .leading)
            VStack(alignment: .leading, spacing: 6) {
                if let n = r.need {
                    let zahl = Text(n.text).fontWeight(.semibold).fixedSize()
                    let voll = Text(tr("voller Akku: {0}", n.time(from: 100))).fixedSize()
                    let jetzt = lamp.status?.battery.map { Text(tr("jetzt noch: {0}", n.time(from: Double($0)))).fixedSize() }
                    let art = Text(n.measured ? tr("gemessen") : tr("geschätzt")).foregroundStyle(.secondary).fixedSize()
                    ViewThatFits(in: .horizontal) {                        // im schmalen Fenster untereinander
                        HStack(alignment: .firstTextBaseline, spacing: 0) { zahl; Spacer(minLength: 10); r.mark.map(mark) }
                        VStack(alignment: .leading, spacing: 4) { zahl; r.mark.map(mark) }
                    }
                    bar(r.bar)
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 14) { voll; jetzt; Spacer(minLength: 0); art }
                        VStack(alignment: .leading, spacing: 2) { HStack(spacing: 14) { voll; Spacer(minLength: 0); art }; jetzt }
                    }.font(.caption)
                } else { Text("–").foregroundStyle(.secondary) }
            }
        }.monospacedDigit().accessibilityElement(children: .combine)
    }
    @ViewBuilder private var runs: some View {
        Text(tr("Zuletzt benutzt")).font(.headline)
        if lamp.modeRuns.isEmpty {
            Text(tr("Noch keine Einträge"))
            note(tr("Nach der nächsten Fahrt mit Licht steht hier, welcher Modus wie lange an war."))
        } else {
            Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 8) {
                GridRow { Text(tr("Tag")); Text(tr("Beginn")); Text(tr("Dauer")); Text(tr("Modus")); Text(tr("Akku")); Text("") }.font(.callout).foregroundStyle(.secondary)
                Divider()
                ForEach(lamp.modeRuns) { r in
                    GridRow {
                        if let d = r.date { Text(text(d, Lang.dayFormat)); Text(text(d, "HH:mm")) } else { Text(tr("Zeit unbekannt")).foregroundStyle(.secondary).gridCellColumns(2) }
                        Text(duration(r.minutes))
                        if let m = lamp.mode(of: r) { Text(tr("Modus {0}", m.index + 1)) } else { Text(tr("früherer Modus")).foregroundStyle(.secondary).fixedSize() }
                        Text(lamp.cost(r).map { tr(r.dimmed ? "bis zu {0} %" : "etwa {0} %", $0) } ?? "–").fixedSize()
                        Text(r.dimmed ? tr("gedimmt") : "").foregroundStyle(.orange).fixedSize()
                    }
                }
            }.monospacedDigit().lineLimit(1)
            if lamp.modeRuns.contains(where: { $0.dimmed }) { note(tr("„Gedimmt“ heißt: Der Akku wurde knapp und die Akku-Reserve hat das Licht dunkler gemacht.")) }
            if lamp.modeRuns.contains(where: { lamp.mode(of: $0) == nil }) { note(tr("„Früherer Modus“ heißt: Du hast ihn inzwischen geändert oder gelöscht.")) }
            if lamp.modeRuns.contains(where: { $0.day == nil }) { note(tr("Nach einem Neustart kennt die Lampe die Uhrzeit erst wieder, wenn sie sich mit der App verbindet. Fahrten davor können ohne Zeit bleiben.")) }
        }
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(tr("Verbrauch")).font(.title2.bold())
            note(tr("So viel Akku braucht jeder Modus wahrscheinlich. Das ist eine Schätzung aus Helligkeit und Muster. Steht „gemessen“ da, hat die Lampe nachgemessen."))
            if lamp.usage == nil { note(tr("Lese die Werte der Lampe …")) } else {
                VStack(alignment: .leading, spacing: 18) { ForEach(lamp.modeRows) { row($0) } }
                    .padding(12).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
                if lamp.roughNeed { note(tr("Die Lampe hat den Verbrauch noch nicht gelernt. Deshalb sind die Zahlen nur grob geschätzt. Nach ein paar Fahrten und einmal Laden werden sie genauer.")) }
            }
            Divider()
            runs
            Divider()
            note(tr("Die Lampe merkt sich die letzten 66 Einträge. Unter 1 Minute kommt nicht in die Liste, zählt aber bei „insgesamt“ mit. Änderst du einen Modus, gilt er als neuer Modus."))
        }.onAppear { lamp.readModeUse() }
    }
}
