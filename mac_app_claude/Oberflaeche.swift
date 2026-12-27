//#claude  Fenster der App
import SwiftUI

private let general = 10, device = 11, power = 12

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
        }.frame(height: 190).accessibilityLabel("Vorschau der Lampe")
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
                Text("Modus \(index + 1)").font(.title2.bold())
                Spacer()
                Menu("Vorlage") {
                    ForEach(Mode.presets, id: \.0) { g in Section(g.0) { ForEach(g.1, id: \.0) { p in Button(p.0) { mode.wrappedValue = p.1 } } } }
                }.fixedSize()
                Menu("Takt") {
                    ForEach(m.blinking, id: \.self) { k in Button("Alle so schnell wie „\(Mode.channels[k])“") { mode.wrappedValue.sameSpeed(as: k) } }
                    Divider()
                    Button("Reihum blinken") { mode.wrappedValue.spread() }
                    Button("Alle gleichzeitig") { mode.wrappedValue.phase = [0, 0, 0, 0, 0] }
                }.fixedSize().disabled(m.blinking.isEmpty)
                if lamp.edited.count > 1 { Button("Löschen", role: .destructive) { lamp.removeMode(index) } }
            }
            LampPicture(mode: m, lamp: lamp)
            Toggle("Sofort auf der Lampe zeigen", isOn: $lamp.live).toggleStyle(.switch)
            VStack(spacing: 12) { ForEach(0..<5, id: \.self) { k in row(k, m) } }
            let capped = (0..<5).filter { m.level[$0] > m.limit($0) }
            if !capped.isEmpty {
                Text("Die Lampe begrenzt das Licht ähnlich wie die Original-Firmware. Hier leuchtet höchstens: " + capped.map { "\(Mode.channels[$0]) \(m.limit($0))\u{A0}%" }.joined(separator: ", ") + ".")
                    .font(.callout).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            if m.blinking.contains(where: { $0 < 4 }) {
                Text("Auf der Straße dürfen Vorder- und Rücklicht in Deutschland nicht blinken (§ 67 StVZO).").font(.callout).foregroundStyle(.secondary)
            }
        }
    }
    private func seconds(_ s: Double, _ n: Int) -> String { s.formatted(.number.precision(.fractionLength(n)).locale(Locale(identifier: "de_DE"))) + " s" }
    private func row(_ k: Int, _ m: Mode) -> some View {
        VStack(spacing: 4) {
            HStack(spacing: 14) {
                Text(Mode.channels[k]).frame(width: 84, alignment: .leading)
                Slider(value: Binding(get: { Double(m.level[k]) }, set: { let v = Int(($0 / 5).rounded()) * 5; if mode.wrappedValue.level[k] != v { mode.wrappedValue.level[k] = v } }), in: 0...100)
                    .accessibilityLabel("Helligkeit \(Mode.channels[k])")
                Text("\(m.level[k]) %").monospacedDigit().frame(width: 48, alignment: .trailing)
                Picker("Effekt \(Mode.channels[k])", selection: Binding(get: { m.fx[k] }, set: { mode.wrappedValue.setEffect(k, $0) })) { ForEach(Mode.order, id: \.self) { Text(Mode.effects[$0]) } }.labelsHidden().frame(width: 190)
            }
            if m.fx[k] > 0 && m.level[k] > 0 {
                HStack(spacing: 8) {
                    Text("Tempo").foregroundStyle(.secondary)
                    Slider(value: Binding(get: { log2(Double(m.speed[k])) }, set: { let v = Int(exp2($0).rounded()); if mode.wrappedValue.speed[k] != v { mode.wrappedValue.setSpeed(k, v) } }), in: log2(Double(Mode.fast[m.fx[k]]))...log2(160))
                        .accessibilityLabel("Tempo \(Mode.channels[k])")
                    Text(seconds(Double(m.speed[k]) / 16, 1)).monospacedDigit().frame(width: 46, alignment: .trailing)
                    Text("Versatz").foregroundStyle(.secondary).padding(.leading, 14)
                    Slider(value: Binding(get: { Double(m.phase[k]) }, set: { let v = Int($0.rounded()); if mode.wrappedValue.phase[k] != v { mode.wrappedValue.phase[k] = v } }), in: 0...15)
                        .accessibilityLabel("Versatz \(Mode.channels[k])")
                    Text(seconds(Double(m.speed[k] * m.phase[k]) / 256, 2)).monospacedDigit().frame(width: 52, alignment: .trailing)
                }.font(.callout).controlSize(.small).padding(.leading, 98)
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
            Text("Allgemein").font(.title2.bold())
            Picker("Automatisch einschalten durch", selection: $lamp.edited.trigger) {
                Text("iPhone-Mitteilung „Firefly an“").tag(0)
                Text("Rad-Training auf der Apple Watch").tag(1)
            }.pickerStyle(.radioGroup)
            Text(lamp.edited.trigger == 0
                 ? "So wie bisher. Dein iPhone bleibt mit der Lampe gekoppelt."
                 : "Die Lampe meldet sich bei der Uhr als Trittfrequenz-Sensor. Startest du ein Rad-Training, geht das Licht an. Die Mitteilungen vom iPhone gehen solange nicht.\n\nNur beim ersten Mal: speichern, auf „Fertig“ klicken, dann auf der Uhr: Einstellungen → Bluetooth → Firefly.")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            Divider()
            Picker("Dann startet", selection: $lamp.edited.startMode) { ForEach(0..<lamp.edited.count, id: \.self) { Text("Modus \($0 + 1)") } }.fixedSize()
            Picker("Licht automatisch aus", selection: $lamp.edited.autoOff) {
                Text("nie").tag(0)
                ForEach(Array(Set([15, 30, 60, 90, 120, 180, 240] + [lamp.edited.autoOff])).sorted().filter { $0 > 0 }, id: \.self) { Text("nach \($0) Minuten") }
            }.fixedSize()
            Divider()
            Picker("Auf \(lamp.edited.trigger == 0 ? "das iPhone" : "die Apple Watch") hören", selection: $lamp.listen) {
                Text("immer").tag(0); Text("zu festen Zeiten").tag(1); Text("nach meinem Kalender").tag(2)
            }.fixedSize()
            if lamp.listen == 2 { CalendarEditor(lamp: lamp) }
            if lamp.listen == 1 {
                HStack(spacing: 6) {
                    ForEach(0..<7, id: \.self) { d in
                        let on = lamp.edited.days >> d & 1 == 1
                        Button(["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][d]) { if lamp.edited.days != 1 << d { lamp.edited.days ^= 1 << d } }
                            .buttonStyle(.plain).frame(width: 38, height: 28)
                            .background(on ? Color.accentColor : Color.gray.opacity(0.2), in: RoundedRectangle(cornerRadius: 7)).foregroundStyle(on ? Color.white : .primary)
                            .accessibilityAddTraits(on ? .isSelected : [])
                    }
                    Spacer().frame(width: 14)
                    time("von", $lamp.edited.from); time("bis", $lamp.edited.to)
                }
                Text((lamp.edited.to <= lamp.edited.from ? "Das Ende ist am nächsten Tag. " : "") + "Außerhalb dieser Zeit ruht die Lampe und spart Strom. Eine laufende Fahrt wird nie unterbrochen. Mit der Taste geht das Licht immer, danach hört die Lampe 10 Minuten zu.\n\nDie Uhrzeit bekommt die Lampe von dieser App. Verbinde sie etwa einmal im Monat, nach der Zeitumstellung und wenn der Akku ganz leer war.")
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Divider()
            Toggle("Kleine Status-LED blinkt auch, wenn alles in Ordnung ist", isOn: $lamp.edited.status)
        }
    }
}

struct CalendarEditor: View {
    @ObservedObject var lamp: Lamp
    private func text(_ d: Date, _ f: String) -> String { let x = DateFormatter(); x.locale = Locale(identifier: "de_DE"); x.dateFormat = f; return x.string(from: d) }
    private func note(_ t: String, _ c: Color = .secondary) -> some View { Text(t).font(.callout).foregroundStyle(c).fixedSize(horizontal: false, vertical: true) }
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if lamp.source?.allowed == false {
                note("Die App darf deinen Kalender nicht lesen. Erlaube „Voller Zugriff“ unter Systemeinstellungen → Datenschutz & Sicherheit → Kalender. Öffne die App danach neu.", .orange)
            } else if lamp.source?.allowed == nil {
                note("Der Mac fragt gleich, ob die App deinen Kalender lesen darf. Sie ändert darin nichts.")
            } else {
                HStack {
                    Picker("Kalender", selection: Binding(get: { lamp.rule.calendar }, set: { id in var r = lamp.rule; r.calendar = id; r.title = lamp.calendars.first { $0.id == id }?.title ?? ""; lamp.rule = r })) {
                        if !lamp.calendars.contains(where: { $0.id == lamp.rule.calendar }) { Text("bitte wählen").tag(lamp.rule.calendar) }
                        ForEach(lamp.calendars) { Text($0.account.isEmpty ? $0.title : "\($0.title) (\($0.account))").tag($0.id) }
                    }.fixedSize()
                    Button("Neu einlesen") { lamp.readCalendar() }
                }
                HStack(spacing: 18) {
                    Picker("Vor der ersten Stunde", selection: $lamp.rule.before) { ForEach([15, 30, 45, 60, 90, 120], id: \.self) { Text("\($0) min") } }.fixedSize()
                    Picker("Nach der letzten", selection: $lamp.rule.after) { ForEach([30, 60, 90, 120, 180], id: \.self) { Text("\($0) min") }; Text("bis 22 Uhr").tag(0) }.fixedSize()
                }
                Toggle("An Tagen ohne Termine von 7 bis 22 Uhr hören", isOn: $lamp.rule.freeDays)
                if let p = lamp.plan {
                    let next = p.days.filter { $0.school && $0.listen.last!.end > Date() }.prefix(3)
                    if next.isEmpty { note("In diesem Kalender stehen für die nächsten 6 Wochen keine Termine.", .orange) } else {
                        VStack(alignment: .leading, spacing: 5) {
                            Text("Dann hört die Lampe zu").font(.headline)
                            ForEach(Array(next), id: \.date) { d in
                                HStack { Text(text(d.date, "EEE d.M.")).foregroundStyle(.secondary).frame(width: 80, alignment: .leading); Text(d.listen.map { text($0.start, "H:mm") + "–" + text($0.end, "H:mm") }.joined(separator: "  und  ")).monospacedDigit() }
                            }
                        }.padding(10).frame(maxWidth: .infinity, alignment: .leading).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
                    }
                }
                if let n = lamp.status?.planDays, n > 0 { note("Der Plan auf der Lampe reicht noch \(n) \(n == 1 ? "Tag" : "Tage").") }
                note("Bei jedem Verbinden bekommt die Lampe die nächsten 6 Wochen. Verbinde sie also alle paar Wochen und wenn sich dein Stundenplan ändert. Ist der Plan abgelaufen, hört die Lampe wieder immer zu. Ganztägige Termine zählen nicht.\n\nMit der Taste geht das Licht immer. Hast du nur einen iCal-Link, füge ihn in der Kalender-App ein: Ablage → Neues Kalenderabonnement.")
            }
        }
    }
}

struct DeviceView: View {
    @ObservedObject var lamp: Lamp
    private var ask: Int? { lamp.ask }              // @State braucht Xcode, deshalb im Modell
    private func ago(_ t: Int) -> String { let s = max(0, (lamp.status?.uptime ?? t) - t); return s < 60 ? "vor \(s) s" : s < 3600 ? "vor \(s / 60) min" : "vor \(s / 3600) h" }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Lampe").font(.title2.bold())
            if let s = lamp.status {
                Grid(alignment: .leading, horizontalSpacing: 20, verticalSpacing: 6) {
                    GridRow { Text("Akku").foregroundStyle(.secondary); Text((lamp.battery.percent.map { "etwa \($0) %" } ?? "unbekannt") + (lamp.battery.charging ? ", lädt" : "")) }
                    GridRow { Text("Firmware").foregroundStyle(.secondary); Text("Version \(s.firmware)") }
                    GridRow { Text("iPhone").foregroundStyle(.secondary); Text(s.phoneBond ? "gekoppelt" : "nicht gekoppelt") }
                }
            }
            HStack {
                Button("Grundeinstellung …") { lamp.ask = 0 }
                Button("Kopplungen löschen …") { lamp.ask = 1 }
                Button("Update-Modus …") { lamp.ask = 2 }
            }
            HStack(alignment: .firstTextBaseline, spacing: 14) {
                Button("Ganz ausschalten") { lamp.sleep() }.disabled(!lamp.canSleep)
                Text((lamp.status?.firmware ?? 9) < 9 ? "Dafür braucht die Lampe Firmware 10 (firefly_v10_dfu.zip)." : lamp.changed ? "Speichere zuerst deine Änderungen." : "Dann funkt sie nicht mehr, auch iPhone und Uhr können sie nicht einschalten. Ein Druck auf die Taste oder das Ladepad weckt sie. Ohne App: Taste fünfmal schnell drücken.")
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            HStack { Text("Was zuletzt passiert ist").font(.headline); Spacer(); Button("Aktualisieren") { lamp.readLog() } }
            ScrollView {
                VStack(alignment: .leading, spacing: 5) {
                    ForEach(lamp.log) { l in HStack { Text(ago(l.time)).foregroundStyle(.secondary).frame(width: 90, alignment: .leading); Text(l.text); Spacer() } }
                }.padding(10)
            }.background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8)).frame(minHeight: 150)
        }
        .onAppear { lamp.readLog() }
        .confirmationDialog(["Alle Modi auf die Grundeinstellung zurücksetzen?", "Alle Kopplungen in der Lampe löschen?", "Lampe in den Update-Modus schalten?"][ask ?? 0],
                            isPresented: Binding(get: { ask != nil }, set: { if !$0 { lamp.ask = nil } })) {
            Button(["Zurücksetzen", "Löschen", "Update-Modus starten"][ask ?? 0], role: ask == 2 ? nil : .destructive) { [lamp.reset, lamp.forget, lamp.update][ask ?? 0]() }
            Button("Abbrechen", role: .cancel) {}
        } message: {
            Text(["Deine Modi in der Lampe werden überschrieben.", "iPhone und Uhr musst du danach neu koppeln.", "Danach kannst du mit nRF Connect eine Firmware auf die Lampe laden. Das Licht geht nicht, bis du das gemacht hast."][ask ?? 0])
        }
    }
}

