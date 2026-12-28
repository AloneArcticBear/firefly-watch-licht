//#claude  Fenster der App
import SwiftUI

private let general = 10, device = 11, power = 12, trips = 13, use = 14, signals = 15
private func batteryIcon(_ p: Int, _ charging: Bool) -> String { charging ? "battery.100percent.bolt" : p > 60 ? "battery.100percent" : p > 20 ? "battery.50percent" : "battery.25percent" }

struct LampPicture: View {                             // Schema, keine genaue Abbildung
    let mode: Mode, lamp: Lamp
    var body: some View {
        TimelineView(.animation) { ctx in
            let v = lamp.picture(mode, at: ctx.date.timeIntervalSinceReferenceDate).map { pow(Double($0) / 100, 0.5) }
            ZStack {
                RoundedRectangle(cornerRadius: 18).fill(Color(white: 0.09))
                ring(.red, v[3], 158)
                ring(.yellow, v[4], 126)
                HStack(spacing: 6) { dot(.red, v[2], 22); dot(.white, v[0], 34); dot(.red, v[1], 22) }
            }
        }.frame(height: 190).accessibilityLabel(tr("Vorschau der Lampe"))
    }
    private func ring(_ c: Color, _ v: Double, _ s: CGFloat) -> some View {
        ZStack { Circle().stroke(Color(white: 0.22), lineWidth: 9); Circle().stroke(c, lineWidth: 9).opacity(v).shadow(color: c, radius: 12 * v) }.frame(width: s, height: s)
    }
    private func dot(_ c: Color, _ v: Double, _ s: CGFloat) -> some View {
        ZStack { Circle().fill(Color(white: 0.22)); Circle().fill(c).opacity(v).shadow(color: c, radius: 16 * v) }.frame(width: s, height: s)
    }
}

