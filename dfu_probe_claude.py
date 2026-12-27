#claude
"""
DFU-Diagnose fuers Firefly: findet heraus, als WAS der Bootloader auftaucht.

Ablauf:
  1. Baseline-Scan (vorher) -> merkt sich alle sichtbaren Geraete.
  2. Verbindet sich mit dem Firefly und sendet den Buttonless-Trigger (0x01).
  3. Scan danach -> zeigt, welches Geraet NEU auftaucht (= der Bootloader)
     bzw. ob das Firefly verschwindet/wiederkommt, inkl. Name + Service-UUIDs.

So sehen wir, wonach der Flasher nach dem Reboot suchen muss.

Nutzung (eigenes Terminal, Bluetooth-Freigabe noetig):
    python3 dfu_probe_claude.py --address GERAETE-ID
"""

import argparse
import asyncio
from bleak import BleakClient, BleakScanner

DFU_CONTROL = "00001531-1212-efde-1523-785feabcd123"
OP_START_DFU = 0x01


async def snapshot(seconds: float):
    found = {}

    def cb(d, adv):
        found[d.address] = (
            d.name or adv.local_name or "(kein Name)",
            adv.rssi,
            tuple(adv.service_uuids or ()),
        )

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    await asyncio.sleep(seconds)
    await scanner.stop()
    return found


async def main(address: str):
    print("1) Baseline-Scan (6s) ...")
    before = await snapshot(6.0)
    print(f"   {len(before)} Geraete sichtbar.")

    print("2) Verbinde + sende Buttonless-Trigger (0x01) ...")
    try:
        async with BleakClient(address, timeout=25.0) as client:
            try:
                await client.start_notify(DFU_CONTROL, lambda *_: None)
            except Exception as e:
                print(f"   (notify-Hinweis: {e})")
            try:
                await client.write_gatt_char(DFU_CONTROL, bytes([OP_START_DFU]), response=True)
                print("   Trigger gesendet.")
            except Exception as e:
                print(f"   (Trigger-Hinweis, evtl. Reboot/Disconnect: {e})")
            await asyncio.sleep(1.5)
    except Exception as e:
        print(f"   (Verbindung endete: {e})  -- oft normal bei Reboot")

    print("3) Scan danach (bis zu 25s, zeige Veraenderungen) ...")
    seen_new = set()
    for i in range(5):
        after = await snapshot(5.0)
        # Neue Adressen
        for addr, (name, rssi, uuids) in after.items():
            if addr not in before and addr not in seen_new:
                seen_new.add(addr)
                print(f"\n   >>> NEU: {name}   {addr}   RSSI {rssi}")
                for u in uuids:
                    print(f"         service: {u}")
        # Ziel noch/wieder da?
        tgt = after.get(address)
        if tgt:
            print(f"   [t+{(i+1)*5}s] Ziel noch sichtbar: {tgt[0]} (RSSI {tgt[2] if False else tgt[1]})")
        else:
            print(f"   [t+{(i+1)*5}s] Ziel {address[:8]}... NICHT sichtbar")

    print("\nFertig. Schick mir die 'NEU:'-Zeilen (Name + Service-UUIDs) -")
    print("damit passe ich die Bootloader-Suche im Flasher an.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="DFU-Bootloader-Diagnose")
    p.add_argument("--address", required=True, help="macOS-UUID des Firefly")
    args = p.parse_args()
    asyncio.run(main(args.address))
