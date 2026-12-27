#claude
"""
Nordic *Legacy* DFU Flasher ueber BLE fuer das Lumos Firefly (nRF52810).

Spricht das Legacy-DFU-Protokoll (bootloader SDK 8-11, dfu_version 0.5), wie es
die Firefly-DFU-ZIPs verwenden. Flasht ausschliesslich das APPLICATION-Image
aus einem DFU-ZIP -> der Bootloader bleibt unangetastet (recovery-sicher).

!!! WICHTIG / SICHERHEIT !!!
- Nur mit DEINEM eigenen Geraet verwenden.
- Erster Einsatz = Restore des Original-Images (recovery-sicher testen).
- Faellt es durch, bleibt der Bootloader intakt -> mit nRF Connect for Mobile
  (oder erneutem Lauf) das Original-ZIP zurueckflashen.
- Geraet waehrend des Flashens NICHT bewegen/ausschalten.

Nutzung:
    # 1) ZIP nur pruefen, ohne zu verbinden (immer zuerst!):
    python3 dfu_flash_claude.py firmware_backup_claude/RESTORE_Firefly_V1.2.6.zip --dry-run

    # 2) echt flashen (UUID aus ble_scan_claude.py):
    python3 dfu_flash_claude.py firmware_backup_claude/RESTORE_Firefly_V1.2.6.zip \
        --address GERAETE-ID

    # per Name statt UUID:
    python3 dfu_flash_claude.py <zip> --name FFPVT

Flags:
    --no-buttonless   kein Reset-in-Bootloader senden (wenn schon im Bootloader)
    --prn N           Packet-Receipt-Notification-Intervall (Default 10, 0=aus)
    --chunk N         Bytes pro Paket (Default 20)
"""

import argparse
import asyncio
import json
import struct
import sys
import zipfile

from bleak import BleakClient, BleakScanner

DFU_SERVICE = "00001530-1212-efde-1523-785feabcd123"
DFU_CONTROL = "00001531-1212-efde-1523-785feabcd123"  # write + notify
DFU_PACKET = "00001532-1212-efde-1523-785feabcd123"   # write-without-response
DFU_VERSION = "00001534-1212-efde-1523-785feabcd123"  # read
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"   # nur in der App, nicht im Bootloader

# Control-Point-Opcodes (Legacy DFU)
OP_START_DFU = 0x01
OP_INIT_DFU = 0x02
OP_RECEIVE_FW = 0x03
OP_VALIDATE = 0x04
OP_ACTIVATE_RESET = 0x05
OP_RESET = 0x06
OP_PKT_RCPT_REQ = 0x08
OP_RESPONSE = 0x10
OP_PKT_RCPT_NOTIF = 0x11

IMG_APPLICATION = 0x04
RESP_SUCCESS = 0x01


class DfuError(Exception):
    pass


def load_zip(path: str):
    """Liest bin + dat + manifest aus einem Legacy-DFU-ZIP."""
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        app = manifest["manifest"]["application"]
        bin_data = z.read(app["bin_file"])
        dat_data = z.read(app["dat_file"])
    return bin_data, dat_data, manifest


