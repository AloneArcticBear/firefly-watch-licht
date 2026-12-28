//#claude  Signale: Bremslicht, Blinker und Gruppe ueber Funk empfangen (ab Firmware 1.15)
import SwiftUI

/// Merkmal 0005 nach Befehl 0x35 17: "LMM1", dann Einstellungen, Zustand und die letzten 8 Nachrichten
struct Radio: Equatable {
    enum State: Int { case idle, listening, learning, learned, timeout, broken }
    struct Packet: Equatable, Identifiable {
        let id: Int, type: Int, value: Int, rssi: Int, own: Bool, ago: Int, count: Int
        /// Ab -65 dBm nimmt die Lampe eine Fernbedienung zum Koppeln an, das ist hier "stark"
        var strength: String { rssi >= -65 ? tr("stark") : rssi >= -80 ? tr("mittel") : tr("schwach") }
        var text: String {
            switch type {
            case 1: return tr("Koppeln")
            case 6: return tr("Gruppe an oder aus")
            case 7: return value == 0 ? tr("Signal aus") : Radio.signal(value)
            case 8: return tr("Licht der Gruppe")
            case 9: return tr("Modus {0}", value + 1)
            default: return tr("Nachricht {0}", type)
            }
        }
    }
    var receive: Bool, brake: Bool, turn: Bool, follow: Bool
    var side: Int                     // 0 Mitte, 1 links, 2 rechts, 3 beide
    var net: [UInt8]                  // Nummer der Gruppe, 0 = keine
    let state: State, left: Int, shown: Int, heard: Int, heardOwn: Int, weak: Int, packets: [Packet]
    init?(_ d: [UInt8]) {
        guard d.count == 96, Radio.isView(d), d[5] < 4, let s = State(rawValue: Int(d[10])) else { return nil }
        func w(_ i: Int) -> Int { Int(d[i]) | Int(d[i + 1]) << 8 }
        receive = d[4] & 1 != 0; brake = d[4] & 2 != 0; turn = d[4] & 4 != 0; follow = d[4] & 8 != 0
        side = Int(d[5]); net = Array(d[6..<10]); state = s; left = Int(d[11]); shown = Int(d[12]); heard = w(14); heardOwn = w(16); weak = w(18)
        packets = (0..<8).compactMap { k in let i = 32 + 8 * k; return w(i + 6) > 0 ? Packet(id: k, type: Int(d[i]), value: Int(d[i + 1]), rssi: Int(Int8(bitPattern: d[i + 2])), own: d[i + 3] == 1, ago: w(i + 4), count: w(i + 6)) : nil }
    }
    static func isView(_ d: [UInt8]) -> Bool { d.starts(with: Array("LMM1".utf8)) }
    static func valid(_ n: [UInt8]) -> Bool { n.count == 4 && n != [0, 0, 0, 0] && n != [255, 255, 255, 255] }
    var hasGroup: Bool { Radio.valid(net) }
    var number: String { net.map { String(format: "%02X", $0) }.joined() }
    var command: [UInt8] { [0x38, (receive ? 1 : 0) | (brake ? 2 : 0) | (turn ? 4 : 0) | (follow ? 8 : 0), UInt8(side)] + net }
    /// Nur 0-9 und A-F, hoechstens 8 Zeichen
    static func clean(_ t: String) -> String { String(t.uppercased().filter { "0123456789ABCDEF".contains($0) }.prefix(8)) }
    static func group(_ t: String) -> [UInt8]? {
        guard t.count == 8, clean(t) == t, let v = UInt32(t, radix: 16) else { return nil }
        let n = [24, 16, 8, 0].map { UInt8(v >> $0 & 255) }
        return valid(n) ? n : nil
    }
    static let tests: [(name: String, value: UInt8)] = [("Links", 0x10), ("Rechts", 0x20), ("Warnblinker", 0x30), ("Bremse", 0x01), ("Aus", 0x00)]
    /// Blinker x 16 + Bremse in Worten
    static func signal(_ v: Int) -> String {
        let t = v >> 4, a = (t == 0 ? [] : [t == 1 ? tr("Blinker links") : t == 2 ? tr("Blinker rechts") : t == 3 ? tr("Warnblinker") : tr("unbekannt")]) + (v & 15 != 0 ? [tr("Bremse")] : [])
        return a.isEmpty ? tr("nichts") : a.joined(separator: " + ")
    }
}

