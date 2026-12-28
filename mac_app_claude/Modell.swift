//#claude  Firefly einstellen: Datenformat und Ablauf (passt zu custom_fw_claude/firefly_v16/main.c)
import Foundation
import Combine

struct Mode: Equatable {
    var level = [0, 0, 0, 0, 0]       // Prozent: Weiss, Rot rechts, Rot links, roter Ring, gelber Ring
    var fx = [0, 0, 0, 0, 0]          // Muster
    var speed = [16, 16, 16, 16, 16]  // Durchlauf in 1/16 s, je LED
    var phase = [0, 0, 0, 0, 0]       // Versatz in 1/16 Durchlauf, je LED

    static let channels = ["Weiß vorne", "Rot rechts", "Rot links", "Roter Ring", "Gelber Ring"]
    static let effects = ["dauernd an", "blinken", "hell und schwach", "kurz blitzen", "Doppelblitz", "pulsieren",
                          "Dreifachblitz", "Dauerlicht + Blitz", "Dauerlicht + Doppelblitz", "atmen", "ausklingen"]
    static let order = [0, 2, 1, 3, 4, 6, 7, 8, 5, 9, 10]                       // Reihenfolge im Menue
    static let share = [10, 20, 17, 80, 40, 20, 30, 30, 24, 20, 25]            // wie in der Firmware: 10 / Leuchtanteil
    static let fast = [5, 5, 5, 5, 10, 5, 16, 5, 10, 5, 5]                      // schnellstes Tempo, sonst mehr als gut 3 Blitze pro Sekunde
    static let presets: [(String, [(String, Mode)])] = [
        ("Nach Studien", [
            ("Hinten: hell und schwach, 1 s", Mode(level: [0, 65, 65, 20, 0], fx: [0, 2, 2, 0, 0], speed: 16)),
            ("Vorne: hell und schwach, 1 s", Mode(level: [80, 0, 0, 0, 0], fx: [2, 0, 0, 0, 0], speed: 16)),
        ]),
        ("Dauerlicht", [
            ("Hinten", Mode(level: [0, 40, 40, 40, 0])),
            ("Vorne", Mode(level: [60, 0, 0, 0, 0])),
            ("Weiß und roter Ring", Mode(level: [20, 0, 0, 20, 0])),
        ]),
        ("Weitere Muster", [
            ("Rot im Wechsel", Mode(level: [0, 60, 60, 30, 0], fx: [0, 1, 1, 0, 0], speed: 12, phase: [0, 0, 8, 0, 0])),
            ("Rotes Lauflicht", Mode(level: [0, 60, 60, 60, 0], fx: [0, 10, 10, 10, 0], speed: 20, phase: [0, 10, 0, 5, 0])),
            ("Dauerlicht mit Doppelblitz", Mode(level: [0, 60, 60, 20, 0], fx: [0, 8, 8, 0, 0], speed: 20)),
            ("Rot atmen", Mode(level: [0, 0, 0, 60, 0], fx: [0, 0, 0, 9, 0], speed: 40)),
            ("Gelb blinken", Mode(level: [0, 0, 0, 0, 60], fx: [0, 0, 0, 0, 1], speed: 16)),
            ("Ringe im Wechsel", Mode(level: [0, 0, 0, 50, 50], fx: [0, 0, 0, 1, 1], speed: 16, phase: [0, 0, 0, 0, 8])),
            ("Weiß blitzen", Mode(level: [80, 0, 0, 20, 0], fx: [3, 0, 0, 0, 0], speed: 16)),
        ]),
    ]
    /// Obergrenze wie in der Firmware (level_max)
    func limit(_ k: Int) -> Int {
        var l = level[1] > 0 || level[2] > 0 ? 40 : k == 4 ? 50 : 100, top = 100
        if k >= 3 && level[3] > 0 && level[4] > 0 { l = l == 40 ? 20 : 50; top = 50 }
        return min(top, l * Mode.share[fx[k]] / 10)
    }
    /// Helligkeit beim Schritt t (32 pro Sekunde), rechnet genau wie level_now in der Firmware
    func now(_ k: Int, _ t: Int) -> Int {
        let v = min(level[k], limit(k)), n = max(Mode.fast[fx[k]], speed[k]) * 2, w = n / 10
        let p = (t % n + n - n * phase[k] / 16) % n
        let blitz = p < n / 8, zwei = blitz || (p >= n / 4 && p < n / 4 + n / 8)
        let x = (p < n / 2 ? p : n - p) * 200 / n, puls = v * x * x / 10000, y = 100 - p * 100 / n
        switch fx[k] {
        case 1: return p < n / 2 ? v : 0
        case 2: return p < n / 2 ? v : (v + 9) / 10
        case 3: return blitz ? v : 0
        case 4: return zwei ? v : 0
        case 5: return puls
        case 6: return p < 5 * w && p / w % 2 == 0 ? v : 0
        case 7: return blitz ? v : (v + 4) / 5
        case 8: return zwei ? v : (v + 4) / 5
        case 9: return puls > v / 10 ? puls : (v + 9) / 10
        case 10: return v * y * y / 10000
        default: return v
        }
    }
    var blinking: [Int] { (0..<5).filter { level[$0] > 0 && fx[$0] > 0 } }
    mutating func setEffect(_ k: Int, _ f: Int) { fx[k] = f; setSpeed(k, speed[k]) }
    mutating func setSpeed(_ k: Int, _ v: Int) { speed[k] = min(160, max(Mode.fast[fx[k]], v)) }
    mutating func sameSpeed(as k: Int) { let v = speed[k]; for i in 0..<5 { setSpeed(i, v) } }
    /// Versatz so verteilen, dass die blinkenden LEDs reihum drankommen
    mutating func spread() { let b = [2, 3, 0, 4, 1].filter { blinking.contains($0) }; for (i, k) in b.enumerated() { phase[k] = i * 16 / b.count } }