class LegacyDfu:
    def __init__(self, client: BleakClient, prn: int, chunk: int):
        self.client = client
        self.prn = prn
        self.chunk = chunk
        self._resp = asyncio.Queue()
        self._rcpt = asyncio.Queue()

    def _on_notify(self, _h, data: bytearray):
        if not data:
            return
        if data[0] == OP_RESPONSE:
            self._resp.put_nowait(bytes(data))
        elif data[0] == OP_PKT_RCPT_NOTIF:
            self._rcpt.put_nowait(bytes(data))

    async def start_notify(self):
        await self.client.start_notify(DFU_CONTROL, self._on_notify)

    async def _await_response(self, expect_op: int, timeout: float = 20.0):
        data = await asyncio.wait_for(self._resp.get(), timeout=timeout)
        if len(data) < 3 or data[1] != expect_op:
            raise DfuError(f"Unerwartete Antwort: {data.hex(' ')}")
        if data[2] != RESP_SUCCESS:
            raise DfuError(f"Fehler-Code {data[2]} bei Opcode 0x{expect_op:02x}")
        return data

    async def _cp(self, payload: bytes):
        await self.client.write_gatt_char(DFU_CONTROL, payload, response=True)

    async def _pkt(self, payload: bytes):
        await self.client.write_gatt_char(DFU_PACKET, payload, response=False)

    async def run(self, bin_data: bytes, dat_data: bytes):
        print(f"  Image: {len(bin_data)} Bytes App, {len(dat_data)} Bytes Init-Packet")

        # 1) START_DFU (application)
        print("  -> START_DFU")
        await self._cp(bytes([OP_START_DFU, IMG_APPLICATION]))
        # Groessen: softdevice=0, bootloader=0, application=len
        await self._pkt(struct.pack("<III", 0, 0, len(bin_data)))
        await self._await_response(OP_START_DFU)
        print("     ok (Groesse akzeptiert)")

        # 2) Init-Packet
        print("  -> INIT_DFU (Init-Packet)")
        await self._cp(bytes([OP_INIT_DFU, 0x00]))      # receive init packet
        await self._pkt(dat_data)
        await self._cp(bytes([OP_INIT_DFU, 0x01]))      # init packet complete
        await self._await_response(OP_INIT_DFU)
        print("     ok (Init-Packet akzeptiert)")

        # 3) Packet-Receipt-Notification-Intervall setzen
        if self.prn > 0:
            await self._cp(bytes([OP_PKT_RCPT_REQ]) + struct.pack("<H", self.prn))

        # 4) RECEIVE_FIRMWARE + Daten streamen
        print(f"  -> RECEIVE_FIRMWARE ({self.chunk} B/Paket, PRN={self.prn})")
        await self._cp(bytes([OP_RECEIVE_FW]))
        total = len(bin_data)
        sent = 0
        pkts = 0
        last_pct = -1
        for off in range(0, total, self.chunk):
            await self._pkt(bin_data[off:off + self.chunk])
            sent = min(off + self.chunk, total)
            pkts += 1
            if self.prn > 0 and pkts % self.prn == 0:
                try:
                    await asyncio.wait_for(self._rcpt.get(), timeout=20.0)
                except asyncio.TimeoutError:
                    raise DfuError("Keine Packet-Receipt-Notification -> abgebrochen")
            pct = sent * 100 // total
            if pct != last_pct and pct % 5 == 0:
                print(f"     {pct:3d}%  ({sent}/{total})")
                last_pct = pct
        await self._await_response(OP_RECEIVE_FW, timeout=40.0)
        print("     ok (Firmware empfangen, CRC geprueft)")

        # 5) VALIDATE
        print("  -> VALIDATE")
        await self._cp(bytes([OP_VALIDATE]))
        await self._await_response(OP_VALIDATE)
        print("     ok (validiert)")

        # 6) ACTIVATE + RESET
        print("  -> ACTIVATE_AND_RESET")
        try:
            await self._cp(bytes([OP_ACTIVATE_RESET]))
        except Exception:
            pass  # Geraet rebootet, Disconnect ist normal
        print("     Geraet rebootet mit neuer Firmware.")


async def find_dfu_target(name: str | None, timeout: float = 15.0):
    """Sucht das Geraet, das den DFU-Service bewirbt (z. B. 'DfuTarg')."""
    print(f"  Suche DFU-Ziel (max {timeout:.0f}s) ...")

    def flt(d, adv):
        if name and name.lower() in ((d.name or adv.local_name or "").lower()):
            return True
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        if DFU_SERVICE in uuids:
            return True
        return (d.name or "").lower() == "dfutarg"

    return await BleakScanner.find_device_by_filter(flt, timeout=timeout)


async def connect_retry(addr, tries=3, timeout=20.0):
    """Verbindet mit Retries - nRF-Bootloader lehnt die 1. Verbindung oft ab."""
    last = None
    for i in range(tries):
        c = BleakClient(addr, timeout=timeout)
        try:
            await c.connect()
            return c
        except Exception as e:
            last = e
            try:
                await c.disconnect()
            except Exception:
                pass
            await asyncio.sleep(1.2)
    raise last or RuntimeError("Verbindung fehlgeschlagen")


