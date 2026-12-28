//#claude  Echte Bluetooth-Verbindung. Sucht nur nach Lampen im Einstell-Modus, verbunden ist immer hoechstens eine.
import CoreBluetooth

final class BLELink: NSObject, Link, CBCentralManagerDelegate, CBPeripheralDelegate {
    static func id(_ n: Int) -> CBUUID { CBUUID(string: String(format: "854F%04X-0084-467D-8F10-CCD6211ED290", n)) }
    private let lamp: Lamp
    private var cm: CBCentralManager!, dev: CBPeripheral?, ch: [Int: CBCharacteristic] = [:]
    private var near: [String: CBPeripheral] = [:], names: [String: String] = [:]       // im Einstell-Modus gehoert
    private var timer: Timer?, since = Date(), attempt = 0

    init(_ l: Lamp) {
        lamp = l; super.init(); start()
        let t = Timer(timeInterval: 0.5, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common); timer = t
    }
    private func start() { since = Date(); cm = CBCentralManager(delegate: self, queue: .main) }
    func write(_ d: [UInt8]) { if let c = ch[2] { dev?.writeValue(Data(d), for: c, type: .withResponse) } }
    func read(_ n: Int) { if let c = ch[n] { dev?.readValue(for: c) } }

    static func state(_ s: CBManagerState) -> BluetoothState {
        switch s { case .poweredOn: return .on; case .poweredOff: return .off; case .unauthorized: return .unauthorized; case .unsupported: return .unsupported; default: return .unclear }
    }
    static func access(_ a: CBManagerAuthorization) -> BluetoothAccess { a == .notDetermined ? .notAsked : a == .allowedAlways ? .allowed : .denied }
    private func tick() {
        guard cm.state != .poweredOn else { lamp.tick(); return }
        let a = BLELink.access(CBManager.authorization), waited = Date().timeIntervalSince(since)
        if cm.state == .unauthorized && a == .allowed && waited >= 3 { start(); return }          // inzwischen erlaubt: noch einmal anfangen
        show(a, waited)
    }
    private func show(_ a: BluetoothAccess, _ waited: Double) { if let p = Lamp.help(BLELink.state(cm.state), a, waited: waited), p != lamp.phase { lamp.phase = p } }

    private func scan() {
        dev = nil; ch = [:]; near = [:]; names = [:]
        if lamp.phase == .ready { lamp.lost() }                          // Bluetooth wurde neu gestartet, ohne den Abriss zu melden
        guard cm.state == .poweredOn else { return }
        lamp.beginSearch()
        // ohne Filter: bei Licht nennt die Lampe im Funk keinen Dienst, an dem macOS sie erkennen koennte
        cm.scanForPeripherals(withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: true])
    }
    /// Akku-Signal: FF FF "FFLY" Prozent, dann Bit 0 = laedt, Bit 1 = Licht an (Firmware 11 bis 14 senden immer 1)
    static func charge(_ d: Data?) -> Heard? {
        guard let b = d.map({ [UInt8]($0) }), b.count == 8, Array(b[0..<6]) == [0xFF, 0xFF] + Array("FFLY".utf8), (1...3).contains(b[7]), b[6] <= 100 else { return nil }
        return Heard(percent: Int(b[6]), charging: b[7] & 1 != 0)
    }
    private func retry(_ p: CBPeripheral) { cm.cancelPeripheralConnection(p) }
    func disconnect() { if let p = dev { retry(p) } }
    /// Die App hat sich fuer diese Lampe entschieden
    func connect(_ id: String) {
        guard cm.state == .poweredOn, dev == nil, let p = near[id] else { scan(); return }
        dev = p; p.delegate = self; attempt += 1
        cm.stopScan(); cm.connect(p)
        let n = attempt
        DispatchQueue.main.asyncAfter(deadline: .now() + 12) { [weak self] in
            guard let self, self.attempt == n, self.dev === p, self.lamp.phase == .connecting else { return }
            self.retry(p); self.scan()
        }
    }

    func centralManagerDidUpdateState(_ c: CBCentralManager) {
        guard c === cm else { return }
        since = Date()
        if c.state == .poweredOn { scan(); return }
        if lamp.phase == .ready || lamp.phase == .connecting { lamp.lost() }
        dev = nil; ch = [:]
        show(BLELink.access(CBManager.authorization), 0)
    }
    func centralManager(_ c: CBCentralManager, didDiscover p: CBPeripheral, advertisementData: [String: Any], rssi: NSNumber) {
        let id = p.identifier.uuidString, name = advertisementData[CBAdvertisementDataLocalNameKey] as? String
        if let h = BLELink.charge(advertisementData[CBAdvertisementDataManufacturerDataKey] as? Data) { lamp.hear(h, name: LampName.heard(name, percent: h.percent), from: id); return }
        let ids = advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] ?? []
        guard dev == nil, ids.contains(BLELink.id(1)) else { return }      // andere Geraete mit Akkudienst nie verbinden
        near[id] = p; if let n = name { names[id] = n }
        lamp.found(id, name: name, rssi: rssi.intValue)
    }
    func centralManager(_ c: CBCentralManager, didConnect p: CBPeripheral) { if p === dev { p.discoverServices([BLELink.id(1)]) } else { retry(p) } }
    func centralManager(_ c: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) { if p === dev { scan() } }
    func centralManager(_ c: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) { if p === dev { lamp.lost(); scan() } }

    // Alles von einer Lampe, die nicht (mehr) dran ist, wird verworfen
    func peripheral(_ p: CBPeripheral, didDiscoverServices error: Error?) {
        guard p === dev else { return }
        guard let s = p.services?.first(where: { $0.uuid == BLELink.id(1) }) else { retry(p); return }
        p.discoverCharacteristics((2...5).map(BLELink.id), for: s)
    }
    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
        guard p === dev else { return }
        for n in 2...5 { ch[n] = s.characteristics?.first { $0.uuid == BLELink.id(n) } }
        guard ch.count == 4, let st = ch[3] else { retry(p); return }
        p.setNotifyValue(true, for: st)
    }
    func peripheral(_ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?) {
        guard p === dev else { return }
        if error == nil, c.isNotifying { lamp.connected(p.identifier.uuidString, name: names[p.identifier.uuidString]) } else { retry(p) }
    }
    func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) { if p === dev { lamp.written(ok: error == nil, from: p.identifier.uuidString) } }
    func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
        guard p === dev, error == nil, let v = c.value, let n = (3...5).first(where: { BLELink.id($0) == c.uuid }) else { return }
        lamp.got(n, [UInt8](v), from: p.identifier.uuidString)
    }
}
