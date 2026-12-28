//#claude  Akku: gelernter Verbrauch, Vorhersage fuer morgen, Verlauf
import SwiftUI

/// Merkmal 0005 nach Befehl 0x35 1: "USE1", dann Zahlen wie in firefly_v8/main.c
struct Usage: Equatable {
    struct Day: Equatable { var day: Int, minutes: Int, load: Double, mode: Int }
    var rate = 0.15                   // Prozent Akku je %h (1 %h = eine LED mit 1 % eine Stunde lang)
    var tomorrow: Int?                // Prozent Akku, nil = noch keine Erfahrung mit so einem Tag
    var mode = 0, minutes = 0, todayMinutes = 0, todayLoad = 0.0, learned = 0, since = 0
    var days: [Day] = []
    init?(_ d: [UInt8]) {
        guard d.count == 96, Array(d[0..<4]) == Array("USE1".utf8) else { return nil }
        func w(_ i: Int) -> Int { Int(d[i]) | Int(d[i + 1]) << 8 }
        rate = Double(w(4)) / 1000; tomorrow = d[6] == 255 ? nil : Int(d[6]); mode = Int(d[7]); minutes = w(8)
        todayMinutes = w(10); todayLoad = Double(w(12)) / 10; learned = Int(d[14]); since = Int(d[15])
        days = (0..<10).map { let i = 16 + 8 * $0; return Day(day: w(i), minutes: w(i + 2), load: Double(w(i + 4)) / 10, mode: Int(d[i + 6])) }.filter { $0.day > 0 }
    }
    func percent(_ load: Double) -> Int { Int((load * rate).rounded(.up)) }
}

extension Lamp {
    /// Gleiche Regel wie in der Lampe: fast leer, oder morgen bleiben keine 10 % Reserve
    var shouldCharge: Bool {
        guard !battery.charging, let p = status?.battery else { return false }
        return p <= 20 || (usage?.tomorrow).map { $0 > 0 && p < min(80, $0) + 10 } == true
    }
    var batteryText: String {
        let t = battery.percent.map { tr("etwa {0} %", $0) } ?? tr("unbekannt")
        return battery.charging ? tr("{0}, lädt", t) : t
    }
    /// Geladene Prozent seit dem Auflegen: letzter Stundenwert vor dem Laden gegen jetzt
    var chargedSince: Int? {
        guard battery.charging, let now = status?.battery, let first = history.first, first.charging, let old = history.first(where: { !$0.charging }), now > old.percent else { return nil }
        return now - old.percent
    }
    /// Ab Firmware 12 meldet die Lampe ihren Akku ans gekoppelte iPhone
    var phoneBattery: Bool { (status?.firmware ?? 0) >= 12 }
    var daysLeft: Int? {
        guard let p = status?.battery, let n = usage?.tomorrow, n > 0 else { return nil }
        return max(0, (p - 10) / n)
    }
    func modeName(_ id: Int) -> String? { saved.flatMap { s in (0..<s.count).first { Int(crc16(s.modes[$0].bytes) & 255) == id } }.map { tr("Modus {0}", $0 + 1) } }
}

func duration(_ m: Int) -> String { m < 60 ? "\(m) min" : m % 60 == 0 ? "\(m / 60) h" : "\(m / 60) h \(m % 60) min" }