struct ModeEditor: View {
    @ObservedObject var lamp: Lamp
    let index: Int
    private var mode: Binding<Mode> { $lamp.edited.modes[index] }
    var body: some View {
        let m = lamp.edited.modes[index]
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Text(tr("Modus {0}", index + 1)).font(.title2.bold())
                Spacer()
                Menu(tr("Vorlage")) {
                    ForEach(Mode.presets, id: \.0) { g in Section(tr(g.0)) { ForEach(g.1, id: \.0) { p in Button(tr(p.0)) { mode.wrappedValue = p.1 } } } }
                }.fixedSize()
                Menu(tr("Takt")) {
                    ForEach(m.blinking, id: \.self) { k in Button(tr("Alle so schnell wie „{0}“", tr(Mode.channels[k]))) { mode.wrappedValue.sameSpeed(as: k) } }
                    Divider()
                    Button(tr("Reihum blinken")) { mode.wrappedValue.spread() }
                    Button(tr("Alle gleichzeitig")) { mode.wrappedValue.phase = [0, 0, 0, 0, 0] }
                }.fixedSize().disabled(m.blinking.isEmpty)
                if lamp.edited.count > 1 { Button(tr("Löschen"), role: .destructive) { lamp.removeMode(index) } }
            }
            LampPicture(mode: m, lamp: lamp)
            HStack {
                Toggle(tr("Sofort auf der Lampe zeigen"), isOn: $lamp.live).toggleStyle(.switch)
                Spacer()
                if let n = lamp.need(m) { Text(n.text).foregroundStyle(.secondary).monospacedDigit() }
            }
            VStack(spacing: 12) { ForEach(0..<5, id: \.self) { k in row(k, m) } }
            let capped = (0..<5).filter { m.level[$0] > m.limit($0) }
            if !capped.isEmpty {
                Text(tr("Die Lampe begrenzt das Licht ähnlich wie die Original-Firmware. Hier leuchtet höchstens: {0}.", capped.map { "\(tr(Mode.channels[$0])) \(tr("{0} %", m.limit($0)))" }.joined(separator: ", ")))
                    .font(.callout).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            if m.blinking.contains(where: { $0 < 4 }) {
                Text(tr("Auf der Straße dürfen Vorder- und Rücklicht in Deutschland nicht blinken (§ 67 StVZO).")).font(.callout).foregroundStyle(.secondary)
            }
        }
    }
    private func seconds(_ s: Double, _ n: Int) -> String { s.formatted(.number.precision(.fractionLength(n)).locale(Lang.locale)) + " s" }
    private func row(_ k: Int, _ m: Mode) -> some View {
        VStack(spacing: 4) {
            HStack(spacing: 14) {
                Text(tr(Mode.channels[k])).frame(width: 104, alignment: .leading)
                Slider(value: Binding(get: { Double(m.level[k]) }, set: { let v = Int(($0 / 5).rounded()) * 5; if mode.wrappedValue.level[k] != v { mode.wrappedValue.level[k] = v } }), in: 0...100)
                    .accessibilityLabel(tr("Helligkeit {0}", tr(Mode.channels[k])))
                Text(tr("{0} %", m.level[k])).monospacedDigit().frame(width: 48, alignment: .trailing)
                Picker(tr("Effekt {0}", tr(Mode.channels[k])), selection: Binding(get: { m.fx[k] }, set: { mode.wrappedValue.setEffect(k, $0) })) { ForEach(Mode.order, id: \.self) { Text(tr(Mode.effects[$0])) } }.labelsHidden().frame(width: 190, alignment: .trailing)
            }
            if m.fx[k] > 0 && m.level[k] > 0 {
                HStack(spacing: 8) {
                    Text(tr("Tempo")).foregroundStyle(.secondary)
                    Slider(value: Binding(get: { log2(Double(m.speed[k])) }, set: { let v = Int(exp2($0).rounded()); if mode.wrappedValue.speed[k] != v { mode.wrappedValue.setSpeed(k, v) } }), in: log2(Double(Mode.fast[m.fx[k]]))...log2(160))
                        .accessibilityLabel(tr("Tempo {0}", tr(Mode.channels[k])))
                    Text(seconds(Double(m.speed[k]) / 16, 1)).monospacedDigit().frame(width: 46, alignment: .trailing)
                    Text(tr("Versatz")).foregroundStyle(.secondary).padding(.leading, 14)
                    Slider(value: Binding(get: { Double(m.phase[k]) }, set: { let v = Int($0.rounded()); if mode.wrappedValue.phase[k] != v { mode.wrappedValue.phase[k] = v } }), in: 0...15)
                        .accessibilityLabel(tr("Versatz {0}", tr(Mode.channels[k])))
                    Text(seconds(Double(m.speed[k] * m.phase[k]) / 256, 2)).monospacedDigit().frame(width: 52, alignment: .trailing)
                }.font(.callout).controlSize(.small).padding(.leading, 118)
            }
        }
    }
}

