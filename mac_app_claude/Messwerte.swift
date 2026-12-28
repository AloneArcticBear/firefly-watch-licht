//#claude  Debug-Modus: rohe Akku-Spannung, solange die App verbunden ist (geht mit jeder Firmware ab 8)
import SwiftUI
import Charts

struct RawSample: Identifiable, Equatable {
    let id: Int, date: Date, raw: Int, light: Bool, charging: Bool, percent: Int?
    var volt: Double { RawSample.volt(raw) }
    /// 10 Bit, 0,6 V intern, Verstaerkung 1/2, Teiler 1:4. Der Teiler ist hergeleitet: 896 (100 % am Lader) ergibt damit genau 4,20 V.
    static func volt(_ raw: Int) -> Double { Double(raw) * 1.2 * 4 / 1024 }
    /// Akku direkt aus dem Messwert, dieselben Stuetzstellen wie pct() in der Firmware; am Lader liegt der Wert etwa 22 hoeher
    static func percent(_ raw: Int, charging: Bool) -> Int {
        let v = raw - (charging ? 22 : 0)
        return min(100, max(1, v >= 853 ? 98 + (v - 853) * 2 / 21 : 1 + (v - 725) * 97 / 128))
    }
    static func text(_ v: Double) -> String { v.formatted(.number.precision(.fractionLength(2)).locale(Lang.locale)) + " V" }
}

extension Lamp {
    /// Die Lampe misst alle 10 s. Dazwischen zaehlt nur eine Aenderung.
    func record(_ s: Status, at now: Date = Date()) {
        guard s.raw > 0 else { return }
        if let l = samples.last, l.raw == s.raw, l.light == s.light, l.charging == s.charging, now.timeIntervalSince(l.date) < 10 { return }
        samples.append(RawSample(id: (samples.last?.id ?? -1) + 1, date: now, raw: s.raw, light: s.light, charging: s.charging, percent: s.battery))
        if samples.count > 9000 { samples.removeFirst(1000) }
    }
    /// Zum Einfuegen in Numbers oder Excel
    var samplesText: String {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return (["Zeit\tMesswert\tVolt\tProzent\tLicht\tLader"] + samples.map { "\(f.string(from: $0.date))\t\($0.raw)\t\(String(format: "%.3f", locale: Lang.locale, $0.volt))\t\($0.percent.map(String.init) ?? "")\t\($0.light ? 1 : 0)\t\($0.charging ? 1 : 0)" }).joined(separator: "\n")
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
                    GridRow { Text(tr("Messwert der Lampe")).foregroundStyle(.secondary); Text("\(s.raw)") }
                    GridRow { Text(tr("Direkt aus der Spannung")).foregroundStyle(.secondary); Text(tr("{0} %", RawSample.percent(s.raw, charging: s.charging))) }
                    GridRow { Text(tr("Anzeige der Lampe")).foregroundStyle(.secondary); Text(s.battery.map { tr("{0} %", $0) } ?? "–") }
                    GridRow { Text(tr("Gerade")).foregroundStyle(.secondary); Text(s.charging ? tr("am Lader: Spannung ist höher") : s.light || s.preview ? tr("Licht an: Spannung ist niedriger") : tr("Licht aus")) }
                }.monospacedDigit()
                if lamp.samples.count >= 3 { chart(lamp.samples) }
                HStack(alignment: .firstTextBaseline, spacing: 14) {
                    Button(tr("Messwerte kopieren")) { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(lamp.samplesText, forType: .string) }.disabled(lamp.samples.isEmpty)
                    note(tr("{0} Werte, zum Beispiel für Numbers", lamp.samples.count))
                }
            } else { note(tr("Die Lampe hat noch nichts gemessen.")) }
            note(tr("Die Lampe misst alle 10 Sekunden. Die App merkt sich die Werte nur, solange sie verbunden ist. Volt ist aus dem Messwert berechnet und nicht mit einem Messgerät geprüft."))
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
