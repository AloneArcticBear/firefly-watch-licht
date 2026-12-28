//#claude  Start der App; mit --test/--bild/--icon laeuft sie ohne Bluetooth
import SwiftUI

struct FireflyApp: App {
    @StateObject private var lamp: Lamp
    private let link: BLELink
    init() { let l = Lamp(); _lamp = StateObject(wrappedValue: l); link = BLELink(l); l.link = link; l.source = AppleCalendar(); l.store = .standard }
    var body: some Scene {
        Window("Firefly", id: "main") { MainView(lamp: lamp).frame(minWidth: 760, minHeight: 600) }.defaultSize(width: 820, height: 760)
    }
}

/// Verbindet die App mit der echten Firmware im Simulator (emu_claude.py ... live)
final class SimLink: Link {
    let lamp: Lamp, proc = Process(), input = Pipe(), output = Pipe()
    var duty = "", events: [String] = [], buf = Data(), changes: [(Double, String)] = [], realtime = false, done = 0, t0 = Date(), planLine = "", exact: (Int, [Int])?
    init(_ l: Lamp, _ a: [String]) {
        lamp = l
        proc.executableURL = URL(fileURLWithPath: a[0]); proc.arguments = [a[1], a[2], "live"]; proc.standardInput = input; proc.standardOutput = output
        try! proc.run()
        output.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            DispatchQueue.main.async { self?.take(d) }
        }
        Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { [weak self] _ in if self?.realtime == false { self?.put("T 3") } }
        Timer.scheduledTimer(withTimeInterval: 0.004, repeats: true) { [weak self] _ in
            guard let self, self.realtime else { return }
            let n = Int(Date().timeIntervalSince(self.t0) * 32); if n > self.done { self.put("T \(n - self.done)"); self.done = n }
        }
    }
    func put(_ s: String) { if proc.isRunning { input.fileHandleForWriting.write((s + "\n").data(using: .utf8)!) } }
    func write(_ d: [UInt8]) { put("W " + d.map { String(format: "%02x", $0) }.joined()) }
    func read(_ n: Int) { put("R \(n)") }
    private func take(_ d: Data) {
        buf.append(d)
        while let i = buf.firstIndex(of: 10) {
            let w = String(decoding: buf[buf.startIndex..<i], as: UTF8.self).split(separator: " ", omittingEmptySubsequences: false).map(String.init)
            buf = Data(buf[(i + 1)...])
            func hex(_ s: String) -> [UInt8] { let c = Array(s); return stride(from: 0, to: c.count, by: 2).map { UInt8(String(c[$0...($0 + 1)]), radix: 16)! } }
            switch w[0] {
            case "C": lamp.connected()
            case "A": lamp.written(ok: true)
            case "N":
                let d = hex(w[1])                       // Bluetooth-Verzoegerung nachahmen
                if realtime { DispatchQueue.main.asyncAfter(deadline: .now() + .random(in: 0.002...0.045)) { self.lamp.got(3, d) } } else { lamp.got(3, d) }
            case "V": lamp.got(Int(w[1])!, hex(w[2]))
            case "L": duty = w[1]; changes.append((Date().timeIntervalSinceReferenceDate, duty))
            case "D": events.append("D"); lamp.lost()
            case "B": events.append("B")
            case "X": exact = (Int(w[1])!, w[2] == "-" ? [0, 0, 0, 0, 0] : w[2].split(separator: ",").map { Int($0)! })
            case "P": planLine = w.dropFirst().joined(separator: " ")
            default: print("Simulator:", w.joined(separator: " "))
            }
        }
    }
}

