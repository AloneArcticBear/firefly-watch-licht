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
}

struct HistoryChart: View {
    @ObservedObject var lamp: Lamp
    private func text(_ d: Date, _ f: String) -> String { let x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = f; return x.string(from: d) }
    var body: some View {
        let p = lamp.history, from = p.last?.date ?? Date(), to = max(p.first?.date ?? Date(), from + 3600), long = to.timeIntervalSince(from) > 2 * 86400
        let near = lamp.hover.flatMap { h in p.min { abs($0.date.timeIntervalSince(h)) < abs($1.date.timeIntervalSince(h)) } }
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(tr("Verlauf")).font(.headline); Spacer()
                Text(near.map { tr($0.charging ? "{0} Uhr: {1} %, am Lader" : "{0} Uhr: {1} %", text($0.date, Lang.dayFormat + ", H:mm"), $0.percent) } ?? "").font(.callout).foregroundStyle(.secondary).monospacedDigit()
            }
            if p.count < 3 {
                Text(tr("Die Lampe merkt sich ab jetzt jede Stunde den Akkustand. Die Kurve erscheint nach etwa zwei Stunden.")).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else {
                Chart {
                    ForEach(p) { AreaMark(x: .value("Zeit", $0.date), y: .value(tr("Akku"), $0.percent), stacking: .unstacked).foregroundStyle(Color.blue.opacity(0.1)) }
                    ForEach(p) { LineMark(x: .value("Zeit", $0.date), y: .value(tr("Akku"), $0.percent)).foregroundStyle(Color.blue).lineStyle(StrokeStyle(lineWidth: 2, lineCap: .round, lineJoin: .round)) }
                    ForEach(p.filter(\.charging)) { RectangleMark(xStart: .value(tr("von"), max(from, $0.date - 3600)), xEnd: .value(tr("bis"), $0.date), yStart: .value("unten", 0), yEnd: .value("oben", 4)).foregroundStyle(Color.green) }
                    if let n = near {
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
                .frame(height: 150)
                if p.contains(where: \.charging) { Label(tr("Grün: Lampe war am Lader"), systemImage: "bolt.fill").font(.caption).foregroundStyle(.secondary) }
            }
        }
    }
}