struct BatteryView: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String, _ c: Color = .secondary) -> some View { Text(t).font(.callout).foregroundStyle(c).fixedSize(horizontal: false, vertical: true) }
    private func date(_ d: Int) -> String {
        let c = Calendar(identifier: .gregorian), x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = Lang.dayFormat
        return x.string(from: c.date(byAdding: .day, value: d, to: c.date(from: DateComponents(year: 2024, month: 1, day: 1))!)!)
    }
    @ViewBuilder private func forecast(_ u: Usage) -> some View {
        if let n = u.tomorrow {
            if n == 0 { Text(tr("Morgen brauchst du wahrscheinlich kein Licht.")).font(.title3) } else {
                Text(tr("Morgen brauchst du wahrscheinlich etwa {0} %.", n)).font(.title3)
                note(lamp.modeName(u.mode).map { tr("Meistens leuchtet die Lampe an solchen Tagen etwa {0}, zuletzt mit {1}.", duration(u.minutes), $0) } ?? tr("Meistens leuchtet die Lampe an solchen Tagen etwa {0}.", duration(u.minutes)))
                if !lamp.battery.charging && !lamp.shouldCharge, let k = lamp.daysLeft { note(k == 1 ? tr("Der Akku reicht noch für etwa {0} solchen Tag.", k) : tr("Der Akku reicht noch für etwa {0} solche Tage.", k)) }
            }
        } else {
            Text(tr("Die Lampe lernt noch.")).font(.title3)
            note(u.days.isEmpty ? tr("Benutze sie ein, zwei Tage ganz normal. Dann schätzt sie, wie viel Akku du am nächsten Tag brauchst.") : tr("Montag bis Freitag und das Wochenende lernt sie getrennt. Für morgen fehlt ihr noch ein Beispiel."))
        }
        if u.learned < 50 && u.tomorrow != 0 { note(tr("Den Verbrauch schätzt sie noch grob. Nach ein paar Fahrten und einmal Laden wird es genauer.")) }
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(tr("Akku")).font(.title2.bold())
            Text(lamp.batteryText).font(.system(size: 34, weight: .semibold)).monospacedDigit()
            if lamp.battery.charging, let p = lamp.battery.percent {
                VStack(alignment: .leading, spacing: 6) {
                    ProgressView(value: Double(p), total: 100).tint(.green).accessibilityLabel(tr("Akku"))
                    if let n = lamp.chargedSince { note(tr("Seit dem Auflegen etwa +{0} %.", n)) }
                }
            }
            if lamp.shouldCharge { Label(tr("Bitte heute noch laden."), systemImage: "exclamationmark.triangle.fill").font(.headline).foregroundStyle(.orange) }
            if let u = lamp.usage {
                VStack(alignment: .leading, spacing: 6) { forecast(u) }
                    .padding(12).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
                if (lamp.status?.firmware ?? 0) >= 10 { HistoryChart(lamp: lamp) }
                if !u.days.isEmpty || u.todayMinutes > 0 {
                    Text(tr("Letzte Tage mit Licht")).font(.headline)
                    Grid(alignment: .leading, horizontalSpacing: 26, verticalSpacing: 6) {
                        if u.todayMinutes > 0 { GridRow { Text(tr("heute")); Text(duration(u.todayMinutes)); Text(tr("etwa {0} %", u.percent(u.todayLoad))); Text("") } }
                        ForEach(Array(u.days.enumerated()), id: \.offset) { _, d in
                            GridRow { Text(date(d.day)).foregroundStyle(.secondary); Text(duration(d.minutes)); Text(tr("etwa {0} %", u.percent(d.load))); Text(lamp.modeName(d.mode) ?? tr("anderer Modus")).foregroundStyle(.secondary) }
                        }
                    }.monospacedDigit()
                }
            }
            if lamp.debug { Divider(); RawView(lamp: lamp) }
            Divider()
            Text(tr("Ohne App")).font(.headline)
            note((lamp.status?.firmware ?? 11) >= 10 ? tr("Drück die Taste zweimal schnell: Alle LEDs blinken schwach, einmal für je 10 %. Bei 60 % also sechsmal, nach fünf kommt eine kleine Pause.") : tr("Drück die Taste dreimal schnell: Alle LEDs blinken schwach, einmal für je 10 %. Bei 60 % also sechsmal, nach fünf kommt eine kleine Pause."))
            if (lamp.status?.firmware ?? 11) >= 11 { note(tr("Auf dem Ladepad zeigt sie das einmal von selbst. Danach blinkt die kleine LED: rot unter 30 %, gelb unter 80 %, dann grün. Ab 95 % leuchtet sie dauernd grün.")) }
            note(tr("Blinkt nur der gelbe Ring, solltest du laden: 5-mal nach dem Ausschalten, wenn der Akku nur noch 20 % hat oder morgen wahrscheinlich nicht reicht. 3-mal beim Einschalten, wenn er nur noch 20 % hat."))
            if lamp.hasRides { note(tr("Wird der Akku unterwegs knapp, macht die Lampe das Licht langsam dunkler, höchstens bis auf 30 %. So geht es nicht plötzlich aus und hält länger.")) }
            if lamp.phoneBattery {
                Divider()
                Text(tr("Akku auf dem iPhone")).font(.headline)
                if lamp.hasPair {
                    note(tr("Einmal koppeln: Steht „{0}“ auf dem iPhone schon unter Einstellungen → Bluetooth? Tippe dort zuerst auf das (i) und dann auf „Dieses Gerät ignorieren“. Klicke danach hier auf den Knopf, dann zeigt dir die App die nächsten Schritte.", lamp.displayName))
                    HStack(alignment: .firstTextBaseline, spacing: 14) {
                        Button(tr("iPhone koppeln")) { lamp.pair() }.buttonStyle(.borderedProminent).disabled(!lamp.canPair)
                        if lamp.changed { note(tr("Speichere zuerst deine Änderungen.")) }
                    }
                } else {
                    note(tr("Einmal koppeln: Klicke zuerst unten auf „Fertig“.\n1. Öffne auf dem iPhone Einstellungen → Bluetooth. Steht dort schon „Firefly“? Tippe auf das (i) und dann auf „Dieses Gerät ignorieren“.\n2. Drück die Taste an der Lampe zweimal schnell. Sie blinkt den Akkustand.\n3. Leg die Lampe aufs Ladepad und warte 2 Minuten. So lange gehört sie noch der Uhr. Drück dabei nichts mehr.\n4. Tippe in den nächsten 4 Minuten unter „Andere Geräte“ auf „Firefly“ und bestätige „Koppeln“. Zu spät? Fang wieder bei Schritt 2 an."))
                }
                note(tr("Danach verbindet sich das iPhone auf dem Ladepad normalerweise von selbst. Wenn nicht, tippe die Lampe in den Bluetooth-Einstellungen an."))
                if lamp.saved?.trigger == 1 { note(tr("Weil die Lampe auf die Uhr hört, verbindet sie sich nur auf dem Ladepad mit dem iPhone.")) }
                note(tr("Der Akku soll dann in den Bluetooth-Einstellungen und im Batterien-Widget stehen. An einem iPhone hat die Anzeige schon geklappt. Ein Ladesymbol erscheint vielleicht nicht."))
            }
        }.onAppear { lamp.readHistory(); if lamp.hasModeUse { lamp.readModeUse() } else { lamp.readUsage(); lamp.readRides() } }
    }
}

/// Kleines Standbild eines Modus fuer die Liste
struct MiniLamp: View {
    let mode: Mode
    private func v(_ k: Int) -> Double { mode.level[k] > 0 ? 0.45 + 0.55 * Double(min(mode.level[k], mode.limit(k))) / 100 : 0 }
    var body: some View {
        ZStack {
            Circle().fill(Color(white: 0.12))
            Circle().stroke(.red, lineWidth: 2.5).opacity(v(3)).frame(width: 26, height: 26)
            Circle().stroke(.yellow, lineWidth: 2).opacity(v(4)).frame(width: 20, height: 20)
            HStack(spacing: 1) {
                Circle().fill(.red).opacity(v(2)).frame(width: 4, height: 4); Circle().fill(.white).opacity(v(0)).frame(width: 6, height: 6); Circle().fill(.red).opacity(v(1)).frame(width: 4, height: 4)
            }
        }.frame(width: 32, height: 32)
    }
}
