//#claude  Licht-Modi als Datei sichern und laden (nur Modi, keine Namen, Zeiten oder Kennungen)
import SwiftUI
import UniformTypeIdentifiers

struct ModeFileError: Error, Equatable { let text: String; init(_ t: String) { text = t } }

/// Lesbares JSON. Beim Laden gelten dieselben Grenzen wie bei mode_fix in der Firmware, aber streng: falsche Werte werden abgelehnt, nicht zurechtgebogen.
enum ModeFile {
    static let kind = "firefly-modi", version = 1, maxSize = 65536
    static let leds = ["weiss", "rot-rechts", "rot-links", "ring-rot", "ring-gelb"]                       // Reihenfolge wie Mode.channels
    static let effects = ["dauer", "blinken", "hell-schwach", "blitz", "doppelblitz", "pulsieren",       // Reihenfolge wie Mode.effects; nie umbenennen
                          "dreifachblitz", "dauer-blitz", "dauer-doppelblitz", "atmen", "ausklingen"]
    static let keys = (level: "helligkeit_prozent", fx: "muster", speed: "tempo_16tel_sekunden", phase: "versatz_16tel")

    /// Von Hand zusammengesetzt, damit die Reihenfolge lesbar bleibt. Es kommen nur Zahlen und feste Namen hinein.
    static func write(_ modes: [Mode]) -> Data {
        let list = modes.map { m -> String in
            let rows = (0..<5).map { k -> String in
                let l = min(100, max(0, m.level[k])), s = min(160, max(Mode.fast[m.fx[k]], m.speed[k]))   // so macht es auch die Lampe
                return "        \"\(leds[k])\": { \"\(keys.level)\": \(l), \"\(keys.fx)\": \"\(effects[m.fx[k]])\", \"\(keys.speed)\": \(s), \"\(keys.phase)\": \(m.phase[k]) }"
            }
            return "    {\n      \"leds\": {\n" + rows.joined(separator: ",\n") + "\n      }\n    }"
        }
        return Data("{\n  \"format\": \"\(kind)\",\n  \"version\": \(version),\n  \"modi\": [\n\(list.joined(separator: ",\n"))\n  ]\n}\n".utf8)
    }
    /// Nur echte ganze Zahlen, kein true/false, kein Text
    private static func int(_ x: Any?) -> Int? {
        guard let n = x as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(), n.doubleValue == n.doubleValue.rounded(), abs(n.doubleValue) < 1e9 else { return nil }
        return n.intValue
    }
    /// Fremder Text fuer die Anzeige: ohne Steuerzeichen und Richtungszeichen, kurz
    static func clean(_ s: String, _ n: Int = 40) -> String {
        let ok = s.unicodeScalars.lazy.filter { ![.control, .format, .surrogate, .privateUse, .unassigned, .lineSeparator, .paragraphSeparator].contains($0.properties.generalCategory) }
        let a = Array(ok.prefix(n + 1)); var v = String.UnicodeScalarView(); v.append(contentsOf: a.prefix(n))
        return String(v).trimmingCharacters(in: .whitespaces) + (a.count > n ? "…" : "")
    }
    static func read(_ d: Data) throws -> [Mode] {
        guard d.count <= maxSize else { throw ModeFileError(tr("Die Datei ist zu groß für Licht-Modi.")) }
        guard let o = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], o["format"] as? String == kind, let v = int(o["version"]), v >= 1 else { throw ModeFileError(tr("Das ist keine Datei mit Firefly-Modi, oder sie ist beschädigt.")) }
        guard v <= version else { throw ModeFileError(tr("Die Datei kommt von einer neueren App. Hol dir zuerst die neue Version.")) }
        guard let list = o["modi"] as? [Any], (1...5).contains(list.count) else { throw ModeFileError(tr("In der Datei müssen 1 bis 5 Modi stehen.")) }
        return try list.enumerated().map { i, x in try mode(x, tr("Modus {0}", i + 1)) }
    }
    private static func mode(_ x: Any, _ name: String) throws -> Mode {
        guard let all = (x as? [String: Any])?["leds"] as? [String: Any], Set(all.keys) == Set(leds) else { throw ModeFileError(tr("{0}: Die fünf LEDs stehen nicht richtig in der Datei.", name)) }
        var m = Mode()
        for k in 0..<5 {
            let at = name + ", " + tr(Mode.channels[k])
            guard let e = all[leds[k]] as? [String: Any], let l = int(e[keys.level]), let f = e[keys.fx] as? String, let s = int(e[keys.speed]), let p = int(e[keys.phase]) else { throw ModeFileError(tr("{0}: Hier fehlt etwas, oder es steht keine ganze Zahl da.", at)) }
            guard let fx = effects.firstIndex(of: f) else { throw ModeFileError(tr("{0}: Das Muster „{1}“ kennt diese App nicht.", at, clean(f, 24))) }
            func range(_ v: Int, _ r: ClosedRange<Int>, _ what: String) throws { if !r.contains(v) { throw ModeFileError(tr("{0}: {1} muss zwischen {2} und {3} liegen.", at, what, r.lowerBound, r.upperBound)) } }
            try range(l, 0...100, tr("Helligkeit"))
            if fx > 0 && s >= 0 && s < Mode.fast[fx] { throw ModeFileError(tr("{0}: Das Muster ist zu schnell. Schnelles Blitzen kann Anfälle auslösen.", at)) }
            try range(s, Mode.fast[fx]...160, tr("Tempo"))
            try range(p, 0...15, tr("Versatz"))
            m.level[k] = l; m.fx[k] = fx; m.speed[k] = s; m.phase[k] = p
        }
        return m
    }
    /// Liest hoechstens ein Byte mehr als erlaubt, und nur aus einer normalen Datei
    static func read(_ url: URL) throws -> [Mode] {
        let u = url.resolvingSymlinksInPath(), bad = ModeFileError(tr("Die Datei lässt sich nicht lesen."))
        guard (try? u.resourceValues(forKeys: [.isRegularFileKey]))?.isRegularFile == true, let h = try? FileHandle(forReadingFrom: u) else { throw bad }
        defer { try? h.close() }
        guard let d = try? h.read(upToCount: maxSize + 1) else { throw bad }                               // nil = leere Datei
        return try read(d)
    }
}

