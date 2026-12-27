#claude
"""
Extrahiert aus der Stock-Firmware die an GPIO/PWM geschriebenen Pin-Masken,
um die Zahl der LED-Pins einzugrenzen.

Leichte lineare Konstanten-Verfolgung ueber den disassemblierten Code:
- merkt sich Immediate-Werte in Registern (movs/mov.w/movw/movt/lsl/orr/ldr-literal)
- bei str rY,[rX(+off)] mit bekanntem GPIO/PWM-Register -> protokolliert den Wert

Nutzung:
    python3 fw_led_pins_claude.py fw_analysis_claude/Chip_nRF52810_application.bin
"""

import struct
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_REG, ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC

APP_BASE = 0x1C000
REGS = {
    0x50000504: "GPIO.OUT", 0x50000508: "GPIO.OUTSET", 0x5000050C: "GPIO.OUTCLR",
    0x50000514: "GPIO.DIR", 0x50000518: "GPIO.DIRSET", 0x5000051C: "GPIO.DIRCLR",
    0x4001C560: "PWM.PSEL.OUT0", 0x4001C564: "PWM.PSEL.OUT1",
    0x4001C568: "PWM.PSEL.OUT2", 0x4001C56C: "PWM.PSEL.OUT3",
}


def bits(mask):
    return [i for i in range(32) if mask & (1 << i)]


def main(path):
    data = open(path, "rb").read()
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True

    writes = []          # (regname, value)
    off = 0
    while off < len(data) - 1:
        progressed = False
        reg = {}         # Registerzustand (bei jedem Resync zuruecksetzen)
        for insn in md.disasm(data[off:], APP_BASE + off):
            progressed = True
            m, ops = insn.mnemonic, insn.operands
            try:
                if m in ("movs", "mov", "mov.w") and len(ops) == 2 \
                        and ops[0].type == ARM_OP_REG and ops[1].type == ARM_OP_IMM:
                    reg[ops[0].reg] = ops[1].imm & 0xFFFFFFFF
                elif m == "movw" and ops[1].type == ARM_OP_IMM:
                    reg[ops[0].reg] = ops[1].imm & 0xFFFF
                elif m == "movt" and ops[1].type == ARM_OP_IMM:
                    reg[ops[0].reg] = (reg.get(ops[0].reg, 0) & 0xFFFF) | ((ops[1].imm & 0xFFFF) << 16)
                elif m in ("lsl", "lsls") and len(ops) == 3 \
                        and ops[1].type == ARM_OP_REG and ops[2].type == ARM_OP_IMM:
                    if ops[1].reg in reg:
                        reg[ops[0].reg] = (reg[ops[1].reg] << ops[2].imm) & 0xFFFFFFFF
                elif m in ("orr", "orrs") and ops[-1].type == ARM_OP_IMM \
                        and ops[0].type == ARM_OP_REG:
                    base = reg.get(ops[0].reg, 0) if len(ops) == 2 else reg.get(ops[1].reg, 0)
                    reg[ops[0].reg] = (base | ops[-1].imm) & 0xFFFFFFFF
                elif m == "ldr" and ops[1].type == ARM_OP_MEM and ops[1].mem.base == ARM_REG_PC:
                    lit = ((insn.address + 4) & ~3) + ops[1].mem.disp
                    o = lit - APP_BASE
                    if 0 <= o <= len(data) - 4:
                        reg[ops[0].reg] = struct.unpack_from("<I", data, o)[0]
                elif m in ("str", "str.w") and ops[0].type == ARM_OP_REG \
                        and ops[1].type == ARM_OP_MEM:
                    baser = ops[1].mem.base
                    if baser in reg:
                        tgt = (reg[baser] + ops[1].mem.disp) & 0xFFFFFFFF
                        if tgt in REGS and ops[0].reg in reg:
                            writes.append((REGS[tgt], reg[ops[0].reg]))
                off = insn.address - APP_BASE + insn.size
            except Exception:
                off = insn.address - APP_BASE + insn.size
        if not progressed:
            off += 2

    print(f"Image: {path}\n")
    print("== Geschriebene Werte an GPIO/PWM-Register ==")
    seen = set()
    dir_pins, out_pins, pwm_pins = set(), set(), set()
    for name, val in writes:
        key = (name, val)
        if key in seen:
            continue
        seen.add(key)
        if name.startswith("PWM.PSEL"):
            pin = val & 0x1F
            conn = (val & 0x80000000) == 0
            print(f"  {name:14} = 0x{val:08X}  -> Pin P0.{pin}{'' if conn else ' (disconnected)'}")
            if conn:
                pwm_pins.add(pin)
        else:
            print(f"  {name:14} = 0x{val:08X}  -> Pins {['P0.%d'%b for b in bits(val)]}")
            if "DIR" in name:
                dir_pins |= set(bits(val))
            if "OUT" in name:
                out_pins |= set(bits(val))

    allp = dir_pins | out_pins | pwm_pins
    print("\n== Zusammenfassung LED-/Output-Pin-Kandidaten ==")
    print(f"  via DIRSET/DIR : {sorted('P0.%d'%p for p in dir_pins)}")
    print(f"  via OUT*       : {sorted('P0.%d'%p for p in out_pins)}")
    print(f"  via PWM        : {sorted('P0.%d'%p for p in pwm_pins)}")
    print(f"  GESAMT distinct: {len(allp)} Pins -> {sorted('P0.%d'%p for p in allp)}")
    print("\nHinweis: Heuristik (lineare Analyse). Die exakte Zahl + Farbe bestaetigt der GPIO-Scan.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "fw_analysis_claude/Chip_nRF52810_application.bin")