    /// Kurz fuer die Liste: welches Muster faellt auf?
    var summary: String { level.allSatisfy { $0 == 0 } ? "aus" : blinking.first.map { Mode.effects[fx[$0]] } ?? "Dauerlicht" }

    init(level: [Int] = [0, 0, 0, 0, 0], fx: [Int] = [0, 0, 0, 0, 0], speed: Int = 16, phase: [Int] = [0, 0, 0, 0, 0]) {
        self.level = level; self.fx = fx; self.speed = Array(repeating: speed, count: 5); self.phase = phase
    }
    static let size = 15
    init?(_ d: [UInt8]) {
        guard d.count == Mode.size, d[0..<5].allSatisfy({ $0 <= 100 }), d[5..<10].allSatisfy({ $0 & 15 < Mode.effects.count }) else { return nil }
        level = d[0..<5].map { Int($0) }; fx = d[5..<10].map { Int($0 & 15) }; phase = d[5..<10].map { Int($0 >> 4) }; speed = d[10..<15].map { Int($0) }
    }
    var bytes: [UInt8] { level.map { UInt8($0) } + (0..<5).map { UInt8(fx[$0] | phase[$0] << 4) } + speed.map { UInt8($0) } }
}

struct Config: Equatable {
    var trigger = 0, startMode = 0, count = 1, autoOff = 0, status = true
    var days = 0, from = 24, to = 88    // Tage als Bits ab Montag, 0 = immer; Zeiten in Viertelstunden
    var modes = Array(repeating: Mode(), count: 5)

    var bytes: [UInt8] {
        [3, UInt8(trigger), UInt8(startMode), UInt8(count), UInt8(autoOff), UInt8(status ? 1 : 0) | UInt8(days << 1), UInt8(from), UInt8(to)] + modes.flatMap(\.bytes)
    }
    init() {}
    init?(_ d: [UInt8]) {
        guard d.count == 8 + 5 * Mode.size, d[0] == 3, (1...5).contains(d[3]), d[2] < d[3] else { return nil }
        trigger = Int(d[1]); startMode = Int(d[2]); count = Int(d[3]); autoOff = Int(d[4]); status = d[5] & 1 != 0
        days = Int(d[5] >> 1); from = Int(d[6]); to = Int(d[7])
        for i in 0..<5 {
            guard let m = Mode(Array(d[(8 + Mode.size * i)..<(8 + Mode.size * (i + 1))])) else { return nil }
            modes[i] = m
        }
    }
    /// Befehle zum Speichern: Stuecke zu 18 Bytes, dann Pruefsumme
    var packets: [[UInt8]] {
        let b = bytes
        var out = stride(from: 0, to: b.count, by: 18).map { [0x10, UInt8($0)] + b[$0..<min($0 + 18, b.count)] }
        let c = crc16(b)
        out.append([0x11, UInt8(c & 255), UInt8(c >> 8)])
        return out
    }
}

struct Status: Equatable {
    var firmware = 11, battery: Int? = nil, light = false, charging = false, low = false, stored = true, preview = false, empty = false
    var phoneBond = false, watchBond = false, uptime = 0, lastCmd = 0, lastOK = false
    var step: Int?                    // so viele Schritte (32 pro s) laeuft der Effekt auf der Lampe schon
    var raw = 0                       // Akku-Messwert (0 = keiner)
    var planDays = 0                  // so lange reicht der Kalender-Plan auf der Lampe noch
    /// ohne das, was sich immer aendert und nirgends sofort zu sehen ist
    var visible: Status { var s = self; s.uptime = 0; s.lastCmd = 0; s.lastOK = false; s.step = nil; return s }
    init() {}
    init?(_ d: [UInt8]) {
        guard d.count >= 14, d[0] == 1 else { return nil }
        firmware = Int(d[1]); battery = d[2] == 255 ? nil : Int(d[2])
        light = d[3] & 1 != 0; charging = d[3] & 2 != 0; low = d[3] & 4 != 0; stored = d[3] & 8 != 0; preview = d[3] & 16 != 0; empty = d[3] & 32 != 0
        phoneBond = d[5] & 1 != 0; watchBond = d[5] & 2 != 0
        raw = Int(d[6]) | Int(d[7]) << 8
        uptime = (0..<4).reduce(0) { $0 | Int(d[8 + $1]) << (8 * $1) }
        lastCmd = Int(d[12]); lastOK = d[13] != 0
        if d.count == 20 { planDays = Int(d[15]); step = (0..<4).reduce(0) { $0 | Int(d[16 + $1]) << (8 * $1) } }
    }
}