/// Was nach dem Laden zu sehen ist: Vorschau mit Auswahl, oder warum es nicht ging
enum Incoming: Equatable { case modes([Mode], file: String), problem(String, file: String) }

extension Lamp {
    /// Genau das, was gerade in der App zu sehen ist, auch wenn es noch nicht auf der Lampe steht
    func modeData(_ only: Int? = nil) -> Data? {
        if let i = only { return i >= 0 && i < edited.count ? ModeFile.write([edited.modes[i]]) : nil }
        return ModeFile.write(Array(edited.modes[0..<edited.count]))
    }
    func storeFile(_ d: Data, _ url: URL) {
        do { try d.write(to: url, options: .atomic); say(tr("Als Datei gesichert ✓")) } catch { say(tr("Die Datei ließ sich nicht sichern."), bad: true) }
    }
    func openFile(_ url: URL) {
        let name = ModeFile.clean(url.lastPathComponent)
        do { incoming = .modes(try ModeFile.read(url), file: name) } catch { incoming = .problem((error as? ModeFileError)?.text ?? tr("Die Datei lässt sich nicht lesen."), file: name) }
    }
    func fits(_ m: [Mode]) -> Bool { edited.count + m.count <= 5 }
    /// Aendert nur die Modi in der App. Zeiten, Ausloeser und alles andere bleiben, auf die Lampe kommt es erst mit "Auf Lampe speichern".
    func take(replace: Bool) {
        guard case .modes(let m, _)? = incoming, phase == .ready, !m.isEmpty, m.count <= 5, replace || fits(m) else { return }
        incoming = nil
        var c = edited; let first = replace ? 0 : c.count
        if replace {
            let start = c.modes[c.startMode]
            c.modes = m + Array(repeating: Mode(), count: 5 - m.count); c.count = m.count
            c.startMode = m.firstIndex(of: start) ?? 0                 // derselbe Startmodus, falls er dabei ist, sonst der erste
            if selected < 5 { selected = 0 }                           // sonst zeigt die Auswahl kurz auf einen Modus, den es nicht mehr gibt
        } else { c.modes.replaceSubrange(first..<(first + m.count), with: m); c.count += m.count }
        edited = c; selected = first; say("")
    }

