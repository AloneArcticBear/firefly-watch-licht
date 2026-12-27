#claude
"""
Baut aus einer rohen nRF52810-App (.bin) ein Legacy-DFU-ZIP, das der
Firefly-Bootloader akzeptiert (unsigniert, dfu_version 0.5).

Erzeugt das 14-Byte-Init-Packet (.dat) mit Nordic-CRC16 und Wildcards -
exakt im Format des Originals. Danach mit nRF Connect flashbar.

Nutzung:
    # eigenes Image verpacken:
    python3 make_dfu_claude.py build meine_app.bin -o meine_firmware.zip

    # Selbsttest: baut das .dat fuer die Original-.bin und vergleicht es
    # byte-genau mit dem Original-.dat (beweist die Korrektheit):
    python3 make_dfu_claude.py verify \
        fw_analysis_claude/Chip_nRF52810_application.bin \
        fw_analysis_claude/Chip_nRF52810_application.dat
"""

import json
import struct
import sys
import zipfile


def nordic_crc16(p: bytes) -> int:
    """CRC-16/CCITT wie Nordic crc16_compute (Legacy-DFU)."""
    crc = 0xFFFF
    for b in p:
        crc = ((crc >> 8) | (crc << 8)) & 0xFFFF
        crc ^= b
        crc ^= (crc & 0xFF) >> 4
        crc ^= (crc << 12) & 0xFFFF
        crc ^= ((crc & 0xFF) << 5) & 0xFFFF
    return crc & 0xFFFF


def make_init_packet(bin_data: bytes) -> bytes:
    """14-Byte Legacy-Init-Packet: alles Wildcard + CRC16 des Images."""
    crc = nordic_crc16(bin_data)
    return struct.pack(
        "<HHIHHH",
        0xFFFF,        # device_type   (Wildcard)
        0xFFFF,        # device_rev    (Wildcard)
        0xFFFFFFFF,    # app_version   (Wildcard)
        0x0001,        # softdevice_count = 1
        0xFFFE,        # softdevice[0] = "any"
        crc,           # firmware_crc16
    )


def make_manifest(crc: int) -> dict:
    return {
        "manifest": {
            "application": {
                "bin_file": "Chip_nRF52810_application.bin",
                "dat_file": "Chip_nRF52810_application.dat",
                "init_packet_data": {
                    "application_version": 4294967295,
                    "device_revision": 65535,
                    "device_type": 65535,
                    "firmware_crc16": crc,
                    "softdevice_req": [65534],
                },
            },
            "dfu_version": 0.5,
        }
    }


def build(bin_path: str, out_zip: str):
    with open(bin_path, "rb") as f:
        bin_data = f.read()
    crc = nordic_crc16(bin_data)
    dat = make_init_packet(bin_data)
    manifest = make_manifest(crc)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Chip_nRF52810_application.bin", bin_data)
        z.writestr("Chip_nRF52810_application.dat", dat)
        z.writestr("manifest.json", json.dumps(manifest, indent=4))
    print(f"OK: {out_zip}")
    print(f"  App    : {len(bin_data)} Bytes")
    print(f"  CRC16  : 0x{crc:04X}")
    print(f"  dat    : {dat.hex()}")
    print("  -> mit nRF Connect for Mobile flashen (DFU -> Distribution packet ZIP).")


def verify(bin_path: str, dat_path: str):
    with open(bin_path, "rb") as f:
        bin_data = f.read()
    with open(dat_path, "rb") as f:
        orig_dat = f.read()
    gen = make_init_packet(bin_data)
    print(f"Original .dat : {orig_dat.hex()}")
    print(f"Generiert .dat: {gen.hex()}")
    if gen == orig_dat:
        print("== IDENTISCH -> Packer ist korrekt, erzeugt gueltige DFU-Pakete. ==")
    else:
        print("!! Unterschied -> Format/CRC pruefen.")
        sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == "build":
        bin_path = sys.argv[2]
        out = "firmware.zip"
        if "-o" in sys.argv:
            out = sys.argv[sys.argv.index("-o") + 1]
        build(bin_path, out)
    elif cmd == "verify":
        verify(sys.argv[2], sys.argv[3])
    else:
        print(f"Unbekannt: {cmd}")
        print(__doc__)


if __name__ == "__main__":
    main()
