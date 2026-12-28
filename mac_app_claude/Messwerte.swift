//#claude  Debug-Modus: rohe Akku-Spannung, solange die App verbunden ist (geht mit jeder Firmware ab 8)
import SwiftUI
import Charts

struct RawSample: Identifiable, Equatable {
    let id: Int, date: Date, raw: Int, light: Bool, charging: Bool, percent: Int?
    var rest: Int? = nil              // Ruhewert der Lampe dazu, ab Firmware 16
    var volt: Double { RawSample.volt(raw) }
    /// 10 Bit, 0,6 V intern, Verstaerkung 1/2, Teiler 1:4. Der Teiler ist hergeleitet: 896 (100 % am Lader) ergibt damit genau 4,20 V.
    static func volt(_ raw: Int) -> Double { pin(raw) * 4 }
    /// Spannung am Mess-Pin: 0 bis 1,2 V in 1024 Stufen
    static func pin(_ raw: Int) -> Double { Double(raw) * 1.2 / 1024 }
    static let charger = 22           // am Lader liegt der Messwert etwa so viel hoeher (CHG_OFFSET in der Firmware)
    /// Akku direkt aus dem Messwert, dieselben Stuetzstellen wie pct() in der Firmware; am Lader liegt der Wert etwa 22 hoeher
    static func percent(_ raw: Int, charging: Bool) -> Int {
        let v = raw - (charging ? charger : 0)
        return min(100, max(1, v >= 853 ? 98 + (v - 853) * 2 / 21 : 1 + (v - 725) * 97 / 128))
    }
    static func text(_ v: Double, _ n: Int = 2) -> String { v.formatted(.number.precision(.fractionLength(n)).locale(Lang.locale)) + " V" }
}

/// Merkmal 0005 nach Befehl 0x35 19: "MES1", dann Zahlen zu je 2 Bytes. Die Lampe misst dafuer nichts zusaetzlich.
struct Measured: Equatable {
    let raw: Int, single: [Int], rest: Int?, latest: [Int], age: Int, at: Date    // latest: letzte Ruhe-Messungen, neueste zuerst
    init?(_ d: [UInt8], at now: Date = Date()) {
        guard d.count == 96, Array(d[0..<4]) == Array("MES1".utf8) else { return nil }
        let w = (0..<12).map { Int(d[4 + 2 * $0]) | Int(d[5 + 2 * $0]) << 8 }
        guard w[0..<11].allSatisfy({ $0 < 1024 }) else { return nil }
        raw = w[0]; single = Array(w[1...4]); rest = w[5] == 0 ? nil : w[5]; latest = w[6...10].filter { $0 > 0 }; age = w[11]; at = now
    }
}

extension Lamp {
    var hasMeasured: Bool { (status?.firmware ?? 0) >= 16 }
    /// Der Status kommt jede Sekunde. Alle 10 s fragen, nur bei offener Seite und nur, wenn sonst nichts zu senden ist.
    private func askMeasured(_ now: Date) {
        guard debug, selected == 12, hasMeasured, idle, now.timeIntervalSince(measuredAsked) >= 10 else { return }
        measuredAsked = now; ask(19)
    }
    func gotMeasured(_ m: Measured) {
        measured = m
        if let l = samples.last, l.raw == m.raw, m.at.timeIntervalSince(l.date) < 15 { samples[samples.count - 1].rest = m.rest }
    }
    /// Die Lampe misst alle 10 s. Dazwischen zaehlt nur eine Aenderung.
    func record(_ s: Status, at now: Date = Date()) {
        askMeasured(now)
        guard s.raw > 0 else { return }
        if let l = samples.last, l.raw == s.raw, l.light == s.light, l.charging == s.charging, now.timeIntervalSince(l.date) < 10 { return }
        samples.append(RawSample(id: (samples.last?.id ?? -1) + 1, date: now, raw: s.raw, light: s.light, charging: s.charging, percent: s.battery,
                                 rest: measured.flatMap { now.timeIntervalSince($0.at) < 30 ? $0.rest : nil }))
        if samples.count > 9000 { samples.removeFirst(1000) }
    }
    /// Zum Einfuegen in Numbers oder Excel
    var samplesText: String {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        func volt(_ v: Double, _ n: Int = 3) -> String { String(format: "%.\(n)f", locale: Lang.locale, v) }
        return (["Zeit\tMesswert\tVolt\tProzent\tLicht\tLader\tPin-Volt\tRuhewert\tRuhewert-Volt"] + samples.map { "\(f.string(from: $0.date))\t\($0.raw)\t\(volt($0.volt))\t\($0.percent.map(String.init) ?? "")\t\($0.light ? 1 : 0)\t\($0.charging ? 1 : 0)\t\(volt(RawSample.pin($0.raw), 4))\t\($0.rest.map(String.init) ?? "")\t\($0.rest.map { volt(RawSample.volt($0)) } ?? "")" }).joined(separator: "\n")
    }
}