    // Dateidialoge. Gesichert wird der Stand beim Klick, nicht der beim Schliessen des Dialogs.
    private func show(_ p: NSSavePanel, _ done: @escaping (URL) -> Void) {
        let ok = { (r: NSApplication.ModalResponse) in if r == .OK, let u = p.url { done(u) } }
        if let w = NSApp.keyWindow { p.beginSheetModal(for: w, completionHandler: ok) } else { p.begin(completionHandler: ok) }
    }
    func askSave(_ only: Int? = nil) {
        guard let d = modeData(only) else { return }
        let p = NSSavePanel(); p.allowedContentTypes = [.json]; p.canCreateDirectories = true
        p.nameFieldStringValue = only.map { "Firefly " + tr("Modus {0}", $0 + 1) } ?? "Firefly " + tr("Modi")
        show(p) { [weak self] in self?.storeFile(d, $0) }
    }
    func askOpen() {
        let p = NSOpenPanel(); p.allowedContentTypes = [.json]; p.allowsMultipleSelection = false; p.canChooseDirectories = false
        show(p) { [weak self] u in DispatchQueue.main.async { self?.openFile(u) } }                         // erst den Dialog schliessen, dann die Vorschau
    }
}

struct ShareMenu: View {
    @ObservedObject var lamp: Lamp
    var body: some View {
        Menu {
            Button(tr("Alle Modi sichern …")) { lamp.askSave() }
            Button(tr("Diesen Modus sichern …")) { lamp.askSave(lamp.selected) }.disabled(lamp.selected >= lamp.edited.count)
            Divider()
            Button(tr("Modi laden …")) { lamp.askOpen() }
        } label: { Image(systemName: "square.and.arrow.up") }
            .menuStyle(.borderlessButton).fixedSize().padding(8).help(tr("Modi als Datei sichern oder laden")).accessibilityLabel(tr("Modi als Datei sichern oder laden"))
            .sheet(isPresented: Binding(get: { lamp.incoming != nil }, set: { if !$0 { lamp.incoming = nil } })) { IncomingView(lamp: lamp) }
    }
}

struct IncomingView: View {
    @ObservedObject var lamp: Lamp
    private func note(_ t: String) -> some View { Text(t).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    private func details(_ m: Mode) -> String {
        let on = (0..<5).filter { m.level[$0] > 0 }
        return on.isEmpty ? tr("aus") : on.map { "\(tr(Mode.channels[$0])) \(tr("{0} %", m.level[$0])) \(tr(Mode.effects[m.fx[$0]]))" }.joined(separator: ", ")
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            switch lamp.incoming {
            case .modes(let m, let file)?:
                Text(tr("Modi aus der Datei")).font(.title2.bold())
                Text(file).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                ForEach(Array(m.enumerated()), id: \.offset) { i, x in
                    HStack(spacing: 10) {
                        Text("\(i + 1)").monospacedDigit().foregroundStyle(.secondary).frame(width: 12)
                        MiniLamp(mode: x)
                        Text(details(x)).font(.callout).fixedSize(horizontal: false, vertical: true)
                    }.accessibilityElement(children: .combine)
                }
                Divider()
                if !lamp.fits(m) { note(tr("Zum Dazutun ist nicht genug Platz: Die Lampe merkt sich höchstens 5 Modi, du hast schon {0}.", lamp.edited.count)) }
                note(tr("Dauerhaft auf der Lampe ist es erst, wenn du auf „Auf Lampe speichern“ klickst. Bis dahin holt „Verwerfen“ den alten Stand zurück."))
                HStack {
                    Button(tr("Abbrechen"), role: .cancel) { lamp.incoming = nil }.keyboardShortcut(.cancelAction)
                    Spacer()
                    Button(tr("Meine ersetzen")) { lamp.take(replace: true) }
                    Button(tr("Dazu")) { lamp.take(replace: false) }.buttonStyle(.borderedProminent).disabled(!lamp.fits(m))
                }
            case .problem(let t, let file)?:
                Label(tr("Laden hat nicht geklappt"), systemImage: "exclamationmark.triangle.fill").font(.title2.bold())
                Text(file).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                Text(t).fixedSize(horizontal: false, vertical: true)
                note(tr("Deine Modi sind unverändert."))
                HStack { Spacer(); Button("OK") { lamp.incoming = nil }.buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction) }
            case nil: EmptyView()
            }
        }.padding(22).frame(width: 470)
    }
}