extension Lamp {
    var hasSignals: Bool { (status?.firmware ?? 0) >= 15 }
    /// Das zeigt die Seite: was gerade zur Lampe unterwegs ist, sonst den Stand von der Lampe
    var radioShown: Radio? { radioWish ?? radio }
    /// Beim Koppeln nicht: die Lampe koennte die neue Nummer gerade gelernt haben, und wir schickten die alte zurueck
    func change(_ f: (inout Radio) -> Void) { if radio?.state != .learning, var r = radioShown { let old = r.command; f(&r); if r.command != old { radioSend(r.command, wish: r) } } }
    /// Wie beim Koppeln: die erste Gruppe schaltet den Empfang, Bremslicht und Blinker ein
    func setGroup() {
        guard let n = Radio.group(groupText) else { return }
        change { r in if !r.hasGroup { r.receive = true; if !r.brake && !r.turn && !r.follow { r.brake = true; r.turn = true } }; r.net = n }
    }
    func deleteGroup() { change { $0.net = [0, 0, 0, 0]; $0.receive = false } }
    func learn(_ on: Bool) { radioSend([0x39, on ? 1 : 0]) }
    func testSignal(_ v: UInt8) { radioSend([0x3A, v]) }
    /// In diesen Modi leuchtet Rot schon ganz hell, dann faellt das Bremslicht kaum auf
    var brightRed: [Int] { (0..<edited.count).filter { i in let m = edited.modes[i]; return (1...3).contains { min(m.level[$0], m.limit($0)) == 100 } } }
}

