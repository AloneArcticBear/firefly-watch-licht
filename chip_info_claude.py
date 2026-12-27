#claude
"""
System-Info fuers Firefly: liest ueber BLE alles aus, was das Geraet preisgibt,
und fasst zusammen, was auf dem Chip liegt (soweit ohne Kabel/SWD ermittelbar).

Nutzung:
    python3 chip_info_claude.py --name FF
    python3 chip_info_claude.py --address GERAETE-ID

Hinweis: Ueber BLE sind nur die vom Geraet exportierten Werte lesbar
(Device Information, Battery, DFU-Version). SoftDevice-Version, Bootloader-
Version, FICR (Chip-ID/Groessen) und UICR brauchen SWD-Debug (Kabel).
"""

import argparse
import asyncio
from bleak import BleakClient, BleakScanner

# Standard-GATT-Characteristics (Device Information / Battery) + DFU-Version
READ_CHARS = {
    "00002a29-0000-1000-8000-00805f9b34fb": ("Manufacturer", "utf8"),
    "00002a24-0000-1000-8000-00805f9b34fb": ("Model Number", "utf8"),
    "00002a25-0000-1000-8000-00805f9b34fb": ("Serial Number", "utf8"),
    "00002a26-0000-1000-8000-00805f9b34fb": ("Firmware Rev", "utf8"),
    "00002a27-0000-1000-8000-00805f9b34fb": ("Hardware Rev", "utf8"),
    "00002a28-0000-1000-8000-00805f9b34fb": ("Software Rev", "utf8"),
    "00002a23-0000-1000-8000-00805f9b34fb": ("System ID", "hex"),
    "00002a19-0000-1000-8000-00805f9b34fb": ("Battery Level", "u8pct"),
    "00001534-1212-efde-1523-785feabcd123": ("DFU Version", "hex"),
}

NUS = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
DFU = "00001530-1212-efde-1523-785feabcd123"


def decode(kind, raw):
    if kind == "utf8":
        return raw.decode("utf-8", "replace").strip("\x00")
    if kind == "u8pct" and raw:
        return f"{raw[0]} %"
    return raw.hex()


async def resolve(name, address):
    if address:
        return address
    print(f"Suche '{name}' ...")
    d = await BleakScanner.find_device_by_filter(
        lambda dev, adv: name.lower() in ((dev.name or adv.local_name or "").lower()),
        timeout=15.0)
    if not d:
        raise SystemExit("Nicht gefunden.")
    print(f"Gefunden: {d.name} -> {d.address}")
    return d.address


async def main(name, address):
    addr = await resolve(name, address)
    print(f"Verbinde mit {addr} ...\n")
    async with BleakClient(addr, timeout=25.0) as c:
        svc = {s.uuid.lower() for s in c.services}
        chs = {ch.uuid.lower() for s in c.services for ch in s.characteristics}

        print("=== VOM GERAET GELESEN (BLE) ===")
        for uuid, (label, kind) in READ_CHARS.items():
            if uuid in chs:
                try:
                    val = await c.read_gatt_char(uuid)
                    print(f"  {label:14}: {decode(kind, val)}")
                except Exception as e:
                    print(f"  {label:14}: (nicht lesbar: {e})")

        print("\n=== GATT-SERVICES ===")
        names = {
            NUS: "Nordic UART (Steuerung)",
            "0000180f-0000-1000-8000-00805f9b34fb": "Battery",
            "0000180a-0000-1000-8000-00805f9b34fb": "Device Information",
            DFU: "Legacy DFU (Firmware-Update)",
        }
        for s in c.services:
            tag = names.get(s.uuid.lower(), "")
            print(f"  {s.uuid}  {tag}")

        has_nus = NUS in svc
        has_dfu = DFU in svc
        mode = "APP (normal)" if has_nus else ("BOOTLOADER" if has_dfu else "?")

        print("\n=== ABGELEITETE CHIP-FAKTEN (bekannt/aus Analyse) ===")
        print("  SoC            : Nordic nRF52810 (ARM Cortex-M4 @64 MHz, kein FPU)")
        print("  Flash / RAM    : 192 KB / 24 KB")
        print("  Flash-Layout   : [ SoftDevice | APPLICATION @0x1C000 | Bootloader ]")
        print("  SoftDevice     : vermutlich S132 v2.x (aus App-Base 0x1C000 abgeleitet, nicht ausgelesen)")
        print("  Bootloader     : Nordic Legacy DFU (dfu_version 0.5, UNSIGNIERT)")
        print(f"  Aktueller Modus: {mode}")

        print("\n=== NUR MIT SWD-KABEL auslesbar (nicht ueber BLE) ===")
        print("  - exakte SoftDevice-Version/-ID (Info-Struct @0x3000)")
        print("  - Bootloader-Version, UICR (z. B. NFC/RESET-Pin-Config)")
        print("  - FICR: Chip-Variante, genaue Flash/RAM-Groesse, Device-Address")
        print("  - APPROTECT-Status (Readback-Schutz)")
        print("  -> braucht J-Link/CMSIS-DAP am SWD-Header (Geraet oeffnen).")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="BLE-Systeminfo fuers Firefly")
    p.add_argument("--name", default=None)
    p.add_argument("--address", default=None)
    a = p.parse_args()
    if not a.name and not a.address:
        a.name = "FF"
    asyncio.run(main(a.name, a.address))
