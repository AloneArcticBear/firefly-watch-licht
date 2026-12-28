//#claude  Mehrere Lampen: Auswahl beim Verbinden, bekannte Lampen, Name der Lampe, Hilfe zur Bluetooth-Erlaubnis
import SwiftUI

// ---------- Name der Lampe (ab Firmware 1.16) ----------
enum LampName {
    static let standard = "Firefly", most = 12, minFirmware = 16
    /// An diesen Woertern erkennt die Lumos-App Lampen im Update-Modus, sie koennte dann selbst flashen
    static let banned = ["ffpvt", "dfu", "lumos", "lmm"]
    enum Fault: Equatable {
        case empty, tooLong(Int), space, control, banned(String)
        var text: String {
            switch self {
            case .empty: return tr("Gib einen Namen ein.")
            case .tooLong(let n): return tr("Der Name ist zu lang: {0} von {1} Plätzen. Umlaute brauchen 2 Plätze, Emojis meistens 4 oder mehr.", n, most)
            case .space: return tr("Am Anfang und am Ende darf kein Leerzeichen stehen.")
            case .control: return tr("Der Name enthält ein unsichtbares Zeichen, das nicht geht.")
            case .banned(let w): return tr("„{0}“ darf nicht vorkommen. Die Lumos-App könnte die Lampe sonst verwechseln und eine falsche Firmware aufspielen.", w.uppercased())
            }
        }
    }
    /// So kommt der Name zur Lampe: UTF-8, Umlaute als ein Zeichen (spart Platz)
    static func bytes(_ t: String) -> [UInt8] { Array(t.precomposedStringWithCanonicalMapping.utf8) }
    /// Dieselben Regeln wie name_ok in der Firmware. nil = erlaubt
    static func fault(_ t: String) -> Fault? {
        let b = bytes(t)
        if b.isEmpty { return .empty }
        if t.precomposedStringWithCanonicalMapping.unicodeScalars.contains(where: { $0.value < 0x20 || (0x7F..<0xA0).contains($0.value) }) { return .control }
        if b.first == 32 || b.last == 32 { return .space }
        let low = b.map { (65...90).contains($0) ? $0 + 32 : $0 }              // gross und klein nur bei A bis Z, wie in der Lampe
        for w in banned { let x = Array(w.utf8); if low.count >= x.count, (0...(low.count - x.count)).contains(where: { Array(low[$0..<($0 + x.count)]) == x }) { return .banned(w) } }
        return b.count > most ? .tooLong(b.count) : nil
    }
    /// Bytes nach Befehl 0x3B: "Firefly" ist dasselbe wie kein eigener Name
    static func command(_ t: String) -> [UInt8] { [0x3B] + (t == standard ? [] : bytes(t)) }
    /// Ansicht 18: "NAM1", Laenge, 12, 0, 0, Name. nil = falsches Format
    static func parse(_ d: [UInt8]) -> String? {
        guard d.count == 96, isView(d), Int(d[4]) <= most, Int(d[5]) == most else { return nil }
        return d[4] == 0 ? standard : String(validatingUTF8: d[8..<(8 + Int(d[4]))].map { CChar(bitPattern: $0) } + [0]).flatMap { $0.utf8.count == Int(d[4]) ? $0 : nil }
    }
    static func isView(_ d: [UInt8]) -> Bool { d.starts(with: Array("NAM1".utf8)) }
    /// Name aus dem Funk im Einstell-Modus. Bis Firmware 1.15 heisst sie dort "Firefly Setup" (13 Bytes, so kann kein eigener Name lauten)
    static func shown(_ t: String?) -> String? {
        guard let t else { return nil }
        let s = String(String.UnicodeScalarView(t.unicodeScalars.filter { $0.value >= 0x20 && !(0x7F..<0xA0).contains($0.value) }).prefix(30))
        return s.isEmpty ? nil : s == "Firefly Setup" ? standard : s
    }
    /// Name aus dem Akku-Signal: "<Name> 50 %". Passt es nicht genau, bleibt der Name unbekannt
    static func heard(_ t: String?, percent: Int) -> String? {
        guard let t, t.hasSuffix(" \(percent) %") else { return nil }
        return shown(String(t.dropLast(" \(percent) %".count)))
    }
}