def classify(client):
    svc = [s.uuid.lower() for s in client.services]
    chs = [ch.uuid.lower() for s in client.services for ch in s.characteristics]
    has_cp = DFU_CONTROL in chs
    has_nus = NUS_SERVICE in svc
    return has_cp, has_nus


async def flash(zip_path, address, name, buttonless, prn, chunk, trigger=True):
    bin_data, dat_data, manifest = load_zip(zip_path)

    target = address
    if target is None and trigger:
        dev = await find_dfu_target(name)
        if not dev:
            raise DfuError("Kein Geraet gefunden (UUID per --address angeben).")
        target = dev.address

    async def do_flash(client):
        dfu = LegacyDfu(client, prn=prn, chunk=chunk)
        await dfu.start_notify()
        await dfu.run(bin_data, dat_data)

    async def send_trigger():
        """Kurz mit der App verbinden und Buttonless-Trigger (0x01) senden."""
        try:
            c = await connect_retry(target, tries=2)
        except Exception as e:
            print(f"  (App fuer Trigger nicht erreichbar: {e!r})")
            return
        try:
            await c.start_notify(DFU_CONTROL, lambda *_: None)
            await c.write_gatt_char(DFU_CONTROL, bytes([OP_START_DFU]), response=True)
            print("  Trigger gesendet (Reboot in Bootloader).")
        except Exception as e:
            print(f"  (Trigger/Reboot: {e!r})")
        finally:
            try:
                await c.disconnect()
            except Exception:
                pass

    # ---- Direkt-Modus (kein Buttonless) ----
    if not buttonless:
        print(f"Verbinde direkt mit {target} ...")
        c = await connect_retry(target)
        try:
            has_cp, has_nus = classify(c)
            print(f"  DFU={has_cp}  NUS={has_nus}")
            if not has_cp:
                raise DfuError("Ziel hat keine DFU-Characteristic.")
            await do_flash(c)
        finally:
            try:
                await c.disconnect()
            except Exception:
                pass
        print("\nFERTIG. Firmware-Version mit ble_inspect_claude.py pruefen.")
        return

    # ---- Buttonless / In-DFU: Bootloader per Scan-Callback SOFORT fangen ----
    # Wichtig fuer macOS: mit dem BLEDevice-Objekt aus dem Scan verbinden
    # (nicht per String-Adresse) und im Callback sofort zuschnappen.
    loop = asyncio.get_event_loop()
    success = False
    state = {"success": False}
    rounds = 3 if trigger else 1

    async def catch_and_flash(deadline):
        tried = set()
        while loop.time() < deadline and not state["success"]:
            hit = asyncio.Event()
            box = {}

            def cb(d, adv):
                if hit.is_set():
                    return
                rssi = adv.rssi if adv.rssi is not None else -999
                nm = d.name or adv.local_name or ""
                mfg = adv.manufacturer_data or {}
                if d.address in tried or d.address == target:
                    return
                # Apple-Continuity-Schwarm (Hersteller 0x004C) rauswerfen
                if 0x004C in mfg and 0x0101 not in mfg:
                    return
                # Bootloader-Verdacht: Lumos-Hersteller 0x0101, oder nah+namenlos, oder 'DfuTarg'
                if (0x0101 in mfg) or (nm == "" and rssi > -75) or "dfu" in nm.lower():
                    box["dev"] = d
                    box["rssi"] = rssi
                    box["mfg"] = list(mfg.keys())
                    hit.set()

            scanner = BleakScanner(detection_callback=cb)
            await scanner.start()
            try:
                await asyncio.wait_for(hit.wait(),
                                       timeout=max(1.0, min(6.0, deadline - loop.time())))
            except asyncio.TimeoutError:
                await scanner.stop()
                continue
            await scanner.stop()

            dev = box["dev"]
            tried.add(dev.address)
            mfg = box.get("mfg", [])
            print(f"  Schnappe {dev.address[:8]}...  RSSI {box['rssi']}  "
                  f"Hersteller={[hex(m) for m in mfg] or '-'}  -> verbinde sofort")
            c = None
            try:
                c = BleakClient(dev, timeout=15.0)
                await c.connect()
                has_cp, has_nus = classify(c)
                tag = "BOOTLOADER" if (has_cp and not has_nus) else ("APP" if has_nus else "?")
                print(f"     DFU={has_cp}  NUS={has_nus}  -> {tag}")
                if has_cp and not has_nus:
                    await do_flash(c)
                    state["success"] = True
            except DfuError:
                raise
            except Exception as e:
                print(f"     (uebersprungen: {e!r})")
            finally:
                if c is not None:
                    try:
                        await c.disconnect()
                    except Exception:
                        pass

    for attempt in range(1, rounds + 1):
        if trigger:
            print(f"--- Runde {attempt}: Trigger senden ---")
            await send_trigger()
        else:
            print("--- Geraet sollte bereits im DFU-Modus sein (blaues Blinken) ---")
        await catch_and_flash(loop.time() + (40.0 if not trigger else 15.0))
        if state["success"]:
            break

    if not state["success"]:
        raise DfuError("Kein DFU-Bootloader gefunden (DFU-Service ohne NUS). "
                       "Mit nRF Connect for Mobile flashen (garantierter Weg).")
    print("\nFERTIG. Firmware-Version mit ble_inspect_claude.py pruefen.")