struct RawView: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String) -> some View { Text(t).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(tr("Rohe Messwerte")).font(.headline)
            if let s = lamp.status, s.raw > 0 {
                Text(RawSample.text(RawSample.volt(s.raw))).font(.system(size: 28, weight: .semibold)).monospacedDigit()
                Grid(alignment: .leading, horizontalSpacing: 20, verticalSpacing: 6) {
                    GridRow { Text(tr("Anzeige der Lampe")).foregroundStyle(.secondary); Text(s.battery.map { tr("{0} %", $0) } ?? "–") }
                    GridRow { Text(tr("Gerade")).foregroundStyle(.secondary); Text(s.charging ? tr("am Lader: Spannung ist höher") : s.light || s.preview ? tr("Licht an: Spannung ist niedriger") : tr("Licht aus")) }
                }.monospacedDigit()
                if lamp.samples.count >= 3 { chart(lamp.samples) }
                steps(s)
                if lamp.hasMeasured, let m = lamp.measured { fromLamp(m) }
                HStack(alignment: .firstTextBaseline, spacing: 14) {
                    Button(tr("Messwerte kopieren")) { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(lamp.samplesText, forType: .string) }.disabled(lamp.samples.isEmpty)
                    note(tr("{0} Werte, zum Beispiel für Numbers", lamp.samples.count))
                }
            } else { note(tr("Die Lampe hat noch nichts gemessen.")) }
            note(tr("Die Lampe misst alle 10 Sekunden. Die App merkt sich die Werte nur, solange sie verbunden ist. Volt ist aus dem Messwert berechnet und nicht mit einem Messgerät geprüft."))
        }
    }
    private func line(_ n: Int, _ t: String, _ v: String) -> some View {
        GridRow { Text("\(n)").foregroundStyle(.tertiary); Text(t).foregroundStyle(.secondary); Text(v).fixedSize(horizontal: false, vertical: true) }
    }
    /// Rechenweg mit den Zahlen von jetzt
    private func steps(_ s: Status) -> some View {
        let pin = RawSample.text(RawSample.pin(s.raw), 4), p = tr("{0} %", RawSample.percent(s.raw, charging: s.charging))
        return VStack(alignment: .leading, spacing: 8) {
            Text(tr("So werden daraus Volt und Prozent")).font(.headline)
            Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 12, verticalSpacing: 6) {
                line(1, tr("Messwert der Lampe"), tr("{0} (möglich sind 0 bis 1023)", s.raw))
                line(2, tr("Spannung am Mess-Pin"), "\(s.raw) × \(RawSample.text(1.2, 1)) ÷ 1024 = \(pin)")
                line(3, tr("Mal 4 = Akku-Spannung"), "\(pin) × 4 = \(RawSample.text(RawSample.volt(s.raw), 3))")
                line(4, tr("Direkt aus der Spannung"), s.charging ? "\(s.raw) − \(RawSample.charger) = \(s.raw - RawSample.charger) → \(p)" : "\(s.raw) → \(p)")
            }.monospacedDigit().padding(12).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
            note(tr("Der Chip misst nicht den Akku direkt, sondern einen kleineren Teil seiner Spannung an einem Mess-Pin. Er teilt 0 bis 1,2 V in 1024 Stufen, misst viermal und nimmt den Mittelwert. Eine Stufe sind am Akku etwa 4,7 mV."))
            note(tr("Der Faktor 4 ist hergeleitet: Damit ergibt der Messwert 896 (voll, am Lader) genau 4,20 V. Mit einem Messgerät ist das nicht nachgemessen."))
            note(tr("Für den Akku-Stand gilt: 725 Stufen (3,40 V) sind 1 %, 853 Stufen (4,00 V) sind 98 %. Am Lader liegt der Messwert etwa 22 Stufen höher, die werden vorher abgezogen. Bei Licht sinkt die Spannung, dann kommt hier weniger heraus, als wirklich im Akku ist."))
        }
    }
    /// Ansicht 19 der Lampe, ab Firmware 16
    private func fromLamp(_ m: Measured) -> some View {
        func list(_ v: [Int]) -> String { v.map(String.init).joined(separator: " · ") }
        return VStack(alignment: .leading, spacing: 8) {
            Text(tr("Direkt aus der Lampe")).font(.headline)
            Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 20, verticalSpacing: 6) {
                GridRow { Text(tr("Ruhewert ohne Licht")).foregroundStyle(.secondary); Text(m.rest.map { "\($0) = \(RawSample.text(RawSample.volt($0), 3))" } ?? tr("noch keiner")).bold() }
                GridRow { Text(tr("Letzte Ruhe-Messungen")).foregroundStyle(.secondary); Text(m.latest.isEmpty ? "–" : list(m.latest)) }
                GridRow { Text(tr("Die vier Einzelmessungen")).foregroundStyle(.secondary); Text(m.single.allSatisfy { $0 == 0 } ? "–" : list(m.single)) }
                GridRow { Text(tr("Letzte Messung")).foregroundStyle(.secondary); Text(tr("vor {0} s", m.age + max(0, Int(Date().timeIntervalSince(m.at))))) }
            }.monospacedDigit()
            note(tr("Bei den Ruhe-Messungen steht links die neueste. Für den Standby-Test ist der Ruhewert der beste Vergleichswert: Er zählt nur Messungen im Dunkeln, und der Einfluss vom Lader ist schon abgezogen. Schreib ihn vorher und nachher auf. Er springt erst ab 3 Stufen Unterschied, damit er nicht dauernd wackelt."))
        }
    }
    private func chart(_ all: [RawSample]) -> some View {
        let step = max(1, all.count / 600), p = all.enumerated().filter { $0.offset % step == 0 || $0.offset == all.count - 1 }.map(\.element)
        let low = p.map(\.volt).min()! - 0.02, high = p.map(\.volt).max()! + 0.02
        return Chart(p) { LineMark(x: .value("Zeit", $0.date), y: .value("Volt", $0.volt)).foregroundStyle(Color.blue).lineStyle(StrokeStyle(lineWidth: 2, lineCap: .round, lineJoin: .round)) }
            .chartYScale(domain: low...high)
            .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) { v in AxisGridLine(); AxisValueLabel { Text(RawSample.text(v.as(Double.self) ?? 0)) } } }
            .frame(height: 140)
    }
}
