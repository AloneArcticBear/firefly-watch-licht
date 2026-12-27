#claude
"""
Statische GPIO/PWM-Analyse der Firefly-Stock-Firmware (nRF52810).

Sucht im Firmware-Image nach Referenzen auf nRF52-Peripherie-Register
(GPIO, GPIOTE, PWM) und leitet daraus die wahrscheinlich als LED genutzten
Pins ab. Das ist ein Ausgangspunkt - die DEFINITIVE Pin->LED-Zuordnung
liefert spaeter die GPIO-Scan-Firmware (jeden Pin einzeln toggeln).

Nutzung:
    python3 fw_gpio_scan_claude.py fw_analysis_claude/Chip_nRF52810_application.bin
"""

import struct
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

APP_BASE = 0x1C000  # App liegt hinter dem SoftDevice

# nRF52 Peripherie-Register (P0 GPIO, GPIOTE, PWM0)
GPIO_BASE = 0x50000000
REGS = {
    0x50000504: "GPIO.OUT",
    0x50000508: "GPIO.OUTSET",
    0x5000050C: "GPIO.OUTCLR",
    0x50000514: "GPIO.DIR",
    0x50000518: "GPIO.DIRSET",
    0x5000051C: "GPIO.DIRCLR",
    0x40006000: "GPIOTE",
    0x4001C000: "PWM0",
    0x4001C560: "PWM0.PSEL.OUT[0]",
    0x4001C564: "PWM0.PSEL.OUT[1]",
    0x4001C568: "PWM0.PSEL.OUT[2]",
    0x4001C56C: "PWM0.PSEL.OUT[3]",
}
PIN_CNF_LO = 0x50000700
PIN_CNF_HI = 0x50000780  # PIN_CNF[0..31]


def scan_literals(data):
    """Alle 4-Byte-LE-Woerter, die auf GPIO/PWM-Register zeigen."""
    hits_reg = {}
    pins_cnf = set()
    for off in range(0, len(data) - 3):
        val = struct.unpack_from("<I", data, off)[0]
        if val in REGS:
            hits_reg.setdefault(REGS[val], []).append(off)
        elif PIN_CNF_LO <= val < PIN_CNF_HI and (val % 4 == 0):
            pin = (val - PIN_CNF_LO) // 4
            pins_cnf.add(pin)
    return hits_reg, pins_cnf


def find_pin_immediates(data):
    """Disassembliert und sucht PSEL-/Pin-artige Immediates (0..31) nahe
       Zugriffen, plus Bitmasken (1<<pin) in der Naehe von OUTSET/OUTCLR."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = False
    masks = {}
    for ins in md.disasm(data, APP_BASE):
        op = ins.op_str
        # einfache Heuristik: movs rX, #imm  mit imm, das genau ein Bit ist
        if ins.mnemonic in ("movs", "mov", "mov.w") and "#" in op:
            try:
                imm = int(op.split("#")[1].split(",")[0], 0)
            except Exception:
                continue
            if 0 < imm <= 0xFFFFFFFF and (imm & (imm - 1)) == 0:  # Zweierpotenz
                bit = imm.bit_length() - 1
                if 0 <= bit <= 31:
                    masks[bit] = masks.get(bit, 0) + 1
    return masks


def main(path):
    with open(path, "rb") as f:
        data = f.read()
    sp, reset = struct.unpack_from("<II", data, 0)
    print(f"Image: {path}  ({len(data)} Bytes), App-Base 0x{APP_BASE:05X}")
    print(f"Initial SP: 0x{sp:08X}   Reset: 0x{reset & ~1:08X}\n")

    hits_reg, pins_cnf = scan_literals(data)

    print("== Gefundene Peripherie-Register (als Literal im Code) ==")
    if hits_reg:
        for name, offs in sorted(hits_reg.items()):
            print(f"  {name:18} {len(offs)}x")
    else:
        print("  (keine direkten Register-Literale - evtl. via SDK-Basis+Offset)")

    print("\n== Einzeln konfigurierte GPIO-Pins (PIN_CNF-Literale) ==")
    if pins_cnf:
        print("  P0." + ", P0.".join(str(p) for p in sorted(pins_cnf)))
        print(f"  -> {len(pins_cnf)} Pin(s) explizit konfiguriert (LED-Kandidaten)")
    else:
        print("  (keine PIN_CNF-Literale gefunden - Pins evtl. berechnet)")

    print("\n== Haeufige Zweierpotenz-Immediates (moegliche Pin-Bitmasken) ==")
    masks = find_pin_immediates(data)
    top = sorted(masks.items(), key=lambda kv: kv[1], reverse=True)[:12]
    for bit, cnt in top:
        print(f"  Bit {bit:2d} (1<<{bit}, 0x{1<<bit:08X})  {cnt}x")
    print("\nHinweis: Das ist eine Heuristik. Sichere Pin->LED-Zuordnung kommt")
    print("per GPIO-Scan-Firmware (jeden Kandidaten einzeln toggeln + schauen).")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Nutzung: fw_gpio_scan_claude.py <app.bin>")
        sys.exit(1)
    main(sys.argv[1])
