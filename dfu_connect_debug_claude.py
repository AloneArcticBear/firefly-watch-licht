#claude
"""
Connect-Debug fuers Firefly-Bootloader-Problem.

Beantwortet praezise: Woran scheitert die Verbindung zum DFU-Bootloader?
- Triggert den Reboot (0x01 auf die App).
- Faengt im Scan-Callback das erste namenlose Nahgeraet (= Bootloader-Verdacht)
  und misst mit Zeitstempeln, wie lange connect() laeuft und ob/wo es haengt.
- Volles bleak/CoreBluetooth-DEBUG-Logging zeigt die einzelnen Phasen
  (didDiscoverPeripheral / didConnectPeripheral / didDiscoverServices ...).

Nutzung:
    python3 dfu_connect_debug_claude.py --address GERAETE-ID
    python3 dfu_connect_debug_claude.py --address <app> --timeout 40 --no-trigger
"""

import argparse
import asyncio
import logging
import time
from bleak import BleakClient, BleakScanner

DFU_CONTROL = "00001531-1212-efde-1523-785feabcd123"
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
OP_START_DFU = 0x01


def ts(t0):
    return f"[+{time.monotonic() - t0:5.2f}s]"


async def trigger(address, t0):
    print(f"{ts(t0)} Trigger: verbinde mit App {address[:8]}... und sende 0x01")
    try:
        c = BleakClient(address, timeout=15.0)
        await c.connect()
        try:
            await c.start_notify(DFU_CONTROL, lambda *_: None)
            await c.write_gatt_char(DFU_CONTROL, bytes([OP_START_DFU]), response=True)
            print(f"{ts(t0)} Trigger gesendet.")
        finally:
            await c.disconnect()
    except Exception as e:
        print(f"{ts(t0)} Trigger endete ({e!r}) - oft normal (Reboot).")


async def catch_bootloader(t0, timeout):
    print(f"{ts(t0)} Scan nach namenlosem Nahgeraet (<= {timeout:.0f}s) ...")
    hit = asyncio.Event()
    box = {}

    def cb(d, adv):
        if hit.is_set():
            return
        rssi = adv.rssi if adv.rssi is not None else -999
        nm = d.name or adv.local_name or ""
        if nm == "" and rssi > -72:
            box["dev"] = d
            box["rssi"] = rssi
            box["t"] = time.monotonic()
            hit.set()

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    try:
        await asyncio.wait_for(hit.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        print(f"{ts(t0)} Kein namenloses Nahgeraet gesehen.")
        await scanner.stop()
        return None
    await scanner.stop()
    print(f"{ts(t0)} Gesehen: {box['dev'].address[:8]}...  RSSI {box['rssi']}")
    return box["dev"]


async def main(address, do_trigger, timeout):
    # DEBUG-Logging von bleak + CoreBluetooth-Backend
    logging.basicConfig(level=logging.DEBUG,
                        format="%(relativeCreated)6.0fms %(name)s %(levelname)s %(message)s")
    t0 = time.monotonic()

    if do_trigger:
        await trigger(address, t0)

    dev = await catch_bootloader(t0, timeout=12.0)
    if dev is None:
        print(f"{ts(t0)} Nichts zum Verbinden. (Bootloader evtl. schon revertiert.)")
        return

    print(f"\n{ts(t0)} >>> connect() Versuch, timeout={timeout}s ...")
    c = BleakClient(dev, timeout=timeout)
    t_connect = time.monotonic()
    try:
        await c.connect()
        dt = time.monotonic() - t_connect
        print(f"\n{ts(t0)} *** CONNECT OK nach {dt:.2f}s ***")
        svc = [s.uuid.lower() for s in c.services]
        chs = [ch.uuid.lower() for s in c.services for ch in s.characteristics]
        print(f"{ts(t0)} DFU-Control: {DFU_CONTROL in chs}   NUS: {NUS_SERVICE in svc}")
        print(f"{ts(t0)} Services: {len(svc)}")
        for u in svc:
            print(f"           {u}")
        await c.disconnect()
        print(f"{ts(t0)} -> Verbindung ging also DOCH. Dann war's reines Timing.")
    except Exception as e:
        dt = time.monotonic() - t_connect
        print(f"\n{ts(t0)} *** CONNECT FEHLER nach {dt:.2f}s: {e!r} ***")
        print("Deutung:")
        print(" - Fehler ~ timeout-Wert  -> Link-Connect haengt (Geraet weg / "
              "nicht connectable / Fenster zu).")
        print(" - Fehler deutlich frueher -> Device aktiv abgelehnt / verschwunden.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Connect-Debug fuer DFU-Bootloader")
    p.add_argument("--address", required=True, help="macOS-UUID der App (fuer Trigger)")
    p.add_argument("--no-trigger", action="store_true", help="keinen Reboot ausloesen")
    p.add_argument("--timeout", type=float, default=40.0, help="connect-Timeout in s")
    args = p.parse_args()
    asyncio.run(main(args.address, not args.no_trigger, args.timeout))