struct GeneralEditor: View {
    @ObservedObject var lamp: Lamp
    private func time(_ t: String, _ v: Binding<Int>) -> some View {
        Picker(t, selection: v) { ForEach(0..<96, id: \.self) { Text(String(format: "%d:%02d", $0 / 4, $0 % 4 * 15)) } }.fixedSize()
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text(tr("Allgemein")).font(.title2.bold())
            Picker(tr("Automatisch einschalten durch"), selection: $lamp.edited.trigger) {
                Text(tr("iPhone-Mitteilung „Firefly an“")).tag(0)
                Text(tr("Rad-Training auf der Apple Watch")).tag(1)
            }.pickerStyle(.radioGroup)
            Text(lamp.edited.trigger == 0
                 ? tr("So wie bisher. Dein iPhone bleibt mit der Lampe gekoppelt.")
                 : tr("Die Lampe meldet sich bei der Uhr als Trittfrequenz-Sensor. Startest du ein Rad-Training, geht das Licht an. Die Mitteilungen vom iPhone gehen solange nicht.\n\nNur beim ersten Mal: speichern, auf „Fertig“ klicken, dann auf der Uhr: Einstellungen → Bluetooth → {0}.", lamp.displayName))
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            Divider()
            Picker(tr("Dann startet"), selection: $lamp.edited.startMode) { ForEach(0..<lamp.edited.count, id: \.self) { Text(tr("Modus {0}", $0 + 1)) } }.fixedSize()
            Picker(tr("Licht automatisch aus"), selection: $lamp.edited.autoOff) {
                Text(tr("nie")).tag(0)
                ForEach(Array(Set([15, 30, 60, 90, 120, 180, 240] + [lamp.edited.autoOff])).sorted().filter { $0 > 0 }, id: \.self) { Text(tr("nach {0} Minuten", $0)) }
            }.fixedSize()
            Divider()
            Picker(lamp.edited.trigger == 0 ? tr("Auf das iPhone hören") : tr("Auf die Apple Watch hören"), selection: $lamp.listen) {
                Text(tr("immer")).tag(0); Text(tr("zu festen Zeiten")).tag(1); Text(tr("nach meinem Kalender")).tag(2)
            }.fixedSize()
            if lamp.listen == 2 { CalendarEditor(lamp: lamp) }
            if lamp.listen == 1 {
                HStack(spacing: 6) {
                    ForEach(0..<7, id: \.self) { d in
                        let on = lamp.edited.days >> d & 1 == 1
                        Button(tr(["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][d])) { if lamp.edited.days != 1 << d { lamp.edited.days ^= 1 << d } }
                            .buttonStyle(.plain).frame(width: 38, height: 28)
                            .background(on ? Color.accentColor : Color.gray.opacity(0.2), in: RoundedRectangle(cornerRadius: 7)).foregroundStyle(on ? Color.white : .primary)
                            .accessibilityAddTraits(on ? .isSelected : [])
                    }
                    Spacer().frame(width: 14)
                    time(tr("von"), $lamp.edited.from); time(tr("bis"), $lamp.edited.to)
                }
                Text((lamp.edited.to <= lamp.edited.from ? tr("Das Ende ist am nächsten Tag.") + " " : "") + tr("Außerhalb dieser Zeit ruht die Lampe und spart Strom. Eine laufende Fahrt wird nie unterbrochen. Mit der Taste geht das Licht immer, danach hört die Lampe 10 Minuten zu.\n\nDie Uhrzeit bekommt die Lampe von dieser App. Verbinde sie etwa einmal im Monat, nach der Zeitumstellung und wenn der Akku ganz leer war."))
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Divider()
            LanguagePicker(lamp: lamp)
            Toggle(tr("Kleine Status-LED blinkt auch, wenn alles in Ordnung ist"), isOn: $lamp.edited.status)
        }
    }
}

struct CalendarEditor: View {
    @ObservedObject var lamp: Lamp
    private func text(_ d: Date, _ f: String) -> String { let x = DateFormatter(); x.locale = Lang.locale; x.dateFormat = f; return x.string(from: d) }
    private func note(_ t: String, _ c: Color = .secondary) -> some View { Text(t).font(.callout).foregroundStyle(c).fixedSize(horizontal: false, vertical: true) }
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if lamp.source?.allowed == false {
                note(tr("Die App darf deinen Kalender nicht lesen. Erlaube „Voller Zugriff“ unter Systemeinstellungen → Datenschutz & Sicherheit → Kalender. Öffne die App danach neu."), .orange)
            } else if lamp.source?.allowed == nil {
                note(tr("Der Mac fragt gleich, ob die App deinen Kalender lesen darf. Sie ändert darin nichts."))
            } else {
                HStack {
                    Picker(tr("Kalender"), selection: Binding(get: { lamp.rule.calendar }, set: { id in var r = lamp.rule; r.calendar = id; r.title = lamp.calendars.first { $0.id == id }?.title ?? ""; lamp.rule = r })) {
                        if !lamp.calendars.contains(where: { $0.id == lamp.rule.calendar }) { Text(tr("bitte wählen")).tag(lamp.rule.calendar) }
                        ForEach(lamp.calendars) { Text($0.account.isEmpty ? $0.title : "\($0.title) (\($0.account))").tag($0.id) }
                    }.fixedSize()
                    Button(tr("Neu einlesen")) { lamp.readCalendar() }
                }
                HStack(spacing: 18) {
                    Picker(tr("Vor der ersten Stunde"), selection: $lamp.rule.before) { ForEach([15, 30, 45, 60, 90, 120], id: \.self) { Text("\($0) min") } }.fixedSize()
                    Picker(tr("Nach der letzten"), selection: $lamp.rule.after) { ForEach([30, 60, 90, 120, 180], id: \.self) { Text("\($0) min") }; Text(tr("bis 22 Uhr")).tag(0) }.fixedSize()
                }
                Toggle(tr("An Tagen ohne Termine von 7 bis 22 Uhr hören"), isOn: $lamp.rule.freeDays)
                if let p = lamp.plan {
                    let next = p.days.filter { $0.school && $0.listen.last!.end > Date() }.prefix(3)
                    if next.isEmpty { note(tr("In diesem Kalender stehen für die nächsten 6 Wochen keine Termine."), .orange) } else {
                        VStack(alignment: .leading, spacing: 5) {
                            Text(tr("Dann hört die Lampe zu")).font(.headline)
                            ForEach(Array(next), id: \.date) { d in
                                HStack { Text(text(d.date, Lang.dayFormat)).foregroundStyle(.secondary).frame(width: 90, alignment: .leading); Text(d.listen.map { text($0.start, "H:mm") + "–" + text($0.end, "H:mm") }.joined(separator: "  " + tr("und") + "  ")).monospacedDigit() }
                            }
                        }.padding(10).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
                    }
                }
                if let n = lamp.status?.planDays, n > 0 { note(n == 1 ? tr("Der Plan auf der Lampe reicht noch {0} Tag.", n) : tr("Der Plan auf der Lampe reicht noch {0} Tage.", n)) }
                note(tr("Bei jedem Verbinden bekommt die Lampe die nächsten 6 Wochen. Verbinde sie also alle paar Wochen und wenn sich dein Stundenplan ändert. Ist der Plan abgelaufen, hört die Lampe wieder immer zu. Ganztägige Termine zählen nicht.\n\nMit der Taste geht das Licht immer. Hast du nur einen iCal-Link, füge ihn in der Kalender-App ein: Ablage → Neues Kalenderabonnement."))
            }
        }
    }
}

struct DeviceView: View {
    @ObservedObject var lamp: Lamp
    private var ask: Int? { lamp.ask }              // @State braucht Xcode, deshalb im Modell
    private func ago(_ t: Int) -> String { let s = max(0, (lamp.status?.uptime ?? t) - t); return s < 60 ? tr("vor {0} s", s) : s < 3600 ? tr("vor {0} min", s / 60) : tr("vor {0} h", s / 3600) }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(tr("Lampe")).font(.title2.bold())
            if let s = lamp.status {
                Grid(alignment: .leading, horizontalSpacing: 20, verticalSpacing: 6) {
                    GridRow { Text(tr("Akku")).foregroundStyle(.secondary); Text(lamp.batteryText) }
                    GridRow { Text(tr("Firmware")).foregroundStyle(.secondary); Text(tr("Version {0}", Lamp.firmwareName(s.firmware))) }
                    GridRow { Text("App").foregroundStyle(.secondary); Text(tr("Version {0}", Lamp.appVersion)) }
                    GridRow {
                        Text("iPhone").foregroundStyle(.secondary)
                        HStack(spacing: 12) { Text(s.phoneBond ? tr("gekoppelt") : tr("nicht gekoppelt")); if lamp.hasPair { Button(tr("iPhone koppeln …")) { lamp.ask = 3 }.disabled(!lamp.canPair) } }
                    }
                }
                if let g = lamp.gap {
                    Label(g == .firmwareOlder ? tr("Für deine Lampe gibt es Firmware {0} (Firefly-Firmware-{0}.zip). Das Update ist empfohlen, aber kein Muss: Alles, was die Lampe jetzt kann, geht weiter.", Lamp.appVersion)
                          : tr("Die Firmware ist neuer als diese App. Hol dir am besten die App {0}, dann kannst du alles Neue benutzen.", Lamp.firmwareName(s.firmware)), systemImage: "info.circle")
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
            if lamp.status != nil { NameEditor(lamp: lamp) }
            HStack {
                Button(tr("Grundeinstellung …")) { lamp.ask = 0 }
                Button(tr("Kopplungen löschen …")) { lamp.ask = 1 }
                Button(tr("Update-Modus …")) { lamp.ask = 2 }
            }
            HStack(alignment: .firstTextBaseline, spacing: 14) {
                Button(tr("Ganz ausschalten")) { lamp.sleep() }.disabled(!lamp.canSleep)
                Text((lamp.status?.firmware ?? 9) < 9 ? tr("Dafür braucht die Lampe Firmware {0} (Firefly-Firmware-{0}.zip).", Lamp.appVersion) : lamp.changed ? tr("Speichere zuerst deine Änderungen.") : tr("Dann funkt sie nicht mehr, auch iPhone und Uhr können sie nicht einschalten. Ein Druck auf die Taste oder das Ladepad weckt sie. Ohne App: Taste fünfmal schnell drücken."))
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Toggle(isOn: $lamp.debug) { Text(tr("Debug-Modus: rohe Akku-Spannung auf der Seite „Akku“ zeigen")) }.toggleStyle(.checkbox)
            HStack { Text(tr("Was zuletzt passiert ist")).font(.headline); Spacer(); Button(tr("Aktualisieren")) { lamp.readLog() } }
            ScrollView {
                VStack(alignment: .leading, spacing: 5) {
                    ForEach(lamp.log) { l in HStack { Text(ago(l.time)).foregroundStyle(.secondary).frame(width: 90, alignment: .leading); Text(tr(l.text)); Spacer() } }
                }.padding(10)
            }.background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8)).frame(minHeight: 150)
        }
        .onAppear { lamp.readLog() }
        .confirmationDialog([tr("Alle Modi auf die Grundeinstellung zurücksetzen?"), tr("Alle Kopplungen in der Lampe löschen?"), tr("Lampe in den Update-Modus schalten?"), tr("iPhone jetzt koppeln?")][ask ?? 0],
                            isPresented: Binding(get: { ask != nil }, set: { if !$0 { lamp.ask = nil } })) {
            Button([tr("Zurücksetzen"), tr("Löschen"), tr("Update-Modus starten"), tr("Koppeln starten")][ask ?? 0], role: (ask ?? 0) >= 2 ? nil : .destructive) { [lamp.reset, lamp.forget, lamp.update, lamp.pair][ask ?? 0]() }
            Button(tr("Abbrechen"), role: .cancel) {}
        } message: {
            Text([tr("Deine Modi in der Lampe werden überschrieben."), tr("iPhone und Uhr musst du danach neu koppeln."), tr("Danach kannst du mit nRF Connect eine Firmware auf die Lampe laden. Das Licht geht nicht, bis du das gemacht hast."), tr("Steht „{0}“ auf dem iPhone schon unter Einstellungen → Bluetooth? Tippe dort zuerst auf das (i) und dann auf „Dieses Gerät ignorieren“.", lamp.displayName)][ask ?? 0])
        }
    }
}