struct SignalView: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String, _ c: Color = .secondary) -> some View { Text(t).font(.callout).foregroundStyle(c).fixedSize(horizontal: false, vertical: true) }
    private func toggle(_ t: String, _ r: Radio, _ k: WritableKeyPath<Radio, Bool>) -> some View {
        Toggle(t, isOn: Binding(get: { r[keyPath: k] }, set: { v in lamp.change { $0[keyPath: k] = v } })).toggleStyle(.switch)
    }
    private func ago(_ s: Int) -> String { s < 60 ? tr("vor {0} s", s) : s < 3600 ? tr("vor {0} min", s / 60) : tr("vor {0} h", s / 3600) }

    @ViewBuilder private func receive(_ r: Radio) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            toggle(tr("Signale empfangen"), r, \.receive).font(.headline).disabled(!r.hasGroup)
            note(tr("Kostet etwas Akku, weil die Lampe bei Licht dauernd zuhört."))
            if !r.hasGroup { note(tr("Kopple zuerst eine Fernbedienung oder gib unten eine Gruppennummer ein.")) }
            else if r.receive && r.state == .listening { Label(tr("Die Lampe hört gerade zu."), systemImage: "checkmark.circle.fill").font(.callout).foregroundStyle(.green) }
            if r.state == .broken { note(tr("Das Zuhören klappt gerade nicht. Die Lampe versucht es gleich noch einmal."), .orange) }
        }
    }
    @ViewBuilder private func remote(_ r: Radio) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Fernbedienung")).font(.headline)
            if r.state == .learning {
                HStack(spacing: 10) {
                    ProgressView().controlSize(.small)
                    Text(tr("Suche die Fernbedienung, noch {0} s", r.left)).monospacedDigit()
                    Button(tr("Abbrechen")) { lamp.learn(false) }
                }
                note(tr("Starte jetzt das Koppeln an der Fernbedienung und halte sie direkt an die Lampe."))
                if r.weak > 0 { note(tr("Gehört, aber zu weit weg. Geh näher an die Lampe."), .orange) }
            } else {
                Button(tr("Fernbedienung koppeln")) { lamp.learn(true) }.buttonStyle(.borderedProminent)
                if r.state == .learned { Label(tr("Gekoppelt. Die Lampe kennt jetzt deine Fernbedienung."), systemImage: "checkmark.circle.fill").font(.callout).foregroundStyle(.green) }
                if r.state == .timeout {
                    note(r.weak > 0 ? tr("Zeit vorbei: Die Fernbedienung war zu weit weg. Halte sie direkt an die Lampe und versuch es noch einmal.") : tr("Zeit vorbei: Die Lampe hat keine Fernbedienung gehört. Versuch es noch einmal."), .orange)
                }
            }
        }
    }
    @ViewBuilder private func options(_ r: Radio) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(tr("Wo sitzt die Lampe?")).font(.headline)
            Picker(tr("Wo sitzt die Lampe?"), selection: Binding(get: { r.side }, set: { v in lamp.change { $0.side = v } })) {
                Text(tr("Links")).tag(1); Text(tr("Mitte")).tag(0); Text(tr("Rechts")).tag(2); Text(tr("Beide Seiten")).tag(3)
            }.pickerStyle(.segmented).labelsHidden().fixedSize()
            note([tr("In der Mitte zeigt sie nur den Warnblinker, so wie die Original-Lampe."), tr("Links zeigt sie den linken Blinker und den Warnblinker."),
                  tr("Rechts zeigt sie den rechten Blinker und den Warnblinker."), tr("Sie zeigt beide Blinker. Das ist zum Testen gedacht.")][r.side])
            HStack(spacing: 28) { toggle(tr("Bremslicht"), r, \.brake); toggle(tr("Blinker"), r, \.turn) }
            toggle(tr("Modus der Gruppe folgen"), r, \.follow)
            if r.follow { note(tr("Schaltet ein anderes Licht der Gruppe seinen Modus um, wechselt deine Lampe mit.")) }
            if r.brake && !lamp.brightRed.isEmpty {
                note(tr("Rot ist schon ganz hell in Modus {0}. Dort fällt das Bremslicht weniger auf.", lamp.brightRed.map { "\($0 + 1)" }.joined(separator: ", ")), .orange)
            }
        }
    }
    @ViewBuilder private func group(_ r: Radio) -> some View {
        let new = Radio.group(lamp.groupText)
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Gruppennummer")).font(.headline)
            HStack(spacing: 10) {
                TextField("", text: Binding(get: { lamp.groupText }, set: { lamp.groupText = Radio.clean($0) }), prompt: Text("0–9, A–F")).font(.body.monospaced()).textFieldStyle(.roundedBorder).frame(width: 110)
                    .accessibilityLabel(tr("Gruppennummer")).onSubmit { lamp.setGroup() }
                Button(tr("Übernehmen")) { lamp.setGroup() }.disabled(new == nil || new == r.net)
                Button(tr("Löschen"), role: .destructive) { lamp.deleteGroup() }.disabled(!r.hasGroup)
            }
            if lamp.groupText.count == 8 && new == nil { note(tr("Diese Nummer geht nicht. Nimm eine andere."), .orange) }
            note(tr("Gleiche Nummer = gleiche Gruppe. Die Nummer hat 8 Zeichen, nur 0–9 und A–F. Beim Koppeln kommt sie von selbst."))
        }
    }
    @ViewBuilder private func test(_ r: Radio) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Ausprobieren")).font(.headline)
            HStack(spacing: 8) {
                ForEach(Radio.tests, id: \.value) { t in Button(tr(t.name)) { lamp.testSignal(t.value) } }
            }
            Text(tr("Die Lampe zeigt gerade: {0}", Radio.signal(r.shown)))
            if r.side != 3 { note(tr("Links und Rechts zeigt sie nur, wenn oben die passende Seite gewählt ist.")) }
        }
    }
    @ViewBuilder private func heard(_ r: Radio) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Zuletzt empfangen")).font(.headline)
            if r.packets.isEmpty { note(tr("Noch nichts. Hier steht, was die Lampe hört, solange diese Seite offen ist.")) } else {
                Grid(alignment: .leading, horizontalSpacing: 14, verticalSpacing: 6) {
                    ForEach(r.packets) { p in
                        GridRow {
                            Text(p.text + (p.count > 1 ? " (\(p.count)×)" : ""))
                            Text(p.own ? tr("deine Gruppe") : tr("andere Gruppe")).foregroundStyle(p.own ? .primary : .secondary)
                            HStack(spacing: 5) { Text(p.strength); Text("\(p.rssi) dBm").font(.caption).foregroundStyle(.secondary) }
                            Text(ago(p.ago)).foregroundStyle(.secondary)
                        }
                    }
                }.monospacedDigit().lineLimit(1)
                note(tr("Seit dem Start gehört: {0}, davon aus deiner Gruppe: {1}", r.heard, r.heardOwn))
            }
        }
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(tr("Signale")).font(.title2.bold())
            if lamp.radioMissing {
                note(tr("Auf der Lampe ist noch eine frühe Firmware {0} ohne Signale. Lade Firefly-Firmware-{0}.zip neu auf die Lampe.", Lamp.firmwareName(lamp.status?.firmware ?? 15)))
            } else if let r = lamp.radioShown {
                note(tr("Mit einer Fernbedienung zeigt die Lampe auch Bremslicht und Blinker. Änderungen gelten hier sofort, ohne Speichern."))
                receive(r).disabled(r.state == .learning); Divider(); remote(r); Divider(); options(r).disabled(r.state == .learning); Divider(); group(r).disabled(r.state == .learning); Divider(); test(r); Divider(); heard(r); Divider()
                note(tr("Noch nicht mit einer echten Lumos-Fernbedienung getestet. Mit der neueren mit USB-C sollte es klappen, mit älteren nicht."))
            } else { note(tr("Lese die Werte der Lampe …")) }
        }.onAppear { lamp.watchRadio(true) }.onDisappear { lamp.watchRadio(false) }
    }
}