func until(_ what: String, _ sec: Double = 8, _ ok: () -> Bool) {
    let end = Date().addingTimeInterval(sec)
    while !ok() && Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.01)) }
    print(ok() ? "OK  " : "FEHLER", what)
    if !ok() { exit(1) }
}
func snapshot(_ lamp: Lamp, _ file: String, dark: Bool = false, width: CGFloat = 820, height: CGFloat = 660, fill: (() -> Void)? = nil) {
    let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: width, height: height), styleMask: [.titled], backing: .buffered, defer: false)
    let v = NSHostingView(rootView: MainView(lamp: lamp).frame(width: width, height: height).background(Color(nsColor: .windowBackgroundColor)))
    w.appearance = NSAppearance(named: dark ? .darkAqua : .aqua); w.contentView = v; v.layoutSubtreeIfNeeded()
    RunLoop.main.run(until: Date().addingTimeInterval(0.4))
    if let f = fill { RunLoop.main.run(until: Date().addingTimeInterval(1.5)); f(); RunLoop.main.run(until: Date().addingTimeInterval(0.4)) }
    let r = v.bitmapImageRepForCachingDisplay(in: v.bounds)!; v.cacheDisplay(in: v.bounds, to: r)
    try! r.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: file)); print("Bild:", file)
}
func link(_ lamp: Lamp, _ d: [UInt8]) { lamp.link?.write(d) }
/// Zieht eine Zeile mit echten Maus-Ereignissen, aber nur in einem eigenen unsichtbaren Fenster
func mouseDrag(_ lamp: Lamp, from: Int, rows: Int, picture: String?) {
    let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 820, height: 660), styleMask: [.borderless], backing: .buffered, defer: false)
    let v = NSHostingView(rootView: MainView(lamp: lamp).frame(width: 820, height: 660).background(Color(nsColor: .windowBackgroundColor)))
    w.contentView = v; w.setFrameOrigin(NSPoint(x: -9000, y: -9000)); w.orderFrontRegardless(); v.layoutSubtreeIfNeeded(); RunLoop.main.run(until: Date().addingTimeInterval(0.3)); defer { w.orderOut(nil) }
    let y0 = 660 - (LampBar.height + 1 + 12 + 14 + 3 + 22 + 47 * Double(from))          // oben steht die Leiste mit dem Lampennamen
    func send(_ t: NSEvent.EventType, _ dy: Double) {
        w.sendEvent(NSEvent.mouseEvent(with: t, location: NSPoint(x: 90, y: y0 - dy), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!)
        RunLoop.main.run(until: Date().addingTimeInterval(0.03))
    }
    send(.leftMouseDown, 0)
    for i in 1...20 {
        send(.leftMouseDragged, Double(rows) * 47 * Double(i) / 20)
        if i == 13, let p = picture { let r = v.bitmapImageRepForCachingDisplay(in: v.bounds)!; v.cacheDisplay(in: v.bounds, to: r); try! r.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: p)) }
    }
    send(.leftMouseUp, Double(rows) * 47); RunLoop.main.run(until: Date().addingTimeInterval(0.1))
}
/// Erfundener Stundenplan, damit der Test nie den echten Kalender anfasst
final class FakeCalendar: CalendarSource {
    var allowed: Bool?, list = [CalendarInfo(id: "a", title: "Privat", account: "iCloud"), CalendarInfo(id: "b", title: "Schule", account: "iCloud")]
    static func day(_ n: Int, _ h: Int, _ m: Int = 0) -> Date { let c = Calendar.current; return c.date(bySettingHour: h, minute: m, second: 0, of: c.date(byAdding: .day, value: n, to: Date())!)! }
    func request(_ done: @escaping () -> Void) { allowed = true; DispatchQueue.main.async(execute: done) }
    func calendars() -> [CalendarInfo] { list }
    func events(_ id: String, _ from: Date, _ to: Date) -> [DateInterval] {
        guard id == "b" else { return [] }
        return [DateInterval(start: Self.day(2, 10), end: Self.day(2, 15, 30)), DateInterval(start: Self.day(1, 8), end: Self.day(1, 8, 45)), DateInterval(start: Self.day(1, 9), end: Self.day(1, 13))]
    }
}
func check(_ ok: Bool, _ what: String) { print(ok ? "OK  " : "FEHLER", what); if !ok { exit(1) } }
func testPlan() {                     // Rechnung ohne Lampe, auch ueber die Zeitumstellung (29.3.2026)
    var cal = Calendar(identifier: .gregorian); cal.timeZone = TimeZone(identifier: "Europe/Berlin")!
    func t(_ mo: Int, _ d: Int, _ h: Int, _ m: Int = 0) -> Date { cal.date(from: DateComponents(year: 2026, month: mo, day: d, hour: h, minute: m))! }
    let now = t(3, 25, 12, 30) + 17
    func show(_ p: Plan) -> [String] { p.minutes(now).map { w in [w.0, w.1].map { x in let c = cal.dateComponents([.month, .day, .hour, .minute], from: now + Double(x) * 60 + 1); return "\(c.day!).\(c.month!). \(c.hour!):\(String(format: "%02d", c.minute!))" }.joined(separator: " - ") } }
    var r = PlanRule(on: true, before: 45, after: 90, freeDays: false)
    let lessons = [DateInterval(start: t(3, 25, 8), end: t(3, 25, 13)), DateInterval(start: t(3, 30, 7, 50), end: t(3, 30, 9)), DateInterval(start: t(3, 30, 11), end: t(3, 30, 15, 10)), DateInterval(start: t(4, 1, 8), end: t(4, 1, 8, 20))]
    let p = Plan(lessons, r, now: now, cal: cal)
    check(show(p) == ["25.3. 12:45 - 25.3. 14:30", "30.3. 7:05 - 30.3. 8:05", "30.3. 14:55 - 30.3. 16:40", "1.4. 7:15 - 1.4. 9:50"], "Schulweg-Zeiten, auch nach der Zeitumstellung: \(show(p))")
    r.after = 0; r.freeDays = true; let q = Plan(lessons, r, now: now, cal: cal), s = show(q)
    check(s[0] == "25.3. 12:45 - 25.3. 22:00" && s[1] == "26.3. 7:00 - 26.3. 22:00" && s.contains("29.3. 7:00 - 29.3. 22:00") && s.contains("30.3. 14:55 - 30.3. 22:00") && s.count == 43, "bis 22 Uhr und freie Tage: \(s.count) Zeiten")
    let k = q.packets(now, cal); check(k.count == 12 && k.dropLast().allSatisfy { $0.count <= 18 } && k.last!.count == 10, "\(k.count) Befehle fuer 6 Wochen")
    let full = (0..<42).map { let d = cal.date(byAdding: .day, value: $0, to: t(3, 25, 8))!; return DateInterval(start: d, end: d + 18000) }; r.after = 60
    let f = Plan(full, r, now: t(3, 25, 0), cal: cal).minutes(t(3, 25, 0)); check(f.count == 84 && f.last!.1 < 65536 && zip(f, f.dropFirst()).allSatisfy { $0.1 < $1.0 }, "42 Schultage passen in den Plan")
    check(localSeconds(t(3, 30, 0), cal) % 604800 == 0 && localSeconds(now, cal) % 604800 == 2 * 86400 + 45017, "Uhrzeit fuer die Lampe")
}
func testBattery() {                  // gerechnet und geprueft wird in der Lampe (lernen_claude.c), hier nur die Anzeige
    var b = BatteryGauge(); b.add(nil, plugged: false, at: 0); check(b.percent == nil, "ohne Messung kein Wert")
    b.add(62, plugged: false, at: 1); check(b.percent == 60, "auf 5 % gerundet"); var n = 0
    for t in 2..<200 { let old = b.percent; b.add([61, 62, 63, 62][t % 4], plugged: t % 4 < 2, at: Double(t)); if b.percent != old { n += 1 }; check2(!b.charging, "Wackeln") }
    check(n == 0, "Zahl springt nicht, Wackeln auf dem Ladepad stoert nicht")
    b.add(70, plugged: true, at: 300); b.add(71, plugged: true, at: 306); check(b.percent == 70 && b.charging, "Laden wird gezeigt"); for p in stride(from: 70, through: 1, by: -1) { b.add(p, plugged: false, at: 400); check2(abs(b.percent! - p) <= 5, "Anzeige \(b.percent!) statt \(p)") }
    check(b.percent == 5, "folgt bis ganz leer")
    let day: [UInt8] = [0x44, 4, 62, 0, 0x90, 1, 7, 0], u = Usage(Array("USE1".utf8) + [150, 0, 6, 7, 60, 0, 30, 0, 200, 0, 77, 9] + day + [UInt8](repeating: 0, count: 72))
    check(u?.tomorrow == 6 && u?.days == [Usage.Day(day: 1092, minutes: 62, load: 40, mode: 7)] && u?.percent(40) == 6 && u?.todayMinutes == 30 && u?.todayLoad == 20 && Usage([UInt8](repeating: 0, count: 96)) == nil, "Verbrauch lesen")
    // Verschieben: alle Wege gegen eine einfache Rechnung
    for n in 2...5 { for a in 0..<n { for z in 0..<n { for st in 0..<n {
        let l = Lamp(); l.edited.count = n; for i in 0..<n { l.edited.modes[i].level[0] = i * 10 + 5 }; l.edited.startMode = st; l.selected = st; let was = l.edited.modes
        l.dragMode(a, by: 47 * Double(z - a) + 9, pitch: 47); var w = Array(was[0..<n]); let m = w.remove(at: a); w.insert(m, at: z)
        check2(Array(l.edited.modes[0..<n]) == w && l.edited.modes[l.edited.startMode] == was[st] && l.selected == z && l.drag?.at == z, "Verschieben \(a) nach \(z)")
        check2(abs(l.drag!.offset - (z == n - 1 ? 0 : 9)) < 0.01, "Lage beim Ziehen \(l.drag!)"); l.dragMode(a, by: 0, pitch: 47); check2(l.edited.modes == was && l.edited.startMode == st, "zurueckziehen"); l.endDrag(); check2(l.drag == nil, "loslassen")
    } } } }
    print("OK   Modi verschieben: alle 220 Wege, Startmodus wandert mit")
}
func check2(_ ok: Bool, _ what: String) { if !ok { print("FEHLER", what); exit(1) } }
/// Dieselbe Seite in allen Sprachen zeigen; fehlende Uebersetzungen sammeln sich in Lang.missing
func inAll(_ lamp: Lamp, _ name: String, _ pictures: String?) {
    guard let p = pictures else { return }
    for l in Lang.all.map(\.0) where l != "de" { Lang.choice = l; lamp.objectWillChange.send(); snapshot(lamp, p + "/s_\(name)_\(l).png") }
    Lang.choice = "de"; lamp.objectWillChange.send()
}
func testLang() {
    check(Lang.blocks.allSatisfy { $0.count == 5 && $0.allSatisfy { !$0.trimmingCharacters(in: .whitespaces).isEmpty } }, "\(Lang.blocks.count) Texte in 5 Sprachen")
    check(Lang.map.count == Lang.blocks.count, "kein Text doppelt")
    for b in Lang.blocks { for t in b { for v in ["{0}", "{1}", "\n\n", "Firefly-Firmware-{0}.zip"] { check2(t.contains(v) == b[0].contains(v), "Platzhalter \(v) in: \(t)") } } }
    var fest = Mode.channels + Mode.effects + LogLine.names.values; for g in Mode.presets { fest.append(g.0); fest += g.1.map(\.0) }
    for t in fest { _ = tr(t) }; check(Lang.missing.isEmpty, "Muster, Vorlagen, Ereignisse uebersetzt \(Lang.missing)")
    let l = Lamp(), d = UserDefaults(suiteName: "firefly.test")!; d.removePersistentDomain(forName: "firefly.test"); l.store = d; l.language = "fr"; check(tr("Fertig") == "Terminé" && tr("Modus {0}", 3) == "Mode 3", "umschalten")
    Lang.choice = ""; let n = Lamp(); n.store = d; check(n.language == "fr" && Lang.current == "fr", "Sprache bleibt gemerkt"); d.removePersistentDomain(forName: "firefly.test")
}
func testHeard(_ pictures: String?) {
    let ok: [UInt8] = [0xFF, 0xFF, 0x46, 0x46, 0x4C, 0x59, 50, 1]
    check(BLELink.charge(Data(ok)) == Heard(percent: 50, charging: true) && BLELink.charge(nil) == nil && BLELink.charge(Data(ok.dropLast())) == nil, "Lade-Durchsage lesen, wie sie Firmware 11 bis 14 senden")
    for s in 0...255 { var b = ok; b[7] = UInt8(s); check2(BLELink.charge(Data(b)) == (s == 1 || s == 3 ? Heard(percent: 50, charging: true) : s == 2 ? Heard(percent: 50, charging: false) : nil), "Zustand \(s)") }; print("OK   Zustand: 1 und 3 laedt, 2 Licht an, alle anderen 253 abgelehnt")
    for i in [0, 1, 2, 5, 6, 7] { var b = ok; b[i] = 200; check(BLELink.charge(Data(b)) == nil, "falsches Byte \(i) abgelehnt") }
    let l = Lamp(); l.hear(Heard(percent: 50, charging: true)); check(l.heard?.percent == 50 && l.phase != .ready, "Stand ohne Verbindung gemerkt")
    l.hear(Heard(percent: 45, charging: false)); check(l.heard == Heard(percent: 45, charging: false), "vom Ladepad genommen, Licht an")
    if let p = pictures {
        for x in Lang.all.map(\.0) { Lang.choice = x; snapshot(l, p + "/licht_an_\(x).png") }; Lang.choice = "de"; snapshot(l, p + "/licht_an_dunkel.png", dark: true)
        l.hear(Heard(percent: 15, charging: false)); snapshot(l, p + "/licht_an_wenig.png"); l.hear(Heard(percent: 50, charging: true)); snapshot(l, p + "/laedt.png")
    }
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
/// App und Firmware haben dieselbe Version; der Hinweis kommt nur, wenn sie sich unterscheiden
/// Akku-Kurve: ohne Lader darf sie nie steigen
func testCurve(_ pictures: String?) {
    func pts(_ v: [Int]) -> [BatteryHistory.Point] { v.enumerated().map { .init(id: $0, date: Date(timeIntervalSince1970: 1_798_449_000 - Double($0) * 3600), percent: abs($1), charging: $1 < 0) } }      // neuester zuerst, minus = am Lader
    func run(_ v: [Int]) -> [Int] { BatteryHistory.settled(pts(v)).map { $0.charging ? -$0.percent : $0.percent } }
    check(run([85, 85, 85, 79, -79, -98]) == [85, 85, 85, 85, -85, -98], "Knick nach dem Licht verschwindet")
    check(run([60, 70, 80]) == [60, 70, 80] && run([90, -90, 40, 45]) == [90, -90, 40, 45], "Fahren und Laden bleiben, wie sie sind")
    check(run([50, -55, 30, 20]) == [50, -55, 30, 30] && run([]) == [] && run([7]) == [7], "Laden trennt die Abschnitte")
    var gut = true
    for _ in 0..<2000 { let v = (0..<169).map { _ in Int.random(in: 1...100) * (Int.random(in: 0..<8) == 0 ? -1 : 1) }, r = run(v)
        for i in 0..<168 where r[i] > 0 && r[i] > abs(r[i + 1]) { gut = false }
        if zip(v, r).contains(where: { abs($1) < abs($0) || ($0 < 0) != ($1 < 0) }) { gut = false } }
    check(gut, "Zufallswerte: steigt nur am Lader, nie unter den Messwert")
    let t = Date(timeIntervalSince1970: 1_798_400_000)
    func lr(_ i: Int, _ a: Double, _ m: Int, _ mode: Int? = 1) -> LightRun { LightRun(id: i, start: t + a * 3600, end: t + a * 3600 + Double(m) * 60, minutes: m, mode: mode, name: "x") }
    let sicht = LightRun.visible([lr(0, 1, 60), lr(1, -1, 90), lr(2, -5, 60), lr(3, 167.99, 1), lr(4, 200, 9)], from: t, to: t + 168 * 3600)
    check(sicht.map(\.id) == [0, 1, 3] && sicht.allSatisfy { $0.start >= t - 1 && $0.end <= t + 168 * 3600 + 1 && $0.end.timeIntervalSince($0.start) >= 168 * 3600 / 160 - 1 }, "Licht im Diagramm: nur im Bild, schmale Balken sichtbar")
    check(LightRun.numbered([lr(0, 5, 10), lr(1, 1, 10), lr(2, 1.5, 10), lr(3, 9, 10, nil)], gap: 3600).map(\.id) == [1, 0], "Nummern stehen nicht uebereinander")
    func bild(_ f: UInt8, _ m: [Mode]) -> Lamp {
        var c = Config(); for i in m.indices { c.modes[i] = m[i] }; c.count = m.count
        let l = Lamp(); l.live = false; l.phase = .ready; l.got(4, c.bytes); l.got(3, [1, f, 85, 8] + [UInt8](repeating: 0, count: 10))
        let cal = Calendar(identifier: .gregorian), null = cal.date(from: DateComponents(year: 2024, month: 1, day: 1))!
        func b(_ v: Int) -> [UInt8] { [UInt8(v & 255), UInt8(v >> 8)] }
        func at(_ h: Double) -> [UInt8] { let d = Date() - h * 3600; return b(cal.dateComponents([.day], from: null, to: d).day!) + b(cal.component(.hour, from: d) * 60 + cal.component(.minute, from: d)) }
        l.got(5, Array("USE1".utf8) + b(150) + [255, 0] + b(0) + b(0) + b(0) + [60, 3] + [UInt8](repeating: 0, count: 80))
        l.got(5, Array("BAT1".utf8) + [0, 12, 40, 85, 0, 0, 0, 0] + [85, 85, 85, 85, 85, 85, 85, 85, 85, 79, 79 | 128, 98 | 128] + [UInt8](repeating: 255, count: 72))
        if f >= 15 { let k = m.map { UInt8($0.id & 255) }
            let e = at(1.5) + b(25) + [k[1], 1] + (at(4) + b(40) + [k[0], 0]) + (at(4.2) + b(9) + [k[1], 1]) + (at(10.5) + b(15) + [k[0], 0])
            l.got(5, Array("SEG1".utf8) + [0, 66, 11, 0] + e + [UInt8](repeating: 0, count: 88 - e.count)) }
        else { l.got(5, Array("RID1".utf8) + [0, 66, 11, 0] + at(10.5) + b(15) + b(300) + [UInt8](repeating: 0, count: 80)) }
        l.selected = 12; return l
    }
    let zwei = Array(Mode.presets.flatMap { $0.1.map(\.1) }.prefix(2))
    check(bild(15, zwei).lightRuns.map(\.mode) == [2, 1, 2, 1] && bild(14, zwei).lightRuns.map(\.minutes) == [15], "Diagramm kennt Modus (1.15) und Fahrten (14)")
    if let p = pictures { for x in Lang.all.map(\.0) { Lang.choice = x; snapshot(bild(15, zwei), p + "/kurve_\(x).png") }; Lang.choice = "de"; snapshot(bild(14, zwei), p + "/kurve_14.png"); snapshot(bild(15, zwei), p + "/kurve_dunkel.png", dark: true) }
    Lang.choice = "de"; check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
/// Debug-Modus: Messwert -> Volt, Aufzeichnung, Bilder
func testRaw(_ pictures: String?) {
    check(abs(RawSample.volt(896) - 4.2) < 0.001 && abs(RawSample.volt(725) - 3.398) < 0.001, "Messwert in Volt")
    check([(874, false, 100), (853, false, 98), (725, false, 1), (600, false, 1), (836, false, 85), (896, true, 100), (875, true, 98)].allSatisfy { RawSample.percent($0.0, charging: $0.1) == $0.2 }, "Prozent wie in der Firmware")
    func st(_ raw: Int, _ light: Bool = false, _ chg: Bool = false) -> [UInt8] { [1, 14, 85, 8 | (light ? 1 : 0) | (chg ? 2 : 0), 0, 0, UInt8(raw & 255), UInt8(raw >> 8)] + [UInt8](repeating: 0, count: 6) }
    let l = Lamp(), t = Date()
    for (i, r) in [836, 836, 836, 830, 0, 830].enumerated() { l.record(Status(st(r))!, at: t + Double(i)) }
    l.record(Status(st(830))!, at: t + 20); l.record(Status(st(830, true))!, at: t + 21)
    check(l.samples.map(\.raw) == [836, 830, 830, 830] && l.samples.last!.light, "nur neue Werte, 0 zaehlt nicht")
    for i in 0..<12000 { l.record(Status(st(800 + i % 7))!, at: t + 30 + Double(i)) }
    check(l.samples.count <= 9000 && Set(l.samples.map(\.id)).count == l.samples.count, "Speicher begrenzt")
    let zeilen = l.samplesText.split(separator: "\n"); check(zeilen.count == l.samples.count + 1 && zeilen.allSatisfy { $0.split(separator: "\t", omittingEmptySubsequences: false).count == 9 }, "Kopieren: Tabelle"); testMeasured()
    let d = UserDefaults(suiteName: "firefly.test")!; d.removePersistentDomain(forName: "firefly.test")
    let a = Lamp(); a.store = d; let vorher = a.debug; a.debug = true; let b = Lamp(); b.store = d; check(!vorher && b.debug, "Debug-Modus: anfangs aus, bleibt gemerkt"); d.removePersistentDomain(forName: "firefly.test")
    func bild(_ page: Int, fw: UInt8 = 16) -> Lamp { let l = Lamp(); l.live = false; l.phase = .ready; l.got(4, Config().bytes)
        for i in 0..<180 { l.record(Status(st(i < 60 ? 845 - i / 30 : i < 120 ? 822 - i / 20 : min(840, 826 + (i - 120) / 4), (60..<120).contains(i)))!, at: Date() - Double(180 - i) * 10) }
        var s = st(840); s[1] = fw; l.got(3, s); if fw >= 16 { l.got(5, mes1([840, 841, 839, 840, 840, 842, 842, 841, 842, 843, 842, 4])) }; l.debug = true; l.selected = page; return l }
    for x in Lang.all.map(\.0) { Lang.choice = x; if let p = pictures { snapshot(bild(12), p + "/roh_\(x).png", height: 1500); snapshot(bild(11), p + "/roh_lampe_\(x).png") } else { snapshot(bild(12), NSTemporaryDirectory() + "roh.png"); snapshot(bild(11), NSTemporaryDirectory() + "roh.png") } }
    if let p = pictures { Lang.choice = "fr"; snapshot(bild(12), p + "/roh_schmal_fr.png", width: 760, height: 1600); Lang.choice = "de"; snapshot(bild(12), p + "/roh_dunkel_de.png", dark: true, height: 1500); snapshot(bild(12, fw: 14), p + "/roh_fw14_de.png", height: 1500) }
    Lang.choice = "de"; check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
func mes1(_ v: [Int]) -> [UInt8] { let d = Array("MES1".utf8) + v.flatMap { [UInt8($0 & 255), UInt8($0 >> 8)] }; return d + [UInt8](repeating: 0, count: 96 - d.count) }
/// Rechenweg und Ansicht 19, ohne Simulator
func testMeasured() {
    check((500...1023).allSatisfy { r in abs(RawSample.pin(r) * 4 - RawSample.volt(r)) < 1e-12 } && abs(RawSample.pin(836) - 0.9797) < 0.0001 && abs(RawSample.volt(1) - 0.0046875) < 1e-9 && RawSample.text(RawSample.volt(725)) == "3,40 V" && RawSample.text(RawSample.volt(853)) == "4,00 V" && RawSample.text(RawSample.volt(896)) == "4,20 V", "Rechenweg: Pin x 4, Zahlen im Text stimmen")
    let v = [836, 835, 837, 836, 836, 838, 838, 837, 0, 0, 0, 70], m = Measured(mes1(v))!
    check(m.raw == 836 && m.single == [835, 837, 836, 836] && m.rest == 838 && m.latest == [838, 837] && m.age == 70, "Ansicht 19 gelesen, leere Plaetze weg")
    check(Measured(mes1([Int](repeating: 0, count: 12)))?.rest == nil && Measured(Array(mes1(v).dropLast())) == nil && Measured(Array("NAM1".utf8) + [UInt8](repeating: 0, count: 92)) == nil && Measured(mes1([2000] + v.dropFirst())) == nil, "Ansicht 19: unbekannt, zu kurz, fremd, unmoeglich")
    func lamp(_ f: UInt8) -> (Lamp, FakeLink) { let l = Lamp(), k = FakeLink(l, f); l.link = k; l.live = false; l.phase = .ready; l.got(4, Config().bytes); status(l, f); ruhe(); k.sent = []; return (l, k) }
    func status(_ l: Lamp, _ f: UInt8, raw: Int = 836) { l.got(3, [1, f, 80, 8, 0, 0, UInt8(raw & 255), UInt8(raw >> 8)] + [UInt8](repeating: 0, count: 6)) }
    func ruhe() { RunLoop.main.run(until: Date().addingTimeInterval(0.15)) }
    let (l, k) = lamp(16)
    status(l, 16); l.debug = true; status(l, 16); l.selected = 11; status(l, 16); ruhe(); check(k.sent.isEmpty, "ohne offene Seite oder Debug-Modus fragt die App nicht")
    l.selected = 12; status(l, 16); ruhe(); status(l, 16); ruhe(); check(k.sent == [[0x35, 19]], "offen: einmal gefragt, dann 10 s Pause")
    l.got(5, mes1(v)); check(l.samples.last?.rest == 838 && l.samplesText.split(separator: "\n").last!.hasSuffix("\t0,9797\t838\t3,928"), "Ruhewert steht in der Tabelle")
    l.measuredAsked = Date() - 11; status(l, 16); ruhe(); check(k.sent.count == 2, "nach 10 s wieder")
    k.sent = []; l.measuredAsked = .distantPast; l.edited.autoOff = 30; l.save(); status(l, 16); check(!k.sent.contains([0x35, 19]) && l.saving, "waehrend des Speicherns fragt die App nicht"); ruhe()
    l.connected(); check(l.measured == nil, "nach neuem Verbinden zuerst leer")
    let (a, ka) = lamp(15); a.debug = true; a.selected = 12; status(a, 15); ruhe(); check(ka.sent.isEmpty && !a.hasMeasured, "Firmware 1.15: keine Frage nach Ansicht 19")
}
/// Modi sichern und laden, ohne Dateidialog und ohne Simulator
func testShare(_ pictures: String?) {
    let dir = FileManager.default.temporaryDirectory.appendingPathComponent("firefly-test-" + UUID().uuidString); try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true); defer { try? FileManager.default.removeItem(at: dir) }
    func modi(_ n: Int, _ von: Int = 0) -> [Mode] { (von..<(von + n)).map { i in var m = Mode(level: [10 + i, 0, 100, 20, 0]); for k in 0..<5 { m.setEffect(k, (i + k * 3) % 11); m.setSpeed(k, 5 + i * 31 + k); m.phase[k] = (i * 5 + k) % 16 }; return m } }
    func lampe(_ m: [Mode], start: Int = 0) -> (Lamp, FakeLink) { var c = Config(); c.count = m.count; c.startMode = start; c.trigger = 1; c.days = 31; c.autoOff = 60; for (i, x) in m.enumerated() { c.modes[i] = x }; let l = Lamp(), k = FakeLink(l, 15); l.link = k; l.live = false; l.phase = .ready; l.got(4, c.bytes); return (l, k) }
    func fehler(_ d: Data) -> String? { do { _ = try ModeFile.read(d); return nil } catch { return (error as? ModeFileError)?.text ?? "?" } }
    func rest(_ a: Config, _ b: Config) -> Bool { var x = a, y = b; x.modes = y.modes; x.count = y.count; x.startMode = 0; y.startMode = 0; return x == y }

    check(ModeFile.effects.count == Mode.effects.count && Set(ModeFile.effects).count == 11 && ModeFile.leds.count == 5 && Mode.fast == [5, 5, 5, 5, 10, 5, 16, 5, 10, 5, 5], "Namen vollstaendig, Grenzen wie in der Firmware")
    var n = 0
    for f in 0..<11 { for s in [Mode.fast[f], 16, 160] { for p in [0, 15] { for l in [0, 1, 100] { var m = Mode(level: [l, 0, 0, l, 0], fx: Array(repeating: f, count: 5), phase: Array(repeating: p, count: 5)); m.speed = Array(repeating: max(s, Mode.fast[f]), count: 5); check2((try? ModeFile.read(ModeFile.write([m]))) == [m], "hin und zurueck \(m)"); n += 1 } } } }
    for g in Mode.presets { for p in g.1 { check2((try? ModeFile.read(ModeFile.write([p.1]))) == [p.1], "Vorlage " + p.0); n += 1 } }
    for z in 1...5 { check2((try? ModeFile.read(ModeFile.write(modi(z)))) == modi(z), "\(z) Modi") }; check(true, "hin und zurueck gleich: \(n) einzelne Modi, 1 bis 5 zusammen")
    let gut = ModeFile.write(modi(2)), text = String(decoding: gut, as: UTF8.self); Lang.choice = "it"; check(ModeFile.write(modi(2)) == gut, "Datei haengt nicht von der Sprache ab"); Lang.choice = "de"
    let json = try! JSONSerialization.jsonObject(with: gut) as! [String: Any], modus = (json["modi"] as! [[String: Any]])[0], led = (modus["leds"] as! [String: [String: Any]])["weiss"]!
    check(Set(json.keys) == ["format", "version", "modi"] && Set(modus.keys) == ["leds"] && Set(led.keys) == ["helligkeit_prozent", "muster", "tempo_16tel_sekunden", "versatz_16tel"] && gut.count < 4096, "nur Licht-Modi in der Datei, \(gut.count) Bytes")

    func tausche(_ a: String, _ b: String) -> Data { let r = text.range(of: a)!; return Data(text.replacingCharacters(in: r, with: b).utf8) }
    let h = "\"helligkeit_prozent\": 10", t = "\"tempo_16tel_sekunden\": 5", v = "\"versatz_16tel\": 0", mu = "\"muster\": \"dauer\""
    let faelle: [(String, Data, String)] = [
        ("leer", Data(), "keine Datei mit"), ("Text", Data("hallo".utf8), "keine Datei mit"), ("abgeschnitten", gut.prefix(gut.count / 2), "keine Datei mit"), ("Zufall", Data((0..<3000).map { _ in UInt8.random(in: 0...255) }), "keine Datei mit"),
        ("nur Liste", Data("[1,2]".utf8), "keine Datei mit"), ("fremdes JSON", Data("{\"name\":\"x\"}".utf8), "keine Datei mit"), ("falsche Kennung", tausche("firefly-modi", "firefly-plan"), "keine Datei mit"), ("tief verschachtelt", Data((String(repeating: "[", count: 30000) + String(repeating: "]", count: 30000)).utf8), "keine Datei mit"),
        ("riesig", gut + Data(repeating: 32, count: 70000), "zu groß"), ("Version 2", tausche("\"version\": 1", "\"version\": 2"), "neueren App"), ("Version 0", tausche("\"version\": 1", "\"version\": 0"), "keine Datei mit"), ("Version true", tausche("\"version\": 1", "\"version\": true"), "keine Datei mit"),
        ("0 Modi", ModeFile.write([]), "1 bis 5"), ("6 Modi", ModeFile.write(modi(6)), "1 bis 5"), ("Modi kein Feld", Data("{\"format\":\"firefly-modi\",\"version\":1,\"modi\":3}".utf8), "1 bis 5"),
        ("LED fehlt", tausche("\"ring-gelb\"", "\"ring-blau\""), "fünf LEDs"), ("Modus ist eine Zahl", Data("{\"format\":\"firefly-modi\",\"version\":1,\"modi\":[3]}".utf8), "fünf LEDs"),
        ("Helligkeit 101", tausche(h, "\"helligkeit_prozent\": 101"), "zwischen 0 und 100"), ("Helligkeit -1", tausche(h, "\"helligkeit_prozent\": -1"), "zwischen 0 und 100"), ("Helligkeit riesig", tausche(h, "\"helligkeit_prozent\": 1e300"), "ganze Zahl"), ("Helligkeit 10,5", tausche(h, "\"helligkeit_prozent\": 10.5"), "ganze Zahl"),
        ("Helligkeit true", tausche(h, "\"helligkeit_prozent\": true"), "ganze Zahl"), ("Helligkeit Text", tausche(h, "\"helligkeit_prozent\": \"10\""), "ganze Zahl"), ("Helligkeit null", tausche(h, "\"helligkeit_prozent\": null"), "ganze Zahl"), ("Helligkeit fehlt", tausche(h, "\"x\": 10"), "ganze Zahl"),
        ("Tempo 161", tausche(t, "\"tempo_16tel_sekunden\": 161"), "zwischen 5 und 160"), ("Tempo 4 bei Dauerlicht", tausche(t, "\"tempo_16tel_sekunden\": 4"), "zwischen 5 und 160"), ("Tempo -3", tausche(t, "\"tempo_16tel_sekunden\": -3"), "zwischen 5 und 160"), ("Versatz 16", tausche(v, "\"versatz_16tel\": 16"), "zwischen 0 und 15"), ("Versatz -1", tausche(v, "\"versatz_16tel\": -1"), "zwischen 0 und 15"),
        ("Muster unbekannt", tausche(mu, "\"muster\": \"strobo\""), "„strobo“"), ("Muster als Zahl", tausche(mu, "\"muster\": 3"), "ganze Zahl")]
    for (name, d, w) in faelle { let f = fehler(d); check2(f?.contains(w) == true, "\(name): \(f ?? "angenommen!")") }; check(true, "\(faelle.count) kaputte und fremde Dateien abgelehnt, jede mit passender Meldung")
    for f in 1..<11 { for s in [0, Mode.fast[f] - 1] { let d = tausche(mu, "\"muster\": \"\(ModeFile.effects[f])\""), z = String(decoding: d, as: UTF8.self).replacingOccurrences(of: t + ",", with: "\"tempo_16tel_sekunden\": \(s),"); check2(fehler(Data(z.utf8))?.contains("zu schnell") == true, "zu schnell: \(ModeFile.effects[f]) \(s)") } }; check(true, "zu schnelle Muster abgelehnt, auch bei Tempo 0")
    let boese = ModeFile.clean("a\u{202E}b\nc\u{0}d\u{1B}[31m" + String(repeating: "x\u{301}", count: 5000)); check(boese.hasPrefix("abcd[31m") && boese.unicodeScalars.count <= 41 && boese.unicodeScalars.allSatisfy { $0.value >= 32 && $0.value != 0x202E }, "Text aus der Datei: ohne Steuerzeichen, gekuerzt")
    let f0 = fehler(tausche(mu, "\"muster\": \"\\u202e\\n" + String(repeating: "y", count: 9000) + "\""))!; check(f0.count < 120 && !f0.contains("\n") && !f0.contains("\u{202E}"), "Meldung bleibt kurz")
    for _ in 0..<3000 { var b = [UInt8](gut); for _ in 0..<Int.random(in: 1...3) { b[Int.random(in: 0..<b.count)] = UInt8.random(in: 0...255) }; if let m = try? ModeFile.read(Data(b)) { check2((1...5).contains(m.count) && m.allSatisfy { x in Mode(x.bytes) == x && (0..<5).allSatisfy { x.speed[$0] >= Mode.fast[x.fx[$0]] && x.speed[$0] <= 160 } }, "Zufall: nur Gueltiges kommt durch") } }; check(true, "3000 zufaellig veraenderte Dateien: kein Absturz, nur Gueltiges kommt durch")

    // Dateien: sichern, was zu sehen ist; laden aendert erst nach der Auswahl etwas
    let (l, k) = lampe(modi(3), start: 1), u = dir.appendingPathComponent("modi.json"), vorher = l.edited
    l.edited.modes[2].level[0] = 77; let sicht = l.edited; l.storeFile(l.modeData()!, u); check(l.changed && !l.failed && (try? ModeFile.read(u)) == Array(sicht.modes[0..<3]) && l.edited == sicht, "alle Modi gesichert, auch die ungespeicherte Aenderung")
    let eins = dir.appendingPathComponent("eins.json"); l.storeFile(l.modeData(2)!, eins); check((try? ModeFile.read(eins)) == [sicht.modes[2]] && l.modeData(3) == nil && l.modeData(-1) == nil, "ein Modus gesichert")
    l.storeFile(l.modeData()!, dir.appendingPathComponent("fehlt/x.json")); check(l.failed, "Sichern fehlgeschlagen: Meldung"); l.discard(); check(l.edited == vorher, "zurueck")
    let kaputt = dir.appendingPathComponent("kaputt.json"); try! Data("{".utf8).write(to: kaputt); let gross = dir.appendingPathComponent("gross.json"); try! Data(repeating: 32, count: 5_000_000).write(to: gross); let leer = dir.appendingPathComponent("leer.json"); try! Data().write(to: leer); let weg = dir.appendingPathComponent("weg.json")
    let rohr = dir.appendingPathComponent("rohr.json"); mkfifo(rohr.path, 0o600)
    for x in [kaputt, gross, leer, weg, dir, rohr, URL(fileURLWithPath: "/dev/zero")] { l.openFile(x); if case .problem? = l.incoming {} else { check(false, "abgelehnt: \(x.lastPathComponent)") }; l.take(replace: true); check2(l.edited == vorher && !l.changed, "nichts geaendert") }; l.incoming = nil; check(true, "kaputt, riesig, leer, weg, Ordner, Leitung, Geraet: abgelehnt, nichts geaendert")

    l.openFile(eins); check(l.incoming == .modes([sicht.modes[2]], file: "eins.json") && l.edited == vorher && k.sent.isEmpty, "Laden zeigt erst die Vorschau")
    l.take(replace: false); check(l.edited.count == 4 && l.edited.modes[0..<3] == vorher.modes[0..<3] && l.edited.modes[3] == sicht.modes[2] && l.edited.startMode == 1 && l.selected == 3 && l.incoming == nil && rest(l.edited, vorher), "Dazu: hinten angehaengt, Startmodus bleibt")
    check(l.changed && l.saved == vorher && k.sent.isEmpty, "auf die Lampe geht dabei nichts"); l.discard(); check(l.edited == vorher && l.selected == 0, "Verwerfen holt alles zurueck")
    let (voll, _) = lampe(modi(5), start: 4), v5 = voll.edited; voll.openFile(eins); voll.take(replace: false); check(voll.edited == v5 && voll.incoming != nil, "5 Modi voll: Dazu geht nicht")
    voll.selected = 4; voll.take(replace: true); check(voll.edited.count == 1 && voll.edited.modes[0] == sicht.modes[2] && voll.edited.modes[1...].allSatisfy { $0 == Mode() } && voll.edited.startMode == 0 && voll.selected == 0 && rest(voll.edited, v5), "Ersetzen geht: Startmodus 1, Zeiten und Ausloeser bleiben")
    let (drei, _) = lampe(modi(3)), d3 = drei.edited; drei.openFile(u); check2(!drei.fits(modi(3)), "Platz"); drei.take(replace: false); check(drei.edited == d3, "3 + 3 passt nicht"); drei.incoming = .modes(modi(2, 7), file: "x"); drei.take(replace: false); check(drei.edited.count == 5, "3 + 2 passt genau")
    let (s, _) = lampe(modi(3), start: 1); s.incoming = .modes([modi(1, 9)[0], modi(3)[2], modi(3)[1]], file: "x"); s.take(replace: true); check(s.edited.startMode == 2, "Startmodus wandert mit, wenn er dabei ist"); s.selected = 10; s.incoming = .modes(modi(1), file: "x"); s.take(replace: true); check(s.edited.startMode == 0 && s.selected == 0 && Config(s.edited.bytes) == s.edited, "sonst der erste; Ergebnis ist fuer die Lampe gueltig")
    s.phase = .searching; let s0 = s.edited; s.incoming = .modes(modi(2), file: "x"); s.take(replace: true); check(s.edited == s0, "ohne Verbindung nichts uebernehmen")

    // Bilder: Menue in der Liste, Vorschau, Fehler
    func blatt(_ l: Lamp, _ name: String, dark: Bool = false) {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 470, height: 300), styleMask: [.titled], backing: .buffered, defer: false), h = NSHostingView(rootView: IncomingView(lamp: l).background(Color(nsColor: .windowBackgroundColor)))
        w.appearance = NSAppearance(named: dark ? .darkAqua : .aqua); w.contentView = h; w.setContentSize(h.fittingSize); h.layoutSubtreeIfNeeded(); RunLoop.main.run(until: Date().addingTimeInterval(0.3))
        let r = h.bitmapImageRepForCachingDisplay(in: h.bounds)!; h.cacheDisplay(in: h.bounds, to: r)
        if let p = pictures { let f = p + "/\(name).png"; try! r.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: f)); print("Bild:", f) }
    }
    let zeig = [Mode.presets[0].1[0].1, Mode(level: [30, 60, 60, 20, 90], fx: [3, 8, 8, 2, 9], speed: 20), Mode()]
    for x in Lang.all.map(\.0) {
        Lang.choice = x
        let (a, _) = lampe(modi(2)), (b, _) = lampe(modi(5)); if let p = pictures { snapshot(a, p + "/teilen_liste_\(x).png") }
        a.incoming = .modes(zeig, file: "Modi von der Tour.json"); blatt(a, "teilen_vorschau_\(x)"); b.incoming = .modes(zeig, file: "Modi.json"); blatt(b, "teilen_voll_\(x)")
        for (n, d, _) in faelle { b.incoming = .problem(fehler(d)!, file: n) }; b.incoming = .problem(fehler(tausche(mu, "\"muster\": \"strobo\""))!, file: "x.json"); blatt(b, "teilen_fehler_\(x)")
        for t in ["Alle Modi sichern …", "Diesen Modus sichern …", "Modi laden …", "Modi", "Modi als Datei sichern oder laden", "{0}: Das Muster ist zu schnell. Schnelles Blitzen kann Anfälle auslösen.", "Die Datei lässt sich nicht lesen."] { _ = tr(t) }
    }
    Lang.choice = "de"; let (a, _) = lampe(modi(5)); a.incoming = .modes(zeig, file: "Modi.json"); blatt(a, "teilen_vorschau_dunkel", dark: true); a.incoming = nil; if let p = pictures { snapshot(a, p + "/teilen_liste_dunkel.png", dark: true, width: 760) }
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)"); print("ALLE OK")
}
func testVersion(_ pictures: String?) {
    let app = Lamp.appVersion, teile = app.split(separator: "."), n = Int(teile.count > 1 ? teile[1] : "") ?? 0
    check(teile.first == "1" && n >= 15 && app == Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String, "Version \(app) steht in der App")
    check([8, 13, 14, 15, 16].map(Lamp.firmwareName) == ["8", "13", "14", "1.15", "1.16"] && Lamp.firmwareName(n) == app, "Namen der Firmware")
    func lamp(_ f: Int) -> Lamp { let l = Lamp(); l.live = false; l.phase = .ready; l.got(4, Config().bytes); l.got(3, [1, UInt8(f), 62, 8] + [UInt8](repeating: 0, count: 10)); l.selected = 11; return l }
    check(Lamp().gap == nil && lamp(n).gap == nil, "gleich: kein Hinweis")
    for f in 8..<n { let l = lamp(f); check2(l.gap == .firmwareOlder && !l.oldFirmware && l.canSleep == (f >= 9), "Firmware \(f)") }; check(lamp(14).gap == .firmwareOlder && !lamp(14).hasModeUse && lamp(14).hasRides, "Firmware 14: Update empfohlen, alles andere geht weiter")
    check(lamp(n + 1).gap == .firmwareNewer && lamp(n + 1).hasModeUse, "Firmware \(Lamp.firmwareName(n + 1)): neuere App holen")
    for x in Lang.all.map(\.0) {
        Lang.choice = x
        for t in ["Dafür braucht die Lampe Firmware {0} (Firefly-Firmware-{0}.zip).", "Diese App braucht Firmware {0}. Klicke auf „Update-Modus“ und lade dann Firefly-Firmware-{0}.zip mit nRF Connect auf die Lampe.", "Für deine Lampe gibt es Firmware {0} (Firefly-Firmware-{0}.zip). Das Update ist empfohlen, aber kein Muss: Alles, was die Lampe jetzt kann, geht weiter."] {
            let s = tr(t, app); check2(s.contains("Firefly-Firmware-\(app).zip") && s.lowercased().contains("firmware \(app)") && !s.contains("{"), "Text \(x): \(s)")
        }
        if let p = pictures { snapshot(lamp(n), p + "/version_gleich_\(x).png"); snapshot(lamp(14), p + "/version_aelter_\(x).png"); snapshot(lamp(n + 1), p + "/version_neuer_\(x).png") }
    }
    Lang.choice = "de"; check(Lang.missing.isEmpty, "Texte nennen \(app), alles uebersetzt \(Lang.missing)")
    if let p = pictures { snapshot(lamp(14), p + "/version_aelter_dunkel.png", dark: true); let l = lamp(7); snapshot(l, p + "/version_sehr_alt.png") }
}
/// Seite "Verbrauch" mit erfundenen Daten, ohne Simulator
final class FakeLink: Link {          // nimmt jeden Befehl an und schreibt ihn auf
    let lamp: Lamp, firmware: UInt8; var sent: [[UInt8]] = []
    init(_ l: Lamp, _ f: UInt8) { lamp = l; firmware = f }
    func write(_ d: [UInt8]) { sent.append(d); DispatchQueue.main.async { self.lamp.written(ok: true); self.lamp.got(3, [1, self.firmware, 62, 8] + [UInt8](repeating: 0, count: 8) + [d[0], 1]) } }
    func read(_ what: Int) {}
}
func testUse(_ pictures: String?) {
    let c = Calendar(identifier: .gregorian), heute = c.dateComponents([.day], from: c.date(from: DateComponents(year: 2024, month: 1, day: 1))!, to: c.startOfDay(for: Date())).day!
    func zwei(_ v: Int) -> [UInt8] { [UInt8(v & 255), UInt8(v >> 8)] }
    func voll(_ d: [UInt8]) -> [UInt8] { d + [UInt8](repeating: 0, count: 96 - d.count) }
    func use1(_ rate: Int, _ learned: UInt8) -> [UInt8] { var d = Array("USE1".utf8) + zwei(rate); d += [3, 0, 20, 0, 0, 0, 0, 0, learned, 30]; return voll(d) }
    func mod1(_ e: [(id: Int, min: Int, mm: Int, mu: Int)]) -> [UInt8] { var d = Array("MOD1".utf8) + [6, 14, 0, 0]; for x in e { for v in [x.id, heute, 450, x.min, x.mm, x.mu, 0] { d += zwei(v) } }; return voll(d) }
    func seg1(_ p: Int, _ e: [(day: Int, at: Int, min: Int, id: Int, slot: Int)]) -> [UInt8] { var d = Array("SEG1".utf8) + [UInt8(p), 66, 11, 0]; for x in e { for v in [x.day, x.at, x.min, x.id & 255 | x.slot << 8] { d += zwei(v) } }; return voll(d) }
    func fast(_ a: Double?, _ b: Double) -> Bool { a.map { abs($0 - b) < 1e-9 } == true }
    // Mittlere Helligkeit von Hand gerechnet
    let m = [Mode(level: [20, 0, 0, 20, 0]), Mode.presets[0].1[0].1, Mode(level: [0, 40, 40, 40, 0]), Mode(level: [80, 0, 0, 20, 0], fx: [3, 0, 0, 0, 0], speed: 16), Mode(level: [5, 0, 0, 0, 0])]
    check(zip(m, [40, 92, 120, 30, 5]).allSatisfy { fast($0.load, $1) } && Mode().load == 0, "mittlere Helligkeit: \(m.map(\.load))")
    check(fast(Mode(level: [0, 100, 0, 100, 100]).load, 80) && fast(Mode(level: [0, 0, 0, 0, 100], fx: [0, 0, 0, 0, 1], speed: 8).load, 50), "Grenze der Lampe zaehlt mit")
    for f in 0..<11 { for v in [5, 7, 16, 33, 160] { var x = Mode(level: [70, 0, 0, 0, 0]); x.setEffect(0, f); x.setSpeed(0, v); let n = x.speed[0] * 2, einmal = x.load; x.phase[0] = 5; check2(fast(x.load, einmal) && fast(einmal, Double((n * 3..<n * 5).reduce(0) { $0 + x.now(0, $1) }) / Double(2 * n)), "Muster \(f), Tempo \(v)") } }
    print("OK   alle 11 Muster: Mittel ueber einen Durchlauf stimmt, Versatz aendert nichts")
    check(Need.about(0) == "unter 10 min" && Need.about(0.5) == "etwa 30 min" && Need.about(1.7) == "etwa 1 h 40 min" && Need.about(2.99) == "etwa 3 h" && Need.about(12.7) == "etwa 13 h" && Need.about(101) == "über 100 h", "Zeiten in Worten")
    check(Need(perHour: 6.4, measured: false).text == "etwa 6\u{A0}% pro Stunde" && Need(perHour: 0.75, measured: false).text == "etwa 0,8\u{A0}% pro Stunde" && Need(perHour: 0.001, measured: false).text == "etwa 0,1\u{A0}% pro Stunde", "Verbrauch in Worten")
    // Erst ab Firmware 1.15 fragt die App danach
    for f in [14, 15] {
        let l = Lamp(), k = FakeLink(l, UInt8(f)); l.live = false; l.link = k; l.phase = .ready; l.got(4, Config().bytes); l.got(3, [1, UInt8(f), 62, 8] + [UInt8](repeating: 0, count: 10))
        func ruhe() -> [UInt8] { var n = -1; while n != k.sent.count { n = k.sent.count; RunLoop.main.run(until: Date().addingTimeInterval(0.05)) }; let r = k.sent.filter { $0[0] == 0x35 }.map { $0[1] }; k.sent = []; return r }
        let beim = ruhe(); l.readModeUse(); let seite = ruhe()
        check(l.hasModeUse == (f == 15) && beim == (f == 15 ? [1, 10] : [1]) && seite == (f == 15 ? [1, 11, 12, 13, 14, 15, 16, 10] : []) && !l.failed, "Firmware \(Lamp.firmwareName(f)): beim Verbinden \(beim), auf der Seite \(seite)")
    }
    var k = Config(); k.count = 5; k.modes = m
    var links: [FakeLink] = []; defer { links = [] }
    func lamp() -> Lamp { let l = Lamp(), f = FakeLink(l, 15); links.append(f); l.link = f; l.live = false; l.phase = .ready; l.got(4, k.bytes); l.got(3, [1, 15, 62, 8] + [UInt8](repeating: 0, count: 10)); l.selected = 14; return l }
    func bilder(_ l: Lamp, _ name: String, _ h: CGFloat) { guard let p = pictures else { return }; for x in Lang.all.map(\.0) { Lang.choice = x; snapshot(l, p + "/\(name)_\(x).png", height: h); if h > 1000 { snapshot(l, p + "/\(name)_schmal_\(x).png", width: 760, height: h) } }; Lang.choice = "de" }
    // Noch nichts gelernt, noch nie gefahren
    let neu = lamp(); check(neu.modeRows.allSatisfy { $0.need == nil && $0.mark == nil } && neu.modeRuns.isEmpty, "am Anfang keine Zahlen"); neu.got(5, use1(150, 0)); neu.got(5, mod1([])); neu.got(5, seg1(0, []))
    check(neu.roughNeed && neu.modeRuns.isEmpty && neu.modeStats.isEmpty && neu.modeRows.allSatisfy { $0.need?.measured == false && $0.stat == nil }, "leer: alles geschaetzt und als grob gekennzeichnet"); bilder(neu, "verbrauch_leer", 860)
    // Geschaetzt und gemessen
    let l = lamp(); l.got(5, use1(150, 90))
    var r = l.modeRows; check(zip(r, [6, 13.8, 18, 4.5, 0.75]).allSatisfy { fast($0.need?.perHour, $1) }, "geschaetzt: \(r.map { $0.need!.text })")
    check(r.map(\.mark) == [nil, nil, .most, nil, .least] && r[2].bar == 1 && fast(r[0].bar, 1.0 / 3) && fast(r[4].bar, 0.75 / 18), "sparsamster und hungrigster Modus, Balken passen dazu")
    check(r[0].need!.time(from: 100) == "etwa 16 h" && r[0].need!.time(from: 62) == "etwa 10 h" && r[0].need!.time(from: 3) == "unter 10 min" && r[4].need!.time(from: 100) == "über 100 h", "Laufzeiten")
    let alt = 0x1234
    l.got(5, mod1([(m[1].id, 700, 120, 240), (m[0].id, 200, 60, 50), (m[2].id, 95, 59, 200), (alt, 400, 300, 600), (m[3].id, 30, 90, 49)]))
    r = l.modeRows; check(l.modeStats.count == 5 && r.map { $0.need!.measured } == [true, true, false, false, false] && fast(r[1].need?.perHour, 12) && fast(r[0].need?.perHour, 5) && !l.roughNeed, "gemessen erst ab 1 h und 5 % Akku")
    check(r.map { $0.stat?.minutes } == [200, 700, 95, 30, nil], "Zeit je Modus")
    let D = 0x1000, W = 0x800, U = 0x2000
    l.got(5, seg1(0, [(heute, 965 | W, 12, m[1].id, 1), (heute, 960 | W, 5, m[0].id, 0), (heute, 452 | W, 18, m[1].id, 1), (heute - 1, 1130, 64, m[2].id, 2), (heute - 2, 450, 60, alt, 3), (heute - 3, 1210 | D, 95, m[1].id, 1), (0, 0, 12, m[0].id, 0), (77, 451 | U, 9, m[3].id, 3), (heute - 6, 451 | W, 17, 0x77, 1), (heute - 7, 0, 1, m[4].id, 4), (heute - 8, 1439, 200, m[0].id, 0)]))
    let z = l.modeRuns; check(z.count == 11 && z.map { l.mode(of: $0)?.index } == [1, 0, 1, 2, nil, 1, 0, 3, nil, 4, 0], "Modus zu jedem Eintrag, geloeschte als frueherer Modus")
    check(z.map(\.dimmed).firstIndex(of: true) == 5 && z[6].date == nil && z[7].date == nil && z[9].minute == 0 && z[9].date != nil, "gedimmt und Zeit unbekannt")
    check(z.map { l.cost($0) } == [3, 1, 4, 20, 12, 19, 1, 1, nil, 1, 17], "Akku je Eintrag: \(z.map { l.cost($0).map(String.init) ?? "–" })")
    let x = c.dateComponents([.hour, .minute], from: z[0].date!); check(x.hour == 16 && x.minute == 5 && c.isDateInToday(z[0].date!), "Uhrzeit")
    l.got(5, seg1(1, [(heute - 11, 450, 18, m[0].id, 0)])); check(l.modeRuns.count == 12 && l.modeRuns[11].id == 11, "zweite Seite angehaengt"); l.got(5, seg1(1, [])); check(l.modeRuns.count == 11, "Seite ersetzt")
    // Falsche Formate aendern nichts und landen nicht im Protokoll
    let log = l.log, st = l.modeStats
    for (o, i, v) in [(true, 4, 7), (true, 5, 8), (true, 0, 0x4E), (false, 4, 6), (false, 5, 55), (false, 6, 12), (false, 3, 0x32)] as [(Bool, Int, UInt8)] { var b = o ? mod1([(1, 5, 0, 0)]) : seg1(0, []); b[i] = v; l.got(5, b); check2(l.modeStats == st && l.modeRuns == z && l.log == log, "falsches Byte \(i)") }
    l.got(5, Array(mod1([]).dropLast())); l.got(5, Array(seg1(0, []).prefix(20))); l.got(5, []); check(l.modeStats == st && l.modeRuns == z && ModeStat.parse([]) == nil && ModeRun.parse([]) == nil, "falsche Formate abgelehnt")
    if let p = pictures { snapshot(l, p + "/verbrauch.png"); snapshot(l, p + "/verbrauch_dunkel.png", dark: true, height: 1180); l.selected = 1 }; bilder(l, "modus_verbrauch", 660); l.selected = 14; bilder(l, "verbrauch", 1180)
    // Ungespeicherte Aenderung: Zahl folgt sofort, die Liste kennt den Modus weiter
    l.edited.modes[1].level[1] = 0; l.edited.modes[1].level[2] = 0; r = l.modeRows
    check(l.changed && fast(r[1].need?.perHour, 3) && r[1].need?.measured == false && r[1].stat == nil && l.mode(of: z[0])?.index == 1 && l.cost(z[0]) == 3, "Aenderung wirkt sofort, alte Eintraege bleiben Modus 2"); if let p = pictures { snapshot(l, p + "/verbrauch_geaendert.png") }
    l.discard(); l.moveMode(1, to: 0); check(l.mode(of: z[0])?.index == 0 && l.mode(of: z[1])?.index == 1 && l.modeRows[0].need?.measured == true, "Verschieben: Eintraege und Messung wandern mit")
    l.discard(); l.removeMode(2); check(l.mode(of: z[3]) == nil && l.mode(of: z[7])?.index == 2, "geloescht: frueherer Modus"); l.discard()
    l.edited.modes[3] = Mode(); check(l.modeRows[3].need == nil && l.modeRows[3].bar == 0 && l.modeRows[2].mark == .most, "Modus ohne Licht: keine Zahl"); if let p = pictures { snapshot(l, p + "/verbrauch_ohne_licht.png") }
    l.discard(); l.edited.count = 1; check(l.modeRows[0].mark == nil && l.modeRows[0].bar == 1, "ein Modus allein bekommt keine Marke"); l.edited.count = 2; l.edited.modes[1] = l.edited.modes[0]; check(l.modeRows.allSatisfy { $0.mark == nil }, "gleich viel: keine Marke")
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
/// Spielt eine Lampe mit Funk-Empfang (Abschnitt 5 im Vertrag), ohne Simulator
final class FakeRadio: Link {
    let lamp: Lamp, firmware: UInt8; var sent: [[UInt8]] = [], knows = true, silent = false, refuse: Set<UInt8> = [], other: [UInt8]?
    var view = Array("LMM1".utf8) + [UInt8](repeating: 0, count: 92)
    init(_ l: Lamp, _ f: UInt8 = 15) { lamp = l; firmware = f }
    func write(_ d: [UInt8]) {
        sent.append(d)
        DispatchQueue.main.async { self.lamp.written(ok: true); if !self.silent { self.lamp.got(3, [1, self.firmware, 62, 8] + [UInt8](repeating: 0, count: 8) + [d[0], self.act(d) ? 1 : 0]) } }
    }
    private func act(_ d: [UInt8]) -> Bool {
        if refuse.contains(d[0]) { return false }
        switch d[0] {
        case 0x35: return d[1] != 17 || knows
        case 0x38:
            guard knows, d.count == 7, d[1] < 16, d[2] < 4 else { return false }
            view[4] = d[3...6].allSatisfy { $0 == 0 } ? d[1] & 14 : d[1]; view[5] = d[2]; for i in 0..<4 { view[6 + i] = d[3 + i] }; view[10] = view[4] & 1; return true
        case 0x39: guard knows, d.count == 2, d[1] < 2 else { return false }; view[10] = d[1] == 1 ? 2 : view[4] & 1; view[11] = d[1] == 1 ? 60 : 0; view[18] = 0; return true
        case 0x3A: guard knows, d.count == 2 else { return false }; view[12] = d[1]; return true
        default: return true
        }
    }
    func read(_ what: Int) { if what == 5, sent.last == [0x35, 17] { let v = other ?? view; DispatchQueue.main.async { self.lamp.got(5, v) } } }
    func packet(_ k: Int, _ type: UInt8, _ value: UInt8, _ rssi: Int, own: Bool, ago: Int, count: Int) { let b = [type, value, UInt8(bitPattern: Int8(rssi)), own ? 1 : 0, UInt8(ago & 255), UInt8(ago >> 8), UInt8(count & 255), UInt8(count >> 8)]; for i in 0..<8 { view[32 + 8 * k + i] = b[i] } }
}
/// Seite "Signale" mit erfundenen Daten
func testSignals(_ pictures: String?) {
    func warte(_ s: Double) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
    var links: [FakeRadio] = []; defer { links = [] }
    func lamp(_ f: UInt8 = 15, _ set: (FakeRadio) -> Void = { _ in }) -> (Lamp, FakeRadio) {
        let l = Lamp(), k = FakeRadio(l, f); links.append(k); set(k); l.live = false; l.link = k; l.phase = .ready; var c = Config(); c.count = 2; c.modes[0] = Mode(level: [20, 0, 0, 20, 0]); c.modes[1] = Mode(level: [0, 0, 0, 60, 0])
        l.got(4, c.bytes); l.got(3, [1, f, 62, 8] + [UInt8](repeating: 0, count: 10)); l.selected = 15; warte(0.1); k.sent = []; return (l, k)
    }
    let A = Array("LMM1".utf8)
    // Lesen
    var v = A + [0b1011, 2, 0x11, 0x22, 0xAB, 0x44, 1, 0, 0x21, 0, 0x2C, 1, 7, 0, 3, 0] + [UInt8](repeating: 0, count: 76)
    let p: [UInt8] = [7, 0x31, 0xC4, 1, 5, 0, 12, 0,  9, 1, 0xB0, 0, 0x10, 0x0E, 1, 0,  1, 0, 0xAB, 0, 0xFF, 0xFF, 0xFF, 0xFF]; for i in 0..<24 { v[32 + i] = p[i] }
    let r = Radio(v)!
    check(r.receive && r.brake && !r.turn && r.follow && r.side == 2 && r.net == [0x11, 0x22, 0xAB, 0x44] && r.number == "1122AB44" && r.shown == 0x21 && r.heard == 300 && r.heardOwn == 7 && r.weak == 3, "Einstellungen und Zaehler gelesen")
    check(r.packets.count == 3 && r.packets.map(\.rssi) == [-60, -80, -85] && r.packets.map(\.own) == [true, false, false] && r.packets.map(\.ago) == [5, 3600, 65535] && r.packets.map(\.count) == [12, 1, 65535], "Nachrichten gelesen, leere Plaetze weggelassen")
    check(r.packets.map(\.text) == ["Warnblinker + Bremse", "Modus 2", "Koppeln"] && r.command == [0x38, 0b1011, 2, 0x11, 0x22, 0xAB, 0x44], "Nachrichten in Worten, Befehl aus dem Stand")
    for s in 0..<6 { var b = v; b[10] = UInt8(s); b[11] = 42; let q = Radio(b); check2(q?.state.rawValue == s && q?.left == 42, "Zustand \(s)") }; print("OK   alle Zustaende 0 bis 5 und der Countdown")
    func staerke(_ x: Int) -> String { Radio.Packet(id: 0, type: 7, value: 0, rssi: x, own: true, ago: 0, count: 1).strength }
    check([-30, -65, -66, -80, -81, -110].map(staerke) == ["stark", "stark", "mittel", "mittel", "schwach", "schwach"], "Staerke in Worten")
    check([0, 1, 0x10, 0x20, 0x30, 0x11, 0x40].map { Radio.signal($0) } == ["nichts", "Bremse", "Blinker links", "Blinker rechts", "Warnblinker", "Blinker links + Bremse", "unbekannt"], "Signale in Worten")
    // Falsche Formate
    for (i, x) in [(0, 0x4D), (3, 0x32), (5, 4), (10, 6)] as [(Int, UInt8)] { var b = v; b[i] = x; check2(Radio(b) == nil, "falsches Byte \(i)") }
    check(Radio(Array(v.dropLast())) == nil && Radio(v + [0]) == nil && Radio([]) == nil, "falsche Formate abgelehnt")
    // Gruppennummer
    check(Radio.group("1122AB44")! == [0x11, 0x22, 0xAB, 0x44] && ["", "1122AB4", "1122AB445", "1122AB4G", "1122ab44", "00000000", "FFFFFFFF", "+1122AB4"].allSatisfy { Radio.group($0) == nil } && Radio.clean(" 11-22 ab:44xyz99") == "1122AB44", "Gruppennummer: 8 Zeichen, nicht 0 und nicht FFFFFFFF")
    // Nur ab Firmware 1.15, und nur wenn die Lampe es kennt
    let (a, ak) = lamp(14); a.watchRadio(true); a.testSignal(1); warte(1.3); a.watchRadio(false); check(!a.hasSignals && ak.sent.isEmpty, "Firmware 14: keine Seite, keine Befehle")
    let (b, bk) = lamp(15) { $0.knows = false }; b.watchRadio(true); warte(2.3)
    check(b.hasSignals && b.radioMissing && b.radio == nil && !b.failed && bk.sent == [[0x35, 17]], "fruehe Firmware 1.15: einmal gefragt, Hinweis statt Fehler"); b.watchRadio(false)
    let (b2, b2k) = lamp(15) { $0.other = A.dropLast() + [0x39] + [UInt8](repeating: 0, count: 92) }; b2.watchRadio(true); warte(0.2); check(b2.radioMissing && b2k.sent.count == 1, "fremde Antwort: auch nur der Hinweis"); b2.watchRadio(false)
    // Abfragen: etwa jede Sekunde, nur solange die Seite offen ist, ohne anderes zu stoeren
    let (l, k) = lamp(); l.edited.modes[0].level[0] = 33; let edited = l.edited, text = l.message, log = l.log
    l.watchRadio(true); warte(3.4); check((3...4).contains(k.sent.count) && k.sent.allSatisfy { $0 == [0x35, 17] } && l.radio?.state == .idle, "Seite offen: \(k.sent.count) Abfragen in 3,4 s")
    check(l.edited == edited && l.changed && l.message == text && l.log == log && !l.failed, "eigene Aenderungen, Meldung und Protokoll bleiben")
    k.sent = []; l.selected = 11; warte(1.3); check(k.sent.isEmpty, "andere Seite: keine Abfragen"); l.selected = 15; l.watchRadio(false); k.sent = []; warte(1.3); check(k.sent.isEmpty, "Seite zu: keine Abfragen")
    l.lost(); l.connected(); l.watchRadio(true); warte(0.1); check(k.sent.isEmpty, "nach einem Abriss erst auf den Status warten"); l.got(3, [1, 15, 62, 8] + [UInt8](repeating: 0, count: 10)); warte(1.3); check(l.radio != nil && k.sent.contains([0x35, 17]), "danach laeuft es von selbst weiter"); l.watchRadio(false); warte(0.1)
    // Einstellungen gehen sofort raus, gezeigt wird der Stand der Lampe
    func sende(_ name: String, _ d: [UInt8], _ f: () -> Void) { k.sent = []; f(); warte(0.1); check(k.sent == [d, [0x35, 17]] && l.radioWish == nil && !l.failed, name + ": " + d.map { String(format: "%02X", $0) }.joined(separator: " ")) }
    l.groupText = "1122AB44"; sende("erste Gruppe schaltet Empfang, Bremslicht und Blinker ein", [0x38, 7, 0, 0x11, 0x22, 0xAB, 0x44]) { l.setGroup() }
    check(l.radio!.receive && l.radio!.state == .listening && l.radio!.number == "1122AB44" && l.groupText == "1122AB44", "Lampe hat es uebernommen")
    sende("Seite links", [0x38, 7, 1, 0x11, 0x22, 0xAB, 0x44]) { l.change { $0.side = 1 } }
    sende("Bremslicht aus", [0x38, 5, 1, 0x11, 0x22, 0xAB, 0x44]) { l.change { $0.brake = false } }
    sende("Blinker aus", [0x38, 1, 1, 0x11, 0x22, 0xAB, 0x44]) { l.change { $0.turn = false } }
    sende("Gruppe folgen", [0x38, 9, 1, 0x11, 0x22, 0xAB, 0x44]) { l.change { $0.follow = true } }
    sende("Empfang aus", [0x38, 8, 1, 0x11, 0x22, 0xAB, 0x44]) { l.change { $0.receive = false } }
    l.groupText = "0A0B0C0D"; sende("andere Gruppe laesst den Rest stehen", [0x38, 8, 1, 10, 11, 12, 13]) { l.setGroup() }
    k.sent = []; for x in ["00000000", "123", "FFFFFFFF"] { l.groupText = x; l.setGroup() }; l.change { $0.side = 1 }; warte(0.1); check(k.sent.isEmpty, "falsche Nummer oder nichts geaendert: kein Befehl")
    sende("Gruppe loeschen", [0x38, 8, 1, 0, 0, 0, 0]) { l.deleteGroup() }; check(l.groupText.isEmpty && !l.radio!.hasGroup, "Feld ist wieder leer")
    k.sent = []; l.change { $0.side = 2 }; l.change { $0.side = 3 }; l.change { $0.brake = true }; check(l.radioShown!.side == 3 && l.radioShown!.brake && l.radio!.side == 1, "schnell geklickt: Schalter folgen sofort"); warte(0.2)
    check(k.sent == [[0x38, 8, 2, 0, 0, 0, 0], [0x38, 10, 3, 0, 0, 0, 0], [0x35, 17]] && l.radio!.side == 3 && l.radio!.brake && l.radioWish == nil, "nur der neueste Stand wird nachgeschickt")
    k.refuse = [0x38]; l.change { $0.side = 0 }; warte(0.1); check(l.failed && l.radioShown!.side == 3 && l.radioWish == nil, "abgelehnt: Meldung, Schalter springt auf den Stand der Lampe zurueck"); k.refuse = []; l.say("")
    k.silent = true; l.change { $0.side = 0 }; warte(5.3); check(l.failed && l.radioShown!.side == 3, "keine Antwort: genauso"); k.silent = false; l.say("")
    // Testknoepfe
    check(Radio.tests.map(\.name) == ["Links", "Rechts", "Warnblinker", "Bremse", "Aus"], "fuenf Testknoepfe")
    for (t, x) in zip(Radio.tests, [0x10, 0x20, 0x30, 0x01, 0x00] as [UInt8]) { sende(t.name, [0x3A, x]) { l.testSignal(t.value) }; check2(l.radio!.shown == Int(x), "gezeigt \(x)") }
    // Koppeln
    sende("Koppeln", [0x39, 1]) { l.learn(true) }; check(l.radio!.state == .learning && l.radio!.left == 60, "Countdown laeuft")
    k.sent = []; l.change { $0.brake = false }; warte(0.1); check(k.sent.isEmpty, "beim Koppeln keine Einstellungen schicken")
    k.view[18] = 2; k.view[11] = 41; l.ask(17); warte(0.1); check(l.radio!.weak == 2 && l.radio!.left == 41, "zu weit weg")
    sende("Abbrechen", [0x39, 0]) { l.learn(false) }; check(l.radio!.state != .learning, "beendet")
    l.learn(true); warte(0.1); k.sent = []; l.watchRadio(true); warte(0.1); l.watchRadio(false); warte(0.1); check(k.sent == [[0x35, 17], [0x39, 0], [0x35, 17]] && l.radio!.state != .learning, "Seite verlassen beendet das Koppeln")
    k.view[10] = 3; k.view[4] = 7; for i in 0..<4 { k.view[6 + i] = UInt8(0xA0 + i) }; l.ask(17); warte(0.1); check(l.radio!.state == .learned && l.groupText == "A0A1A2A3" && l.radio!.receive, "gelernt: Nummer steht im Feld")
    l.groupText = "12"; l.ask(17); warte(0.1); check(l.groupText == "12", "beim Tippen kommt die Abfrage nicht dazwischen")
    k.view[10] = 4; l.ask(17); warte(0.1); check(l.radio!.state == .timeout, "Zeit vorbei"); k.view[10] = 5; l.ask(17); warte(0.1); check(l.radio!.state == .broken, "Zuhoeren klappt nicht")
    // Speichern waehrend die Seite offen ist
    let (s, sk) = lamp(); s.edited.modes[0].level[0] = 44; s.watchRadio(true); s.save(); warte(0.3); let n = sk.sent.firstIndex { $0[0] == 0x11 }; check(n != nil && !s.failed && s.saving, "Speichern geht durch, auch mit offener Seite"); s.got(4, s.edited.bytes); check(!s.saving && !s.changed && s.message == "Gespeichert ✓", "gespeichert"); s.watchRadio(false)
    check(l.brightRed.isEmpty, "Rot nicht ganz hell"); l.edited.modes[1].level[3] = 100; check(l.brightRed == [1], "Modus 2 hat Rot auf 100 %"); l.edited.modes[1].level[1] = 5; check(l.brightRed.isEmpty, "Grenze der Lampe zaehlt mit")
    check(LogLine.parse([24, 1, 0, 0, 25, 2, 0, 0, 26, 3, 0, 0]).map(\.text) == ["Zuhören hat nicht geklappt", "Keine Fernbedienung gefunden", "Fernbedienung gekoppelt"], "Protokoll kennt 24 bis 26")
    // Bilder
    if let d = pictures {
        func bild(_ name: String, all: Bool = true, dark: Bool = false, narrow: Bool = false, h: CGFloat = 1240, knows: Bool = true, _ f: (FakeRadio) -> Void = { _ in }) {
            for x in all ? Lang.all.map(\.0) : ["de"] { Lang.choice = x; let (l, k) = lamp(15) { $0.knows = knows; f($0) }; l.edited.modes[1].level[3] = 100; snapshot(l, d + "/\(name)_\(x)\(dark ? "_dunkel" : "").png", dark: dark, width: narrow ? 760 : 820, height: h); l.watchRadio(false); warte(0.05); _ = k }; Lang.choice = "de"
        }
        func an(_ k: FakeRadio) {
            k.view[4] = 15; k.view[5] = 1; for (i, x) in [0x11, 0x22, 0xAB, 0x44].enumerated() { k.view[6 + i] = UInt8(x) }; k.view[10] = 1; k.view[12] = 0x11; k.view[14] = 214; k.view[16] = 187
            k.packet(0, 7, 0x11, -52, own: true, ago: 1, count: 4); k.packet(1, 7, 0x30, -71, own: true, ago: 9, count: 38); k.packet(2, 7, 0, -70, own: true, ago: 48, count: 25); k.packet(3, 9, 1, -83, own: false, ago: 130, count: 1); k.packet(4, 8, 0, -91, own: false, ago: 420, count: 12); k.packet(5, 1, 0, -44, own: true, ago: 4000, count: 60); k.packet(6, 6, 1, -78, own: true, ago: 65535, count: 300); k.packet(7, 3, 80, -66, own: false, ago: 65535, count: 65535)
        }
        bild("signale_neu"); bild("signale_an", an); bild("signale_an", all: false, dark: true, an); bild("signale_schmal", narrow: true, h: 1300, an)
        bild("signale_koppeln", h: 660) { $0.view[10] = 2; $0.view[11] = 47; $0.view[18] = 3 }
        bild("signale_gelernt", all: false, h: 660) { an($0); $0.view[10] = 3 }; bild("signale_zeit_weit", h: 660) { $0.view[10] = 4; $0.view[18] = 3 }; bild("signale_zeit", all: false, h: 660) { $0.view[10] = 4 }; bild("signale_kaputt", all: false, h: 660) { an($0); $0.view[10] = 5 }; bild("signale_frueh", h: 660, knows: false)
    }
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
extension LampName {
    static let testBad = ["abcdefghijklm", "Schönes Räder", "🚲🚲🚲🚲", " Rad", "Rad ", " ", "a\tb", "a\u{7F}", "a\u{85}b", "FFPVT", "xffPvtx", "DFU", "Mein dfu", "Lumos", "xLUMOSx", "LMM1", "a lmm"]
}
/// Spielt eine ganze Lampe: Einstellungen, Name, Neustart. Mehrere davon haengen an einem Funk (FakeAir).
final class FakeLamp {
    let id: String, firmware: UInt8; var name: String, config = Config(), sent: [[UInt8]] = [], parts: [UInt8] = [], view: UInt8 = 0
    var refuse: Set<UInt8> = [], silent: Set<UInt8> = [], lies: String?, junk = false, views: [UInt8] = []
    init(_ id: String, _ name: String, _ fw: UInt8 = 16, level: Int) { self.id = id; self.name = name; firmware = fw; config.modes[0] = Mode(level: [level, 0, 0, 0, 0]) }
    var status: [UInt8] { [1, firmware, 62, 8, 0, 0, 0x20, 3] + [UInt8](repeating: 0, count: 4) }
    func act(_ d: [UInt8]) -> Bool {
        if refuse.contains(d[0]) { return false }
        switch d[0] {
        case 0x10: if d[1] == 0 { parts = [] }; parts += d[2...]; return true
        case 0x11: guard let c = Config(parts), Int(crc16(parts)) == Int(d[1]) | Int(d[2]) << 8 else { return false }; config = c; return true
        case 0x35: view = d[1]; return d[1] < (firmware >= 16 ? 20 : 18) && !views.contains(d[1])
        case 0x3B: guard firmware >= 16 else { return false }; name = d.count > 1 ? String(decoding: d[1...], as: UTF8.self) : "Firefly"; return true
        default: return true
        }
    }
    func value(_ n: Int) -> [UInt8] {
        if n == 4 { return config.bytes }
        guard view == 18 else { return [UInt8](repeating: 0, count: 96) }
        let b = Array((lies ?? name).utf8), own = b == Array("Firefly".utf8) ? [] : b
        return junk ? [UInt8](repeating: 65, count: 96) : Array("NAM1".utf8) + [UInt8(own.count), 12, 0, 0] + own + [UInt8](repeating: 0, count: 88 - own.count)
    }
}
final class FakeAir: Link {
    let lamp: Lamp; var on: FakeLamp?, all: [FakeLamp] = [], wishes: [String] = [], cuts = 0, delay = 0.0, stay = false
    init(_ l: Lamp, _ a: [FakeLamp]) { lamp = l; all = a; l.link = self }
    private func later(_ f: @escaping () -> Void) { if delay > 0 { DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: f) } else { DispatchQueue.main.async(execute: f) } }
    func join(_ x: FakeLamp) { on = x; lamp.connected(x.id, name: x.name); lamp.got(3, x.status + [0, 0], from: x.id) }
    func drop() { on = nil; lamp.lost() }
    func connect(_ id: String) { wishes.append(id); later { if let x = self.all.first(where: { $0.id == id }) { self.join(x) } } }
    func disconnect() { cuts += 1; drop() }
    func write(_ d: [UInt8]) {
        guard let x = on else { return }; x.sent.append(d)
        later { self.lamp.written(ok: true, from: x.id); if x.silent.contains(d[0]) { return }; let ok = x.act(d); self.lamp.got(3, x.status + [d[0], ok ? 1 : 0], from: x.id); if d[0] == 0x30, !self.stay, self.on === x { self.drop() } }
    }
    func read(_ n: Int) { guard let x = on else { return }; later { self.lamp.got(n, x.value(n), from: x.id) } }
}
/// Mehrere Lampen, Namen, Erlaubnis: alles ohne Bluetooth
func testLamps(_ pictures: String?) {
    func warte(_ s: Double) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
    let d = UserDefaults(suiteName: "firefly.test")!; func leer() { d.removePersistentDomain(forName: "firefly.test") }; leer(); defer { leer() }
    // Erlaubnis
    let H = Lamp.help
    check(H(.unclear, .notAsked, 0) == nil && H(.unclear, .notAsked, 1.4) == nil && H(.unclear, .notAsked, 1.5) == .askBluetooth && H(.unauthorized, .notAsked, 2) == .askBluetooth, "Frage von macOS offen: nach 1,5 s kommt die Hilfe")
    check(H(.unauthorized, .denied, 0) == .noBluetooth && H(.unclear, .denied, 0) == .noBluetooth && H(.unauthorized, .allowed, 0) == .noBluetooth, "abgelehnt: sofort sagen")
    check([BluetoothAccess.notAsked, .denied, .allowed].allSatisfy { H(.on, $0, 9) == .searching } && H(.unclear, .allowed, 9) == .searching && H(.unclear, .allowed, 1) == nil, "erlaubt: es geht von selbst weiter")
    if case .problem = H(.off, .allowed, 0) {} else { check(false, "Bluetooth aus") }; if case .problem = H(.unsupported, .notAsked, 0) {} else { check(false, "kein Bluetooth") }
    check(BLELink.access(.notDetermined) == .notAsked && BLELink.access(.denied) == .denied && BLELink.access(.restricted) == .denied && BLELink.access(.allowedAlways) == .allowed && BLELink.state(.resetting) == .unclear && BLELink.state(.unknown) == .unclear && BLELink.state(.poweredOn) == .on, "Zustaende von macOS uebersetzt")
    // Namen
    for n in ["Rad", "Grünes Rad", "🚲 Rot", "abcdefghijkl", "Firefly", "ÄÖÜäöü", "a b", "DF U", "lum os", "50 %"] { check2(LampName.fault(n) == nil, "erlaubt: \(n)") }
    for n in LampName.testBad + [""] { check2(LampName.fault(n) != nil, "verboten: \(n.debugDescription)") }; print("OK   Namen: 10 erlaubt, \(LampName.testBad.count + 1) verboten")
    check(LampName.fault("Schönes Räder") == .tooLong(15) && LampName.fault("🚲🚲🚲🚲") == .tooLong(16) && LampName.fault("Mein LUMOS Licht") == .banned("lumos") && LampName.bytes("a\u{308}") == [0xC3, 0xA4], "Umlaute 2 Bytes, Emoji 4, zerlegte Zeichen zusammengesetzt")
    func nam(_ b: [UInt8], _ n: Int? = nil) -> [UInt8] { Array("NAM1".utf8) + [UInt8(n ?? b.count), 12, 0, 0] + b + [UInt8](repeating: 0, count: 88 - b.count) }
    check(LampName.parse(nam([])) == "Firefly" && LampName.parse(nam(Array("Grünes Rad".utf8))) == "Grünes Rad" && LampName.parse(nam([], 13)) == nil && LampName.parse(nam([0xC3])) == nil && LampName.parse(nam([65, 0, 66])) == nil && LampName.parse(Array(nam([]).dropLast())) == nil, "Ansicht 18 lesen, falsche Formate ablehnen")
    check(LampName.shown("Firefly Setup") == "Firefly" && LampName.shown("Rad Setup") == "Rad Setup" && LampName.shown(nil) == nil && LampName.shown("a\nb") == "ab" && LampName.heard("Rad 50 %", percent: 50) == "Rad" && LampName.heard("Rad 50 % 40 %", percent: 40) == "Rad 50 %" && LampName.heard("Rad", percent: 50) == nil && LampName.heard("Rad 50 %", percent: 49) == nil, "Namen aus dem Funk")
    // Auswahl
    var c = Chooser(); c.hear("a", "Rad", -50, at: 0); check(c.auto(at: 1.4, not: nil) == nil && c.auto(at: 1.5, not: nil) == "a" && c.auto(at: 9, not: "a") == nil && c.mustChoose("a") && !c.mustChoose(nil), "eine Lampe: nach 1,5 s von selbst, die eben verlassene nicht")
    c.hear("b", nil, -75, at: 1); c.hear("b", "Helm", -75, at: 1.2); check(c.auto(at: 5, not: nil) == nil && c.mustChoose(nil) && c.choices.map(\.name) == ["Rad", "Helm"] && c.choices.map(\.level) == [2, 1], "zwei Lampen: auswaehlen")
    c.prune(at: 6.1); check(c.choices.map(\.id) == ["b"] && c.auto(at: 7, not: nil) == nil && c.mustChoose(nil), "nach 6 s ohne Signal weg, die andere wird nicht heimlich genommen"); c.prune(at: 7.2); check(c.choices.isEmpty && !c.several, "alle weg: von vorn")
    var f = Chooser(), wechsel = 0, alt = 2; f.hear("a", nil, -64, at: 0); for i in 1..<200 { f.hear("a", nil, -65 + (i % 2 == 0 ? 3 : -3), at: Double(i) / 5); if f.choices[0].level != alt { wechsel += 1; alt = f.choices[0].level } }; check(wechsel == 0, "Signalstaerke flackert nicht"); f.hear("a", nil, 127, at: 40); check(f.choices[0].level == 2, "127 heisst nicht gemessen"); for i in 0..<30 { f.hear("a", nil, -95, at: 40 + Double(i) / 5) }; check(f.choices[0].level == 0, "weit weg: schwach")
    // Drei Lampen, zwei davon heissen gleich. Der alte Zeitplan aus 1.15 liegt noch da.
    let regel = PlanRule(on: true, calendar: "b", title: "Schule", before: 45, after: 90, freeDays: false); d.set(try! JSONEncoder().encode(regel), forKey: "plan")
    let A = FakeLamp("AAAA-1111", "Rad", level: 10), B = FakeLamp("BBBB-2222", "Firefly Setup", 15, level: 20), C = FakeLamp("CCCC-3333", "Rad", level: 30)
    let kal = FakeCalendar(); kal.allowed = true
    // Geladene Modi und Messwerte duerfen nicht zur naechsten Lampe mitkommen; bei derselben Lampe bleiben geladene Modi stehen
    let w = Lamp(); w.live = false; w.connected("W1"); w.incoming = .modes([Mode()], file: "x"); w.measured = Measured(mes1([850, 850, 850, 850, 850, 851]))
    w.lost(); w.connected("W1"); check(w.incoming != nil && w.measured == nil, "dieselbe Lampe: geladene Modi bleiben, Messwerte neu"); w.lost(); w.connected("W2"); check(w.incoming == nil && w.measured == nil, "andere Lampe: geladene Modi sind weg")
    let l = Lamp(); l.source = kal; l.live = false; l.store = d; let air = FakeAir(l, [A, B, C]); check(!l.rule.on && l.known.isEmpty, "vor dem Verbinden gehoert der Plan niemandem")
    l.beginSearch(); l.found(A.id, name: A.name, rssi: -50, at: 0); l.tick(at: 1); check(l.phase == .searching, "noch sammeln"); l.found(A.id, name: A.name, rssi: -50, at: 1.4); l.tick(at: 1.6)
    until("eine Lampe verbindet sich von selbst") { l.saved?.modes[0].level[0] == 10 && l.lampName == "Rad" }
    until("Plan aufgefrischt") { A.sent.contains { $0[0] == 0x33 && $0[1] > 0 } }; warte(0.1)
    check(l.rule == regel && l.savedRule == regel && l.plan != nil && !l.changed && d.string(forKey: "planLampe") == A.id && d.data(forKey: "plan." + A.id) != nil && d.data(forKey: "plan") != nil, "alter Zeitplan gehoert jetzt der ersten Lampe")
    check(l.known.map(\.id) == [A.id] && l.known[0].name == "Rad" && l.known[0].firmware == 16 && l.known[0].battery == 60, "Lampe gemerkt")
    // Andere Lampe
    l.edited.modes[0].level[0] = 11; check(!l.canSwitch, "erst speichern, dann wechseln"); l.other(); check(l.phase == .ready, "Knopf bleibt aus"); l.discard()
    l.other(); until("Andere Lampe: getrennt") { l.phase == .searching && A.sent.last == [0x30] }; check(l.goodbye.contains("„Rad“"), l.goodbye)
    air.wishes = []; l.found(A.id, name: A.name, rssi: -50, at: 100); l.tick(at: 103); check(air.wishes.isEmpty && l.mustChoose, "die alte wird nicht von selbst wieder verbunden, steht aber da"); if let p = pictures { snapshot(l, p + "/lampen_noch_da.png") }
    l.found(B.id, name: B.name, rssi: -70, at: 103); l.found(C.id, name: C.name, rssi: -85, at: 103); l.tick(at: 105); check(air.wishes.isEmpty && l.choices.count == 3 && l.choices.map { l.title($0) } == ["Rad", "Firefly", "Rad"], "drei zur Auswahl")
    check(l.details(l.choices[0]).contains("zuletzt verbunden: heute") && l.details(l.choices[0]).contains("60") && l.details(l.choices[0]).hasSuffix("1111") && l.details(l.choices[2]) == "neu, noch nie verbunden · Kennung 3333" && l.details(l.choices[1]) == "neu, noch nie verbunden", "gleiche Namen sind zu unterscheiden")
    func bilder(_ x: Lamp, _ n: String, h: CGFloat = 860) { guard let p = pictures else { return }; for s in Lang.all.map(\.0) { Lang.choice = s; x.objectWillChange.send(); snapshot(x, p + "/\(n)_\(s).png", height: h) }; Lang.choice = "de"; snapshot(x, p + "/\(n)_dunkel.png", dark: true, height: h); snapshot(x, p + "/\(n)_schmal.png", width: 760, height: 600) }
    bilder(l, "lampen_auswahl")
    l.connect("gibtsnicht"); check(l.phase == .searching, "unbekannte Kennung: nichts"); l.connect(B.id); until("B verbunden") { l.saved?.modes[0].level[0] == 20 && l.status != nil }; warte(0.2)
    check(l.lampID == B.id && !l.rule.on && !l.savedRule.on && l.edited == B.config && l.displayName == "Firefly" && !l.hasName && l.samples.count == 1 && B.sent.contains(Plan.clear), "B hat nichts von A: kein Kalender, eigene Einstellungen"); check(!B.sent.contains { $0[0] == 0x32 || $0[0] == 0x3B || $0 == [0x35, 18] }, "B hat nie den Plan von A bekommen, keine Befehle, die sie nicht kennt")
    // Zeitplan von B getrennt speichern
    l.listen = 2; l.rule.before = 30; l.save(); until("B gespeichert") { !l.saving && !l.changed }; func plan(_ x: FakeLamp) -> PlanRule? { d.data(forKey: "plan." + x.id).flatMap { try? JSONDecoder().decode(PlanRule.self, from: $0) } }
    check(plan(B)?.before == 30 && plan(A) == regel && B.config == l.saved, "jede Lampe hat ihren eigenen Zeitplan")
    // Abriss mit ungespeicherten Aenderungen, dann kommt eine andere, dann wieder dieselbe
    l.edited.modes[0].level[0] = 25; l.rule.before = 15; l.ask = 0; l.log = [LogLine(id: 0, time: 1, text: "Lampe gestartet")]; let mein = l.edited; air.drop(); check(l.ask == nil && l.unsaved == ["Firefly"], "Abriss: Rueckfrage zu, Aenderungen gemerkt")
    air.join(C); check(l.saved == nil && !l.changed && l.log.isEmpty && !l.rule.on && l.edited == Config(), "andere Lampe: sofort alles leer"); l.save(); l.showPreview(); check(!l.saving && !C.sent.contains { $0[0] == 0x10 }, "vor dem Lesen kein Speichern")
    until("C gelesen") { l.saved == C.config }; warte(0.2); check(l.edited == C.config && !l.changed && l.unsaved == ["Firefly"] && C.config.modes[0].level[0] == 30, "C zeigt nur C"); check(!C.sent.contains { $0[0] == 0x32 || $0[0] == 3 }, "C hat nichts bekommen")
    air.drop(); air.join(B); until("B wieder da") { l.message.hasPrefix("Wieder verbunden") }; check(l.edited == mein && l.rule.before == 15 && l.savedRule.before == 30 && l.changed && l.saved == B.config && l.samples.count >= 1, "Aenderungen von B sind wieder da")
    air.drop(); check(l.edited == mein, "Abriss"); air.join(B); until("dieselbe Lampe sofort wieder") { l.message.hasPrefix("Wieder verbunden") }; check(l.edited == mein && l.changed, "Aenderungen bleiben wie bisher"); l.discard()
    // Wechsel mitten im Speichern, mit verspaeteten Antworten
    let vorher = A.config; for n in 1...7 {
        A.config = vorher; air.drop(); air.join(A); until2("A gelesen") { l.saved == A.config }; warte(0.05); if l.changed { l.discard() }; l.edited.modes[0].level[0] = 77; A.sent = []; C.sent = []
        l.save(); let e = Date() + 3; while A.sent.filter({ $0[0] == 0x10 || $0[0] == 0x11 }).count < n && l.saving && Date() < e { warte(0.001) }
        air.drop(); air.join(C); l.got(4, A.config.bytes, from: A.id); l.got(3, A.status + [0x11, 1], from: A.id); l.written(ok: false, from: A.id); until2("C gelesen nach \(n) Stuecken") { l.saved == C.config }; warte(0.05); l.got(4, A.config.bytes, from: A.id); l.got(3, [1, 15, 9, 8, 0, 0, 9, 9, 0, 0, 0, 0, 0x11, 1], from: A.id); check2(l.status?.battery == 62, "fremder Status")      // noch spaeter
        check2(l.saved == C.config && l.edited == C.config && !l.saving && !l.changed && !l.failed && C.config.modes[0].level[0] == 30 && !C.sent.contains { [0x10, 0x11, 0x32].contains($0[0]) }, "Wechsel nach \(n) Stuecken: gelesen \(l.saved == C.config), \(l.edited == C.config), speichert \(l.saving), geaendert \(l.changed), Fehler \(l.failed) \(l.message), C \(C.sent)")
    }; print("OK   Wechsel mitten im Speichern an 7 Stellen: nichts landet auf der anderen Lampe")
    air.drop(); l.got(4, A.config.bytes, from: C.id); l.got(3, A.status + [0, 0]); check(l.saved == C.config && l.status == nil, "ohne Verbindung wird nichts angenommen")
    // Erlaubnis fuer den Kalender kommt erst, wenn schon eine andere Lampe da ist
    kal.allowed = nil; A.sent = []; C.sent = []; air.join(A); air.drop(); air.join(C); warte(0.2); check(!C.sent.contains { $0[0] == 0x32 || ($0[0] == 0x33 && $0[1] > 0) }, "spaete Kalender-Erlaubnis schickt C nicht den Plan von A"); kal.allowed = true
    // Gemerkt ueber den Neustart, Vergessen
    let n = Lamp(); n.source = kal; n.live = false; n.store = d; let air2 = FakeAir(n, [A, B, C]); check(n.known.count == 3 && Set(n.known.map(\.id)) == [A.id, B.id, C.id] && !n.rule.on, "bekannte Lampen bleiben gemerkt"); bilder(n, "lampen_bekannt")
    air2.join(A); check(n.rule == regel, "Zeitplan von A nach dem Neustart"); n.forgetLamp(A.id); check(n.known.count == 3, "die verbundene Lampe kann man nicht vergessen"); warte(0.1); n.edited.modes[0].level[0] = 1; air2.drop()
    A.sent = []; n.forgetLamp(A.id); check(n.known.count == 2 && n.unsaved.isEmpty && n.lampID == nil && n.saved == nil && plan(A) == nil && plan(B) != nil && A.sent.isEmpty, "vergessen: nur in der App"); air2.join(A); warte(0.1); check(!n.rule.on && n.known.count == 3, "danach neu, der alte Plan wandert nicht noch einmal"); air2.drop()
    d.set(Data([1, 2, 3]), forKey: "lampen"); let k = Lamp(); k.store = d; check(k.known.isEmpty, "kaputter Eintrag stoert nicht")
    // Lampe trennt sich nicht von selbst
    let s = Lamp(), airS = FakeAir(s, [A]); s.live = false; airS.stay = true; airS.join(A); until2("gelesen") { s.saved != nil }; warte(0.1); s.other(); warte(3.2); check(airS.cuts == 1 && s.phase == .searching, "Andere Lampe: trennt notfalls selbst")
    // Umbenennen
    func neu(_ fw: UInt8 = 16, _ set: (FakeLamp) -> Void = { _ in }) -> (Lamp, FakeLamp, FakeAir) { let x = FakeLamp("DDDD-4444", "Firefly", fw, level: 40), l = Lamp(), a = FakeAir(l, [x]); set(x); l.live = false; a.join(x); until2("bereit") { l.saved != nil && l.status != nil }; warte(0.15); l.selected = 11; return (l, x, a) }
    var halten: [FakeAir] = []; defer { halten = [] }
    do { let (l, x, a) = neu(); halten.append(a); check(l.lampName == "Firefly" && l.nameText == "Firefly" && l.hasName && !l.canRename("Firefly"), "Name gelesen"); x.sent = []; for b in LampName.testBad + [""] { l.rename(b) }; warte(0.05); check(x.sent.isEmpty, "verbotene Namen gehen gar nicht erst raus")
        l.nameText = "Grünes Rad"; l.rename(l.nameText); check(l.nameState == .saving && !l.canSwitch, "unterwegs"); until("umbenannt und nachgelesen") { l.nameState == .saved && l.lampName == "Grünes Rad" }; check(x.sent == [[0x3B] + Array("Grünes Rad".utf8), [0x35, 18]] && l.displayName == "Grünes Rad" && l.known[0].name == "Grünes Rad" && !l.failed, "Befehl 3B, dann Ansicht 18"); bilder(l, "name_ok")
        l.nameText = "Räder vom Nachbar"; check(l.nameState == .idle && !l.canRename(l.nameText), "zu lang"); bilder(l, "name_lang"); l.nameText = "Lumos"; bilder(l, "name_verboten"); x.sent = []; l.rename("Firefly"); until("zurueck zu Firefly") { l.nameState == .saved && l.lampName == "Firefly" }; check(x.sent[0] == [0x3B] && l.nameText == "Firefly", "ohne Bytes")
        l.nameText = "Rad"; l.rename("Rad"); until2("Rad") { l.nameState == .saved }; l.selected = 10; l.edited.trigger = 1; bilder(l, "name_uhr"); l.discard(); l.selected = 11; l.forget(); until("Hinweis nennt den Namen") { l.message.contains("„Rad“") }; l.pair(); air.drop(); a.drop(); check(l.displayName == "Rad" && l.pairing, "Koppeln nennt den Namen"); bilder(l, "name_koppeln") }
    func fehler(_ was: String, _ set: (FakeLamp) -> Void, sek: Double = 0.2, _ f: (Lamp, FakeLamp, FakeAir) -> Void = { _, _, _ in }) { let (l, x, a) = neu(); halten.append(a); set(x); l.nameText = "Rad"; l.rename("Rad"); f(l, x, a); warte(sek); if case .failed(let t) = l.nameState { print("OK  ", was + ":", t) } else { check(false, was + ": \(l.nameState)") }; check2(l.nameText == "Rad" && l.displayName != "Rad", was + ": Feld bleibt, Name nicht behauptet"); if was == "abgelehnt" { bilder(l, "name_fehler") } }
    fehler("abgelehnt", { $0.refuse = [0x3B] }); fehler("heisst danach anders", { $0.lies = "Helm" }); fehler("Nachlesen abgelehnt", { $0.views = [18] }); fehler("Nachlesen unlesbar", { $0.junk = true }); fehler("keine Antwort", { $0.silent = [0x3B] }, sek: 5.3); fehler("keine Antwort beim Nachlesen", { $0.silent = [0x35] }, sek: 5.3)
    fehler("Abriss", { _ in }) { _, _, a in a.drop() }; fehler("Schreiben misslungen", { $0.silent = [0x3B] }) { l, x, _ in l.written(ok: false, from: x.id) }
    do { let (l, x, a) = neu(); halten.append(a); l.nameText = "Rad"; l.rename("Rad"); a.drop(); let y = FakeLamp("EEEE-5555", "Helm", level: 5); a.join(y); warte(0.2); check(l.lampName == "Helm" && l.nameText == "Helm" && l.nameState == .idle && !y.sent.contains { $0[0] == 0x3B }, "Wechsel mitten im Umbenennen: die andere behaelt ihren Namen"); _ = x }
    for fw in 8...15 { let (l, x, a) = neu(UInt8(fw)); halten.append(a); l.rename("Rad"); warte(0.03); check2(!l.hasName && !l.nameMissing && !x.sent.contains { $0[0] == 0x3B || $0 == [0x35, 18] } && !l.failed && l.displayName == "Firefly", "Firmware \(fw)"); if fw == 15 { bilder(l, "name_alt") } }; print("OK   Firmware 8 bis 15: kein Umbenennen, keine neuen Befehle")
    do { let (l, _, a) = neu(16) { $0.views = [18] }; halten.append(a); check(l.nameMissing && !l.hasName && !l.failed, "fruehe Firmware 1.16: Hinweis statt Fehler") }
    // Akku-Signal ohne Verbindung
    let h = Lamp(), t0 = Date(); h.hear(Heard(percent: 50, charging: false), name: nil, from: "x", at: t0); check(h.heardLamps.map(\.name) == [nil], "ohne Namen: nichts behaupten"); h.hear(Heard(percent: 50, charging: false), name: "Rad", from: "x", at: t0 + 1); h.hear(Heard(percent: 80, charging: true), name: "Helm", from: "y", at: t0 + 1); h.hear(Heard(percent: 45, charging: false), name: nil, from: "x", at: t0 + 2)
    check(h.heardLamps == [HeardLamp(id: "x", name: "Rad", state: Heard(percent: 45, charging: false)), HeardLamp(id: "y", name: "Helm", state: Heard(percent: 80, charging: true))], "zwei Lampen getrennt, Name bleibt"); bilder(h, "lampen_akku")
    h.hear(Heard(percent: 45, charging: true), name: "Rad", from: "z", at: t0 + 3); check(h.heardLamps.count == 3, "gleicher Name von woanders: vielleicht eine zweite Lampe"); h.hear(Heard(percent: 45, charging: true), name: "Rad", from: "z", at: t0 + 11); check(h.heardLamps.map(\.id) == ["y", "z"], "alter Eintrag still: vom Licht aufs Ladepad gelegt")
    let e = Lamp(); e.phase = .askBluetooth; bilder(e, "erlaubnis_offen"); e.phase = .noBluetooth; bilder(e, "erlaubnis_nein")
    if pictures == nil { for p in [Lamp.Phase.askBluetooth, .noBluetooth] { e.phase = p; snapshot(e, NSTemporaryDirectory() + "lampen.png") }; snapshot(n, NSTemporaryDirectory() + "lampen.png") }; _ = Lamp.forgetText; for w in ["Vergessen", "Vergessen …", "„{0}“ in der App vergessen?"] { _ = tr(w) }
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)"); print("ALLE OK")
}
func until2(_ what: String, _ ok: () -> Bool) { let e = Date() + 5; while !ok() && Date() < e { RunLoop.main.run(until: Date().addingTimeInterval(0.002)) }; check2(ok(), what) }
/// Hinweis zum iPhone auf der Akku-Seite: erst ab Firmware 12, ohne Simulator
func testPhone(_ pictures: String?) {
    for f in 8...15 { for t in 0...1 {
        let l = Lamp(); l.live = false; l.phase = .ready; var c = Config(); c.trigger = t; l.got(4, c.bytes)
        l.got(3, [1, UInt8(f), 62, 8] + [UInt8](repeating: 0, count: 10)); l.selected = 12
        check(l.saved?.trigger == t && l.phoneBattery == (f >= 12) && l.canPair == (f >= 13), "Firmware \(f), Ausloeser \(t): Hinweis \(l.phoneBattery ? "da" : "nicht da")")
        if let p = pictures, f >= 12 || (f == 11 && t == 1) { for x in Lang.all.map(\.0) { Lang.choice = x; snapshot(l, p + "/iphone_\(f)_\(t)_\(x).png", height: 820) }; Lang.choice = "de" }
    } }
    let l = Lamp(); l.live = false; l.phase = .ready; l.got(4, Config().bytes); l.got(3, [1, 13, 62, 8] + [UInt8](repeating: 0, count: 10)); l.edited.trigger ^= 1
    check(!l.canPair && l.hasPair, "erst speichern, dann koppeln"); l.pair(); check(!l.pairing, "Knopf bleibt aus"); l.edited.trigger ^= 1
    if let p = pictures { l.selected = 11; snapshot(l, p + "/lampe_de.png"); l.pairing = true; l.phase = .searching; for x in Lang.all.map(\.0) { Lang.choice = x; snapshot(l, p + "/koppeln_\(x).png") }; Lang.choice = "de" }
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
/// Fahrten-Liste mit erfundenen Daten, ohne Simulator
func testRides(_ pictures: String?) {
    let c = Calendar(identifier: .gregorian), heute = c.dateComponents([.day], from: c.date(from: DateComponents(year: 2024, month: 1, day: 1))!, to: c.startOfDay(for: Date())).day!
    func page(_ p: Int, _ r: [(Int, Int, Int, Int)]) -> [UInt8] {
        var d = Array("RID1".utf8) + [UInt8(p), 66, 11, 0]
        for x in r { for v in [x.0, x.1, x.2, x.3] { d += [UInt8(v & 255), UInt8(v >> 8)] } }
        return d + [UInt8](repeating: 0, count: 96 - d.count)
    }
    let l = Lamp(); l.live = false; l.phase = .ready; var k = Config(); k.count = 2; k.modes[0].level = [20, 0, 0, 20, 0]; k.modes[1].level = [0, 40, 40, 20, 0]; l.got(4, k.bytes); l.selected = 13
    l.got(3, [1, 13, 62, 8] + [UInt8](repeating: 0, count: 10)); check(!l.hasRides, "erst ab Firmware 14")
    l.got(3, [1, 14, 62, 8] + [UInt8](repeating: 0, count: 10)); check(l.hasRides && l.rides.isEmpty, "am Anfang leer")
    if let p = pictures { snapshot(l, p + "/fahrten_leer.png") }; inAll(l, "fahrten_leer", pictures)
    var u = Array("USE1".utf8) + [150, 0, 3, 0, 20, 0, 0, 0, 0, 0, 90, 30]; u += [UInt8](repeating: 0, count: 80); l.got(5, u)
    let W = 0x800, D = 0x1000
    l.got(5, page(0, [(heute, 960 | W, 21, 140), (heute, 452 | W, 18, 120), (heute - 1, 965 | W, 19, 127), (heute - 1, 450 | W, 18, 120), (heute - 3, 1130, 64, 427), (heute - 6, 451 | W, 17, 113), (heute - 7, 455 | W, 18, 120), (heute - 8, 1210 | D, 95, 480), (0, 0, 12, 80), (heute - 9, 448 | W, 18, 120), (heute - 10, 0, 3, 20)]))
    check(l.rides.count == 11 && l.lastWeek().count == 6 && l.rides[0].watch && !l.rides[4].watch && l.rides[7].dimmed && l.rides[8].date == nil && l.rides[0].minute == 960, "erste Seite gelesen")
    check(l.cost([l.rides[0]]) == 3 && l.cost(l.lastWeek()) == 16 && l.lastWeek().reduce(0) { $0 + $1.minutes } == 157, "Akku gerechnet: \(l.cost([l.rides[0]])!) und \(l.cost(l.lastWeek())!) %")
    let x = c.dateComponents([.hour, .minute], from: l.rides[1].date!); check(x.hour == 7 && x.minute == 32 && c.isDateInToday(l.rides[1].date!), "Uhrzeit")
    l.got(5, page(1, [(heute - 11, 450 | W, 18, 120)])); check(l.rides.count == 12 && l.rides[11].id == 11, "zweite Seite angehaengt"); l.got(5, page(1, [])); check(l.rides.count == 11, "Seite ersetzt")
    let n = l.log; var kaputt = page(0, []); kaputt[6] = 9; l.got(5, kaputt); check(l.rides.count == 11 && l.log == n, "falsches Format abgelehnt")
    if let p = pictures { snapshot(l, p + "/fahrten.png"); snapshot(l, p + "/fahrten_dunkel.png", dark: true); snapshot(l, p + "/fahrten_lang.png", height: 900) }; inAll(l, "fahrten", pictures)
    check(Lang.missing.isEmpty, "alles uebersetzt \(Lang.missing)")
}
/// part 1: Vorschau, Muster, Modi; part 2: Kalender, Akku, Fahrten, Koppeln; 0: beides nacheinander
func test(_ a: [String], pictures: String?, part: Int = 0) {
    let lamp = Lamp(), sim = SimLink(lamp, a), cal = FakeCalendar(); lamp.link = sim; lamp.source = cal
    if let p = pictures { snapshot(Lamp(), p + "/1_verbinden.png") }; inAll(Lamp(), "verbinden", pictures); let hl = Lamp(); hl.hear(Heard(percent: 50, charging: true)); if let p = pictures { snapshot(hl, p + "/18_durchsage.png") }; inAll(hl, "durchsage", pictures)
    until("verbunden, Einstellungen und Akku gelesen") { lamp.saved != nil && lamp.status != nil && !lamp.log.isEmpty && lamp.battery.percent == 95 }
    guard lamp.edited.count == 1, lamp.edited.modes[0].level == [20, 0, 0, 20, 0] else { print("FEHLER Grundeinstellung"); exit(1) }
    if part != 2 {
    for v in stride(from: 0, through: 100, by: 5) { lamp.edited.modes[0].level[0] = v }
    until("Regler schnell gezogen, Lampe zeigt den letzten Wert") { sim.duty == "100,0,0,20,0" }
    lamp.addMode(); lamp.edited.modes[1] = Mode(level: [30, 80, 80, 15, 90], fx: [0, 0, 0, 0, 0], speed: 10)
    until("Rot begrenzt auf 40 %, gelber Ring auf 20 %") { sim.duty == "30,40,40,15,20" }
    if let p = pictures { snapshot(lamp, p + "/2_modus.png"); snapshot(lamp, p + "/3_modus_dunkel.png", dark: true) }; inAll(lamp, "modus", pictures)
    if let p = pictures { lamp.edited.modes[1] = Mode.presets[0].1[0].1; snapshot(lamp, p + "/8_studie.png"); lamp.edited.modes[1] = Mode.presets[2].1[1].1; snapshot(lamp, p + "/9_lauflicht.png") }
    // Jedes Muster mit eigenem Tempo und Versatz: Bild und Lampe muessen Schritt fuer Schritt gleich sein
    var steps = 0
    for i in 0..<33 {
        var m = Mode(); for k in 0..<5 { m.level[k] = [0, 7, 30, 65, 100].randomElement()!; m.setEffect(k, k == 0 ? i % 11 : Int.random(in: 0..<11)); m.setSpeed(k, Int.random(in: 5...60)); m.phase[k] = Int.random(in: 0...15) }
        if i % 2 == 0 { m.level[1] = 0; m.level[2] = 0 }
        lamp.edited.modes[1] = m; let end = Date().addingTimeInterval(3)
        while lamp.shown != m && Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.005)) }
        for _ in 0..<5 {
            sim.exact = nil; sim.put("T 1"); sim.put("X"); while sim.exact == nil && Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.002)) }
            guard let (t, d) = sim.exact, lamp.shown == m, d == (0..<5).map({ $0 == 4 ? min(99, m.now($0, t)) : m.now($0, t) }) else { print("FEHLER Muster \(m) Lampe \(String(describing: sim.exact)) Bild \(sim.exact.map { e in (0..<5).map { m.now($0, e.0) } } ?? [])"); exit(1) }
            steps += 1
        }
    }
    print("OK   Alle 11 Muster: Bild und Lampe gleich (\(steps) Stichproben)")
    for g in Mode.presets { for p in g.1 { check2(Mode(p.1.bytes) == p.1 && (0..<5).allSatisfy { p.1.level[$0] <= p.1.limit($0) && p.1.speed[$0] >= Mode.fast[p.1.fx[$0]] }, "Vorlage " + p.0) } }
    // Gleichlauf: Lampe in Echtzeit, Bild muss gleichzeitig umschalten
    lamp.edited.modes[1] = Mode(level: [0, 0, 0, 40, 0], fx: [0, 0, 0, 1, 0], speed: 12); lamp.selected = 0; lamp.selected = 1
    until("Blinken bestaetigt") { lamp.shown == lamp.edited.modes[1] }
    sim.realtime = true; sim.t0 = Date(); sim.done = 0
    var pic: [(Double, Bool)] = [], last = false, end = Date().addingTimeInterval(9), stall: [(Double, Double)] = [], before = Date().timeIntervalSinceReferenceDate
    while Date() < end {
        RunLoop.main.run(until: Date().addingTimeInterval(0.002))
        let t = Date().timeIntervalSinceReferenceDate; if t - before > 0.015 { stall.append((before, t)) }; before = t       // der Mac selbst hat gestockt
        let on = lamp.picture(lamp.edited.modes[1], at: t - EffectClock.lead)[3] > 0
        if on != last { last = on; pic.append((t, on)) }
    }
    let late = sim.changes.filter { $0.0 > end.timeIntervalSinceReferenceDate - 5 && ($0.1 == "0,0,0,40,0" || $0.1 == "0,0,0,0,0") }
    let err = late.map { c in pic.filter { $0.1 == (c.1 == "0,0,0,40,0") }.map { abs($0.0 - c.0) }.min() ?? 9 }.sorted()
    print("     Umschaltungen: \(err.count), Abweichung Mitte \(Int((err.isEmpty ? 9 : err[err.count / 2]) * 1000)) ms, groesste \(Int((err.last ?? 9) * 1000)) ms")
    let t9 = end.timeIntervalSinceReferenceDate
    print("     einzeln:", late.map { c in let p = pic.filter { $0.1 == (c.1 == "0,0,0,40,0") }.min { abs($0.0 - c.0) < abs($1.0 - c.0) }?.0 ?? 0; return "\(Int((c.0 - t9) * 1000)):\(Int((p - c.0) * 1000))" }.joined(separator: " "), "| Mac stockt:", stall.filter { $0.1 > t9 - 5 }.map { "\(Int(($0.0 - t9) * 1000))+\(Int(($0.1 - $0.0) * 1000))" }.joined(separator: " "))
    until("Bild laeuft im Takt der Lampe (unter 40 ms)", 0.1) { err.count >= 8 && err.last! < 0.04 }
    sim.realtime = false; end = Date()
    lamp.live = false; until("Vorschau aus") { sim.duty == "-" }
    lamp.addMode(); lamp.edited.modes[2] = Mode(level: [55, 5, 0, 100, 35], fx: [3, 5, 0, 4, 2], speed: 33, phase: [0, 15, 0, 3, 8]); lamp.edited.modes[2].speed = [33, 160, 5, 10, 21]; lamp.edited.startMode = 2; lamp.edited.autoOff = 90; lamp.edited.days = 0b0011111; lamp.edited.from = 68; lamp.edited.to = 4; lamp.edited.status = false
    let want = lamp.edited
    lamp.save(); until("gespeichert und zurueckgelesen") { !lamp.saving && !lamp.failed && lamp.saved == want && !lamp.changed && lamp.message.hasPrefix("Gespeichert") }
    until("dauerhaft im Flash") { lamp.status?.stored == true }
    lamp.removeMode(0); guard lamp.edited.count == 2, lamp.edited.startMode == 1, lamp.changed else { print("FEHLER Loeschen"); exit(1) }
    lamp.discard(); guard lamp.edited == want, !lamp.changed else { print("FEHLER Verwerfen"); exit(1) }
    lamp.removeMode(0)
    // Reihenfolge aendern: Lampe zeigt weiter dasselbe Licht, gespeichert wird die neue Reihenfolge
    lamp.discard(); lamp.live = true; lamp.selected = 0; until("Vorschau Modus 1") { lamp.shown == want.modes[0] && lamp.status?.preview == true }
    let was = lamp.edited; mouseDrag(lamp, from: 0, rows: 2, picture: pictures.map { $0 + "/10_ziehen.png" })
    check(lamp.edited.modes[0..<3] == [was.modes[1], was.modes[2], was.modes[0]] && lamp.selected == 2 && lamp.edited.startMode == 1 && lamp.drag == nil, "Modus 1 mit der Maus nach unten gezogen")
    lamp.save(); until("neue Reihenfolge gespeichert") { !lamp.saving && !lamp.changed && lamp.saved?.modes[2] == was.modes[0] && lamp.shown == was.modes[0] }; lamp.live = false; until("Vorschau aus") { sim.duty == "-" }
    if let p = pictures { lamp.edited.trigger = 1; lamp.selected = 10; snapshot(lamp, p + "/4_allgemein.png"); lamp.edited.trigger = 0; lamp.selected = 11; lamp.readLog(); until("Protokoll") { lamp.log.contains { $0.text == "Einstellungen gespeichert" } }; snapshot(lamp, p + "/5_lampe.png") }
    }
    if part == 1 { check(Lang.missing.isEmpty, "alle gezeigten Texte uebersetzt \(Lang.missing)"); sim.proc.terminate(); print("ALLE OK"); return }
    lamp.live = false
    // Kalender: auswaehlen, speichern, auf der Lampe nachsehen
    lamp.selected = 10; lamp.edited.trigger = 1; lamp.listen = 2; until("Kalender erlaubt, Schule gefunden") { lamp.rule.title == "Schule" && lamp.plan != nil && lamp.edited.days == 0 }
    lamp.rule.freeDays = false; if let p = pictures { snapshot(lamp, p + "/7_kalender.png") }; inAll(lamp, "kalender", pictures); lamp.selected = 11; inAll(lamp, "lampe", pictures); lamp.selected = 10
    let r = lamp.rule; lamp.save(); until("Kalender-Plan gespeichert") { !lamp.saving && !lamp.failed && !lamp.changed && lamp.savedRule == r && lamp.message.hasPrefix("Gespeichert") && lamp.status!.planDays >= 41 }
    sim.put("P"); until("Plan gelesen") { !sim.planLine.isEmpty }
    func same(_ line: String) -> Bool {
        let w = line.split(separator: " ").map(String.init); guard w.count == 6 else { return false }
        let m = Calendar.current, ref = m.date(from: DateComponents(year: 2024, month: 1, day: 1))!, base = Double(w[0])!
        let today: Int = m.dateComponents([.day], from: ref, to: m.startOfDay(for: Date())).day!
        var got: [Double] = [], want: [Double] = []
        for x in w[2...] { for y in x.split(separator: "-") { got.append(base + Double(y)! * 60) } }
        for (d, h, n) in [(1, 7, 0), (1, 8, 15), (1, 12, 45), (1, 14, 0), (2, 9, 0), (2, 10, 15), (2, 15, 15), (2, 16, 30)] as [(Int, Int, Int)] { want.append(Double((today + d) * 86400 + h * 3600 + n * 60)) }
        return got.count == want.count && zip(got, want).allSatisfy { abs($0 - $1) <= 60 }
    }
    check(same(sim.planLine), "auf der Lampe stehen genau die Zeiten vom Schulweg")
    lamp.finish(); until("getrennt") { lamp.phase == .searching }; sim.planLine = ""; cal.list[1] = CalendarInfo(id: "b", title: "Schule neu", account: "")
    sim.put("M"); until("neu verbunden, Plan aufgefrischt") { lamp.phase == .ready && lamp.saved != nil && lamp.log.first?.text == "Kalender-Plan bekommen" || { lamp.readLog(); return false }() }
    lamp.listen = 0; lamp.save(); until("Kalender wieder aus") { !lamp.saving && !lamp.changed && lamp.status!.planDays == 0 && !lamp.savedRule.on }
    lamp.listen = 2; lamp.discard(); check(!lamp.changed && !lamp.rule.on && lamp.listen == 0, "Verwerfen setzt auch den Kalender zurueck"); sim.events = []
    // Verbrauch: fuenf Tage je eine Stunde Licht mit Modus 1, dann muss die Vorhersage stimmen
    lamp.edited.modes[0] = Mode(level: [20, 0, 0, 20, 0]); lamp.edited.autoOff = 0; lamp.edited.count = 2; lamp.edited.startMode = 0; lamp.save(); until("fuer den Verbrauch gespeichert") { !lamp.saving && !lamp.changed }
    lamp.usage.map { check($0.days.isEmpty && $0.tomorrow == nil, "anfangs noch nichts gelernt") } ?? check(false, "Verbrauch gelesen"); lamp.selected = 12; if let p = pictures { snapshot(lamp, p + "/11_akku_neu.png") }
    for t in 0..<9 { link(lamp, [2, 1, 0]); until("Licht an") { lamp.status?.light == true }; sim.put("J 3600"); link(lamp, [2, 0, 0]); until("Licht aus") { lamp.status?.light == false }; sim.put("U \(842 - 8 * t)"); sim.put("J 82000"); for _ in 0..<5 { sim.put("J 160") } }
    lamp.readUsage(); until("Verlauf hat 9 Tage") { lamp.usage?.days.count == 9 }
    let u = lamp.usage!; check(u.days.allSatisfy { abs($0.minutes - 60) <= 1 && abs($0.load - 40) < 0.5 && lamp.modeName($0.mode) == "Modus 1" } && (5...8).contains(u.tomorrow ?? 0) && abs(u.minutes - 60) <= 1, "gelernt: jeden Tag 1 h mit Modus 1, morgen \(u.tomorrow ?? -1) %")
    lamp.readHistory(); until("Akku-Kurve gelesen") { lamp.history.count == 169 }
    check(zip(lamp.history, lamp.history.dropFirst()).allSatisfy { $0.date >= $1.date && $0.percent <= $1.percent + 2 } && (38...44).contains(lamp.history[0].percent) && lamp.history.last!.percent > 75, "Kurve faellt von \(lamp.history.last!.percent) auf \(lamp.history[0].percent) %")
    until("Akku noch gut") { !lamp.shouldCharge }; if let p = pictures { snapshot(lamp, p + "/12_akku.png") }; inAll(lamp, "akku", pictures)
    if let p = pictures {                             // erfundene Woche mit Laden, nur fuer das Bild
        let week = { for s in 0..<2 { var b = Array("BAT1".utf8) + [UInt8(s), 168, 20, 58, 0, 0, 0, 0]; for i in 0..<84 { let k = i + s * 84, v = k < 90 ? 58 + k * 4 / 10 : k < 94 ? 94 - (k - 90) * 18 : 24 + (k - 94) / 2; b.append(UInt8(v) | (k >= 90 && k < 94 ? 128 : 0)) }; lamp.got(5, b) } }
        lamp.hover = Date() - 50 * 3600; snapshot(lamp, p + "/15_kurve.png", fill: week); snapshot(lamp, p + "/16_kurve_dunkel.png", dark: true, fill: week); lamp.hover = nil
    }
    sim.put("U 748"); sim.put("J 20"); for _ in 0..<8 { sim.put("J 11") }; until("Akku fast leer: Hinweis") { lamp.shouldCharge && (lamp.battery.percent ?? 99) <= 20 }; if let p = pictures { snapshot(lamp, p + "/13_akku_leer.png", dark: true) }; sim.put("U 770"); for _ in 0..<8 { sim.put("J 11") }
    sim.put("C 1"); sim.put("U \(805 + 22)"); sim.put("J 11"); sim.put("J 11"); until("Laden wird erkannt") { lamp.battery.charging }
    lamp.readHistory(); until("Kurve am Lader") { lamp.history.first?.charging == true }; print("     Jetzt \(lamp.status?.battery ?? -1) %, davor \(lamp.history.prefix(4).map { "\($0.percent)\($0.charging ? "+" : "")" })"); until("geladen seit dem Auflegen") { let alt = lamp.history.first { !$0.charging }!.percent; return lamp.chargedSince == lamp.status!.battery! - alt && lamp.chargedSince! >= 10 }; print("     +\(lamp.chargedSince!) %, Stand \(lamp.battery.percent!) %")
    if let p = pictures { lamp.selected = 12; snapshot(lamp, p + "/17_laden.png") }; inAll(lamp, "laden", pictures); sim.put("C 0"); sim.put("U 790"); sim.put("J 11"); until("Laden vorbei") { !lamp.battery.charging && lamp.chargedSince == nil }
    lamp.readLog(); until("Protokoll wieder da") { lamp.log.contains { $0.text == "Befehl: Licht aus" || $0.text == "Licht aus" || $0.text == "Einstellungen gespeichert" } }
    lamp.reset(); until("Grundeinstellung") { lamp.saved?.count == 1 && !lamp.changed }
    lamp.forget(); until("Kopplungen geloescht") { lamp.message.hasPrefix("Kopplungen") }
    lamp.edited.trigger = 1; let mine = lamp.edited
    lamp.finish(); until("Fertig: Lampe trennt") { sim.events == ["D"] && lamp.phase == .searching }
    sim.put("M"); until("wieder verbunden, eigene Aenderung noch da") { lamp.phase == .ready && lamp.edited == mine && lamp.changed && lamp.saved != nil && lamp.status != nil }
    check(!lamp.canSleep, "Ausschalten erst nach dem Speichern")
    lamp.save(); until("Uhr als Ausloeser gespeichert") { lamp.saved?.trigger == 1 && !lamp.changed }
    sim.events = []; lamp.sleep(); until("Ganz aus: Lampe trennt") { sim.events == ["D"] && lamp.phase == .searching && lamp.goodbye.contains("ganz aus") }
    if let p = pictures { snapshot(lamp, p + "/14_ganz_aus.png") }
    sim.put("J 86400"); sim.put("M"); until("nach einem Tag wieder verbunden") { lamp.phase == .ready && lamp.saved?.trigger == 1 && lamp.goodbye.isEmpty && lamp.status != nil }; lamp.readLog(); until("Ganz aus steht im Protokoll") { lamp.log.contains { $0.text == "Ganz ausgeschaltet" } }
    if lamp.hasRides {
        lamp.finish(); until("getrennt") { lamp.phase == .searching }; sim.put("K"); sim.put("J 400"); sim.put("K"); sim.put("J 400"); sim.put("M"); until("nach einer Fahrt verbunden") { lamp.phase == .ready && lamp.status != nil && lamp.saved != nil }
        lamp.readRides(); until("Fahrt steht in der Liste") { lamp.rides.count == 1 && lamp.usage != nil }; let r = lamp.rides[0]; check((6...7).contains(r.minutes) && !r.watch && r.load > 0 && r.date.map { abs($0.timeIntervalSinceNow) < 3600 } == true, "\(r.minutes) min, \(r.load) %h, \(r.date!)")
    }
    if lamp.hasModeUse {                              // zwei Modi leuchten lassen, dann muss die Seite zur Lampe passen
        let a = Mode(level: [25, 0, 0, 20, 0]), b = Mode.presets[0].1[0].1                                     // die Fahrt davor war mit der Grundeinstellung
        lamp.edited.count = 2; lamp.edited.modes[0] = a; lamp.edited.modes[1] = b; lamp.edited.startMode = 0; lamp.edited.autoOff = 0; lamp.save(); until("zwei Modi gespeichert") { !lamp.saving && !lamp.changed && lamp.saved?.count == 2 }
        func ruhe(_ v: Int) { sim.put("U \(v)"); sim.put("J 400"); for _ in 0..<8 { sim.put("J 11") } }
        lamp.finish(); until("getrennt") { lamp.phase == .searching }
        ruhe(825); sim.put("K"); sim.put("J 5400"); sim.put("K"); sim.put("K"); ruhe(805)                      // 90 min Modus 1, Akku von 76,7 auf 61,6 %
        sim.put("K"); sim.put("K"); sim.put("T 5900"); sim.put("K"); sim.put("J 400"); sim.put("M")            // 3 min Modus 2 blinkt Schritt fuer Schritt
        until("nach zwei Modi verbunden", 90) { lamp.phase == .ready && lamp.status != nil && lamp.saved != nil }
        lamp.selected = 14; lamp.readModeUse(); lamp.readRides(); until("Seite Verbrauch gelesen") { lamp.modeRuns.count == 3 && lamp.modeStats.count == 3 && lamp.rides.count == 3 && lamp.usage != nil }
        let r = lamp.modeRuns, f = lamp.rides, x = lamp.modeRows; print("     Liste \(r.map { "\($0.minutes) min \(lamp.mode(of: $0).map { "Modus \($0.index + 1)" } ?? "?")" }), Fahrten \(f.map { "\($0.minutes) min \($0.load) %h" }), \(x.map { "\($0.need!.text), \($0.need!.measured ? "gemessen" : "geschaetzt")" })")
        check(r.map { lamp.mode(of: $0)?.index } == [1, 0, nil] && r.map(\.slot) == [1, 0, 0] && r[0].minutes == 3 && abs(r[1].minutes - 90) <= 1 && r.allSatisfy { !$0.dimmed && $0.date.map { abs($0.timeIntervalSinceNow) < 4 * 3600 } == true }, "die Lampe weiss, welcher Modus wann an war")
        check(lamp.stat(b)?.minutes == 3 && lamp.stat(a)?.minutes == r[1].minutes && lamp.modeStats.map(\.id) == [b.id, a.id, Mode(level: [20, 0, 0, 20, 0]).id], "Zeit je Modus")
        check(abs(f[0].load - b.load * 5900 / 32 / 3600) < 0.15 && abs(f[1].load - a.load * 1.5) < 0.5, "Helligkeit gerechnet wie in der Lampe: \(f[0].load) und \(f[1].load) %h")
        check(x[0].need!.measured && abs(x[0].need!.perHour - 10.1) < 0.6 && !x[1].need!.measured && abs(x[1].need!.perHour - b.load * lamp.usage!.rate) < 1e-9 && abs(lamp.cost(r[1])! - 16) <= 1, "Modus 1 gemessen, Modus 2 geschaetzt")
        if let p = pictures { snapshot(lamp, p + "/19_verbrauch.png") }; inAll(lamp, "verbrauch", pictures)
    }
    if lamp.hasSignals {                              // Bremslicht, Blinker, Gruppe: alles, was ohne Funkpaket geht
        lamp.selected = 15; lamp.watchRadio(true); until("Seite Signale: Lampe hat geantwortet") { lamp.radio != nil || lamp.radioMissing }
        if lamp.radioMissing { print("----  Signale UEBERSPRUNGEN: diese Firmware antwortet noch nicht mit LMM1"); check(!lamp.failed, "kein Fehler, nur der Hinweis"); if let p = pictures { snapshot(lamp, p + "/20_signale.png") } } else {
            let r = lamp.radio!; check(!r.receive && !r.brake && !r.turn && !r.follow && r.side == 0 && !r.hasGroup && r.state == .idle && r.shown == 0, "am Anfang alles aus")
            lamp.change { $0.side = 3 }; until("Seite gespeichert") { lamp.radio?.side == 3 && lamp.radioWish == nil }
            for (t, x) in zip(Radio.tests, [0x10, 0x20, 0x30, 0x01, 0x00]) { lamp.testSignal(t.value); until("Test \(t.name)") { lamp.radio?.shown == x } }
            lamp.groupText = "1122AB44"; lamp.setGroup(); until("Gruppe gespeichert, Empfang an") { lamp.radio?.number == "1122AB44" && lamp.radio?.receive == true && lamp.radio?.brake == true && lamp.radio?.turn == true }
            if let p = pictures { snapshot(lamp, p + "/20_signale.png") }; inAll(lamp, "signale", pictures); lamp.watchRadio(true)
            lamp.learn(true); until("Koppeln laeuft") { lamp.radio?.state == .learning && lamp.radio!.left > 0 }; sim.put("J 61"); until("Koppeln: Zeit vorbei, Gruppe bleibt") { lamp.radio?.state == .timeout && lamp.radio?.number == "1122AB44" }
            lamp.learn(true); until("noch einmal") { lamp.radio?.state == .learning }; lamp.learn(false); until("abgebrochen") { lamp.radio?.state != .learning }
            lamp.deleteGroup(); until("Gruppe geloescht, Empfang aus") { lamp.radio?.hasGroup == false && lamp.radio?.receive == false }; check(!lamp.failed && !lamp.changed, "sonst nichts veraendert")
        }
        lamp.watchRadio(false)
    }
    if lamp.hasName {                                 // Umbenennen mit der echten Firmware: Umlaut, Emoji, 12 Bytes, alles Verbotene, zurueck
        lamp.selected = 11; until("Name gelesen") { lamp.lampName == "Firefly" && lamp.nameText == "Firefly" }
        for n in ["Rad", "Grünes Rad", "🚲 Rot", "abcdefghijkl", "Firefly 2"] { check2(LampName.fault(n) == nil, "erlaubt: \(n)"); lamp.rename(n); until("heisst jetzt \(n)") { lamp.nameState == .saved && lamp.lampName == n && lamp.displayName == n } }
        if let p = pictures { snapshot(lamp, p + "/21_name.png") }; inAll(lamp, "name", pictures)
        func roh(_ b: [UInt8]) -> Bool? { lamp.status?.lastCmd = 0; link(lamp, [0x3B] + b); let e = Date() + 3; while lamp.status?.lastCmd != 0x3B && Date() < e { RunLoop.main.run(until: Date().addingTimeInterval(0.01)) }; return lamp.status?.lastCmd == 0x3B ? lamp.status?.lastOK : nil }
        for n in LampName.testBad + ["Rad"] { let a = LampName.fault(n) == nil, b = roh(LampName.bytes(n)); check2(a == b, "Regeln verschieden bei \(n.debugDescription): App \(a), Lampe \(String(describing: b))") }
        print("OK   App und Lampe lehnen dieselben \(LampName.testBad.count) Namen ab")
        lamp.ask(18); until("Lampe nennt den Namen von eben") { lamp.lampName == "Rad" }
        until("Name dauerhaft im Flash") { lamp.status?.stored == true }
        lamp.finish(); until("getrennt") { lamp.phase == .searching }; sim.put("J 5"); sim.put("M"); until("nach neuem Verbinden heisst sie noch so") { lamp.phase == .ready && lamp.lampName == "Rad" && lamp.saved != nil }
        lamp.rename("Firefly"); until("wieder Firefly") { lamp.nameState == .saved && lamp.lampName == "Firefly" }; check(!lamp.failed && !lamp.changed, "sonst nichts veraendert")
    } else if (lamp.status?.firmware ?? 0) >= 16 { check(false, "Firmware 1.16 kennt Ansicht 18") }
    if lamp.hasMeasured {                             // Ansicht 19: was die Lampe wirklich misst
        lamp.debug = true; lamp.selected = 12; until("Ansicht 19 gelesen", 15) { lamp.measured != nil }; let m = lamp.measured!, s = m.single
        check(s.allSatisfy { $0 > 0 } && (s.reduce(0, +) + 2) / 4 == m.raw && m.age <= 11, "Mittelwert \(m.raw) aus \(s), vor \(m.age) s")
        lamp.measured = nil; lamp.measuredAsked = .distantPast; sim.put("U 815"); sim.put("J 400"); for _ in 0..<8 { sim.put("J 11") }
        until("Ruhewert folgt der Spannung", 15) { if let m = lamp.measured, m.rest.map({ abs($0 - 815) <= 6 }) != true { lamp.measuredAsked = .distantPast }; return lamp.measured?.raw == 815 && lamp.measured?.rest.map { abs($0 - 815) <= 6 } == true }
        check(lamp.measured!.latest.first == 815 && !lamp.failed && lamp.samples.last?.rest == lamp.measured!.rest, "Ruhewert \(lamp.measured!.rest!), letzte \(lamp.measured!.latest)"); if let p = pictures { snapshot(lamp, p + "/21_messwerte.png", height: 1500) }; inAll(lamp, "messwerte", pictures); lamp.debug = false
    }
    if lamp.hasPair {
        sim.events = []; lamp.pair(); until("iPhone koppeln: Lampe trennt, App zeigt die Schritte") { sim.events == ["D"] && lamp.phase == .searching && lamp.pairing && lamp.goodbye.isEmpty }
        inAll(lamp, "koppeln", pictures); sim.put("J 185"); sim.put("M"); until("danach wieder verbunden") { lamp.phase == .ready && !lamp.pairing && lamp.status != nil && lamp.saved != nil }
    }
    lamp.update(); until("Update-Modus erreicht", 15) { sim.events.contains("B") }
    check(Lang.missing.isEmpty, "alle gezeigten Texte uebersetzt \(Lang.missing)")
    sim.proc.terminate(); print("ALLE OK")
}
func testMouse(_ picture: String?) {   // ohne Simulator: Liste mit vier Modi, Zeilen ziehen und anklicken
    var c = Config(); c.count = 4; for i in 0..<4 { c.modes[i].level[0] = 20 * i + 10 }; c.startMode = 3
    func fresh() -> Lamp { let l = Lamp(); l.live = false; l.phase = .ready; l.got(4, c.bytes); return l }
    for (a, z) in [(0, 2), (3, 0), (1, 2), (2, 1), (0, 3)] {
        let l = fresh(); mouseDrag(l, from: a, rows: z - a, picture: a == 0 && z == 2 ? picture : nil); let got = l.edited.modes[0..<4].map { ($0.level[0] - 10) / 20 }
        var w = [0, 1, 2, 3]; w.insert(w.remove(at: a), at: z); check(got == w && l.selected == z && l.drag == nil && l.edited.startMode == w.firstIndex(of: 3), "Maus zieht Modus \(a + 1) auf Platz \(z + 1): \(got.map { $0 + 1 })")
    }
    let l = fresh(); mouseDrag(l, from: 2, rows: 0, picture: nil); check(l.selected == 2 && !l.changed, "Klick waehlt nur aus")
}
func testEight(_ a: [String]) {                     // mit Firmware 8 geht alles ausser dem neuen Knopf
    let lamp = Lamp(), sim = SimLink(lamp, a); lamp.link = sim
    until("Firmware 8 geht weiter") { lamp.saved != nil && lamp.status?.firmware == 8 && !lamp.oldFirmware && lamp.usage != nil }; check(!lamp.canSleep, "ohne Ausschalten"); sim.proc.terminate()
}
func testOld(_ a: [String], picture: String) {       // Lampe hat noch Firmware 3
    let lamp = Lamp(), sim = SimLink(lamp, a); lamp.link = sim
    until("Alte Firmware erkannt") { lamp.oldFirmware && lamp.status != nil }
    snapshot(lamp, picture + "/6_alte_firmware.png")
    lamp.update(); until("Update-Modus aus alter Firmware", 15) { sim.events.contains("B") }
    sim.proc.terminate()
}
struct Icon: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 185).fill(LinearGradient(colors: [Color(white: 0.24), Color(white: 0.07)], startPoint: .top, endPoint: .bottom)).frame(width: 824, height: 824)
            Circle().stroke(.red, lineWidth: 64).frame(width: 470, height: 470).shadow(color: .red, radius: 60)
            Circle().fill(.white).frame(width: 210, height: 210).shadow(color: .white, radius: 80)
        }.frame(width: 1024, height: 1024)
    }
}
@main enum Start {
    static func main() {
        let a = Array(CommandLine.arguments.dropFirst())
        MainActor.assumeIsolated {
            if a.first?.hasPrefix("--") == true { Lang.choice = "de" }
            switch a.first {
            case "--test-sprachen": testLang()
            case "--test-durchsage": _ = NSApplication.shared; testHeard(a.count > 1 ? a[1] : nil)
            case "--test-roh": _ = NSApplication.shared; testRaw(a.count > 1 ? a[1] : nil)
            case "--test-teilen": _ = NSApplication.shared; testShare(a.count > 1 ? a[1] : nil)
            case "--test-kurve": _ = NSApplication.shared; testCurve(a.count > 1 ? a[1] : nil)
            case "--test-version": _ = NSApplication.shared; testVersion(a.count > 1 ? a[1] : nil)
            case "--test-verbrauch": _ = NSApplication.shared; testUse(a.count > 1 ? a[1] : nil)
            case "--test-signale": _ = NSApplication.shared; testSignals(a.count > 1 ? a[1] : nil)
            case "--test-lampen": _ = NSApplication.shared; testLamps(a.count > 1 ? a[1] : nil)
            case "--test-iphone": _ = NSApplication.shared; testPhone(a.count > 1 ? a[1] : nil)
            case "--test-fahrten": _ = NSApplication.shared; testRides(a.count > 1 ? a[1] : nil)
            case "--test-plan": testPlan(); testBattery()
            case "--test": _ = NSApplication.shared; test(Array(a[1...3]), pictures: a.count > 4 ? a[4] : nil, part: a.count > 5 ? Int(a[5])! : 0)
            case "--test-maus": _ = NSApplication.shared; NSApp.setActivationPolicy(.accessory); testMouse(a.count > 1 ? a[1] : nil)
            case "--test-acht": _ = NSApplication.shared; testEight(Array(a[1...3]))
            case "--test-alt": _ = NSApplication.shared; testOld(Array(a[1...3]), picture: a[4])
            case "--icon":
                let r = ImageRenderer(content: Icon()); r.scale = 1
                try! NSBitmapImageRep(cgImage: r.cgImage!).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[1]))
            default: FireflyApp.main()
            }
        }
    }
}
