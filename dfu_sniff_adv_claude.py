#claude
"""
Advertisement-Dump: identifiziert den Firefly-Bootloader eindeutig.

Triggert den Reboot und protokolliert danach ~20s JEDES Advertisement von
Nahgeraeten mit Hersteller-ID + Bytes + Service-UUIDs. Apple-Geraete (0x004C)
werden markiert, damit der nRF-Bootloader (andere/keine Hersteller-ID, evtl.
0x0101 Lumos) klar heraussticht.

Nutzung:
    python3 dfu_sniff_adv_claude.py --address GERAETE-ID
    python3 dfu_sniff_adv_claude.py --address <app> --no-trigger --seconds 25
"""

import argparse
import asyncio
import time
from bleak import BleakClient, BleakScanner

DFU_CONTROL = "00001531-1212-efde-1523-785feabcd123"
DFU_SERVICE = "00001530-1212-efde-1523-785feabcd123"
OP_START_DFU = 0x01


async def trigger(address, t0):
    print(f"[+{time.monotonic()-t0:4.1f}s] Trigger an App {address[:8]}... (0x01)")
    try:
        c = BleakClient(address, timeout=15.0)
        await c.connect()
        try:
            await c.start_notify(DFU_CONTROL, lambda *_: None)
            await c.write_gatt_char(DFU_CONTROL, bytes([OP_START_DFU]), response=True)
            print("           Trigger gesendet.")
        finally:
            await c.disconnect()
    except Exception as e:
        print(f"           Trigger endete ({e!r}) - oft normal (Reboot).")


def mfg_str(mfg):
    if not mfg:
        return "-"
    parts = []
    for cid, data in mfg.items():
        parts.append(f"0x{cid:04x}:{data.hex()[:20]}")
    return " ".join(parts)


async def main(address, do_trigger, seconds):
    t0 = time.monotonic()
    if do_trigger:
        await trigger(address, t0)

    print(f"\nBeobachte {seconds:.0f}s. Interessant = NICHT-Apple oder 0x0101 oder DFU-Service:\n")
    rows = {}

    def cb(d, adv):
        rssi = adv.rssi if adv.rssi is not None else -999
        if rssi <= -80:
            return
        mfg = adv.manufacturer_data or {}
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        is_apple = 0x004C in mfg
        is_lumos = 0x0101 in mfg
        has_dfu = DFU_SERVICE in uuids
        interesting = (not is_apple) or is_lumos or has_dfu
        key = d.address
        prev = rows.get(key)
        if prev is None or rssi > prev[1]:
            rows[key] = (d.name or adv.local_name or "", rssi, mfg_str(mfg), uuids,
                         is_apple, is_lumos, has_dfu, interesting,
                         round(time.monotonic() - t0, 1))

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    await asyncio.sleep(seconds)
    await scanner.stop()

    # Ausgabe: Interessante zuerst, nach RSSI
    items = sorted(rows.items(), key=lambda kv: (kv[1][7], kv[1][1]), reverse=True)
    print(f"{'ADRESSE':12} {'RSSI':>5} {'t':>5}  {'NAME':14} HERSTELLER / SERVICES")
    print("-" * 92)
    for addr, (nm, rssi, mfg, uuids, is_apple, is_lumos, has_dfu, inter, t) in items:
        flag = "<<<" if (inter and rssi > -75) else ""
        tags = []
        if is_apple: tags.append("APPLE")
        if is_lumos: tags.append("LUMOS-0x0101")
        if has_dfu: tags.append("DFU-SERVICE")
        line = f"{addr[:12]} {rssi:>5} {t:>5}  {(nm or '-')[:14]:14} {mfg}"
        if uuids:
            line += "  svc:" + ",".join(u[:8] for u in uuids)
        if tags:
            line += "  [" + "/".join(tags) + "]"
        print(line + ("  " + flag if flag else ""))

    print("\nDie mit <<< markierten (nah + nicht-Apple) sind die Bootloader-Kandidaten.")
    print("Schick mir diese Zeilen - dann sperren wir den Flasher genau auf diese Signatur.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Adv-Dump zur Bootloader-Identifikation")
    p.add_argument("--address", required=True, help="macOS-UUID der App (fuer Trigger)")
    p.add_argument("--no-trigger", action="store_true", help="keinen Reboot ausloesen")
    p.add_argument("--seconds", type=float, default=20.0, help="Beobachtungsdauer")
    args = p.parse_args()
    asyncio.run(main(args.address, not args.no_trigger, args.seconds))
