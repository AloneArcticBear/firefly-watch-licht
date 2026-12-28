//#claude  Akku-Verlauf: Kurve der letzten 7 Tage
import SwiftUI
import Charts

/// Merkmal 0005 nach Befehl 0x35 2 und 3: "BAT1", Seite, Anzahl, Alter in min, jetzt, Lader, 84 Werte (neuester zuerst)
struct BatteryHistory: Equatable {
    struct Point: Equatable, Identifiable { let id: Int, date: Date, percent: Int, charging: Bool }
    let page: Int, points: [Point]
    init?(_ d: [UInt8], now: Date) {
        guard d.count == 96, Array(d[0..<4]) == Array("BAT1".utf8), d[4] < 2 else { return nil }
        page = Int(d[4]); let page = page
        var p = (0..<84).compactMap { i -> Point? in
            let k = i + page * 84, v = d[12 + i]
            return k < Int(d[5]) && v != 255 ? Point(id: k + 1, date: now - Double(Int(d[6]) * 60 + k * 3600), percent: Int(v & 127), charging: v & 128 != 0) : nil
        }
        if page == 0 && d[7] != 255 { p.insert(Point(id: 0, date: now, percent: Int(d[7]), charging: d[8] != 0), at: 0) }
        points = p
    }
    /// Ohne Lader kann der Akku nicht voller werden. Steigt der Messwert trotzdem, hat sich nur die Spannung nach dem Licht erholt:
    /// dann war der niedrige Wert davor falsch, und es gilt der spaetere. "charging" heisst: in der Stunde vor diesem Punkt am Lader.
    static func settled(_ p: [Point]) -> [Point] {          // neuester zuerst
        var later = 0
        return p.map { x in
            let v = max(x.percent, later)
            later = x.charging ? 0 : v
            return Point(id: x.id, date: x.date, percent: v, charging: x.charging)
        }
    }
}

/// Zeit mit Licht im Diagramm: ab Firmware 1.15 je Modus, davor je Fahrt
struct LightRun: Identifiable, Equatable {
    let id: Int, start: Date, end: Date, minutes: Int
    var mode: Int?, name: String       // mode = Nummer der Taste, nil = Fahrt oder frueherer Modus
    /// Nur was ins Bild passt, auf den Rand gekuerzt und breit genug, dass man es sieht
    static func visible(_ r: [LightRun], from: Date, to: Date) -> [LightRun] {
        let least = to.timeIntervalSince(from) / 160
        return r.filter { $0.end > from && $0.start < to }.map { x in
            let a = max(from, x.start), b = max(a + least, min(to, x.end)), over = max(0, b.timeIntervalSince(to))
            return LightRun(id: x.id, start: a - over, end: b - over, minutes: x.minutes, mode: x.mode, name: x.name)
        }
    }
    /// Nummern nur, wo Platz ist: sonst stehen sie uebereinander
    static func numbered(_ r: [LightRun], gap: TimeInterval) -> [LightRun] {
        var last: Date?, out: [LightRun] = []
        for x in r.sorted(by: { $0.start < $1.start }) where x.mode != nil && (last.map { x.middle.timeIntervalSince($0) >= gap } ?? true) { out.append(x); last = x.middle }
        return out
    }
    var middle: Date { start + end.timeIntervalSince(start) / 2 }
}
extension Lamp {
    var lightRuns: [LightRun] {
        if hasModeUse {
            return modeRuns.compactMap { r in r.date.map { d in
                let m = mode(of: r)?.index
                return LightRun(id: r.id, start: d, end: d + Double(r.minutes) * 60, minutes: r.minutes, mode: m.map { $0 + 1 }, name: m.map { tr("Modus {0}", $0 + 1) } ?? tr("früherer Modus"))
            } }
        }
        return rides.compactMap { r in r.date.map { LightRun(id: r.id, start: $0, end: $0 + Double(r.minutes) * 60, minutes: r.minutes, mode: nil, name: tr("Licht an")) } }
    }
}