struct LanguagePicker: View {
    @ObservedObject var lamp: Lamp
    var body: some View {
        Picker(tr("Sprache"), selection: $lamp.language) {
            Text(tr("wie der Mac")).tag("")
            ForEach(Lang.all, id: \.0) { Text($0.1).tag($0.0) }
        }.fixedSize()
    }
}

struct ConnectView: View {
    @ObservedObject var lamp: Lamp
    private func signal(_ x: HeardLamp) -> some View {
        let h = x.state
        return VStack(spacing: 6) {
            if let n = x.name { Text(n).font(.headline).lineLimit(1) } else if lamp.heardLamps.count > 1 { Text(tr("Lampe ohne Namen")).foregroundStyle(.secondary) }
            Label(h.charging ? tr("Lädt: {0} %", h.percent) : tr("Licht an: {0} %", h.percent), systemImage: batteryIcon(h.percent, h.charging)).font(.title3.bold()).monospacedDigit()
            ProgressView(value: Double(h.percent), total: 100).tint(h.charging || h.percent > 20 ? .green : .orange).frame(width: lamp.heardLamps.count > 1 ? 200 : 260).accessibilityLabel(tr("Akku"))
            if !h.charging { Text(tr("Akku der Lampe")).font(.callout).foregroundStyle(.secondary) }     // sonst klingt es nach Helligkeit
        }
    }
    var body: some View {
        GeometryReader { g in ScrollView { page.frame(maxWidth: .infinity, minHeight: g.size.height) } }          // mit vielen Lampen wird es hoeher als das Fenster
    }
    private var page: some View {
        VStack(spacing: 22) {
            Image(systemName: "lightbulb.led.fill").font(.system(size: 54)).foregroundStyle(.orange)
            if lamp.phase == .ready && lamp.oldFirmware {
                Text(tr("Auf der Lampe ist noch eine ältere Firmware")).font(.title2.bold())
                Text(tr("Diese App braucht Firmware {0}. Klicke auf „Update-Modus“ und lade dann Firefly-Firmware-{0}.zip mit nRF Connect auf die Lampe.", Lamp.appVersion))
                    .multilineTextAlignment(.center).frame(maxWidth: 440)
                HStack { Button(tr("Nicht jetzt")) { lamp.finish() }; Button(tr("Update-Modus")) { lamp.update() }.buttonStyle(.borderedProminent) }
            } else if case .problem(let t) = lamp.phase {
                Text(t).font(.title3).multilineTextAlignment(.center).frame(maxWidth: 420)
            } else if lamp.phase == .askBluetooth || lamp.phase == .noBluetooth {
                BluetoothHelp(denied: lamp.phase == .noBluetooth)
            } else if lamp.pairing && !lamp.mustChoose {
                Text(tr("Jetzt am iPhone koppeln")).font(.title2.bold())
                VStack(alignment: .leading, spacing: 10) {
                    Label(tr("Öffne auf dem iPhone Einstellungen → Bluetooth."), systemImage: "1.circle.fill")
                    Label(tr("Tippe unter „Andere Geräte“ auf „{0}“ und dann auf „Koppeln“.", lamp.displayName), systemImage: "2.circle.fill")
                    Label(tr("Die kleine LED blinkt violett. Wird sie grün, hat es geklappt."), systemImage: "3.circle.fill")
                }.font(.title3).frame(maxWidth: 460, alignment: .leading)
                Text(tr("Du hast 3 Minuten. Drück solange nicht auf die Taste, das bricht ab. Ist noch ein anderes iPhone mit der Lampe gekoppelt? Schalte dort so lange Bluetooth aus. Zu spät? Verbinde die Lampe wieder mit der App und klicke noch einmal auf den Knopf.")).multilineTextAlignment(.center).frame(maxWidth: 440).font(.callout).foregroundStyle(.secondary)
                Button(tr("Fertig")) { lamp.pairing = false }.buttonStyle(.borderedProminent)
            } else {
                if !lamp.heardLamps.isEmpty {
                    LazyVGrid(columns: Array(repeating: GridItem(.fixed(lamp.heardLamps.count > 1 ? 220 : 280), spacing: 24, alignment: .top), count: min(2, lamp.heardLamps.count)), spacing: 18) { ForEach(lamp.heardLamps) { signal($0) } }
                }
                let choose = lamp.mustChoose && lamp.phase == .searching
                if choose && lamp.choices.count > 1 { ChoiceList(lamp: lamp) } else {
                Text(lamp.goodbye.isEmpty ? tr("Lampe verbinden") : lamp.goodbye).font(.title2.bold()).multilineTextAlignment(.center)
                VStack(alignment: .leading, spacing: 10) {
                    Label(tr("Drück die Taste an der Lampe dreimal schnell."), systemImage: "1.circle.fill")
                    Label(tr("Die kleine LED blinkt türkis. Die App verbindet sich von selbst."), systemImage: "2.circle.fill")
                }.font(.title3)
                HStack(spacing: 8) { ProgressView().controlSize(.small); Text(lamp.phase == .connecting ? tr("Lampe gefunden, verbinde …") : tr("Suche die Lampe …")).foregroundStyle(.secondary) }
                Text(tr("Klappt es nicht oder ist noch Firmware 8 oder 9 drauf? Halte die Taste, bis die LED blau leuchtet, und lass dann los.")).multilineTextAlignment(.center).frame(maxWidth: 440).font(.callout).foregroundStyle(.secondary)
                    if choose { ChoiceList(lamp: lamp) }                   // nur die eben verlassene: weiter nach der anderen suchen
                }
                let open = lamp.unsaved
                if !open.isEmpty { Text(lamp.known.count < 2 ? tr("Deine ungespeicherten Änderungen bleiben erhalten.") : tr("Ungespeicherte Änderungen bleiben erhalten, bis du die App schließt: {0}", open.joined(separator: ", "))).font(.callout).foregroundStyle(.orange).multilineTextAlignment(.center).frame(maxWidth: 440) }
                if !lamp.known.isEmpty && lamp.phase == .searching { KnownList(lamp: lamp) }
            }
            LanguagePicker(lamp: lamp).controlSize(.small).padding(.top, 8)
        }.padding(40)
    }
}

