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
func snapshot(_ lamp: Lamp, _ file: String, dark: Bool = false, fill: (() -> Void)? = nil) {
    let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 820, height: 660), styleMask: [.titled], backing: .buffered, defer: false)
    let v = NSHostingView(rootView: MainView(lamp: lamp).frame(width: 820, height: 660).background(Color(nsColor: .windowBackgroundColor)))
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
    let y0 = 660 - (12 + 14 + 3 + 22 + 47 * Double(from))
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
    for b in Lang.blocks { for t in b { for v in ["{0}", "{1}", "\n\n", "firefly_v11_dfu.zip"] { check2(t.contains(v) == b[0].contains(v), "Platzhalter \(v) in: \(t)") } } }
    var fest = Mode.channels + Mode.effects + LogLine.names.values; for g in Mode.presets { fest.append(g.0); fest += g.1.map(\.0) }
    for t in fest { _ = tr(t) }; check(Lang.missing.isEmpty, "Muster, Vorlagen, Ereignisse uebersetzt \(Lang.missing)")
    let l = Lamp(), d = UserDefaults(suiteName: "firefly.test")!; d.removePersistentDomain(forName: "firefly.test"); l.store = d; l.language = "fr"; check(tr("Fertig") == "Terminé" && tr("Modus {0}", 3) == "Mode 3", "umschalten")
    Lang.choice = ""; let n = Lamp(); n.store = d; check(n.language == "fr" && Lang.current == "fr", "Sprache bleibt gemerkt"); d.removePersistentDomain(forName: "firefly.test")
}
func testHeard() {
    let ok: [UInt8] = [0xFF, 0xFF, 0x46, 0x46, 0x4C, 0x59, 50, 1]
    check(BLELink.charge(Data(ok)) == 50 && BLELink.charge(nil) == nil && BLELink.charge(Data(ok.dropLast())) == nil, "Lade-Durchsage lesen")
    for i in [0, 1, 2, 5, 6, 7] { var b = ok; b[i] = 200; check(BLELink.charge(Data(b)) == nil, "falsches Byte \(i) abgelehnt") }
    let l = Lamp(); l.hear(50); check(l.heard == 50 && l.phase != .ready, "Stand ohne Verbindung gemerkt")
}
func test(_ a: [String], pictures: String?) {
    let lamp = Lamp(), sim = SimLink(lamp, a), cal = FakeCalendar(); lamp.link = sim; lamp.source = cal
    if let p = pictures { snapshot(Lamp(), p + "/1_verbinden.png") }; inAll(Lamp(), "verbinden", pictures); let hl = Lamp(); hl.hear(50); if let p = pictures { snapshot(hl, p + "/18_durchsage.png") }; inAll(hl, "durchsage", pictures)
    until("verbunden, Einstellungen und Akku gelesen") { lamp.saved != nil && lamp.status != nil && !lamp.log.isEmpty && lamp.battery.percent == 95 }
    guard lamp.edited.count == 1, lamp.edited.modes[0].level == [20, 0, 0, 20, 0] else { print("FEHLER Grundeinstellung"); exit(1) }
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
    var pic: [(Double, Bool)] = [], last = false, end = Date().addingTimeInterval(9)
    while Date() < end {
        RunLoop.main.run(until: Date().addingTimeInterval(0.002))
        let t = Date().timeIntervalSinceReferenceDate, on = lamp.picture(lamp.edited.modes[1], at: t - EffectClock.lead)[3] > 0
        if on != last { last = on; pic.append((t, on)) }
    }
    let late = sim.changes.filter { $0.0 > end.timeIntervalSinceReferenceDate - 5 && ($0.1 == "0,0,0,40,0" || $0.1 == "0,0,0,0,0") }
    let err = late.map { c in pic.filter { $0.1 == (c.1 == "0,0,0,40,0") }.map { abs($0.0 - c.0) }.min() ?? 9 }.sorted()
    print("     Umschaltungen: \(err.count), Abweichung Mitte \(Int((err.isEmpty ? 9 : err[err.count / 2]) * 1000)) ms, groesste \(Int((err.last ?? 9) * 1000)) ms")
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
    sim.put("U 748"); sim.put("J 20"); for _ in 0..<8 { sim.put("J 11") }; until("Akku fast leer: Hinweis") { lamp.shouldCharge && (lamp.battery.percent ?? 99) <= 20 }; if let p = pictures { snapshot(lamp, p + "/13_akku_leer.png", dark: true) }; sim.put("U 850"); for _ in 0..<8 { sim.put("J 11") }
    sim.put("C 1"); sim.put("U \(790 + 22)"); sim.put("J 11"); sim.put("J 11"); until("Laden wird erkannt") { lamp.battery.charging }
    lamp.readHistory(); until("geladen seit dem Auflegen") { (lamp.chargedSince ?? 0) >= 10 }; print("     +\(lamp.chargedSince!) %, Stand \(lamp.battery.percent!) %")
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
            case "--test-durchsage": testHeard()
            case "--test-plan": testPlan(); testBattery()
            case "--test": _ = NSApplication.shared; test(Array(a[1...3]), pictures: a.count > 4 ? a[4] : nil)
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