struct HistoryChart: View {
    @ObservedObject var lamp: Lamp
    private func text(_ d: Date, _ f: String) -> String { let x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = f; return x.string(from: d) }
    var body: some View {
        let p = BatteryHistory.settled(lamp.history), from = p.last?.date ?? Date(), to = max(p.first?.date ?? Date(), from + 3600), long = to.timeIntervalSince(from) > 2 * 86400
        let near = lamp.hover.flatMap { h in p.min { abs($0.date.timeIntervalSince(h)) < abs($1.date.timeIntervalSince(h)) } }
        let runs = LightRun.visible(lamp.lightRuns, from: from, to: to), reach = to.timeIntervalSince(from) / 100
        let hit = lamp.hover.flatMap { h in runs.filter { h >= $0.start - reach && h <= $0.end + reach }.min { abs($0.middle.timeIntervalSince(h)) < abs($1.middle.timeIntervalSince(h)) } }
        let begin = hit.flatMap { x in lamp.lightRuns.first { $0.id == x.id }?.start }
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(tr("Verlauf")).font(.headline); Spacer()
                Text(hit.map { tr("{0} Uhr: {1}, {2}", text(begin ?? $0.start, Lang.dayFormat + ", H:mm"), $0.name, duration($0.minutes)) } ?? near.map { tr($0.charging ? "{0} Uhr: {1} %, am Lader" : "{0} Uhr: {1} %", text($0.date, Lang.dayFormat + ", H:mm"), $0.percent) } ?? "").font(.callout).foregroundStyle(.secondary).monospacedDigit()
            }
            if p.count < 3 {
                Text(tr("Die Lampe merkt sich ab jetzt jede Stunde den Akkustand. Die Kurve erscheint nach etwa zwei Stunden.")).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else {
                Chart {
                    ForEach(runs) { RectangleMark(xStart: .value(tr("von"), $0.start), xEnd: .value(tr("bis"), $0.end), yStart: .value("unten", 0), yEnd: .value("oben", 100)).foregroundStyle(Color.orange.opacity(hit?.id == $0.id ? 0.6 : 0.35)) }
                    ForEach(p) { AreaMark(x: .value("Zeit", $0.date), y: .value(tr("Akku"), $0.percent), stacking: .unstacked).foregroundStyle(Color.blue.opacity(0.1)) }
                    ForEach(p) { LineMark(x: .value("Zeit", $0.date), y: .value(tr("Akku"), $0.percent)).foregroundStyle(Color.blue).lineStyle(StrokeStyle(lineWidth: 2, lineCap: .round, lineJoin: .round)) }
                    ForEach(p.filter(\.charging)) { RectangleMark(xStart: .value(tr("von"), max(from, $0.date - 3600)), xEnd: .value(tr("bis"), $0.date), yStart: .value("unten", 0), yEnd: .value("oben", 4)).foregroundStyle(Color.green) }
                    ForEach(LightRun.numbered(runs, gap: to.timeIntervalSince(from) / 35)) { r in
                        PointMark(x: .value("Zeit", r.middle), y: .value(tr("Akku"), 14)).symbol { Text("\(r.mode ?? 0)").font(.caption.bold()).foregroundStyle(Color.primary) }
                    }
                    if hit == nil, let n = near {
                        RuleMark(x: .value("Zeit", n.date)).foregroundStyle(Color.secondary.opacity(0.5)).lineStyle(StrokeStyle(lineWidth: 1))
                        PointMark(x: .value("Zeit", n.date), y: .value(tr("Akku"), n.percent)).foregroundStyle(Color.blue).symbolSize(70)
                    }
                }
                .chartYScale(domain: 0...100).chartXScale(domain: from...to)
                .chartYAxis { AxisMarks(position: .leading, values: [0, 50, 100]) { v in AxisGridLine(); AxisValueLabel { Text(tr("{0} %", v.as(Int.self) ?? 0)) } } }
                .chartXAxis { AxisMarks(values: long ? .stride(by: .day) : .automatic(desiredCount: 5)) { v in AxisGridLine(); AxisValueLabel { if let d = v.as(Date.self) { Text(text(d, long ? "EEE" : "H:mm")) } } } }
                .chartOverlay { c in GeometryReader { g in
                    Rectangle().fill(.clear).contentShape(Rectangle()).onContinuousHover { h in
                        if case .active(let q) = h, let f = c.plotFrame { lamp.hover = c.value(atX: q.x - g[f].origin.x) } else { lamp.hover = nil }
                    }
                } }
                .frame(height: 170)
                if !runs.isEmpty { Label(tr(lamp.hasModeUse ? "Orange: Licht war an. Die Zahl ist der Modus." : "Orange: Licht war an."), systemImage: "lightbulb.fill").font(.caption).foregroundStyle(.secondary) }
                if p.contains(where: \.charging) { Label(tr("Grün: am Lader. Dort ist der Wert ungenau und oft etwas zu hoch."), systemImage: "bolt.fill").font(.caption).foregroundStyle(.secondary) }
            }
        }
    }
}