struct MainView: View {
    @ObservedObject var lamp: Lamp
    static let rowHeight = 44.0, gap = 3.0
    /// Zeile eines Modus: anklicken waehlt aus, ziehen verschiebt
    private func modeRow(_ i: Int) -> some View {
        let on = lamp.selected == i, moved = lamp.drag?.at == i, m = lamp.edited.modes[i]
        return HStack(spacing: 8) {
            Text("\(i + 1)").monospacedDigit().foregroundStyle(.secondary).frame(width: 12)
            MiniLamp(mode: m)
            VStack(alignment: .leading, spacing: 1) { Text(tr("Modus {0}", i + 1)); Text(tr(m.summary).prefix(1).uppercased() + tr(m.summary).dropFirst()).font(.caption).foregroundStyle(.secondary).lineLimit(1) }
            Spacer(minLength: 0)
            if lamp.edited.count > 1 { Image(systemName: "line.3.horizontal").font(.caption).foregroundStyle(.tertiary) }
        }
        .padding(.horizontal, 8).frame(height: Self.rowHeight).contentShape(Rectangle())
        .background(on ? Color.accentColor.opacity(0.22) : .clear, in: RoundedRectangle(cornerRadius: 7))
        .background { if moved { RoundedRectangle(cornerRadius: 7).fill(Color(nsColor: .windowBackgroundColor)).shadow(radius: 5) } }
        .offset(y: moved ? lamp.drag!.offset : 0).zIndex(moved ? 1 : 0)
        .onTapGesture { lamp.selected = i }
        .gesture(DragGesture(minimumDistance: 4, coordinateSpace: .named("modi"))
            .onChanged { lamp.dragMode(i, by: $0.translation.height, pitch: Self.rowHeight + Self.gap) }.onEnded { _ in lamp.endDrag() })
        .contextMenu {
            Button(tr("Nach oben")) { lamp.moveMode(i, to: i - 1) }.disabled(i == 0)
            Button(tr("Nach unten")) { lamp.moveMode(i, to: i + 1) }.disabled(i + 1 == lamp.edited.count)
        }
        .accessibilityElement(children: .combine).accessibilityAddTraits(on ? [.isButton, .isSelected] : .isButton)
        .accessibilityAction { lamp.selected = i }
        .accessibilityAction(named: tr("Nach oben")) { lamp.moveMode(i, to: i - 1) }.accessibilityAction(named: tr("Nach unten")) { lamp.moveMode(i, to: i + 1) }
    }
    private func row(_ t: String, _ icon: String, _ tag: Int, _ extra: String = "") -> some View {
        Button { lamp.selected = tag } label: {
            HStack { Image(systemName: icon).frame(width: 24); Text(t); Spacer(); Text(extra).foregroundStyle(.secondary).monospacedDigit() }
                .padding(.vertical, 7).padding(.horizontal, 8).contentShape(Rectangle())
                .background(lamp.selected == tag ? Color.accentColor.opacity(0.22) : .clear, in: RoundedRectangle(cornerRadius: 7))
        }.buttonStyle(.plain).accessibilityAddTraits(lamp.selected == tag ? .isSelected : [])
    }
    var body: some View {
        if lamp.phase != .ready || lamp.saved == nil || lamp.oldFirmware { ConnectView(lamp: lamp) } else {
            VStack(spacing: 0) {
            LampBar(lamp: lamp)
            Divider()
            HStack(spacing: 0) {
                VStack(alignment: .leading, spacing: Self.gap) {
                    Text(lamp.edited.count > 1 ? tr("Modi der Taste, zum Sortieren ziehen") : tr("Modi der Taste")).font(.caption).foregroundStyle(.secondary).padding(.leading, 8)
                    ForEach(0..<lamp.edited.count, id: \.self) { modeRow($0) }
                    HStack(spacing: 0) {
                        if lamp.edited.count < 5 { Button { lamp.addMode() } label: { Label(tr("Modus dazu"), systemImage: "plus") }.buttonStyle(.borderless).padding(8) }
                        Spacer(minLength: 0)
                        ShareMenu(lamp: lamp)
                    }
                    Divider().padding(.vertical, 8)
                    row(tr("Allgemein"), "gearshape", general)
                    row(tr("Lampe"), "lightbulb", device)
                    row(tr("Akku"), batteryIcon(lamp.battery.percent ?? 100, lamp.battery.charging), power, lamp.battery.percent.map { tr("{0} %", $0) } ?? "")
                    if lamp.hasRides { row(tr("Fahrten"), "bicycle", trips) }
                    if lamp.hasModeUse { row(tr("Verbrauch"), "chart.bar.fill", use) }
                    if lamp.hasSignals { row(tr("Signale"), "antenna.radiowaves.left.and.right", signals) }
                    if lamp.shouldCharge { Label(tr("Bitte laden"), systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange).padding(.leading, 8).padding(.top, 4) }
                    Spacer()
                }.coordinateSpace(.named("modi")).padding(12).frame(width: 220).background(.quaternary.opacity(0.35))
                Divider()
                VStack(spacing: 0) {
                    ScrollView {
                        Group {
                            if lamp.selected == general { GeneralEditor(lamp: lamp) }
                            else if lamp.selected == device { DeviceView(lamp: lamp) }
                            else if lamp.selected == power { BatteryView(lamp: lamp) }
                            else if lamp.selected == trips { RidesView(lamp: lamp) }
                            else if lamp.selected == use { UsageView(lamp: lamp) }
                            else if lamp.selected == signals { SignalView(lamp: lamp) }
                            else if lamp.selected < lamp.edited.count { ModeEditor(lamp: lamp, index: lamp.selected) }
                        }.padding(22).frame(maxWidth: .infinity, alignment: .topLeading)
                    }
                    Divider()
                    HStack {
                        Text(lamp.status?.empty == true ? tr("Der Akku ist leer. Bitte laden.") : lamp.changed && !lamp.saving && !lamp.failed ? tr("Noch nicht gespeichert") : lamp.message)
                            .foregroundStyle(lamp.failed ? .red : .secondary).lineLimit(2)
                        Spacer()
                        if lamp.changed && !lamp.saving { Button(tr("Verwerfen")) { lamp.discard() } }
                        Button(tr("Fertig")) { lamp.finish() }.disabled(lamp.saving || lamp.changed).help(tr("Lampe wieder für iPhone oder Uhr freigeben"))
                        Button(tr("Auf Lampe speichern")) { lamp.save() }.buttonStyle(.borderedProminent).keyboardShortcut("s").disabled(!lamp.canSave)
                    }.padding(14)
                }
            }
            }
        }
    }
}