def do_dry_run(zip_path):
    bin_data, dat_data, manifest = load_zip(zip_path)
    print("=== DRY-RUN (es wird NICHT verbunden/geflasht) ===")
    print(f"ZIP            : {zip_path}")
    print(f"dfu_version    : {manifest['manifest'].get('dfu_version')}")
    app = manifest["manifest"]["application"]
    print(f"bin            : {app['bin_file']}  ({len(bin_data)} Bytes)")
    print(f"dat/init-packet: {app['dat_file']}  ({len(dat_data)} Bytes)")
    print(f"init_packet    : {json.dumps(app['init_packet_data'])}")
    has_bl = any(k in manifest["manifest"] for k in ("bootloader", "softdevice", "softdevice_bootloader"))
    print(f"Enthaelt Bootloader/SoftDevice: {has_bl}  "
          f"({'ACHTUNG' if has_bl else 'nein -> recovery-sicher'})")
    print("Alles ok. Zum echten Flashen --address/--name angeben (ohne --dry-run).")


def main():
    p = argparse.ArgumentParser(description="Legacy-DFU-Flasher (BLE) fuers Firefly")
    p.add_argument("zip", help="DFU-ZIP (z. B. RESTORE_Firefly_V1.2.6.zip)")
    p.add_argument("--address", help="macOS-UUID des Geraets")
    p.add_argument("--name", help="Geraet per (Teil-)Name suchen")
    p.add_argument("--dry-run", action="store_true", help="nur ZIP pruefen")
    p.add_argument("--no-buttonless", action="store_true", help="keinen Bootloader-Reboot senden")
    p.add_argument("--in-dfu", action="store_true",
                   help="Geraet ist schon im DFU-Modus (blaues Blinken): kein Trigger, direkt flashen")
    p.add_argument("--prn", type=int, default=10, help="Packet-Receipt-Intervall (0=aus)")
    p.add_argument("--chunk", type=int, default=20, help="Bytes pro Paket")
    args = p.parse_args()

    if args.dry_run:
        do_dry_run(args.zip)
        return
    if not args.in_dfu and not args.address and not args.name:
        p.error("--address ODER --name angeben (oder --dry-run / --in-dfu)")

    try:
        asyncio.run(flash(args.zip, args.address, args.name,
                          buttonless=(not args.no_buttonless) or args.in_dfu,
                          prn=args.prn, chunk=args.chunk,
                          trigger=not args.in_dfu))
    except DfuError as e:
        print(f"\nDFU-FEHLER: {e}")
        print("Bootloader bleibt intakt. Fallback: nRF Connect for Mobile + Original-ZIP.")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nAbgebrochen. Bootloader bleibt intakt; Original-ZIP erneut flashen.")
        sys.exit(130)


if __name__ == "__main__":
    main()