struct ConnectView: View {
    @ObservedObject var lamp: Lamp
    var body: some View {
        VStack(spacing: 22) {
            Image(systemName: "lightbulb.led.fill").font(.system(size: 54)).foregroundStyle(.orange)
            if lamp.phase == .ready && lamp.oldFirmware {
                Text("Auf der Lampe ist noch eine ältere Firmware").font(.title2.bold())
                Text("Diese App braucht Firmware 10. Klicke auf „Update-Modus“ und lade dann firefly_v10_dfu.zip mit nRF Connect auf die Lampe.")
                    .multilineTextAlignment(.center).frame(maxWidth: 440)
                HStack { Button("Nicht jetzt") { lamp.finish() }; Button("Update-Modus") { lamp.update() }.buttonStyle(.borderedProminent) }
            } else if case .problem(let t) = lamp.phase {
                Text(t).font(.title3).multilineTextAlignment(.center).frame(maxWidth: 420)
            } else {
                Text(lamp.goodbye.isEmpty ? "Lampe verbinden" : lamp.goodbye).font(.title2.bold()).multilineTextAlignment(.center)
                VStack(alignment: .leading, spacing: 10) {
                    Label("Drück die Taste an der Lampe dreimal schnell.", systemImage: "1.circle.fill")
                    Label("Die kleine LED blinkt türkis. Die App verbindet sich von selbst.", systemImage: "2.circle.fill")
                }.font(.title3)
                HStack(spacing: 8) { ProgressView().controlSize(.small); Text(lamp.phase == .connecting ? "Lampe gefunden, verbinde …" : "Suche die Lampe …").foregroundStyle(.secondary) }
                Text("Klappt es nicht oder ist noch Firmware 8 oder 9 drauf? Halte die Taste, bis die LED blau leuchtet, und lass dann los.").multilineTextAlignment(.center).frame(maxWidth: 440).font(.callout).foregroundStyle(.secondary)
                if lamp.changed { Text("Deine ungespeicherten Änderungen bleiben erhalten.").font(.callout).foregroundStyle(.orange) }
            }
        }.padding(40).frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct MainView: View {
    @ObservedObject var lamp: Lamp
    private var batteryIcon: String { let b = lamp.battery.percent ?? 100; return lamp.battery.charging ? "battery.100percent.bolt" : b > 60 ? "battery.100percent" : b > 20 ? "battery.50percent" : "battery.25percent" }
    static let rowHeight = 44.0, gap = 3.0
    /// Zeile eines Modus: anklicken waehlt aus, ziehen verschiebt
    private func modeRow(_ i: Int) -> some View {
        let on = lamp.selected == i, moved = lamp.drag?.at == i, m = lamp.edited.modes[i]
        return HStack(spacing: 8) {
            Text("\(i + 1)").monospacedDigit().foregroundStyle(.secondary).frame(width: 12)
            MiniLamp(mode: m)
            VStack(alignment: .leading, spacing: 1) { Text("Modus \(i + 1)"); Text(m.summary).font(.caption).foregroundStyle(.secondary).lineLimit(1) }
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
            Button("Nach oben") { lamp.moveMode(i, to: i - 1) }.disabled(i == 0)
            Button("Nach unten") { lamp.moveMode(i, to: i + 1) }.disabled(i + 1 == lamp.edited.count)
        }
        .accessibilityElement(children: .combine).accessibilityAddTraits(on ? [.isButton, .isSelected] : .isButton)
        .accessibilityAction { lamp.selected = i }
        .accessibilityAction(named: "Nach oben") { lamp.moveMode(i, to: i - 1) }.accessibilityAction(named: "Nach unten") { lamp.moveMode(i, to: i + 1) }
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
            HStack(spacing: 0) {
                VStack(alignment: .leading, spacing: Self.gap) {
                    Text(lamp.edited.count > 1 ? "Modi der Taste, zum Sortieren ziehen" : "Modi der Taste").font(.caption).foregroundStyle(.secondary).padding(.leading, 8)
                    ForEach(0..<lamp.edited.count, id: \.self) { modeRow($0) }
                    if lamp.edited.count < 5 { Button { lamp.addMode() } label: { Label("Modus dazu", systemImage: "plus") }.buttonStyle(.borderless).padding(8) }
                    Divider().padding(.vertical, 8)
                    row("Allgemein", "gearshape", general)
                    row("Lampe", "lightbulb", device)
                    row("Akku", batteryIcon, power, lamp.battery.percent.map { "\($0) %" } ?? "")
                    if lamp.shouldCharge { Label("Bitte laden", systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange).padding(.leading, 8).padding(.top, 4) }
                    Spacer()
                }.coordinateSpace(.named("modi")).padding(12).frame(width: 220).background(.quaternary.opacity(0.35))
                Divider()
                VStack(spacing: 0) {
                    ScrollView {
                        Group {
                            if lamp.selected == general { GeneralEditor(lamp: lamp) }
                            else if lamp.selected == device { DeviceView(lamp: lamp) }
                            else if lamp.selected == power { BatteryView(lamp: lamp) }
                            else if lamp.selected < lamp.edited.count { ModeEditor(lamp: lamp, index: lamp.selected) }
                        }.padding(22).frame(maxWidth: .infinity, alignment: .topLeading)
                    }
                    Divider()
                    HStack {
                        Text(lamp.status?.empty == true ? "Der Akku ist leer. Bitte laden." : lamp.changed && !lamp.saving && !lamp.failed ? "Noch nicht gespeichert" : lamp.message)
                            .foregroundStyle(lamp.failed ? .red : .secondary).lineLimit(2)
                        Spacer()
                        if lamp.changed && !lamp.saving { Button("Verwerfen") { lamp.discard() } }
                        Button("Fertig") { lamp.finish() }.disabled(lamp.saving || lamp.changed).help("Lampe wieder für iPhone oder Uhr freigeben")
                        Button("Auf Lampe speichern") { lamp.save() }.buttonStyle(.borderedProminent).keyboardShortcut("s").disabled(!lamp.canSave)
                    }.padding(14)
                }
            }
        }
    }
}