// ---------- Auswahl beim Verbinden ----------
/// Sammelt Lampen im Einstell-Modus. Zeiten in Sekunden kommen von aussen, damit man es ohne Bluetooth pruefen kann.
struct Chooser {
    struct Choice: Equatable, Identifiable {
        let id: String; var name: String?, level: Int                 // 2 stark, 1 mittel, 0 schwach
        var strength: String { [tr("schwach"), tr("mittel"), tr("stark")][level] }
    }
    static let collect = 1.5, gone = 6.0
    private struct Seen { var choice: Choice, rssi: Double, first: Double, last: Double }
    private var seen: [Seen] = []                                          // in der Reihenfolge, in der sie auftauchten: nichts springt unter der Maus weg
    private(set) var several = false                                       // einmal mehrere gehoert: dann waehlt der Mensch, auch wenn eine wieder verschwindet
    var choices: [Choice] { seen.map(\.choice) }
    mutating func reset() { self = Chooser() }
    /// Gleiche Grenzen wie auf der Seite Signale, mit 4 dB Spiel gegen Flackern
    static func level(_ r: Double, was: Int?) -> Int {
        let n = r >= -65 ? 2 : r >= -80 ? 1 : 0
        guard let w = was, abs(w - n) == 1 else { return n }
        let edge = max(w, n) == 2 ? -65.0 : -80.0
        return abs(r - edge) < 4 ? w : n
    }
    mutating func hear(_ id: String, _ name: String?, _ rssi: Int, at t: Double) {
        prune(at: t)
        let r = (-120 ..< 20).contains(rssi) ? Double(rssi) : nil           // 127 heisst: nicht gemessen
        if let i = seen.firstIndex(where: { $0.choice.id == id }) {
            seen[i].last = t; if let n = name { seen[i].choice.name = n }
            if let r { seen[i].rssi = seen[i].rssi * 0.7 + r * 0.3; seen[i].choice.level = Chooser.level(seen[i].rssi, was: seen[i].choice.level) }
        } else { let r = r ?? -90; seen.append(Seen(choice: Choice(id: id, name: name, level: Chooser.level(r, was: nil)), rssi: r, first: t, last: t)) }
        if seen.count > 1 { several = true }
    }
    mutating func prune(at t: Double) { seen.removeAll { t - $0.last >= Chooser.gone }; if seen.isEmpty { several = false } }
    /// Genau eine Lampe, lange genug gesammelt und nicht gerade erst verlassen: dann ohne Nachfrage verbinden
    func auto(at t: Double, not left: String?) -> String? {
        guard !several, seen.count == 1, let s = seen.first, s.choice.id != left, t - s.first >= Chooser.collect else { return nil }
        return s.choice.id
    }
    func mustChoose(_ left: String?) -> Bool { several || seen.contains { $0.choice.id == left } }
}

struct KnownLamp: Codable, Equatable, Identifiable {
    let id: String                    // CBPeripheral.identifier, gilt nur auf diesem Mac
    var name = LampName.standard, seen = Date(timeIntervalSince1970: 0), battery: Int?, firmware: Int?
    init(id: String) { self.id = id }
}
/// Lampe, die ihren Akku ohne Verbindung meldet. Die Adresse ist dort eine andere als im Einstell-Modus, bekannt ist nur der Name.
struct HeardLamp: Equatable, Identifiable { let id: String; var name: String?, state: Heard }

// ---------- Erlaubnis fuer Bluetooth ----------
enum BluetoothAccess { case notAsked, denied, allowed }
enum BluetoothState { case unclear, off, unauthorized, unsupported, on }
extension Lamp {
    static let patience = 1.5         // so lange darf der Zustand unklar sein, bevor die App nachfragt
    /// Was zeigt die App, solange Bluetooth nicht laeuft? nil = noch abwarten, nichts aendern
    static func help(_ s: BluetoothState, _ a: BluetoothAccess, waited: Double) -> Phase? {
        switch s {
        case .on: return .searching
        case .unsupported: return .problem(tr("Dieser Mac hat kein passendes Bluetooth."))
        case .off: return .problem(tr("Bluetooth ist aus. Bitte oben in der Menüleiste einschalten."))
        case .unclear, .unauthorized:
            if a == .notAsked { return waited >= patience ? .askBluetooth : nil }       // die Frage von macOS ist noch offen
            if a == .denied || s == .unauthorized { return .noBluetooth }
            return waited >= patience ? .searching : nil                                // erlaubt, Bluetooth startet gerade
        }
    }
    static let bluetoothSettings = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Bluetooth")!
}

