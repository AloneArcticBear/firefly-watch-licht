//#claude  Echte Bluetooth-Verbindung. Sucht nur nach einer Lampe im Einstell-Modus.
import CoreBluetooth

final class BLELink: NSObject, Link, CBCentralManagerDelegate, CBPeripheralDelegate {
    static func id(_ n: Int) -> CBUUID { CBUUID(string: String(format: "854F%04X-0084-467D-8F10-CCD6211ED290", n)) }
    private let lamp: Lamp
    private var cm: CBCentralManager!, dev: CBPeripheral?, ch: [Int: CBCharacteristic] = [:]

    init(_ l: Lamp) { lamp = l; super.init(); cm = CBCentralManager(delegate: self, queue: .main) }
    func write(_ d: [UInt8]) { if let c = ch[2] { dev?.writeValue(Data(d), for: c, type: .withResponse) } }
    func read(_ n: Int) { if let c = ch[n] { dev?.readValue(for: c) } }

    private func scan() {
        dev = nil; ch = [:]
        guard cm.state == .poweredOn else { return }
        lamp.phase = .searching
        // ohne Filter: bei Licht nennt die Lampe im Funk keinen Dienst, an dem macOS sie erkennen koennte
        cm.scanForPeripherals(withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: true])
    }
    /// Akku-Signal: FF FF "FFLY" Prozent, dann Bit 0 = laedt, Bit 1 = Licht an (Firmware 11 bis 14 senden immer 1)
    static func charge(_ d: Data?) -> Heard? {
        guard let b = d.map({ [UInt8]($0) }), b.count == 8, Array(b[0..<6]) == [0xFF, 0xFF] + Array("FFLY".utf8), (1...3).contains(b[7]), b[6] <= 100 else { return nil }
        return Heard(percent: Int(b[6]), charging: b[7] & 1 != 0)
    }
    private func retry(_ p: CBPeripheral) { cm.cancelPeripheralConnection(p) }

    func centralManagerDidUpdateState(_ c: CBCentralManager) {
        switch c.state {
        case .poweredOn: scan()
        case .poweredOff: lamp.lost(); lamp.phase = .problem(tr("Bluetooth ist aus. Bitte oben in der Menüleiste einschalten."))
        case .unauthorized: lamp.phase = .problem(tr("Die App darf kein Bluetooth benutzen. Erlaube es unter Systemeinstellungen → Datenschutz & Sicherheit → Bluetooth."))
        case .unsupported: lamp.phase = .problem(tr("Dieser Mac hat kein passendes Bluetooth."))
        default: break
        }
    }
    func centralManager(_ c: CBCentralManager, didDiscover p: CBPeripheral, advertisementData: [String: Any], rssi: NSNumber) {
        if let h = BLELink.charge(advertisementData[CBAdvertisementDataManufacturerDataKey] as? Data) { lamp.hear(h); return }
        let ids = advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] ?? []
        guard dev == nil, ids.contains(BLELink.id(1)) else { return }      // andere Geraete mit Akkudienst nie verbinden
        dev = p; p.delegate = self
        c.stopScan(); lamp.phase = .connecting; c.connect(p)
        DispatchQueue.main.asyncAfter(deadline: .now() + 12) { [weak self] in
            guard let self, self.dev === p, self.lamp.phase == .connecting else { return }
            self.retry(p); self.scan()
        }
    }
    func centralManager(_ c: CBCentralManager, didConnect p: CBPeripheral) { p.discoverServices([BLELink.id(1)]) }
    func centralManager(_ c: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) { if p === dev { scan() } }
    func centralManager(_ c: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) { if p === dev { lamp.lost(); scan() } }

    func peripheral(_ p: CBPeripheral, didDiscoverServices error: Error?) {
        guard let s = p.services?.first(where: { $0.uuid == BLELink.id(1) }) else { retry(p); return }
        p.discoverCharacteristics((2...5).map(BLELink.id), for: s)
    }
    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
        for n in 2...5 { ch[n] = s.characteristics?.first { $0.uuid == BLELink.id(n) } }
        guard ch.count == 4, let st = ch[3] else { retry(p); return }
        p.setNotifyValue(true, for: st)
    }
    func peripheral(_ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?) {
        if error == nil, c.isNotifying { lamp.connected() } else { retry(p) }
    }
    func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) { lamp.written(ok: error == nil) }
    func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
        guard error == nil, let v = c.value, let n = (3...5).first(where: { BLELink.id($0) == c.uuid }) else { return }
        lamp.got(n, [UInt8](v))
    }
}