struct LogLine: Identifiable, Equatable {
    let id: Int, time: Int, text: String
    static let names = [1: "Lampe gestartet", 2: "Gerät verbunden", 3: "Gerät getrennt", 4: "Verbindung verschlüsselt", 5: "iPhone-Mitteilungen bereit",
        6: "Uhr nutzt den Sensor", 7: "Uhr nutzt den Sensor nicht mehr", 8: "Befehl: Licht an", 9: "Befehl: Licht aus", 10: "Taste gedrückt",
        11: "Einstell-Modus an", 12: "Einstell-Modus aus", 13: "Fremdes Gerät abgelehnt", 14: "Akku leer, Licht aus", 15: "Automatisch ausgeschaltet", 16: "Einstellungen gespeichert",
        17: "Ruhezeit beginnt", 18: "Lampe hört wieder zu", 19: "Kalender-Plan bekommen",
        20: "Akku-Stand gezeigt", 21: "Akku-Warnung gezeigt", 22: "Ganz ausgeschaltet", 23: "Akku knapp, Licht wird dunkler",
        24: "Fernbedienung gekoppelt", 25: "Keine Fernbedienung gefunden", 26: "Zuhören hat nicht geklappt"]
    static func parse(_ d: [UInt8]) -> [LogLine] {
        stride(from: 0, to: d.count - 3, by: 4).compactMap { i in
            let v = (0..<4).reduce(0) { $0 | Int(d[i + $1]) << (8 * $1) }
            return v == 0 ? nil : LogLine(id: i, time: v >> 8, text: names[v & 255] ?? tr("Ereignis {0}", v & 255))
        }.reversed()
    }
}

/// Schaetzt, wann der Effekt auf der Lampe angefangen hat. Meldungen kommen nie zu frueh an, nur unterschiedlich spaet:
/// die mit der kleinsten Verzoegerung ist die genaueste.
struct EffectClock {
    private var seen: [(at: Double, start: Double)] = [], odd: Double?
    static let lead = 0.03            // so lange braucht ein Bild etwa bis auf den Bildschirm
    var start: Double? { seen.map(\.start).min() }
    mutating func reset() { seen = []; odd = nil }
    mutating func add(_ step: Int, at: Double) {
        let s = at - Double(step) / 32
        if let old = start, s > old + 0.12 {                    // viel spaeter: einmal verzoegert oder Effekt neu gestartet?
            guard let o = odd, abs(o - s) < 0.12 else { odd = s; return }
            seen = []
        }
        odd = nil
        seen.append((at, s)); seen.removeAll { $0.at < at - 12 }
    }
    func step(_ now: Double) -> Int? { start.map { max(0, Int((now + Self.lead - $0) * 32)) } }
}

/// Akku-Anzeige in 5er-Schritten. Gerechnet wird in der Lampe; hier wird nur verhindert, dass die Zahl an einer Grenze hin und her springt.
struct BatteryGauge {
    private(set) var charging = false, percent: Int?
    private var plug: (on: Bool, since: Double)?
    mutating func reset() { self = BatteryGauge() }
    mutating func add(_ p: Int?, plugged: Bool, at: Double) {
        if plug == nil { charging = plugged }
        if plug?.on != plugged { plug = (plugged, at) }
        if at - plug!.since >= 5 { charging = plugged }       // kurzes Wackeln auf dem Ladepad nicht zeigen
        guard let p else { return }
        if let old = percent, abs(p - old) < 4 { return }
        percent = min(100, max(5, (p + 2) / 5 * 5))
    }
}

/// Akkustand, den die Lampe ohne Verbindung meldet: auf dem Ladepad (ab Firmware 11) und bei Licht (ab Firmware 1.15)
struct Heard: Equatable { let percent: Int, charging: Bool }

/// Verbindung zur Lampe: echtes Bluetooth oder Simulator
protocol Link: AnyObject {
    func write(_ d: [UInt8])
    func read(_ what: Int)            // 4 Einstellungen, 5 Protokoll
    func connect(_ id: String)        // diese gefundene Lampe verbinden
    func disconnect()
}
extension Link { func connect(_ id: String) {}; func disconnect() {} }

