#claude
"""
BLE-Scanner fuer macOS (Lumos FireFly Projekt).

Findet Bluetooth-Low-Energy-Geraete in Reichweite -- auch solche, die NICHT
mit dem Mac gekoppelt sind (z. B. Lumos Firefly, Smart-Lampen, Fitness-Tracker,
Beacons). Das ist der Unterschied zu `blueutil --inquiry`, das nur klassisches
Bluetooth (BR/EDR) sieht.

Nutzung:
    python3 ble_scan_claude.py                # 10 s scannen, Tabelle ausgeben
    python3 ble_scan_claude.py --seconds 20   # laenger scannen
    python3 ble_scan_claude.py --name firefly # nur Geraete, deren Name "firefly" enthaelt
    python3 ble_scan_claude.py --services     # zusaetzlich beworbene Service-UUIDs zeigen

Beim ersten Start fragt macOS nach der Bluetooth-Berechtigung fuer das Terminal.
"""

import argparse
import asyncio
from bleak import BleakScanner


async def scan(seconds: float, name_filter: str | None, show_services: bool):
    seen = {}

    def callback(device, adv):
        seen[device.address] = (device, adv)

    scanner = BleakScanner(detection_callback=callback)
    print(f"Scanne {seconds:.0f} s nach BLE-Geraeten ... (Strg+C zum Abbrechen)\n")
    await scanner.start()
    try:
        await asyncio.sleep(seconds)
    finally:
        await scanner.stop()

    rows = []
    for address, (device, adv) in seen.items():
        name = device.name or adv.local_name or "(kein Name)"
        if name_filter and name_filter.lower() not in name.lower():
            continue
        rssi = adv.rssi if adv.rssi is not None else 0
        rows.append((rssi, name, address, adv))

    # Staerkstes Signal (naechstes Geraet) zuerst
    rows.sort(key=lambda r: r[0], reverse=True)

    if not rows:
        print("Keine passenden BLE-Geraete gefunden.")
        return

    print(f"{'RSSI':>5}  {'NAME':<28}  {'ADRESSE (macOS-UUID)'}")
    print("-" * 70)
    for rssi, name, address, adv in rows:
        print(f"{rssi:>5}  {name[:28]:<28}  {address}")
        if show_services and adv.service_uuids:
            for uuid in adv.service_uuids:
                print(f"        service: {uuid}")
        if show_services and adv.manufacturer_data:
            for cid, data in adv.manufacturer_data.items():
                print(f"        manufacturer 0x{cid:04x}: {data.hex()}")

    print(f"\n{len(rows)} Geraet(e). Niedrigere (negativere) RSSI = weiter weg.")
    print("Hinweis: macOS zeigt statt der MAC-Adresse eine geraetespezifische UUID.")


def main():
    p = argparse.ArgumentParser(description="BLE-Scanner fuer macOS")
    p.add_argument("--seconds", type=float, default=10.0, help="Scan-Dauer in Sekunden")
    p.add_argument("--name", default=None, help="nur Geraete, deren Name diesen Text enthaelt")
    p.add_argument("--services", action="store_true", help="Service-UUIDs & Hersteller-Daten zeigen")
    args = p.parse_args()
    asyncio.run(scan(args.seconds, args.name, args.services))


if __name__ == "__main__":
    main()
