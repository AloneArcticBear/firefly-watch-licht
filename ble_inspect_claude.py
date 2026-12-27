#claude
"""
BLE-GATT-Inspektor (Lumos FireFly Projekt).

Verbindet sich mit EINEM BLE-Geraet (per macOS-UUID oder Namen) und listet
alle Services + Characteristics auf. Liest zusaetzlich die ueblichen Info-
Werte (Herstellername, Modell, Firmware, Akkustand) aus, soweit lesbar.
Damit bestaetigt man, ob es das Lumos Firefly ist, und findet die
Characteristic, ueber die man es spaeter steuert.

Nutzung:
    # per UUID (aus ble_scan_claude.py):
    python3 ble_inspect_claude.py GERAETE-ID

    # oder per Name:
    python3 ble_inspect_claude.py --name FFPVT

Nur mit DEINEN eigenen Geraeten verwenden.
Beim ersten Start fragt macOS nach der Bluetooth-Berechtigung.
"""

import argparse
import asyncio
from bleak import BleakClient, BleakScanner

# Gaengige Characteristics, deren Wert als Text/Zahl interessant ist
KNOWN = {
    "00002a00-0000-1000-8000-00805f9b34fb": ("Device Name", "utf8"),
    "00002a24-0000-1000-8000-00805f9b34fb": ("Model Number", "utf8"),
    "00002a25-0000-1000-8000-00805f9b34fb": ("Serial Number", "utf8"),
    "00002a26-0000-1000-8000-00805f9b34fb": ("Firmware Rev", "utf8"),
    "00002a27-0000-1000-8000-00805f9b34fb": ("Hardware Rev", "utf8"),
    "00002a28-0000-1000-8000-00805f9b34fb": ("Software Rev", "utf8"),
    "00002a29-0000-1000-8000-00805f9b34fb": ("Manufacturer", "utf8"),
    "00002a19-0000-1000-8000-00805f9b34fb": ("Battery Level", "u8"),
}


def decode(uuid: str, raw: bytes) -> str:
    kind = KNOWN.get(uuid.lower(), (None, None))[1]
    if kind == "utf8":
        try:
            return raw.decode("utf-8", "replace").strip("\x00")
        except Exception:
            return raw.hex()
    if kind == "u8" and raw:
        return f"{raw[0]} %"
    return raw.hex()


async def resolve_address(target: str, by_name: bool) -> str | None:
    if not by_name:
        return target
    print(f"Suche Geraet mit Namen '{target}' ...")
    dev = await BleakScanner.find_device_by_filter(
        lambda d, adv: target.lower() in ((d.name or adv.local_name or "").lower()),
        timeout=15.0,
    )
    if dev is None:
        print("Nicht gefunden.")
        return None
    print(f"Gefunden: {dev.name}  ->  {dev.address}")
    return dev.address


async def inspect(target: str, by_name: bool):
    address = await resolve_address(target, by_name)
    if not address:
        return

    print(f"\nVerbinde mit {address} ...")
    async with BleakClient(address, timeout=20.0) as client:
        print("Verbunden. GATT-Tabelle:\n")
        for service in client.services:
            print(f"SERVICE {service.uuid}  ({service.description})")
            for ch in service.characteristics:
                props = ",".join(ch.properties)
                label = KNOWN.get(ch.uuid.lower(), (ch.description, None))[0]
                line = f"  CHAR {ch.uuid}  [{props}]  {label}"
                print(line)
                if "read" in ch.properties:
                    try:
                        val = await client.read_gatt_char(ch.uuid)
                        print(f"       = {decode(ch.uuid, val)}")
                    except Exception as e:
                        print(f"       (read fehlgeschlagen: {e})")
                for d in ch.descriptors:
                    print(f"       descriptor {d.uuid}")
        print("\nFertig. Schreibbare Characteristics ([write]/[write-without-response])")
        print("sind die Kandidaten fuer die Steuerung.")


def main():
    p = argparse.ArgumentParser(description="BLE-GATT-Inspektor")
    p.add_argument("target", nargs="?", help="macOS-UUID des Geraets")
    p.add_argument("--name", help="stattdessen per (Teil-)Name suchen")
    args = p.parse_args()
    if args.name:
        asyncio.run(inspect(args.name, by_name=True))
    elif args.target:
        asyncio.run(inspect(args.target, by_name=False))
    else:
        p.error("UUID als Argument oder --name angeben")


if __name__ == "__main__":
    main()