// ---------- Texte zu einer Lampe ----------
extension Lamp {
    func known(_ id: String) -> KnownLamp? { known.first { $0.id == id } }
    static func when(_ d: Date) -> String {
        let x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = "H:mm"; let t = x.string(from: d)
        if Calendar.current.isDateInToday(d) { return tr("heute") + ", " + t }
        x.dateFormat = Lang.dayFormat; return x.string(from: d) + ", " + t
    }
    /// Bei gleichen Namen: die letzten vier Zeichen der Kennung
    static func tag(_ id: String) -> String { String(id.suffix(4)).uppercased() }
    func details(_ k: KnownLamp) -> String {
        tr("zuletzt verbunden: {0}", Lamp.when(k.seen)) + (k.battery.map { " · " + tr("Akku da etwa {0} %", $0) } ?? "")
    }
    func title(_ c: Chooser.Choice) -> String { c.name ?? known(c.id)?.name ?? tr("Lampe ohne Namen") }
    func details(_ c: Chooser.Choice) -> String {
        var t = known(c.id).map(details) ?? tr("neu, noch nie verbunden")
        if choices.filter({ title($0) == title(c) }).count > 1 { t += " · " + tr("Kennung {0}", Lamp.tag(c.id)) }
        return t
    }
}

// ---------- Ansichten ----------
/// Mehrere Lampen im Einstell-Modus: eine anklicken
struct ChoiceList: View {
    @ObservedObject var lamp: Lamp
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(lamp.choices.count > 1 ? tr("Welche Lampe?") : tr("Diese Lampe ist noch da")).font(lamp.choices.count > 1 ? .title2.bold() : .headline).frame(maxWidth: .infinity)
            ForEach(lamp.choices) { c in
                Button { lamp.connect(c.id) } label: {
                    HStack(spacing: 12) {
                        Image(systemName: "lightbulb.fill").foregroundStyle(.orange)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(lamp.title(c)).font(.headline).lineLimit(1)
                            Text(lamp.details(c)).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer(minLength: 8)
                        VStack(alignment: .trailing, spacing: 2) { Text(tr("Signal")).font(.caption).foregroundStyle(.secondary); Text(c.strength) }.fixedSize()
                        Image(systemName: "chevron.right").foregroundStyle(.tertiary)
                    }.multilineTextAlignment(.leading).padding(12).contentShape(Rectangle()).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 9))
                }.buttonStyle(.plain)
            }
            if lamp.choices.count > 1 { Text(tr("Nicht sicher, welche es ist? Halte sie direkt an den Mac, dann wird ihr Signal stark.")).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
        }.frame(maxWidth: 480)
    }
}

struct KnownList: View {
    @ObservedObject var lamp: Lamp
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Bekannte Lampen")).font(.headline)
            ForEach(lamp.known) { k in
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(k.name).lineLimit(1)
                        Text(lamp.details(k) + (lamp.known.filter { $0.name == k.name }.count > 1 ? " · " + tr("Kennung {0}", Lamp.tag(k.id)) : "")).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                    Spacer(minLength: 8)
                    Button(tr("Vergessen …")) { lamp.forgetting = k }.controlSize(.small).fixedSize()
                }
            }
        }.padding(12).frame(maxWidth: 480, alignment: .leading).background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 9))
        .confirmationDialog(tr("„{0}“ in der App vergessen?", lamp.forgetting?.name ?? ""), isPresented: Binding(get: { lamp.forgetting != nil }, set: { if !$0 { lamp.forgetting = nil } })) {
            Button(tr("Vergessen"), role: .destructive) { [k = lamp.forgetting] in if let k { lamp.forgetLamp(k.id) } }
            Button(tr("Abbrechen"), role: .cancel) {}
        } message: { Text(Lamp.forgetText) }
    }
}
extension Lamp {
    static var forgetText: String { tr("Die App vergisst Name, Akkustand, Kalender-Auswahl und ungespeicherte Änderungen dieser Lampe. Kopplungen und Modi in der Lampe bleiben.\n\nVerbindest du sie wieder, ist sie für die App neu. Einen Kalender-Plan musst du dann neu einstellen.") }
}