final class Lamp: ObservableObject {
    enum Phase: Equatable { case problem(String), askBluetooth, noBluetooth, searching, connecting, ready }
    @Published var phase = Phase.searching
    /// Die Lampe meldet sich jede Sekunde. Neu gezeichnet wird nur, wenn man etwas davon sieht, sonst alle 10 s (Angaben wie "vor 3 Minuten")
    var status: Status? { willSet {
        let t = Date().timeIntervalSinceReferenceDate
        if newValue?.visible != status?.visible || t - drawn >= 10 { drawn = t; objectWillChange.send() }
    } }
    private var drawn = 0.0
    @Published var edited = Config() { didSet { if live && loaded && !moving && edited.modes != oldValue.modes { showPreview() } } }
    @Published private(set) var saved: Config?
    @Published var log: [LogLine] = []
    @Published var message = ""
    @Published var failed = false
    @Published private(set) var saving = false
    @Published var goodbye = ""
    @Published var pairing = false                  // zeigt nach dem Knopf die Schritte am iPhone
    @Published private(set) var oldFirmware = false
    @Published var language = Lang.choice { didSet { Lang.choice = language; store?.set(language, forKey: "sprache"); if !failed { message = "" } } }
    /// Akku-Signale ohne Verbindung, je Absender eins. Zu welcher Lampe sie gehoeren, sagt nur der Name.
    @Published private(set) var heardLamps: [HeardLamp] = []
    private var heardAt: [String: Date] = [:]
    var heard: Heard? { heardLamps.max { heardAt[$0.id] ?? .distantPast < heardAt[$1.id] ?? .distantPast }?.state }
    func hear(_ h: Heard, name: String? = nil, from: String = "", at now: Date = Date()) {
        heardAt[from] = now
        var l = heardLamps
        if let i = l.firstIndex(where: { $0.id == from }) { l[i].state = h; if let n = name { l[i].name = n } } else { l.append(HeardLamp(id: from, name: name, state: h)) }
        // Vom Licht aufs Ladepad wechselt die Lampe ihre Adresse: derselbe Name von woanders ersetzt den Eintrag, sobald der alte still ist
        if let n = l.first(where: { $0.id == from })?.name { l.removeAll { $0.id != from && $0.name == n && now.timeIntervalSince(heardAt[$0.id] ?? .distantPast) > 8 } }
        if l != heardLamps { heardLamps = l }
        let wait = h.charging ? 60.0 : 20              // ist das Licht aus, soll "Licht an" bald verschwinden
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [weak self] in
            guard let self, let t = self.heardAt[from], Date().timeIntervalSince(t) >= wait - 1 else { return }
            self.heardAt[from] = nil; self.heardLamps.removeAll { $0.id == from }
        }
    }

    // Mehrere Lampen (Lampen.swift). Verbunden ist immer nur eine; alles, was zu ihr gehoert, wird beim Wechsel getauscht.
    private(set) var lampID: String?                                      // zuletzt verbundene Lampe, bleibt nach einem Abriss stehen
    private var session = 0                                               // zaehlt Verbindungen: Antworten auf alte Fragen erkennen
    @Published private(set) var known: [KnownLamp] = [] { didSet { if known != oldValue { store?.set(try? JSONEncoder().encode(known), forKey: "lampen") } } }
    @Published var forgetting: KnownLamp?                                 // offene Rueckfrage "Vergessen?"
    @Published private(set) var choices: [Chooser.Choice] = []
    @Published private(set) var mustChoose = false
    private var chooser = Chooser(), left: String?                        // left = mit "Andere Lampe" verlassen, nicht von selbst wieder verbinden
    private struct Draft { let edited: Config, saved: Config, rule: PlanRule }
    private struct Kept { let draft: Draft?, samples: [RawSample] }
    private var kept: [String: Kept] = [:]                                // was zu den anderen Lampen gehoert, solange die App laeuft
    private static func now() -> Double { ProcessInfo.processInfo.systemUptime }

    func beginSearch() { chooser.reset(); showChoices(); phase = .searching }
    private func showChoices() {
        if choices != chooser.choices { choices = chooser.choices }
        if mustChoose != chooser.mustChoose(left) { mustChoose.toggle() }
    }
    /// Eine Lampe im Einstell-Modus ist zu hoeren
    func found(_ id: String, name: String?, rssi: Int, at t: Double = Lamp.now()) {
        guard phase == .searching else { return }
        chooser.hear(id, LampName.shown(name), rssi, at: t); showChoices()
    }
    /// Etwa zweimal pro Sekunde beim Suchen
    func tick(at t: Double = Lamp.now()) {
        guard phase == .searching else { return }
        chooser.prune(at: t); showChoices()
        if let id = chooser.auto(at: t, not: left) { connect(id) }
    }
    func connect(_ id: String) {
        guard phase == .searching, choices.contains(where: { $0.id == id }) else { return }
        phase = .connecting; link?.connect(id)
    }
    var canSwitch: Bool { phase == .ready && !saving && !changed && nameState != .saving }
    /// Einstell-Modus dieser Lampe beenden und eine andere suchen
    func other() {
        guard canSwitch else { return }
        left = lampID; goodbye = tr("„{0}“ ist wieder frei. Jetzt die andere Lampe:", displayName); send([0x30])
        let s = session
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in if let self, self.session == s, self.phase == .ready { self.link?.disconnect() } }
    }
    private func remember(_ f: (inout KnownLamp) -> Void) {
        guard let id = lampID else { return }
        var k = known(id) ?? KnownLamp(id: id); f(&k)
        if k != known(id) { known = ([k] + known.filter { $0.id != id }).sorted { $0.seen > $1.seen } }
    }
    /// Nur in der App vergessen, die Lampe merkt davon nichts
    func forgetLamp(_ id: String) {
        guard !(id == lampID && phase == .ready) else { return }
        known.removeAll { $0.id == id }; kept[id] = nil; store?.removeObject(forKey: "plan." + id)
        if id == lampID { lampID = nil; clear(nil) }
        if id == left { left = nil }
    }
    /// Zeitplan-Regel dieser Lampe. Bis 1.15 gab es nur eine fuer alle: sie gehoert der ersten Lampe, die sich verbindet.
    private func storedRule(_ id: String) -> PlanRule {
        guard let store else { return PlanRule() }
        if store.data(forKey: "plan." + id) == nil, store.string(forKey: "planLampe") == nil, let d = store.data(forKey: "plan") {
            store.set(d, forKey: "plan." + id); store.set(id, forKey: "planLampe")          // der alte Eintrag bleibt fuer aeltere App-Versionen stehen
        }
        return store.data(forKey: "plan." + id).flatMap { try? JSONDecoder().decode(PlanRule.self, from: $0) } ?? PlanRule()
    }
    /// Eine andere Lampe als zuletzt: nichts von der alten darf uebrig bleiben
    private func change(to id: String) {
        if let old = lampID { kept[old] = Kept(draft: changed ? saved.map { Draft(edited: edited, saved: $0, rule: rule) } : nil, samples: samples) }
        lampID = id; clear(kept.removeValue(forKey: id))
    }
    private func clear(_ k: Kept?) {
        queue = []; current = nil; waitStatus = false; stamp += 1; loaded = false; verify = nil; saving = false; shown = nil; status = nil; oldFirmware = false
        log = []; hover = nil; ask = nil; incoming = nil; measured = nil; samples = k?.samples ?? []; selected = 0
        lampName = nil; nameText = ""; nameState = .idle; wanted = nil
        saved = nil; edited = k?.draft?.edited ?? Config(); saved = k?.draft?.saved
        savedRule = lampID.map(storedRule) ?? PlanRule(); sentRule = savedRule; rule = k?.draft?.rule ?? savedRule
        readCalendar()
    }
    /// Lampen mit Aenderungen, die noch nicht gespeichert sind
    var unsaved: [String] {
        (changed ? [displayName] : []) + kept.filter { $0.value.draft != nil }.map { known($0.key)?.name ?? LampName.standard }.sorted()
    }

    // Name (ab Firmware 1.16)
    enum NameState: Equatable { case idle, saving, saved, failed(String) }
    @Published private(set) var lampName: String?                         // von der Lampe gelesen
    @Published var nameText = "" { didSet { if nameText != oldValue && nameState != .saving && nameState != .idle { nameState = .idle } } }
    @Published private(set) var nameState = NameState.idle
    @Published private(set) var nameMissing = false                       // fruehe Firmware 1.16 ohne Namen
    private var wanted: String?, nameAsked = false
    var displayName: String { lampName ?? lampID.flatMap { known($0)?.name } ?? LampName.standard }
    var hasName: Bool { (status?.firmware ?? 0) >= LampName.minFirmware && !nameMissing }
    func canRename(_ t: String) -> Bool { phase == .ready && hasName && !saving && nameState != .saving && LampName.fault(t) == nil && t != lampName }
    func rename(_ t: String) {
        guard canRename(t) else { return }
        let name = t.precomposedStringWithCanonicalMapping
        wanted = name; nameState = .saving
        queue.removeAll { $0 == [0x35, 18] }
        send(LampName.command(name)); send([0x35, 18])                     // danach nachsehen, was die Lampe daraus gemacht hat
    }
    private func nameFailed(_ t: String) { wanted = nil; nameState = .failed(t) }
    private func gotName(_ n: String) {
        let old = lampName, w = wanted
        wanted = nil; lampName = n; nameMissing = false; remember { $0.name = n }
        if nameText.isEmpty || nameText == old || w == n { nameText = n }
        if let w { if w == n { nameState = .saved } else { nameFailed(tr("Das hat nicht geklappt. Die Lampe heißt „{0}“.", n)) } }
    }
    /// App und Firmware haben dieselbe Version: Firmware 15 heisst 1.15, aeltere behalten ihre Nummer
    static func firmwareName(_ n: Int) -> String { n >= 15 ? "1.\(n)" : "\(n)" }
    static let appVersion = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "?"
    enum Gap { case firmwareOlder, firmwareNewer }
    var gap: Gap? {
        guard let f = status?.firmware, let a = Lamp.appVersion.split(separator: ".").dropFirst().first.flatMap({ Int($0) }), f != a else { return nil }
        return f < a ? .firmwareOlder : .firmwareNewer
    }
    @Published var ask: Int?          // offene Rueckfrage in der Ansicht tr("Lampe")
    @Published var live = true { didSet { guard live != oldValue else { return }; if live { showPreview() } else { send([4]) } } }
    @Published var selected = 0 { didSet { if live && loaded && !moving && selected != oldValue { showPreview() } } }
    @Published var rule = PlanRule() { didSet { if rule != oldValue { readCalendar() } } }
    @Published private(set) var savedRule = PlanRule()
    @Published private(set) var plan: Plan?
    @Published private(set) var calendars: [CalendarInfo] = []
    var source: CalendarSource?
    var store: UserDefaults? { didSet {
        if let l = store?.string(forKey: "sprache"), l != language { language = l }
        debug = store?.bool(forKey: "debug") ?? false
        if let d = store?.data(forKey: "lampen"), let k = try? JSONDecoder().decode([KnownLamp].self, from: d) { known = k }       // der Zeitplan kommt erst beim Verbinden, er gehoert zur Lampe
    } }
    @Published var debug = false { didSet { if debug != oldValue { store?.set(debug, forKey: "debug") } } }      // zeigt rohe Messwerte auf der Seite Akku
    @Published var samples: [RawSample] = []                              // aeltester zuerst
    @Published var measured: Measured?                                    // Ansicht 19 (Messwerte.swift)
    var measuredAsked = Date.distantPast
    @Published var incoming: Incoming?                                    // geladene Modi, noch nicht uebernommen (Teilen.swift)
    var idle: Bool { phase == .ready && !saving && current == nil && queue.isEmpty }
    private var sentRule = PlanRule(), greeted = false, moving = false
    @Published private(set) var usage: Usage?
    @Published private(set) var history: [BatteryHistory.Point] = []      // neuester zuerst
    @Published private(set) var rides: [Ride] = []                        // neueste zuerst
    @Published private(set) var modeStats: [ModeStat] = []                // Zeit und Verbrauch je Modus
    @Published private(set) var modeRuns: [ModeRun] = []                  // welcher Modus wann an war, neueste zuerst
    // Seite "Signale" (Signale.swift): der Stand kommt etwa jede Sekunde von der Lampe, solange die Seite offen ist
    @Published private(set) var radio: Radio?
    @Published private(set) var radioWish: Radio?    // unterwegs zur Lampe, noch nicht bestaetigt
    @Published private(set) var radioMissing = false // fruehe Firmware 1.15 ohne Signale
    @Published var groupText = ""
    private var radioTimer: Timer?, radioAsked = false
    func watchRadio(_ on: Bool) {
        radioTimer?.invalidate(); radioTimer = nil
        guard on else { if radio?.state == .learning { learn(false) }; return }
        radioMissing = false; if hasSignals { ask(17) }                    // nach einem Abriss kommt der Status erst noch
        radioTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] t in
            guard let self else { t.invalidate(); return }
            guard self.phase == .ready, self.hasSignals, self.selected == 15, !self.radioMissing, !self.saving, self.current == nil, self.queue.isEmpty else { return }
            self.ask(17)
        }
    }
    /// Einstellung, Koppeln oder Test: gleich senden und danach nachsehen, was die Lampe daraus gemacht hat
    func radioSend(_ d: [UInt8], wish: Radio? = nil) {
        guard phase == .ready, hasSignals else { return }
        if let w = wish { radioWish = w }
        queue.removeAll { $0 == [0x35, 17] || ($0[0] == 0x38 && d[0] == 0x38) }
        send(d); send([0x35, 17])
    }
    private func gotRadio(_ r: Radio) {
        if r.net != radio?.net { groupText = r.hasGroup ? r.number : "" }
        radio = r; radioMissing = false
        if current?[0] != 0x38 && !queue.contains(where: { $0[0] == 0x38 }) { radioWish = nil }
    }
    @Published var hover: Date?       // Maus ueber der Kurve
    struct Drag: Equatable { var start: Int, at: Int, offset = 0.0 }
    @Published private(set) var drag: Drag?          // dieser Modus wird gerade verschoben
    weak var link: Link?
    private(set) var shown: Mode?     // das zeigt die Lampe gerade wirklich (bestaetigt)
    private(set) var clock = EffectClock()
    private(set) var battery = BatteryGauge() { willSet { if newValue.percent != battery.percent || newValue.charging != battery.charging { objectWillChange.send() } } }
    private var queue: [[UInt8]] = [], current: [UInt8]?, waitStatus = false, taken = false, stamp = 0, loaded = false, verify: Config?

    var changed: Bool { saved != nil && (edited != saved || rule != savedRule) }
    var canSave: Bool { changed && !saving && (!rule.on || plan != nil) }

    // Zeiten: 0 immer, 1 feste Zeiten, 2 Kalender
    var listen: Int {
        get { rule.on ? 2 : edited.days != 0 ? 1 : 0 }
        set {
            guard newValue != listen else { return }
            edited.days = newValue == 1 ? 127 : 0
            rule.on = newValue == 2
            if newValue == 2, source?.allowed == nil { source?.request { [weak self] in self?.readCalendar() } }
        }
    }
    private static var german: Calendar { var c = Calendar(identifier: .gregorian); c.timeZone = .current; return c }
    func readCalendar() {
        guard rule.on, let s = source, s.allowed == true else { plan = nil; calendars = []; return }
        calendars = s.calendars()
        if !calendars.contains(where: { $0.id == rule.calendar }) {        // Kennung kann sich aendern, dann hilft der Name
            let same = calendars.first { !rule.title.isEmpty && $0.title == rule.title }
            guard let c = same ?? (rule.calendar.isEmpty ? calendars.first { $0.title.range(of: "schul|stundenplan|untis|school|timetable|école|emploi du temps|escuela|colegio|horario|scuola|lezioni", options: [.regularExpression, .caseInsensitive]) != nil } : nil) else { plan = nil; return }
            rule.calendar = c.id; rule.title = c.title; return             // ruft readCalendar noch einmal auf
        }
        let now = Date()
        plan = Plan(s.events(rule.calendar, Lamp.german.startOfDay(for: now), now + Double(Plan.length + 1) * 86400), rule, now: now, cal: Lamp.german)
    }
    private func sendPlan() {
        readCalendar(); sentRule = rule
        if !rule.on { send(Plan.clear) } else if let p = plan { p.packets(Date(), Lamp.german).forEach(send) }
    }
    /// Beim Verbinden: Uhr stellen und den gespeicherten Plan auffrischen
    private func greet() {
        greeted = true
        let s = localSeconds(Date(), Lamp.german)
        send([0x31] + (0..<4).map { UInt8(s >> (8 * $0) & 255) })
        guard rule == savedRule else { return }                            // eigene Aenderung erst beim Speichern
        let n = session                                                    // bis zur Antwort kann schon eine andere Lampe verbunden sein
        if rule.on, source?.allowed == nil { source?.request { [weak self] in if let self, self.session == n, self.rule == self.savedRule { self.sendPlan() } } } else { sendPlan() }
        if rule.on && plan == nil && source?.allowed != nil { say(tr("Der Kalender ist nicht lesbar. Sieh unter „Allgemein“ nach."), bad: true) }
    }
    func say(_ t: String, bad: Bool = false) { message = t; failed = bad }

    func showPreview() {
        guard phase == .ready, loaded, selected < 5 else { return }
        queue.removeAll { $0[0] == 3 }                 // nur der neueste Stand zaehlt
        send([3] + edited.modes[selected].bytes)
    }
    /// Bild fuer die Vorschau: im Takt der Lampe, wenn sie mitleuchtet, sonst eigener Takt
    func picture(_ m: Mode, at t: Double) -> [Int] {
        if live, status?.preview == true, let s = shown, let n = clock.step(t) { return (0..<5).map { s.now($0, n) } }
        return (0..<5).map { m.now($0, Int(t * 32)) }
    }
    func save() {
        guard phase == .ready, saved != nil, !saving, !rule.on || plan != nil else { return }
        saving = true; verify = edited; say(tr("Speichere …"))
        sendPlan()
        edited.packets.forEach(send)
    }
    func reset() { send([0x12]) }
    func forget() { send([0x21]) }
    func discard() { if let s = saved { edited = s; rule = savedRule; if selected < 5 && selected >= s.count { selected = 0 }; say("") } }
    func update() { goodbye = tr("Update-Modus: Öffne jetzt nRF Connect auf dem iPhone."); send([0x20, 0x44, 0x46, 0x55]) }
    func finish() { goodbye = tr("Fertig! Die Lampe hört wieder auf dein iPhone oder deine Uhr."); send([0x30]) }
    /// Ganz aus: die Lampe trennt sich und funkt nicht mehr, bis die Taste gedrueckt wird
    var canSleep: Bool { (status?.firmware ?? 0) >= 9 && !saving && !changed }
    func sleep() { goodbye = tr("Die Lampe ist ganz aus. Ein Druck auf die Taste schaltet sie wieder ein."); send([0x36]) }
    /// Knopf "iPhone koppeln" (ab Firmware 13): die Lampe trennt sich und nimmt 3 min lang ein neues iPhone an
    var hasPair: Bool { (status?.firmware ?? 0) >= 13 }
    var canPair: Bool { hasPair && !saving && !changed }
    func pair() { guard phase == .ready, canPair else { return }; goodbye = ""; pairing = true; send([0x37]) }
    func readLog() { ask(0) }
    func readUsage() { ask(1) }
    func readHistory() { if (status?.firmware ?? 0) >= 10 { ask(2); ask(3) } }
    func ask(_ what: UInt8) { if !queue.contains([0x35, what]) && current != [0x35, what] { send([0x35, what]) } }

    // Befehle einzeln senden; bei wichtigen auch auf die Antwort der Lampe warten
    private func send(_ d: [UInt8]) { guard phase == .ready else { return }; queue.append(d); pump() }
    private func pump() {
        guard current == nil, !queue.isEmpty else { return }
        let d = queue.removeFirst()
        current = d; taken = false; waitStatus = [0x11, 0x12, 0x21, 0x33, 0x35, 0x38, 0x39, 0x3A, 0x3B].contains(d[0]); stamp += 1
        let s = stamp
        link?.write(d)
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self] in
            guard let self, self.stamp == s, self.current != nil else { return }
            self.queue = []; self.next(); self.fail(tr("Die Lampe antwortet nicht. Bitte noch einmal versuchen."))
        }
    }
    private func next() { current = nil; waitStatus = false; pump() }
    private func fail(_ t: String) { saving = false; verify = nil; radioWish = nil; if wanted != nil { nameFailed(t) }; say(t, bad: true) }

    // Rueckmeldungen der Verbindung
    /// id = Kennung der Lampe; ohne (Simulator) bleibt es dieselbe
    func connected(_ id: String? = nil, name: String? = nil) {
        session += 1
        if let id, id != lampID { change(to: id) }
        left = nil; chooser.reset(); showChoices(); nameAsked = false; nameMissing = false
        fresh()
        if id != nil { remember { $0.seen = Date(); if let n = LampName.shown(name) { $0.name = n } } }
    }
    private func fresh() { phase = .ready; goodbye = ""; pairing = false; say(""); clock.reset(); shown = nil; greeted = false; usage = nil; history = []; rides = []; modeStats = []; modeRuns = []; radio = nil; radioWish = nil; radioMissing = false; radioAsked = false; groupText = ""; measured = nil; measuredAsked = .distantPast; drag = nil; battery.reset(); link?.read(4); link?.read(5) }
    func lost() {
        session += 1; if phase == .ready { remember { $0.seen = Date() } }
        queue = []; current = nil; waitStatus = false; stamp += 1; status = nil; drag = nil; loaded = false; oldFirmware = false; ask = nil
        if wanted != nil { nameFailed(tr("Verbindung beim Umbenennen verloren. Verbinde die Lampe wieder und sieh nach, wie sie heißt.")) }
        if saving { fail(tr("Verbindung beim Speichern verloren. Bitte noch einmal speichern.")) }
        beginSearch()
    }
    /// Kommt das noch von der Lampe, die jetzt verbunden ist? Ohne Absender (Simulator) ja.
    private func mine(_ from: String?) -> Bool { phase == .ready && (from == nil || from == lampID) }
    func written(ok: Bool, from: String? = nil) {
        guard mine(from), current != nil else { return }
        if ok, let c = current, c[0] == 3 { shown = Mode(Array(c[1...])) }
        if !ok { queue = []; next(); fail(tr("Die Lampe hat den Befehl nicht bekommen.")); return }
        taken = true                                   // erst jetzt gehoert ein Status zu diesem Befehl
        if !waitStatus { next() }
    }
    func got(_ what: Int, _ d: [UInt8], from: String? = nil) {
        guard mine(from) else { return }
        switch what {
        case 3:
            guard let s = Status(d) else { return }
            if s.firmware < 8 { oldFirmware = true } else if !greeted { greet(); readUsage(); if s.firmware >= 15 { ask(10) }; if s.firmware >= LampName.minFirmware { ask(18) } }
            if s.preview && status?.preview != true { clock.reset() }
            if let n = s.step { clock.add(n, at: Date().timeIntervalSinceReferenceDate) }
            battery.add(s.battery, plugged: s.charging, at: Date().timeIntervalSinceReferenceDate)
            status = s; record(s); remember { $0.firmware = s.firmware; if let p = battery.percent { $0.battery = p } }
            if waitStatus, taken, let c = current, s.lastCmd == Int(c[0]) {
                if c == [0x35, 17] && !s.lastOK { radioMissing = true; radio = nil; radioWish = nil; next(); return }     // kein Fehler: diese Firmware kennt es nur noch nicht
                if c == [0x35, 18] && !s.lastOK {                          // Nachlesen geht nicht: nie behaupten, der Name waere gespeichert
                    if wanted != nil { nameFailed(tr("Die Lampe verrät ihren Namen gerade nicht. Vielleicht heißt sie trotzdem schon neu.")) } else { nameMissing = true }
                    next(); return
                }
                if c[0] == 0x3B && !s.lastOK { queue.removeAll { $0 == [0x35, 18] }; nameFailed(tr("Die Lampe hat den Namen abgelehnt. Sie heißt weiter „{0}“.", displayName)); next(); return }
                if !s.lastOK { queue = [] } else if c[0] == 0x35 { radioAsked = c[1] == 17; nameAsked = c[1] == 18; link?.read(5) }      // vor dem naechsten Befehl abholen
                next()
                if !s.lastOK { fail(tr("Die Lampe hat das abgelehnt.")) }
                else if [0x35, 0x38, 0x39, 0x3A, 0x3B].contains(c[0]) {}
                else if c[0] == 0x33 { savedRule = sentRule; if let id = lampID { store?.set(try? JSONEncoder().encode(savedRule), forKey: "plan." + id) } }
                else if c[0] == 0x21 { say(tr("Kopplungen gelöscht. Entferne „{0}“ auch in den Bluetooth-Einstellungen vom iPhone.", displayName)) }
                else { if c[0] == 0x12 { verify = nil; loaded = false; saved = nil }; link?.read(4) }
            }
        case 4:
            if let f = d.first, f < 3 { oldFirmware = true; return }
            guard let c = Config(d) else { say(tr("Die Einstellungen der Lampe passen nicht zu dieser App."), bad: true); return }
            if let v = verify {
                saving = false; verify = nil
                if c == v { say(tr("Gespeichert ✓")) } else { say(tr("Die Lampe hat etwas anderes gespeichert. Bitte noch einmal versuchen."), bad: true) }
                saved = c
            } else if !(changed && !loaded) {          // nach einem Abriss eigene Aenderungen behalten
                let first = saved == nil
                saved = c; edited = c
                if selected < 5 && selected >= c.count { selected = 0 }
                if !first || message.isEmpty { say(tr("Einstellungen von der Lampe gelesen.")) }
            } else { saved = c; say(tr("Wieder verbunden. Deine Änderungen sind noch nicht gespeichert.")) }
            let first = !loaded
            loaded = true
            if first && live { showPreview() }
        case 5:
            if radioAsked && !Radio.isView(d) { radioMissing = true; radio = nil; radioWish = nil }
            radioAsked = false
            let name = LampName.parse(d)
            if nameAsked && name == nil { if wanted != nil { nameFailed(tr("Die Lampe verrät ihren Namen gerade nicht. Vielleicht heißt sie trotzdem schon neu.")) } else { nameMissing = true } }
            nameAsked = false
            if let n = name { gotName(n) } else if let r = Radio(d) { gotRadio(r) } else if let m = Measured(d) { gotMeasured(m) } else if let u = Usage(d) { usage = u } else if let h = BatteryHistory(d, now: Date()) { history = h.page == 0 ? h.points : history.filter { $0.id <= 84 } + h.points }
            else if let r = Ride.parse(d) { rides = rides.filter { $0.id < r.page * Ride.perPage } + r.rides }
            else if let m = ModeStat.parse(d) { modeStats = m }
            else if let r = ModeRun.parse(d) { modeRuns = modeRuns.filter { $0.id < r.page * ModeRun.perPage } + r.runs }
            else if (d.first ?? 0) < 32 { log = LogLine.parse(d) }         // Protokoll beginnt mit einer Nummer, alles andere mit Buchstaben
        default: break
        }
    }

    func addMode() { guard edited.count < 5 else { return }; edited.modes[edited.count] = Mode.presets[0].1[0].1; edited.count += 1; selected = edited.count - 1 }
    /// Modus verschieben. Startmodus und Auswahl wandern mit, die Lampe zeigt weiter dasselbe Licht.
    func moveMode(_ from: Int, to: Int) {
        guard from != to, from >= 0, to >= 0, from < edited.count, to < edited.count else { return }
        func new(_ i: Int) -> Int { i == from ? to : from < i && i <= to ? i - 1 : to <= i && i < from ? i + 1 : i }
        var c = edited
        c.modes.insert(c.modes.remove(at: from), at: to); c.startMode = new(c.startMode)
        moving = true; edited = c; if selected < 5 { selected = new(selected) }; moving = false
    }
    /// Ziehen mit der Maus: Zeile "start" wurde um dy bewegt, Zeilen sind pitch hoch
    func dragMode(_ start: Int, by dy: Double, pitch: Double) {
        guard start < edited.count, drag == nil || drag!.start == start else { return }
        var d = drag ?? Drag(start: start, at: start)
        if drag == nil { selected = start }
        let to = min(edited.count - 1, max(0, start + Int((dy / pitch).rounded())))
        moveMode(d.at, to: to); d.at = to
        d.offset = min(Double(edited.count - 1 - start) * pitch, max(-Double(start) * pitch, dy)) - Double(to - start) * pitch
        drag = d
    }
    func endDrag() { drag = nil }
    func removeMode(_ i: Int) {
        guard edited.count > 1, i < edited.count else { return }
        var c = edited
        c.modes.remove(at: i); c.modes.append(Mode()); c.count -= 1
        if c.startMode == i { c.startMode = 0 } else if c.startMode > i { c.startMode -= 1 }
        edited = c
        if selected < 5 && selected >= c.count { selected = c.count - 1 }
    }
}