struct BluetoothHelp: View {
    let denied: Bool
    var body: some View {
        if denied {
            Text(tr("Die App darf kein Bluetooth benutzen. Erlaube es unter Systemeinstellungen → Datenschutz & Sicherheit → Bluetooth.")).font(.title3).multilineTextAlignment(.center).frame(maxWidth: 420)
            Button(tr("Systemeinstellungen öffnen")) { NSWorkspace.shared.open(Lamp.bluetoothSettings) }.buttonStyle(.borderedProminent)
            Text(tr("Schalte dort „Firefly“ ein. Danach geht es von selbst weiter. Wenn nicht, öffne die App neu.")).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center).frame(maxWidth: 440)
        } else {
            Text(tr("macOS wartet auf deine Erlaubnis")).font(.title2.bold()).multilineTextAlignment(.center)
            VStack(alignment: .leading, spacing: 10) {
                Label(tr("Such das Fenster mit der Frage nach Bluetooth."), systemImage: "1.circle.fill")
                Label(tr("Klicke dort auf „Erlauben“. Danach geht es von selbst weiter."), systemImage: "2.circle.fill")
            }.font(.title3).frame(maxWidth: 460, alignment: .leading)
            Text(tr("Fenster nicht zu sehen? Drück ctrl + Pfeil nach oben und sieh auch auf den anderen Schreibtischen nach. Hilft das nicht, starte den Mac neu und öffne die App wieder.")).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center).frame(maxWidth: 440).fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Oben im Fenster: mit welcher Lampe ist die App verbunden?
struct LampBar: View {
    @ObservedObject var lamp: Lamp
    static let height = 44.0
    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "lightbulb.fill").foregroundStyle(.orange)
            Text(lamp.displayName).font(.title3.bold()).lineLimit(1)
            Text(tr("verbunden")).foregroundStyle(.secondary)
            Spacer(minLength: 10)
            if lamp.changed && !lamp.saving { Text(tr("Speichere zuerst deine Änderungen.")).font(.callout).foregroundStyle(.secondary).lineLimit(1) }
            Button(tr("Andere Lampe")) { lamp.other() }.disabled(!lamp.canSwitch).help(tr("Diese Lampe freigeben und eine andere suchen"))
        }.padding(.horizontal, 20).frame(height: Self.height)
    }
}

struct NameEditor: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String, _ c: Color = .secondary) -> some View { Text(t).font(.callout).foregroundStyle(c).fixedSize(horizontal: false, vertical: true) }
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Name der Lampe")).font(.headline)
            if !lamp.hasName {
                if lamp.nameMissing { note(tr("Diese Firmware kennt noch keine Namen. Lade Firefly-Firmware-{0}.zip neu auf die Lampe.", Lamp.appVersion)) }
                else { note(tr("Umbenennen geht ab Firmware 1.16. Lade dafür Firefly-Firmware-{0}.zip auf die Lampe.", Lamp.appVersion)) }
            } else {
                let fault = LampName.fault(lamp.nameText), n = LampName.bytes(lamp.nameText).count
                HStack(spacing: 10) {
                    TextField("", text: $lamp.nameText, prompt: Text(LampName.standard)).textFieldStyle(.roundedBorder).frame(width: 170).accessibilityLabel(tr("Name der Lampe")).onSubmit { lamp.rename(lamp.nameText) }
                    Text("\(n)/\(LampName.most)").monospacedDigit().foregroundStyle(n > LampName.most ? Color.orange : .secondary).accessibilityLabel(tr("{0} von {1} Plätzen", n, LampName.most))
                    Button(tr("Umbenennen")) { lamp.rename(lamp.nameText) }.disabled(!lamp.canRename(lamp.nameText))
                    Button(tr("Zurück zu Firefly")) { lamp.rename(LampName.standard) }.disabled(!lamp.canRename(LampName.standard))
                }
                if let f = fault, lamp.nameText != lamp.lampName { note(f.text, .orange) }
                switch lamp.nameState {
                case .idle: EmptyView()
                case .saving: HStack(spacing: 8) { ProgressView().controlSize(.small); note(tr("Benenne um …")) }
                case .saved: Label(tr("Die Lampe heißt jetzt „{0}“.", lamp.displayName), systemImage: "checkmark.circle.fill").font(.callout).foregroundStyle(.green)
                case .failed(let t): note(t, .red)
                }
                note(tr("iPhone und Uhr zeigen vielleicht noch eine Zeit lang den alten Namen. Die Mitteilungen heißen weiter „Firefly an“ und „Firefly aus“."))
            }
        }
    }
}
