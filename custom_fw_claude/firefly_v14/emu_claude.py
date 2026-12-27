#claude
"""Fuehrt firefly_v14.bin Befehl fuer Befehl aus (Cortex-M4-Teilmenge) und spielt SoftDevice,
Hardware, Watchdog und iPhone nach, dazu Mac und Uhr. Jeder unerlaubte Zugriff ist ein Fehler. Flasht nichts.
Aufruf: ../../.venv/bin/python emu_claude.py firefly_v14.elf [Teil]"""
import os, binascii, re, struct, subprocess, sys, zipfile, random
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import *
M = 0xFFFFFFFF
STORE = 788
LIGHTS = 1 << 9 | 1 << 10 | 1 << 8 | 1 << 12 | 1 << 13
ADDR0 = bytes([1, 0x55, 0x66, 0x77, 0x88, 0x99, 0xC1])
BASE, RAM0, RAM1, BOND = 0x1C000, 0x20002080, 0x20005670, 0x27000
BOOT, BOOT_SP, BOOT_PC = 0x3C000, 0x20002C00, 0x3C5B5
L = dict((k, int(v)) for k, v in (z.strip().split("=") for z in open("layout_claude.txt")))
SYM = {p[2]: int(p[0], 16) for p in (z.split() for z in subprocess.check_output(["arm-none-eabi-nm", sys.argv[1]], text=True).splitlines()) if len(p) == 3}
FW = zipfile.ZipFile("firefly_v14_dfu.zip").read("Chip_nRF52810_application.bin")
class Fehler(Exception): pass
def need(c, t):
    if not c: raise Fehler(t)
s32 = lambda x: x - (1 << 32) if x & 0x80000000 else x
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS); md.detail = True
CC = {"eq": lambda c: c.Z, "ne": lambda c: not c.Z, "hs": lambda c: c.C, "cs": lambda c: c.C, "lo": lambda c: not c.C, "cc": lambda c: not c.C,
      "mi": lambda c: c.N, "pl": lambda c: not c.N, "hi": lambda c: c.C and not c.Z, "ls": lambda c: not c.C or c.Z,
      "ge": lambda c: c.N == c.V, "lt": lambda c: c.N != c.V, "gt": lambda c: not c.Z and c.N == c.V, "le": lambda c: c.Z or c.N != c.V}
INV = {"eq": "ne", "ne": "eq", "hs": "lo", "lo": "hs", "cs": "cc", "cc": "cs", "mi": "pl", "pl": "mi", "hi": "ls", "ls": "hi", "ge": "lt", "lt": "ge", "gt": "le", "le": "gt"}
SHIFT = {ARM_SFT_LSL: "lsl", ARM_SFT_LSR: "lsr", ARM_SFT_ASR: "asr", ARM_SFT_ROR: "ror"}
REGS = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
SIZES = {"ldr": (4, 0), "ldrb": (1, 0), "ldrh": (2, 0), "ldrsb": (1, 1), "ldrsh": (2, 1), "str": (4, 0), "strb": (1, 0), "strh": (2, 0)}
class Ins:
    def __init__(s, code, pc):
        i = next(md.disasm(code, pc), None); need(i, f"kein Befehl bei {pc:#x}")
        s.pc, s.nx, s.txt = pc, pc + i.size, f"{i.mnemonic} {i.op_str}"
        m = i.mnemonic.split(".")[0]; s.cond = None; s.S = i.update_flags; s.size = i.size
        if m[0] == "b" and len(m) == 3 and m[1:] in CC: s.cond, m = m[1:], "b"
        if s.S and m.endswith("s") and m not in ("mls",): m = m[:-1]
        s.m, s.o, s.ops = m, [], i.op_str
        for o in i.operands:
            sh = (SHIFT.get(o.shift.type), o.shift.value) if o.shift.type else None
            rn = lambda r: REGS.get(i.reg_name(r), i.reg_name(r)) if r else None
            if o.type == ARM_OP_REG: s.o.append(("r", rn(o.reg), sh))
            elif o.type == ARM_OP_IMM: s.o.append(("i", o.imm & M, sh))
            elif o.type == ARM_OP_MEM: s.o.append(("m", rn(o.mem.base), rn(o.mem.index), o.mem.disp, sh if sh else (("lsl", o.mem.lshift) if o.mem.lshift else None)))
            else: s.o.append(("x", None, None))
        p = re.search(r"\], #(-?(?:0x)?[0-9a-f]+)$", s.ops); s.post = int(p.group(1), 0) if p else None; s.pre = s.ops.rstrip().endswith("]!")
        s.wb = "!" in s.ops
class CPU:
    kein_akku = False
    def __init__(c, uicr=BOOT, vec=(BOOT_SP, BOOT_PC)):
        c.flash = {BOND + k: 0xFF for k in range(4096)}; c.cache = {}; c.rom = bytearray(FW); c.uicr = uicr; c.vec = vec
        c.reason = 0; c.pressed = False; c.charging = False; c.volt = 850; c.n = 0; c.stackmin = RAM1; c.resets = []; c.svcs = set(); c.evq = []; c.socq = []
        c.phone = None; c.enable_err = 0; c.ppi_err = 0; c.rnd = random.Random(1); c.boot()
    # ---- Speicher
    def boot(c):
        c.ram = bytearray(c.rnd.randbytes(RAM1 - RAM0)); c.per = {}; c.out = 0; c.cnf = {}; c.gpregret = 0; c.sd = False; c.address = ADDR0; c.hnd = 14; c.db = {}; c.cccd = {}; c.h = {}; c.ad = c.sr = b'';
        c.wdt = None; c.pwm = 0; c.tmr = False; c.gte = 0; c.ppi = {}; c.ppi_on = 0; c.miss = False; c.cnt = 0; c.duty4 = None; c.irq = 0; c.rtc = False; c.evq.clear(); c.socq.clear(); c.pend = None; c.adv = False; c.vtor = None; c.adc_n = 0
        c.R = {f"r{i}": 0xDEAD0000 + i for i in range(13)}; c.R["sp"], pc = struct.unpack_from("<II", c.rom); c.R["lr"] = M; c.pc = pc & ~1
        c.N = c.Z = c.C = c.V = False; c.it = []; c.state = "run"; c.msp_set = False
    def rd(c, a, n=4):
        if RAM0 <= a and a + n <= RAM1: return int.from_bytes(c.ram[a - RAM0:a - RAM0 + n], "little")
        if BASE <= a and a + n <= BASE + len(c.rom): return int.from_bytes(c.rom[a - BASE:a - BASE + n], "little")
        if BOND <= a and a + n <= BOND + 4096: return sum(c.flash[a + k] << 8 * k for k in range(n))
        need(n == 4 and a % 4 == 0, f"Lesen {n} Byte bei {a:#x}")
        if a == 0x10001014: return c.uicr
        if a in (c.uicr, c.uicr + 4) and c.uicr < 0x80000: return c.vec[(a - c.uicr) // 4]
        if a == 0x50000510: return (0 if c.pressed else 1 << 7) | (0 if c.charging else 1 << 4)
        if a == 0x40000400: return c.reason
        if a == 0x40010400: return int(c.wdt is not None)
        if a in (0x40011100, 0x40007100, 0x40007104, 0x40007114, 0x4001C104, 0x40009548, 0xE000E100, 0xE000E410, 0xE000E414): return c.irq if a == 0xE000E100 else c.per.get(a, 0)
        raise Fehler(f"unerlaubtes Lesen {a:#x}")
    def wr(c, a, v, n=4):
        v &= (1 << 8 * n) - 1
        if RAM0 <= a and a + n <= RAM1: c.ram[a - RAM0:a - RAM0 + n] = v.to_bytes(n, "little"); return
        need(n == 4 and a % 4 == 0, f"Schreiben {n} Byte bei {a:#x}")
        if a == 0x50000508: need(v & ~0xE8000000 == 0, f"OUTSET {v:#x}"); c.out |= v
        elif a == 0x5000050C: need(v & ~(0xE8000000 | LIGHTS) == 0, f"OUTCLR {v:#x}"); c.out &= ~v; need(c.out >> 27 & 1 or (c.out >> 29 == 7 and c.duty is None and not c.adv and not (c.phone and c.phone.conn)), "Versorgung aus, aber nicht in Ruhe")
        elif 0x50000700 <= a < 0x50000780:
            pin = (a - 0x50000700) // 4; need((pin in (8, 9, 10, 12, 13, 27, 29, 30, 31) and v == 3) or (pin in (4, 7) and v == 0xC), f"Pin {pin} = {v}"); c.cnf[pin] = v
        elif a == 0x40000400: c.reason &= ~v
        elif a == 0x4000051C: c.gpregret = v
        elif a == 0x4001050C: need(c.wdt is None and v == 1, "WDT CONFIG")
        elif a == 0x40010504: need(v == 131071, "WDT CRV")
        elif a == 0x40010508: need(v == 1, "WDT RREN")
        elif a == 0x40010000: c.wdt = 0
        elif a == 0x40010600: need(v == 0x6E524635, "WDT RR"); c.wdt = 0
        elif 0x4001C000 <= a < 0x4001D000: c.pwm_wr(a - 0x4001C000, v)
        elif 0x40009000 <= a < 0x4000A000: c.tmr_wr(a - 0x40009000, v)
        elif 0x40006000 <= a < 0x40007000: c.gte_wr(a - 0x40006000, v)
        elif 0x40007000 <= a < 0x40008000: c.adc_wr(a - 0x40007000, v)
        elif a == 0x40011100: c.per[a] = v
        elif a == 0x40011508: need(v == 1023, "RTC PRESCALER")
        elif a == 0x40011304: need(v == 1, "RTC INTEN")
        elif a == 0x40011000: c.rtc = True
        elif a in (0xE000E410, 0xE000E414): need((v >> (8 if a & 4 == 0 else 16)) & 0xFF == 0xC0, "Prio"); c.per[a] = v
        elif a == 0xE000E100: need(v == 1 << 17 | 1 << 22, "ISER"); c.irq |= v
        elif a == 0xE000E180: c.irq &= ~v
        elif a == 0xE000E280: pass
        elif a == 0xE000ED0C: need(v == 0x05FA0004, "AIRCR"); c.state = "SOFTRESET"
        else: raise Fehler(f"unerlaubtes Schreiben {a:#x}={v:#x}")
    def tmr_wr(c, r, v):                          # TIMER1 fuer den gelben Ring
        B = 0x40009000; old = c.per.get(B + 0x540, 0); c.per[B + r] = v
        if r == 0: need([c.per.get(B + x) for x in (0x504, 0x508, 0x510, 0x544, 0x200, 0x00C)] == [0, 0, 4, 1000, 2, 1], "TIMER1-Einstellung"); c.tmr = True
        elif r == 0x10: c.tmr = False; c.miss = False
        elif r == 0x540:
            need(10 <= v <= 990, "TIMER1 CC0"); c.cnt = c.rnd.randrange(1000)
            if c.tmr and v <= c.cnt < old: c.miss = True       # Ausschalt-Zeitpunkt verpasst
        elif r == 0x48: c.per[B + 0x548] = c.cnt
        else: need(r in (0x0C, 0x200, 0x504, 0x508, 0x510, 0x544), f"TIMER1 {r:#x}")
    def gte_wr(c, r, v):
        if r == 0x510: need(v in (0, 3 | 13 << 8), "GPIOTE"); c.gte = v
        elif r == 0x60: need(c.gte, "GPIOTE aus"); c.miss = False
        else: raise Fehler(f"GPIOTE {r:#x}")
    def yellow(c):
        need(not c.miss, "gelber Ring blitzt")
        if not c.gte or not c.tmr or c.ppi_on != 3: return 0
        need(c.ppi == {0: (0x40009140, 0x40006060), 1: (0x40009144, 0x40006030)}, "PPI"); return c.per[0x40009540] / 10
    @property
    def duty(c):
        """Weiss, Rot rechts, Rot links, roter Ring, gelber Ring in Prozent; None = aus"""
        y = c.yellow()
        if c.duty4 is not None: need(c.out >> 27 & 1, "Licht ohne Versorgung")
        if c.duty4 is None: need(not c.gte and not c.tmr and not c.ppi_on, "gelber Ring bleibt an"); return None
        return c.duty4 + (y,)
    def pwm_wr(c, r, v):
        c.per[0x4001C000 + r] = v
        if r == 4: c.per[0x4001C104] = 1; c.duty4 = None
        elif r == 0x500:
            c.pwm = v
            if not v: c.duty4 = None
        elif r == 8:
            g = lambda x: c.per.get(0x4001C000 + x)
            need(c.pwm == 1 and [g(x) for x in (0x560, 0x564, 0x568, 0x504, 0x508, 0x50C, 0x510, 0x514, 0x524, 0x528, 0x52C)] == [9, 10, 8, 0, 1000, 4, 2, 0, 4, 0, 0] and g(0x56C) == 12, "PWM-Einstellung")
            w = [c.rd(g(0x520) + 2 * k, 2) for k in range(4)]; need(all(x <= 1000 for x in w), "PWM-Wert"); c.duty4 = tuple((1000 - x) / 10 for x in w)
        else: need(r in (0x104, 0x504, 0x508, 0x50C, 0x510, 0x514, 0x520, 0x524, 0x528, 0x52C, 0x560, 0x564, 0x568, 0x56C), f"PWM {r:#x}")
    def adc_wr(c, r, v):
        B = 0x40007000; c.per[B + r] = v; g = lambda x: c.per.get(B + x)
        if r == 0: need(g(0x500) == 1, "ADC aus"); c.per[B + 0x100] = 1
        elif r == 4:
            need([g(x) for x in (0x5F0, 0x5F4, 0x550, 0x554, 0x558, 0x630)] == [1, 0, 5, 0, 0x20400, 1], "ADC-Einstellung"); c.wr(g(0x62C), c.volt, 2); c.per[B + 0x104] = 1; c.adc_n += 1
        elif r == 8: c.per[B + 0x114] = 1
        else: need(r in (0x100, 0x104, 0x114, 0x500, 0x550, 0x554, 0x558, 0x5F0, 0x5F4, 0x62C, 0x630), f"ADC {r:#x}")
    # ---- Rechenwerk
    def g(c, r): return (c.cur.pc + 4) & M if r == "pc" else c.R[r]
    def shf(c, v, sh):
        if not sh or sh[0] is None: return v, c.C
        k, n = sh
        if n == 0: return v, c.C
        if k == "lsl": return (v << n) & M, bool(v >> (32 - n) & 1) if n <= 32 else False
        if k == "lsr": return v >> n, bool(v >> (n - 1) & 1)
        if k == "asr": return (s32(v) >> n) & M, bool(s32(v) >> (n - 1) & 1)
        return ((v >> n) | (v << (32 - n))) & M, bool(v >> (n - 1) & 1)
    def val(c, o): return c.shf(c.g(o[1]), o[2]) if o[0] == "r" else (o[1], c.C)
    def addr(c, o):
        b = c.g(o[1])
        if o[1] == "pc": b &= ~3
        return (b + o[3] + (c.shf(c.R[o[2]], o[4])[0] if o[2] else 0)) & M
    def nz(c, v): c.N, c.Z = bool(v >> 31), v == 0
    def addc(c, x, y, ci, S):
        t = x + y + ci; r = t & M
        if S: c.nz(r); c.C = t > M; c.V = bool(~(x ^ y) & (x ^ r) >> 0 & 0x80000000)
        return r
    def go(c, v):
        if v == 0xFFFFFFF9: c.state = "iret"; return c.pc
        need(v & 1, f"Sprung ohne Thumb-Bit {v:#x}"); return v & ~1
    def step(c):
        pc = c.pc; i = c.cache.get(pc)
        if i is None: need(BASE + 0x100 <= pc < BASE + len(c.rom), f"PC {pc:#x}"); i = c.cache[pc] = Ins(bytes(c.rom[pc - BASE:pc - BASE + 4]), pc)
        c.cur = i; c.n += 1; m, o, nx, S, R = i.m, i.o, i.nx, i.S, c.R; cond = i.cond
        if c.it:
            cond = c.it.pop(0)
            if i.size == 2: S = False
        if cond and not CC[cond](c): c.pc = nx; return
        if m in SIZES:
            n, sg = SIZES[m]; a = c.addr(o[1]) if i.post is None else c.g(o[1][1])
            if m[0] == "l":
                v = c.rd(a, n)
                if sg and v >> (8 * n - 1): v = (v - (1 << 8 * n)) & M
            else: c.wr(a, R[o[0][1]], n)
            if i.post is not None: R[o[1][1]] = (a + i.post) & M
            elif i.pre: R[o[1][1]] = a
            if m[0] == "l":
                if o[0][1] == "pc": nx = c.go(v)
                else: R[o[0][1]] = v
        elif m in ("ldrd", "strd"):
            a = c.addr(o[2]) if i.post is None else c.g(o[2][1]); need(a % 4 == 0, f"{i.txt}: {a:#x} schief")
            if m == "ldrd": x, y = c.rd(a), c.rd(a + 4); R[o[0][1]], R[o[1][1]] = x, y
            else: c.wr(a, R[o[0][1]]); c.wr(a + 4, R[o[1][1]])
            if i.post is not None: R[o[2][1]] = (a + i.post) & M
            elif i.pre: R[o[2][1]] = a
        elif m in ("push", "pop", "ldm", "stm", "ldmia", "stmia", "stmdb"):
            st = m in ("push", "pop"); b = "sp" if st else o[0][1]; rl = [x[1] for x in (o if st else o[1:])]; a = R[b]; need(a % 4 == 0, f"{i.txt} schief")
            if m in ("push", "stmdb"): a -= 4 * len(rl); lo = a; end = a
            else: lo = a; end = a + 4 * len(rl)
            if m in ("push", "stm", "stmia", "stmdb"):
                for k, r in enumerate(rl): c.wr(lo + 4 * k, R[r])
                if st or i.wb: R[b] = end
            else:
                vs = [c.rd(lo + 4 * k) for k in range(len(rl))]
                if st or (i.wb and b not in rl): R[b] = end
                for r, v in zip(rl, vs):
                    if r == "pc": nx = c.go(v)
                    else: R[r] = v
        elif m in ("add", "addw", "sub", "subw", "rsb", "adc", "sbc", "neg", "cmp", "cmn"):
            if m == "neg": x, y = c.val(o[1])[0], 0; m = "rsb"
            elif len(o) == 3: x, y = c.val(o[1])[0], c.val(o[2])[0]
            else: x, y = c.val(o[0])[0], c.val(o[1])[0]
            if o[-1][0] == "i" and len(o) == 3 and o[1][1] == "pc": x &= ~3
            if m in ("add", "addw", "cmn"): r = c.addc(x, y, 0, S or m == "cmn")
            elif m == "adc": r = c.addc(x, y, int(c.C), S)
            elif m == "sbc": r = c.addc(x, ~y & M, int(c.C), S)
            elif m == "rsb": r = c.addc(~x & M, y, 1, S)
            else: r = c.addc(x, ~y & M, 1, S or m == "cmp")
            if m not in ("cmp", "cmn"): R[o[0][1]] = r
        elif m in ("mov", "movw", "mvn", "and", "orr", "eor", "bic", "orn", "tst", "teq"):
            y, cy = c.val(o[-1])
            if m in ("mov", "movw"): r = y
            elif m == "mvn": r = ~y & M
            else:
                x = c.g(o[1][1]) if len(o) == 3 else c.g(o[0][1])
                r = {"and": x & y, "tst": x & y, "orr": x | y, "eor": x ^ y, "teq": x ^ y, "bic": x & ~y, "orn": (x | ~y) & M}[m]
            if S or m in ("tst", "teq"): c.nz(r); c.C = cy
            if m not in ("tst", "teq"):
                if o[0][1] == "pc": nx = c.go(r)
                else: R[o[0][1]] = r
        elif m in ("lsl", "lsr", "asr", "ror"):
            x = c.g(o[1][1]) if len(o) == 3 else (c.g(o[0][1]) if o[1][2] is None else c.g(o[1][1])); q = o[-1]
            k = q[1] if q[0] == "i" else (q[2][1] if q[2] else R[q[1]] & 0xFF); r, cy = c.shf(x, (m, k)) if k < 32 else (0, False)
            if S: c.nz(r); c.C = cy
            R[o[0][1]] = r
        elif m in ("ubfx", "sbfx"):
            r = R[o[1][1]] >> o[2][1] & (1 << o[3][1]) - 1
            if m == "sbfx" and r >> o[3][1] - 1: r = (r - (1 << o[3][1])) & M
            R[o[0][1]] = r
        elif m in ("uxtb", "uxth", "sxtb", "sxth"):
            n = 8 if m[-1] == "b" else 16; r = c.val(o[1])[0] & (1 << n) - 1; R[o[0][1]] = (r - (1 << n)) & M if m[0] == "s" and r >> n - 1 else r
        elif m == "mul":
            r = c.g(o[-2][1]) * c.g(o[-1][1]) & M; R[o[0][1]] = r
            if S: c.nz(r)
        elif m in ("mla", "mls"): p = R[o[1][1]] * R[o[2][1]]; R[o[0][1]] = (R[o[3][1]] + (p if m == "mla" else -p)) & M
        elif m == "sdiv": sx_ = lambda v: v - (1 << 32) if v >> 31 else v; x_, d = sx_(R[o[1][1]]), sx_(R[o[2][1]]); q_ = abs(x_) // abs(d) if d else 0; R[o[0][1]] = (-q_ if (x_ < 0) != (d < 0) else q_) & M
        elif m == "udiv": d = R[o[2][1]]; R[o[0][1]] = R[o[1][1]] // d if d else 0
        elif m == "clz": R[o[0][1]] = 32 - R[o[1][1]].bit_length()
        elif m == "b":
            nx = o[0][1]
            if nx == pc: c.state = "HANG"
        elif m == "bl": R["lr"] = nx | 1; nx = o[0][1]
        elif m == "blx": t = R[o[0][1]]; R["lr"] = nx | 1; nx = c.go(t)
        elif m == "bx":
            t = R[o[0][1]]
            if t == c.vec[1]: c.state = "BOOTLOADER"; c.pc = t; return
            nx = c.go(t)
        elif m in ("cbz", "cbnz"): nx = o[1][1] if (R[o[0][1]] == 0) == (m == "cbz") else nx
        elif m in ("tbb", "tbh"): idx = R[o[0][2]]; nx = pc + 4 + 2 * (c.rd(pc + 4 + idx, 1) if m == "tbb" else c.rd(pc + 4 + 2 * idx, 2))
        elif m.startswith("it"): k = i.ops.strip(); c.it = [k] + [k if ch == "t" else INV[k] for ch in m[2:]]
        elif m == "svc": c.pc = nx; c.svc(o[0][1]); return
        elif m == "msr": need("msp" in i.ops, i.txt); R["sp"] = R[o[-1][1]]; c.msp_set = True; c.pc = nx; return
        elif m in ("bfi", "bfc"):
            q = o[-2][1]; k = ((1 << o[-1][1]) - 1) << q; R[o[0][1]] = R[o[0][1]] & ~k | (R[o[1][1]] << q & k if m == "bfi" else 0)
        elif m == "adr": R[o[0][1]] = (((pc + 4) & ~3) + o[1][1]) & M
        elif m in ("dsb", "isb", "nop"): pass
        else: raise Fehler(f"Befehl fehlt im Simulator: {i.txt} @ {pc:#x}")
        if c.msp_set: pass
        elif RAM0 <= R["sp"] <= RAM1: c.stackmin = min(c.stackmin, R["sp"])
        else: raise Fehler("Stack ausserhalb")
        c.pc = nx
    def intr(c, vec):
        """Unterbrechung wie auf dem Chip: r0-r3, r12, lr, pc, Flags werden gesichert."""
        save = (dict(c.R), c.pc, c.N, c.Z, c.C, c.V, c.it); c.R["sp"] = (c.R["sp"] - 32) & ~7; c.R["lr"] = 0xFFFFFFF9
        for r in ("r0", "r1", "r2", "r3", "r12"): c.R[r] = c.rnd.getrandbits(32)
        c.it = []; c.pc = c.rd(BASE + 4 * vec) & ~1; c.state = "run"
        for _ in range(500):
            c.step()
            if c.state != "run": break
        need(c.state == "iret", "Unterbrechung kehrt nicht zurueck"); now = c.R
        c.R, c.pc, c.N, c.Z, c.C, c.V, c.it = save; need(all(now[f"r{k}"] == c.R[f"r{k}"] for k in range(4, 12)), "Register zerstoert"); c.state = "run"
    # ---- SoftDevice
    def buf(c, a, n, ram=False): need((RAM0 <= a and a + n <= RAM1) or (not ram and BASE <= a and a + n <= BASE + len(c.rom)), f"Zeiger {a:#x}"); return bytes(c.rd(a + k, 1) for k in range(n))
    def put(c, a, d): c.buf(a, len(d), True); [c.wr(a + k, b, 1) for k, b in enumerate(d)]
    def svc(c, n):
        r = [c.R[f"r{k}"] for k in range(4)]; c.svcs.add(n); ret = 0; P = c.phone
        if n >= 0x60 or n in (0x21, 0x22, 0x23, 0x28, 0x29, 0x48, 0x52): need(c.sd, f"SVC {n:#x} ohne SoftDevice")
        if n == 0x11: c.sd = False
        elif n == 0x21: need(r[0] == 3 and set(c.ppi) == {0, 1}, "PPI an"); ret = c.ppi_err; c.ppi_on |= 0 if ret else 3
        elif n == 0x22: need(r[0] == 3, "PPI aus"); c.ppi_on &= ~3
        elif n == 0x23: need(r[0] <= 1, "PPI-Kanal"); c.ppi[r[0]] = (r[1], r[2])
        elif n == 0x13: c.vtor = r[0]; need(r[0] in (BASE, c.uicr) and not c.sd, "Vektortabelle")
        elif n == 0x10: need(c.buf(r[0], 4) == bytes([0, 16, 2, 0]) and c.vtor == BASE and r[1] & 1, "sd_enable"); c.sd = True
        elif n == 0x60:
            e = c.buf(r[0], L["en_sz"]); need(e[L["en_vs"]] == 5 and e[L["en_per"]] == 1 and e[L["en_cen"]] == 0 and struct.unpack_from("<I", e, L["en_tab"])[0] == 0 and c.rd(r[1]) == RAM0, "ble_enable"); ret = c.enable_err
        elif n == 0x7C: need(c.buf(r[1], r[2]) == b"Firefly", "Name")
        elif n == 0x63: u = c.buf(r[0], 16); c.uuids = getattr(c, "uuids", {}); c.uuids[u] = 2 + len(c.uuids) if u not in c.uuids else c.uuids[u]; c.put(r[1], bytes([c.uuids[u]]))
        elif n == 0x72: need(r[1] <= 31 and r[3] <= 31, "Werbedaten"); c.ad, c.sr = c.buf(r[0], r[1]), c.buf(r[2], r[3])
        elif n == 0x73: e = c.buf(r[0], L["adv_ch"] + 1); c.adv_int, x0 = struct.unpack_from("<HH", e, L["adv_int"]); need(c.adv_int in (338, 874) and x0 == 0 and c.out >> 27 & 1, "Intervall"); need(not c.adv and not (P and P.conn), "adv doppelt"); c.adv = True; t_ = c.buf(r[0], 1)[0]; need(t_ == 0, f"Art der Werbung {t_}")
        elif n == L["S_STOP"]: need(c.adv, "adv_stop"); c.adv = False
        elif n == L["S_AGET"]: c.put(r[0], c.address)
        elif n == L["S_ASET"]: need(r[0] == 0 and not c.adv, "Adresse"); c.address = c.buf(r[1], 7); need(c.address[0] == 1 and c.address[2:] == ADDR0[2:], "Adresse")
        elif n == L["S_SVC"]: c.buf(r[1], 4); need(r[0] == 1, "Dienst"); ret = 4 if c.kein_akku and c.buf(r[1], 2) in (b"\x0f\x18", b"\x0a\x18") else 0; c.hnd += not ret; c.wr(r[2], c.hnd, 2)
        elif n == L["S_CHR"]:
            md, at = c.buf(r[1], L["md_cccd"] + 4), c.buf(r[2], L["at_val"] + 4); g4 = lambda b, o: struct.unpack_from("<I", b, o)[0]; g2 = lambda b, o: struct.unpack_from("<H", b, o)[0]
            pr = md[L["md_props"]]; uu = struct.unpack("<HB", c.buf(g4(at, L["at_uuid"]), 3)); perm = c.buf(g4(at, L["at_md"]), 3); il, ml = g2(at, L["at_il"]), g2(at, L["at_ml"]); need(il <= ml, "Laenge")
            need(bool(perm[0] == 0x11) == bool(pr & 2) and bool(perm[1] == 0x11) == bool(pr & 8) and perm[2] == 1 | 1 << 1, f"Rechte {perm.hex()} {pr:#x}"); cc = g4(md, L["md_cccd"]); need(bool(cc) == bool(pr & 16), "CCCD")
            if cc: need(c.buf(cc, 3) == bytes([0x11, 0x11, 2]), "CCCD-Rechte")
            c.hnd += 2; v = c.hnd; c.db[v] = [uu[0], bytearray(c.buf(g4(at, L["at_val"]), il)), ml, pr]; k = 0
            if cc: c.hnd += 1; k = c.hnd
            c.put(r[3], struct.pack("<4H", v, 0, k, 0)); c.cccd[uu[0]] = k; c.h[uu[0]] = v
        elif n == L["S_VSET"]: b = c.buf(r[2], 8); ln = struct.unpack_from("<H", b, L["v_len"])[0]; need(r[0] == 0xFFFF and r[1] in c.db and ln <= c.db[r[1]][2], "value_set"); c.db[r[1]][1] = bytearray(c.buf(struct.unpack_from("<I", b, L["v_p"])[0], ln))
        elif n == L["S_HVX"]:
            b = c.buf(r[1], 16); h = struct.unpack_from("<H", b, L["hx_h"])[0]; need(P and P.conn and r[0] == 0 and b[L["hx_t"]] == 1 and h in c.db, "hvx"); ln = c.rd(struct.unpack_from("<I", b, L["hx_n"])[0], 2); need(ln <= 20, "hvx-Laenge"); d = c.buf(struct.unpack_from("<I", b, L["hx_d"])[0], ln)
            if c.db[h][0] in P.gsub: c.db[h][1] = bytearray(d); P.got_note(c.db[h][0], d)
            else: ret = 8
        elif n == 0x48: c.state = "sleep"
        elif n == 0x52:
            if c.socq: c.wr(r[0], c.socq.pop(0))
            else: ret = 5
        elif n == 0x61:
            if not c.evq: ret = 5
            else:
                e = c.evq.pop(0); need(c.rd(r[1], 2) >= len(e) and r[0] % 4 == 0, "Ereignispuffer"); c.put(r[0], e); c.wr(r[1], len(e), 2)
        elif n == 0x28: need(r[0] == 0x27, "falsche Flash-Seite!"); c.pend = ("e",)
        elif n == 0x29: need(r[0] == BOND and r[2] * 4 == STORE and r[1] % 4 == 0, "falsches Flash-Ziel!"); c.buf(r[1], STORE, True); c.pend = ("w", r[1])
        else: need(P is not None, f"SVC {n:#x}"); ret = P.svc(n, r)
        c.R["r0"] = ret
        for k in ("r1", "r2", "r3", "r12"): c.R[k] = c.rnd.getrandbits(32)
    # ---- Zeit
    def tick(c, n=1):
        for _ in range(n):
            k = 0
            while c.state == "run":
                c.step(); k += 1; need(k < 400000, "Endlosschleife")
                if c.rtc and c.rnd.random() < .002 and c.state == "run" and not c.it: c.intr(38)      # Funk-Interrupt mitten im Code
            if c.state in ("BOOTLOADER", "SOFTRESET"): return c.state
            if c.wdt is not None:
                c.wdt += 1
                if c.wdt > 128: c.resets.append("WDT"); c.boot(); c.reason = 2; c.phone and c.phone.lost(); continue
            else: need(c.state != "HANG", "HAENGT ohne Watchdog")
            if c.state == "HANG": continue
            if c.pend:
                if c.pend[0] == "e": c.flash = {a: 0xFF for a in c.flash}
                else:
                    for q in range(STORE): b = c.rd(c.pend[1] + q, 1); need(c.flash[BOND + q] == 0xFF, "nicht geloescht"); c.flash[BOND + q] = b
                c.pend = None; c.socq.append(2)
            if c.rtc and c.irq >> 17 & 1: c.per[0x40011100] = 1; c.state = "run"; c.intr(33); need(c.per[0x40011100] == 0, "RTC-Ereignis")
            c.state = "run"
        return "ok"
    def var(c, n): return s32(c.rd(SYM[n]))
    def led(c): return "".join(x for x, p in (("B", 29), ("G", 30), ("R", 31)) if not c.out >> p & 1)
    def flashes(c, n=256):
        s = "";
        for _ in range(n):
            c.tick(); s += c.led() or "."
        return s
    def btn(c, n=5): c.pressed = True; c.tick(n); c.pressed = False; return c.tick(3)
def rcrc(d):
    x = 0xFFFF
    for b in d:
        x ^= b << 8
        for _ in range(8): x = (x << 1 ^ 0x1021) & 0xFFFF if x & 0x8000 else x << 1
    return x
class Guest:
    """Mac oder Uhr: nutzt die Dienste der Lampe"""
    def __init__(p, c, kind): p.c = c; p.kind = kind; p.conn = False; p.gsub = set(); p.notes = []
    def lost(p): p.conn = False; p.gsub = set()
    ev = lambda p, *a, **k: Phone.ev(p, *a, **k)
    def sees(p): return p.c.adv and (p.c.ad[4:5] == b"\x07" and p.c.ad[5:].hex() == "90d21e21d6cc108f7d4684000100" "4f85" and p.c.address[1] == 0x75 if p.kind == "mac" else p.c.ad == bytes.fromhex("020106" "03031618" "03198304") and p.c.address[1] == 0x45)
    def connect(p): need(p.sees(), p.kind + " sieht die Lampe nicht"); p.c.phone = p; p.c.adv = False; p.conn = True; p.ev("CONNECTED"); p.c.tick(2)
    def drop(p): p.lost(); p.ev("DISCONNECTED", conn=b"\0\0"); p.c.tick(2)
    def write(p, h, d): p.ev("WRITE", L["wr_d"] + len(d), conn=b"\0\0", wr_h=struct.pack("<H", h), wr_op=b"\1", wr_len=struct.pack("<H", len(d)), wr_d=bytes(d)); p.c.tick(2)
    def sub(p, u, on=1):
        (p.gsub.add if on else p.gsub.discard)(u); p.write(p.c.cccd[u], bytes([on, 0]))
    def cmd(p, *d): p.write(p.c.h[2], bytes(d)); p.c.tick(2); s = p.status(); need(s[12] == d[0], "Antwort fehlt"); return bool(s[13])
    def got_note(p, u, d): p.notes.append((u, d))
    def status(p): return [d for u, d in p.notes if u == 3][-1]
    def read(p, u): need(p.c.db[p.c.h[u]][3] & 2, "nicht lesbar"); return bytes(p.c.db[p.c.h[u]][1])
    def save(p, cfg):
        for k in range(0, len(cfg), 18): need(p.cmd(0x10, k, *cfg[k:k + 18]), "Stueck")
        x = rcrc(cfg); return p.cmd(0x11, x & 255, x >> 8)
    def svc(p, n, r):
        c = p.c; need(r[0] == 0 and p.conn, f"SVC {n:#x}: keine Verbindung")
        if n == 0xA9: need(r[1:] == [0, 0, 0], "sys_attr")
        elif n == 0x76: p.lost(); p.ev("DISCONNECTED", conn=b"\0\0")
        elif n == 0x7F: need(r[1] == 0x85 if p.kind == "mac" else r[1] in (0, 0x85), "Kopplung"); p.pairing = r[1]
        else: raise Fehler(f"SVC {n:#x} bei {p.kind}")
        return 0
class Phone:
    """iPhone: Dienst 40..52, NS 42/43, CP 46, DS 49/50"""
    zahl = 0
    def abo(p): p.gsub.add(0x2A19); p.ev("WRITE", L["wr_d"] + 2, conn=b"\0\0", wr_h=struct.pack("<H", p.c.cccd[0x2A19]), wr_op=b"\1", wr_len=b"\2\0", wr_d=b"\1\0"); p.c.tick(4)
    def __init__(p, c): Phone.zahl += 1; p.nr = Phone.zahl; p.c = c; c.phone = p; p.conn = False; p.ltk = None; p.sub = set(); p.req = None; p.cp = 0; p.refused = 0; p.kicks = 0; p.keys = None; p.notes = {}; p.silent = 0; p.nreq = 0; p.gsub = set()
    def lost(p): p.conn = False; p.sub = set(); p.gsub = set()
    def ev(p, name, size=48, **f):
        e = bytearray(max(size, 48)); struct.pack_into("<HH", e, 0, L[name], len(e) - 4)
        for k, v in f.items(): e[L[k]:L[k] + len(v)] = v
        p.c.evq.append(bytes(e))
    def sees(p): return p.c.adv and p.c.address == ADDR0 and p.c.ad.hex() in ("020106" "1115" "d0002d121e4b0fa4994eceb531f40579", "020106" "03030f18" "1115" "d0002d121e4b0fa4994eceb531f40579")
    def connect(p): need(p.sees(), "iPhone sieht die Lampe nicht"); p.c.phone = p; p.c.adv = False; p.conn = True; p.sub = set(); p.ev("CONNECTED"); p.c.tick()
    def drop(p): p.lost(); p.ev("DISCONNECTED", conn=b"\0\0"); p.c.tick(2)
    def got_note(p, u, d): need(u == 0x2A19 and len(d) == 1, "Mitteilung"); p.akku = getattr(p, "akku", []) + [d[0]]
    def level(p): c = p.c; h = c.h[0x2A19]; need(p.conn and c.db[h][3] == 18, "Akku lesbar"); return c.db[h][1][0]
    def pair(p): p.keys = None; p.ev("SEC_PARAMS"); p.c.tick(); return p.keys
    def finish(p):
        c = p.c; own, _ = p.keys; p.ltk = (bytes(range(1, 17)), 0x1234 + p.nr, b"ZUFALL!!")
        k = bytearray(L["ek_sz"]); k[0:16] = p.ltk[0]; k[16] = 0x40; struct.pack_into("<H", k, L["ek_ediv"], p.ltk[1]); k[L["ek_rand"]:L["ek_rand"] + 8] = p.ltk[2]; c.put(own, bytes(k))
        p.secure(); p.ev("AUTH", auth_status=bytes([0, 4, 2, 0, 1, 2])); c.tick(6)
    def secure(p): p.ev("CONN_SEC", lvbyte=b"\x21\x10"); p.c.tick()
    def resume(p, ediv=None):
        p.connect(); p.got = None; p.ev("SEC_INFO", ediv=struct.pack("<H", ediv or p.ltk[1]), rand=p.ltk[2]); p.c.tick()
        if p.got == p.ltk[0]: p.secure(); p.c.tick(8); return True
        return False
    def note(p, uid, title, text="", date="20261227T150000", flags=0, eid=0):
        p.notes[uid] = (title.encode(), text.encode(), date.encode()); p.hvx(42, struct.pack("<BBBBI", eid, flags, 0, 1, uid)); p.c.tick(4)
    def hvx(p, h, d): need(h in p.sub, "nicht abonniert"); p.ev("HVX", 18 + len(d), hvx_h=struct.pack("<H", h), hvx_t=b"\1", hvx_l=struct.pack("<H", len(d)), hvx_d=d)
    def answer(p, q):
        t = p.notes[struct.unpack_from("<I", q, 1)[0]]; r = q[:5] + b"\1" + struct.pack("<H", len(t[0][:32])) + t[0][:32] + b"\3" + struct.pack("<H", len(t[1][:32])) + t[1][:32] + b"\5" + struct.pack("<H", len(t[2])) + t[2]
        for k in range(0, len(r), 20): p.hvx(49, r[k:k + 20])
    def svc(p, n, r):
        c = p.c
        if n != 0x67: need(r[0] == 0 and p.conn, f"SVC {n:#x}: Verbindung {r[0]:#x}")
        if n == 0xA9:
            if r[1]: need(c.buf(r[1], r[2]) == b"ABO" + bytes(p.nr for _ in range(17)) and r[3] == 0, "Abo"); p.gsub.add(0x2A19)
            else: need(r[1:] == [0, 0, 0], "sys_attr"); p.gsub = set()
        elif n == 0xAA: need(c.rd(r[2], 2) >= 20 and r[3] == 0, "Abo-Platz"); c.put(r[1], b"ABO" + bytes(p.nr for _ in range(17))); c.wr(r[2], 20, 2)
        elif n == 0x7E: s = c.buf(r[1], L["sp_sz"]); need(s == bytes([s[0], 7, 16, 1, 2]) and s[0] & 1, "sec_params"); p.asked = True
        elif n == 0x7F:
            if r[1]: need(r[1] == 0x85 and r[2] == r[3] == 0, "Ablehnung"); p.refused += 1
            else: s = c.buf(r[2], L["sp_sz"]); need(s[1:] == bytes([7, 16, 1, 2]), "sec_params"); p.keys = (c.rd(r[3] + L["k_own_enc"]), c.rd(r[3] + L["k_peer_id"])); need(all(p.keys), "Schluesselspeicher")
        elif n == 0x86: need(r[2] == r[3] == 0, "sec_info"); p.got = c.buf(r[1], 16) if r[1] else None
        elif n == 0x76: need(r[1] == 0x13, "Trenngrund"); p.kicks += 1; p.lost(); p.ev("DISCONNECTED", conn=b"\0\0")
        elif n == 0x75: v = struct.unpack("<4H", c.buf(r[1], 8)); need(v == (160, 240, 3, 600), "Verbindungswerte"); p.cp += 1
        elif n == 0x99: pass
        elif n == 0x90:
            u = struct.unpack("<HB", c.buf(r[2], 3)); need(r[1] == 1 and u[0] == 0xF431, "Dienst"); p.ev("SRV", srv_n=b"\1\0", srv_uuid=c.buf(r[2], 4), srv_h=struct.pack("<HH", 40, 52))
        elif n == 0x92:
            a, _ = struct.unpack("<HH", c.buf(r[1], 4)); U = {int.from_bytes(k[12:14], "little"): t for k, t in c.uuids.items()}
            for h, u in ((42, 0x120D), (46, 0xD8F3), (49, 0xC6E9)):
                if h - 1 >= a: p.ev("CHAR", chr_n=b"\1\0", chr_uuid=struct.pack("<HB", u, U[u]), chr_val=struct.pack("<H", h)); return 0
            p.ev("CHAR", gstat=b"\x0a\x01")
        elif n == 0x93:
            a, b = struct.unpack("<HH", c.buf(r[1], 4)); hs = list(range(a, b + 1))[:4]
            p.ev("DESC", 14 + 24, dsc_n=struct.pack("<H", len(hs)), dsc_0=b"".join(struct.pack("<HHBB", h, 0x2902 if h in (43, 50) else 0x2800, 1, 0) for h in hs))
        elif n == 0x98:
            w = c.buf(r[1], 12); need(w[L["w_op"]] == 1, "write_op"); h, ln = struct.unpack_from("<H", w, L["w_h"])[0], struct.unpack_from("<H", w, L["w_len"])[0]; d = c.buf(struct.unpack_from("<I", w, L["w_p"])[0], ln)
            if h in (43, 50): need(d == b"\1\0", "CCCD"); p.sub.add(h - 1); p.ev("WRSP")
            else:
                need(h == 46 and len(d) == 12 and d[0] == 0 and d[5:] == bytes([1, 32, 0, 3, 32, 0, 5]), "Anfrage"); p.nreq += 1; p.ev("WRSP")
                if p.silent: p.silent -= 1
                else: p.answer(d)
        else: raise Fehler(f"SVC {n:#x} unbekannt")
        return 0
def ok(t): print("OK  ", t)
def start(**k): c = CPU(**k); p = Phone(c); c.tick(3); return c, p
def lampe(c): return c.duty
def mode(w=0, rr=0, rl=0, ring=0, yel=0, fx=(0, 0, 0, 0, 0), speed=16):
    """fx: Muster + 16 * Versatz; speed: eine Zahl fuer alle oder fuenf"""
    return bytes([w, rr, rl, ring, yel, *fx, *([speed] * 5 if isinstance(speed, int) else speed)])
SHARE = (1, 2, 1.7, 8, 4, 2, 3, 3, 2.4, 2, 2.5); FAST = (5, 5, 5, 5, 10, 5, 16, 5, 10, 5, 5)
def soll(lv, fx, sp, t):
    """Was jede LED beim Schritt t zeigen muss; eigene Rechnung, nicht aus der Firmware abgeschrieben"""
    out = []; red = lv[1] or lv[2]; two = lv[3] and lv[4]
    for q in range(5):
        f, ph = fx[q] % 16, fx[q] // 16; f = f if f < 11 else 0; ph = ph if fx[q] % 16 < 11 else 0; n = 2 * min(160, max(sp[q], FAST[f])); lim = 40 if red else 50 if q == 4 else 100; cap = 100
        if q > 2 and two: lim, cap = (20 if red else 50), 50
        v = min(lv[q], 100, cap, round(lim * SHARE[f])); a = (t - n * ph // 16) % n; base = -(-v // 10); fuenf = (v + 4) // 5; tri = (min(a, n - a) * 200 // n); puls = v * tri * tri // 10000; aus = 100 - a * 100 // n
        e = a < n // 8; z = e or 0 <= a - n // 4 < n // 8; d = any(2 * i * (n // 10) <= a < (2 * i + 1) * (n // 10) for i in range(3))
        out.append([v, v * (a < n // 2), v if a < n // 2 else base, v * e, v * z, puls, v * d, v if e else fuenf, v if z else fuenf, puls if puls > v // 10 else base, v * aus * aus // 10000][f])
    return out
def config(modes, trigger=0, start_mode=0, count=None, auto=0, status=1, days=0, von=0, bis=0): return bytes([3, trigger, start_mode, count or len(modes), auto, status | days << 1, von, bis]) + b"".join(modes + [mode()] * (5 - len(modes)))
def paired():
    c, p = start(); p.connect(); c.tick(40); need(p.pair(), "Kopplung"); p.finish(); c.tick(8); need(p.sub == {42, 49}, "abonniert"); return c, p
def setup(c):
    """Taste 2 s halten, loslassen, Mac verbinden"""
    c.btn(64); c.tick(6); m = Guest(c, "mac"); m.connect(); m.sub(3); return m
def t_phone():
    c, p = start(); need(p.sees() and c.wdt is not None and c.duty is None and set(c.cnf) == {4, 7, 8, 9, 10, 12, 13, 27, 29, 30, 31} and c.out >> 27 & 1 and not c.out & LIGHTS, "Start"); f = c.flashes(); need(set(f) == {"B", "."} and f.count("B") == 8, "blau: " + f); ok("Start, Pins, Funk an, blauer Blitz")
    c, p = paired(); need(c.flashes(64).count("G") == 2, "gruen"); need(bytes(c.flash[BOND + k] for k in range(4)) == struct.pack("<I", 0x46463031), "Flash"); ok("iPhone koppeln, Schluessel im Flash, gruen")
    p.note(1, "Firefly an", date="20261227T100000", flags=4); need(c.duty is None, "alter Befehl"); c.tick(330); need(p.cp == 1, "Strom sparen")
    p.note(2, "Kurzbefehle", "Firefly an"); need(c.duty == (20, 0, 0, 20, 0), "an"); p.note(3, "Kurzbefehle", "Firefly aus"); need(c.duty is None and not c.out & LIGHTS, "aus"); p.note(4, "Firefly", "Anzeige"); need(c.duty is None, "Anzeige"); ok("Firefly an / aus wie in Version 2")
    p.silent = 1; p.note(5, "Firefly an"); need(c.duty is None, "?"); c.tick(200); need(c.duty, "Wiederholung"); p.drop(); need(p.sees() and c.duty, "Trennung"); need(p.resume(), "Schluessel"); p.note(6, "Firefly aus", date="20261227T160000", flags=4); need(c.duty is None, "nachholen"); ok("Verlorene Antwort, Neuverbinden, Nachholen")
    p.drop(); need(not p.resume(0x9999), "fremd"); need(p.pair() is None and p.refused == 1, "Fremdkopplung"); c.tick(61 * 32); need(p.kicks == 1, "Rauswurf"); p.connect(); c.btn(); need(c.duty and p.pair(), "Taste"); c.tick(12); c.btn(); need(c.duty is None, "Taste aus"); ok("Fremde abgelehnt, nach Tastendruck koppelbar")
def t_rescue():
    c, p = start(); c.btn(); c.volt = 745; c.tick(11 * 32); f = c.flashes(64); need(c.duty and f.replace(".", "") == "BBBB" and "BB........BB" in f, "Doppelblitz " + f); c.volt = 700; c.tick(75 * 32); need(c.duty is None and c.var("bat_cut"), "Akku leer"); c.btn(); need(c.duty is None, "Sperre"); c.charging = True; c.tick(11 * 32); c.btn(); need(c.duty, "Laden"); ok("Akkuwarnung, Abschaltung, Laden")
    c.pressed = True; need(c.tick(2 * 32) == "ok" and c.led() == "B" and c.duty, "Vorstufe"); need(c.tick(3 * 32 + 3) == "ok" and c.led() == "BGR" and c.duty is None, "halten"); c.pressed = False; r = c.tick(140)
    need(r == "BOOTLOADER" and c.resets == ["WDT"] and c.gpregret == 0xB1 and c.R["sp"] == BOOT_SP and c.R["lr"] == M and c.wdt is None and c.vtor == BOOT and c.irq == 0, "Rueckweg " + r); ok("Taste 5 s halten -> Watchdog -> Bootloader (0xB1)")
    for name, t, b in (("60 min", 3600, 0), ("30 Tage", 30 * 86400, 1)):
        c, p = start()
        if b: c.btn(); c.tick(20); c.btn(); c.wr(SYM["ticks"], 13 * 3600 * 32); need(c.tick(200) == "ok" and not c.var("quit"), "zu frueh")
        c.wr(SYM["ticks"], t * 32 - 20); need(c.tick(15) == "ok" and not c.var("quit"), "zu frueh"); need(c.tick(200) == "BOOTLOADER", name); ok(f"Zeitlimit {name} -> Bootloader")
    c = CPU(); c.pressed = True; need(c.tick(1) == "BOOTLOADER" and c.gpregret == 0xB1, "Taste beim Start"); ok("Taste beim Einschalten -> Bootloader")
    c = CPU(); c.enable_err = 4; need(c.tick(140) == "BOOTLOADER" and c.resets == ["WDT"], "Bluetooth-Fehler"); ok("Bluetooth startet nicht -> Bootloader")
    c, p = start(); c.rom[SYM["app_poll"] - BASE:SYM["app_poll"] - BASE + 2] = b"\xfe\xe7"; c.cache.clear(); need(c.tick(140) == "BOOTLOADER", "Haenger"); ok("Programm haengt -> Bootloader")
    for name, u, v in (("UICR leer", M, (0, 0)), ("Bootloader-Vektor leer", BOOT, (M, M))): c = CPU(u, v); c.pressed = True; need(c.tick(1) == "SOFTRESET" and c.gpregret == 0xB1, name); ok(name + " -> normaler Reset mit 0xB1")
def t_mac():
    c, p = paired(); m = Guest(c, "mac"); need(not m.sees(), "Mac ohne Taste"); m.write(c.h[2], b"\x02\x01\x00"); m.write(c.h[2], b"\x20DFU"); need(c.duty is None and not c.var("quit"), "Befehl ohne Einstell-Modus");  bond = bytes(c.flash[BOND + k] for k in range(36)); c.pressed = True; c.tick(60); need(c.led() == "B", "blau halten"); c.pressed = False; c.tick(6)
    need(m.sees() and not p.conn, "Einstell-Modus"); m.connect(); m.sub(3); c.tick(3); need(c.led() == "BG", "tuerkis"); ok("Taste halten -> iPhone getrennt, Mac verbindet")
    s = m.status(); need(len(s) == 20 and s[:3] == bytes([1, 14, 95]) and s[3] == 8 and s[5] == 1 and s[6] | s[7] << 8 == 850, "Status " + s.hex()); need(m.read(4) == bytes(c.rom[SYM["cfg_default"] - BASE:SYM["cfg_default"] - BASE + 83]), "Einstellungen lesen"); ok("Status und Einstellungen lesbar, Akku 95 %")
    m.ev("SEC_PARAMS"); c.tick(2); need(m.pairing == 0x85, "Mac koppelt nicht")
    need(m.cmd(3, *mode(50, 0, 0, 0, 30)) and c.duty == (50, 0, 0, 0, 30), "Ring gelb"); need(m.cmd(3, *mode(50, 0, 0, 30, 45)) and c.duty == (50, 0, 0, 30, 45) and m.status()[3] & 16, "beide Ringe"); need(m.cmd(3, *mode(50, 0, 0, 30)) and c.duty == (50, 0, 0, 30, 0), "Ring rot"); c.ppi_err = 6; need(m.cmd(3, *mode(10, yel=30)) and c.duty == (10, 0, 0, 0, 0), "PPI-Fehler: Gelb bleibt dunkel"); c.ppi_err = 0; need(m.cmd(4) and c.duty is None, "Vorschau aus"); need(not m.cmd(3, 1, 2), "kurzer Befehl"); need(not m.cmd(0x77), "unbekannt"); need(not m.cmd(0x20, 1, 2, 3) and not c.var("quit"), "DFU ohne Kennwort"); ok("Live-Vorschau, roter und gelber Ring getrennt, falsche Befehle abgelehnt")
    new = config([mode(35, ring=10), mode(0, 80, 70, fx=(0, 1, 0x81, 0, 0), speed=10), mode(ring=45, yel=40, fx=(0, 0, 0, 1, 0x81), speed=(40, 7, 99, 16, 16))], start_mode=1, auto=2, status=0)
    need(not m.cmd(0x10, 66, *range(18)) and not m.cmd(0x11, 0, 0) and m.read(4)[3] == 1, "falsche Pruefsumme"); need(m.save(new), "speichern"); c.tick(6); need(m.read(4) == new and m.status()[3] & 8, "zuruecklesen"); need(bytes(c.flash[BOND + k] for k in range(36)) == bond and bytes(c.flash[BOND + 76 + k] for k in range(83)) == new, "Flash"); ok("Einstellungen gespeichert, iPhone-Kopplung bleibt")
    q_ = config([mode(50, 60, ring=9, fx=(0x3C, 15, 0, 0x52, 0), speed=(0, 200, 5, 7, 255))]); need(m.save(q_), "Unsinn speichern"); need(m.read(4)[8:23] == mode(50, 60, ring=9, fx=(0, 0, 0, 0x52, 0), speed=(5, 160, 5, 7, 160)), "unbekannte Muster und Tempi: " + m.read(4)[8:23].hex()); need(m.save(new), "wieder richtig"); c.tick(6)
    m.cmd(3, *mode(99)); m.drop(); need(c.duty is None and m.sees(), "Vorschau endet"); c.tick(121 * 32); need(not m.sees() and p.sees(), "zurueck"); need(p.resume(), "iPhone wieder da"); p.note(9, "Firefly an"); need(c.duty and c.duty[0] == 0 and c.duty[1] == 80 and c.duty[2] == 0, f"Startmodus {c.duty}"); c.tick(12); need(c.duty[1] == 0 and c.duty[2] == 70, "Wechselblinken"); ok("Nach 2 min wieder iPhone, Startmodus und Wechselblinken")
    c.tick(118 * 32); need(c.duty is not None, "zu frueh aus"); c.tick(3 * 32); need(c.duty is None, "Abschaltzeit"); ok("Automatisch aus nach 2 min"); c.btn(); need(c.duty == (35, 0, 0, 10, 0), "M1"); c.tick(10); c.btn(); need(c.duty[1] or c.duty[2], "M2"); c.tick(10); c.btn(); need(c.duty == (0, 0, 0, 45, 0), "M3"); c.tick(17); need(c.duty == (0, 0, 0, 0, 40), "Ringe im Wechsel"); c.btn(); need(c.duty is None, "aus"); ok("Taste schaltet durch 3 Modi und aus")
    c.tick(125 * 32); need(set(c.flashes(300)) == {"."}, "Status-LED dunkel"); ok("Status-LED auf Wunsch aus")
    flash = dict(c.flash); c2 = CPU(); c2.flash = flash; c2.boot(); q = Phone(c2); q.ltk = p.ltk; c2.tick(3); need(q.resume(), "nach Neustart"); c2.btn(); need(c2.duty == (35, 0, 0, 10, 0), "Einstellungen nach Neustart"); ok("Alles ueberlebt einen Neustart")
    m = setup(c2); lg = struct.unpack("<24I", m.read(5)); need([x & 255 for x in lg if x][0] == 1 and 11 in [x & 255 for x in lg], "Protokoll"); need(m.cmd(0x12) and m.read(4)[3] == 1, "Grundeinstellung"); need(m.cmd(0x21), "vergessen"); c2.tick(6); need(m.status()[5] == 0 and c2.flash[BOND] == 0xFF, "Kopplung weg"); m.write(c2.h[2], b"\x30"); c2.tick(8); need(not m.conn and q.sees(), "Ende"); ok("Protokoll, Grundeinstellung, Kopplung vergessen, Beenden")
    m = setup(c2); m.write(c2.h[2], b"\x20DFU"); need(c2.tick(150) == "BOOTLOADER" and c2.gpregret == 0xB1, "Update-Modus vom Mac"); ok("Update-Modus vom Mac aus")
def t_limits():
    c, p = start(); m = setup(c); rnd = random.Random(7)
    for k in range(70):
        lv = [rnd.choice((0, 5, 33, 60, 100, 255)) for _ in range(5)]; f = [rnd.randrange(11) for _ in range(5)]; sp = [rnd.choice((0, 5, 8, 10, 13, 16, 21, 32)) for _ in range(5)]
        if k % 3 == 0: lv[1] = lv[2] = 0
        if k % 4 == 0: lv[3 + k // 4 % 2] = 0
        if k < 33: lv = [[100, 0, 0, 100, 0], [100, 0, 0, 0, 100], [100] * 5][k // 11]; f = [k % 11] * 5
        fx = [a + 16 * rnd.randrange(16) for a in f]; x = mode(*lv, tuple(fx), sp); need(m.cmd(3, *x), "Vorschau"); m.cmd(4); m.cmd(3, *x)
        n = [2 * max(a, FAST[b]) for a, b in zip(sp, f)]; N = 2 * max(n); a = [0.0] * 5; top = [0.0] * 5; m.drop() if 0 else None
        for i in range(N):
            c.tick(); d = c.duty or (0,) * 5; need(d[3] + d[4] <= 100, "beide Ringe zu hell")
            for q in range(5):
                a[q] += d[q] if i < N // n[q] * n[q] else 0; top[q] = max(top[q], d[q])
        red = lv[1] or lv[2]; two = lv[3] and lv[4]
        for q in range(5):
            lim = 40 if red else 50 if q == 4 else 100; cap = 100
            if q > 2 and two: lim = 20 if red else 50; cap = 50
            want = min(lv[q], cap, round(lim * SHARE[f[q]]), 99 if q == 4 else 100); need(a[q] / (N // n[q] * n[q]) <= lim + .01, f"Grenze {lv} {fx} {q}: {a[q] / N}"); need(abs(top[q] - want) <= (want * .2 + 1 if f[q] in (5, 9, 10) else 0), f"Helligkeit {lv} {fx} Kanal {q}: {top[q]} statt {want}")
    ok("70 zufaellige Modi mit allen 11 Mustern: Durchschnitt nie ueber der Grenze, beide Ringe zusammen nie mehr als einer")
    for f in range(11):                          # hoechstens 3,2 Blitze pro Sekunde, auch bei Tempo 0
        m.cmd(4); m.cmd(3, *mode(80, fx=(f, 0, 0, 0, 0), speed=0)); d = []
        for _ in range(320): c.tick(); d.append(c.duty[0] if c.duty else 0)
        auf = sum(1 for x, y in zip(d, d[1:]) if y == max(d) and x < y); need(auf <= 33, f"Muster {f}: {auf / 10} Blitze pro Sekunde")
    ok("Kein Muster blitzt oefter als 3,2 mal pro Sekunde")
    v3 = bytes([1, 0, 1, 3, 45, 0, 0, 0]) + bytes([20, 0, 0, 25, 0, 0, 0, 0, 0, 16, 0, 0]) + bytes([0, 60, 50, 30, 0, 1, 2, 0, 1, 12, 0, 0]) + bytes([5, 0, 0, 40, 3, 0, 0, 1, 1, 9, 0, 0]) + bytes([0, 0, 0, 0, 0, 0, 0, 0, 0, 16, 0, 0]) * 2
    v6 = bytes([2, 1, 1, 3, 45, 1 | 31 << 1, 68, 78]) + bytes([20, 0, 0, 25, 10, 0, 0, 0, 5, 2, 24, 0]) + bytes([0, 60, 50, 30, 0, 0, 1, 2, 3, 1, 12, 0]) + bytes([5, 0, 0, 0, 40, 4, 0, 0, 0, 1, 20, 0]) + bytes([0] * 10 + [16, 0]) * 2
    want6 = config([mode(20, ring=25, yel=10, fx=(0, 0, 0, 5, 0x81), speed=24), mode(0, 60, 50, 30, 0, (0, 1, 0x81, 3, 1), 12), mode(5, yel=40, fx=(4, 0, 0, 0, 1), speed=20)], trigger=1, start_mode=1, auto=45, status=1, days=31, von=68, bis=78)
    want = config([mode(20, ring=25), mode(0, 60, 50, 0, 30, (0, 1, 0x81, 0, 0), 12), mode(5, yel=40, fx=(3, 0, 0, 0, 1), speed=9)], start_mode=1, auto=45, status=0)
    def fnv(d):
        h = 0x811C9DC5
        for b in d: h = (h ^ b) * 16777619 & M
        return h
    norm = bytes(c.rom[SYM["cfg_default"] - BASE:SYM["cfg_default"] - BASE + 83])
    for name, alt, z, soll_ in (("Firmware 3", v3, fnv(v3), want), ("Firmware 3 beschaedigt", v3, fnv(v3) ^ 1, norm), ("Firmware 6", v6, fnv(v6), want6), ("Firmware 6 beschaedigt", v6, fnv(v6) ^ 1, norm), ("Format 9", b"\x09" + v6[1:], fnv(b"\x09" + v6[1:]), norm)):
        d = CPU(); d.flash.update({BOND + 72 + k: b for k, b in enumerate(struct.pack("<I", 0x46464331) + alt + struct.pack("<I", z))}); d.boot(); Phone(d); d.tick(3); q = setup(d); need(q.read(4) == soll_, f"{name}: {q.read(4).hex()} statt {soll_.hex()}")
    v7 = config([mode(20, ring=25, fx=(0, 0, 0, 0x39, 0), speed=(9, 16, 16, 40, 16)), mode(0, 60, 50)], trigger=1, start_mode=1, auto=45, days=31, von=68, bis=78)
    for z, soll_ in ((0, v7), (1, norm)):
        d = CPU(); d.flash.update({BOND + 72 + k: b for k, b in enumerate(struct.pack("<I", 0x46464331) + v7 + b"\0" + struct.pack("<I", fnv(v7) ^ z))}); d.boot(); Phone(d); d.tick(3); q = setup(d); need(q.read(4) == soll_, "Firmware 7"); need(not any(x[0] for x in verbrauch(q)[1]), "Verlauf leer")
    ok("Gespeicherte Modi aus Firmware 3 bis 7 werden uebernommen, beschaedigte ersetzt")
def t_watch():
    c, p = start(); m = setup(c); need(m.save(config([mode(30, ring=30)], trigger=1)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(8); w = Guest(c, "uhr"); need(w.sees() and not p.sees(), "Uhr sieht Sensor"); w.connect(); c.tick(64); need(c.duty is None and c.led() in ("", "G"), "nur verbunden"); w.sub(0x2A5B); need(c.duty == (30, 0, 0, 30, 0), "Training an"); c.tick(100); need([x for x in w.notes if x[0] == 0x2A5B][-1][1] == b"\2\0\0\0\0", "Messwert"); ok("Uhr abonniert Sensor -> Licht an")
    w.drop(); c.tick(20 * 32); need(c.duty, "kurzer Abriss"); w.connect(); w.sub(0x2A5B); c.tick(40 * 32); need(c.duty, "bleibt an"); w.sub(0x2A5B, 0); c.tick(31 * 32); need(c.duty is None, "Training aus"); ok("Kurzer Abriss egal, Training zu Ende -> Licht aus")
    w.sub(0x2A5B); c.btn(); need(c.duty is None, "Taste"); c.tick(200); need(c.duty is None, "bleibt aus"); m = None; c.btn(64); c.tick(80); need(Guest(c, "mac").sees(), "Einstell-Modus trotz Uhr"); ok("Taste und Einstell-Modus gehen auch mit der Uhr")
def jump(c, sec, more=0):
    """Uhr der Lampe (ticks) vorstellen; Woche der Lampe laeuft mit"""
    t = c.rd(SYM["ticks"]); c.wr(SYM["ticks"], t + int(sec * 32) & M); return c.tick(8 + more)
def t_times():
    H = 3600; MO = 0; wk = lambda d, h, m=0: d * 86400 + h * H + m * 60
    c, p = start(); m = setup(c); need(m.save(config([mode(30, ring=30)], trigger=1, days=0b0011111, von=17 * 4, bis=19 * 4 + 2)), "speichern"); need(m.read(4)[5:8] == bytes([1 | 31 << 1, 68, 78]), "Felder")
    need(m.status()[14] == 0 and not m.cmd(0x31, 1, 2), "falsche Zeit"); need(m.cmd(0x31, *struct.pack("<I", wk(0, 12))) and m.status()[14] == 1, "Uhr"); t0 = c.rd(SYM["ticks"]); now = lambda: wk(0, 12) + (c.rd(SYM["ticks"]) - t0) / 32
    m.write(c.h[2], b"\x30"); c.tick(8); w = Guest(c, "uhr"); need(w.sees(), "10 min nach der Taste wach"); jump(c, 601); need(not c.adv and not c.out >> 27 & 1 and set(c.flashes(300)) == {"."}, "Ruhe"); n = len(c.svcs); c.svcs.clear(); a0 = c.adc_n; c.tick(400); need(c.svcs <= {0x48, 0x52, 0x61} and c.adc_n == a0, f"in Ruhe kein Funk, kein Messen {c.svcs}"); ok("Ausserhalb der Zeit: Funk, LED und Versorgung aus")
    jump(c, wk(0, 16, 59) - now()); need(not c.adv, "zu frueh"); c.tick(62 * 32); need(w.sees() and c.adv_int == 338 and c.out >> 27 & 1, "17 Uhr wach"); c.tick(181 * 32); need(c.adv and c.adv_int == 874, "langsamer funken"); w.connect(); w.sub(0x2A5B); need(c.duty == (30, 0, 0, 30, 0), "Training"); ok("Zur eingestellten Zeit wach, Uhr schaltet das Licht ein")
    jump(c, wk(0, 20) - now()); need(c.duty and w.conn, "Fahrt laeuft weiter"); w.drop(); c.tick(20 * 32); need(c.adv and c.duty, "kurzer Abriss nach Ende"); c.tick(12 * 32); need(c.duty is None and not c.adv and not c.out >> 27 & 1, "danach Ruhe"); ok("Fahrt ueber das Ende hinaus: Licht bleibt an, danach Ruhe")
    c.btn(); need(c.duty and c.out >> 27 & 1, "Taste in Ruhe"); c.tick(4); need(w.sees(), "Taste weckt"); c.tick(12); c.btn(); need(c.duty is None, "aus"); jump(c, 590); need(c.adv, "noch wach"); jump(c, 12); need(not c.adv, "wieder Ruhe"); m = setup(c); need(m.read(4)[5] == 63, "Einstell-Modus aus der Ruhe"); m.write(c.h[2], b"\x30"); c.tick(8); ok("Taste weckt fuer 10 min, Einstell-Modus geht immer")
    jump(c, wk(5, 18) - now()); need(not c.adv, "Samstag aus"); jump(c, wk(7, 17, 1) - now()); need(c.adv, "naechsten Montag wieder"); ok("Wochentage stimmen, auch ueber das Wochenende")
    rnd = random.Random(3); st = SYM["store"] + 76
    for k in range(150):
        d, a, b = rnd.randrange(1, 128), rnd.randrange(96), rnd.randrange(96); a, b = (a, a) if k % 10 == 0 else (a, 0) if k % 10 == 1 else (a, b)
        c.ram[st + 5 - RAM0:st + 8 - RAM0] = bytes([1 | d << 1, a, b]); c.wr(SYM["t_use"], c.rd(SYM["ticks"])); jump(c, 700 + rnd.randrange(86400)); t = now() % 604800
        soll = any(d >> i & 1 and i * 86400 + a * 900 <= x < i * 86400 + (b + (96 if b <= a else 0)) * 900 for i in range(7) for x in (t, t + 604800)); need(c.adv == soll, f"Zeit {d:07b} {a} {b} {t}: {c.adv}")
    ok("150 zufaellige Zeiten, auch ueber Mitternacht")
    c.ram[st + 5 - RAM0:st + 8 - RAM0] = bytes([3, 0, 1]); c.wr(SYM["t_use"], c.rd(SYM["ticks"])); jump(c, wk(8, 12) - now() % 604800); need(not c.out >> 27 & 1, "Ruhe vor Limit"); jump(c, 30 * 86400); need(c.tick(150) == "BOOTLOADER" and c.gpregret == 0xB1, "Rueckweg aus der Ruhe")
    c, p = start(); m = setup(c); m.save(config([mode(30)], trigger=1, days=1, von=0, bis=4)); m.cmd(0x31, *struct.pack("<I", wk(2, 12))); m.write(c.h[2], b"\x30"); jump(c, 700); need(not c.out >> 27 & 1, "Ruhe"); c.pressed = True; r_ = c.tick(5 * 32 + 150); need(r_ == "BOOTLOADER", "5 s halten in der Ruhe"); ok("Rueckweg in den Bootloader klappt auch aus der Ruhe")
    c, p = paired(); c.tick(340); need(c.var("seeded"), "eingelesen"); m = setup(c); need(m.save(config([mode(20)], days=127, von=8 * 4, bis=20 * 4)) and m.cmd(0x31, *struct.pack("<I", wk(2, 21))), "iPhone-Zeiten"); m.write(c.h[2], b"\x30"); c.tick(8); need(p.resume(), "verbunden"); jump(c, 700); need(not p.conn and not c.adv, "iPhone getrennt"); jump(c, 11 * H); need(p.resume(), "morgens"); p.note(50, "Firefly an", date="20261230T030000", flags=4); c.tick(20); need(c.duty is None, "alter Befehl aus der Nacht"); c.tick(330); p.note(51, "Firefly an", date="20261230T081500"); need(c.duty, "neuer Befehl"); ok("iPhone: nachts getrennt, alte Befehle werden nicht nachgeholt")
    c, p = start(); c.wr(SYM["store"] + 72 + 4 + 4, c.rd(SYM["store"] + 80) & 0xFFFF00FF | 0xFF << 8); jump(c, 9 * H); need(c.adv, "ohne Uhrzeit immer wach"); ok("Ohne Uhrzeit hoert die Lampe immer zu")
    c, p = paired(); c.btn(); c.tick(20); c.btn(); c.tick(340)
    for k in range(3): jump(c, 25 * 86400); need(not c.var("quit"), "30 Tage zu frueh"); p.note(60 + 2 * k, "Firefly an", date=f"2027010{k + 1}T100000"); need(c.duty, "an"); p.note(61 + 2 * k, "Firefly aus", date=f"2027010{k + 1}T110000"); need(c.duty is None, "aus")
    jump(c, 29 * 86400); need(not c.var("quit"), "zu frueh"); jump(c, 2 * 86400); need(c.var("quit"), "Zeitlimit bleibt"); ok("Zeitlimit zaehlt ab der letzten Benutzung")
def plan_cmds(m, base, laenge, w, crc=None):
    b = b"".join(struct.pack("<HH", *x) for x in w); r_ = all([m.cmd(0x32, i // 4, *b[i:i + 16]) for i in range(0, len(b), 16)])
    return r_ and m.cmd(0x33, len(w), *struct.pack("<IHH", base, laenge, binascii.crc_hqx(b, 0xFFFF) if crc is None else crc))
def t_plan():
    """Plan aus dem Kalender: gegen eine einfache Rechnung in Python pruefen"""
    D = 1440; T0 = 1092 * 7 * 86400 // 7 + 6 * 86400 + 16 * 3600   # irgendein Sonntag, 16 Uhr
    c, p = start(); m = setup(c); need(m.save(config([mode(30, ring=30)], trigger=1)), "speichern"); w = [(D + 405, D + 495), (D + 780, D + 840), (2 * D + 405, 2 * D + 495)]
    need(not m.cmd(0x32, 0, 1, 2, 3) and not m.cmd(0x32, 126, *bytes(16)) and not m.cmd(0x32, 128, *bytes(4)) and not m.cmd(0x32, 0), "falsche Stuecke")
    base = T0 - 16 * 3600; need(plan_cmds(m, 0, 5 * D, w), "Plan"); need(m.status()[14:16] == bytes(2), "ohne Uhr gilt kein Plan"); need(plan_cmds(m, base, 5 * D, w), "Plan"); need(m.cmd(0x31, *struct.pack("<I", T0)), "Uhr"); t0 = c.rd(SYM["ticks"]); now = lambda: T0 + (c.rd(SYM["ticks"]) - t0) / 32
    need(m.status()[15] == 5, f"Tage {m.status()[15]}"); need(not plan_cmds(m, base, 5 * D, w, 1) and m.status()[15] == 0, "Pruefsumme"); need(not plan_cmds(m, base, 5 * D, [(5, 5)]) and not plan_cmds(m, base, 100, [(5, 101)]) and not plan_cmds(m, base, 65535, []), "unsinnige Zeiten"); need(plan_cmds(m, base, 5 * D, w), "Plan")
    need(m.cmd(0x32, 0, *struct.pack("<HH", *w[0])) and m.status()[15] == 0, "halber Plan gilt nicht"); need(plan_cmds(m, base, 5 * D, w), "Plan"); ok("Plan uebertragen, Fehler werden abgelehnt")
    m.write(c.h[2], b"\x30"); c.tick(8); jump(c, 601); need(not c.adv and not c.out >> 27 & 1, "Ruhe am Sonntag"); at = lambda d, mi: jump(c, base + (d * D + mi) * 60 - now())
    at(1, 404); need(not c.adv, "6:44"); c.tick(62 * 32); u = Guest(c, "uhr"); need(u.sees(), "6:45 wach"); u.connect(); u.sub(0x2A5B); need(c.duty == (30, 0, 0, 30, 0), "Schulweg: Licht"); at(1, 500); need(c.duty and u.conn, "spaet dran: Licht bleibt"); u.drop(); c.tick(33 * 32); need(c.duty is None and not c.adv, "in der Schule Ruhe"); at(1, 781); need(c.adv, "Heimweg"); at(1, 840.2); need(not c.adv, "danach Ruhe"); ok("Schulweg: wach vor der ersten und nach der letzten Stunde")
    at(4, 1439.5); need(not c.adv, "letzter Tag"); at(5, 0.2); need(c.adv, "Plan abgelaufen: immer zuhoeren"); ok("Abgelaufener Plan: Lampe hoert wieder immer zu")
    rnd = random.Random(8)
    for k in range(12):
        c, p = start(); m = setup(c); days = rnd.choice((0, 0, 0b1000001)); m.save(config([mode(20)], trigger=1, days=days, von=32, bis=80)); n = rnd.choice((0, 1, 5, 84, 128)); L_ = rnd.randrange(2000, 45 * D + 1); e = sorted(rnd.sample(range(L_ + 1), 2 * n)); w = list(zip(e[::2], e[1::2])); T0 = rnd.randrange(10 ** 8); base = T0 - rnd.randrange(86400)
        need(m.cmd(0x31, *struct.pack("<I", T0)), "Uhr"); t0 = c.rd(SYM["ticks"]); need(plan_cmds(m, base, L_, w), f"Plan {n}"); need(m.status()[15] == -(-(L_ - (int(now()) - base) // 60) // D), "Tage"); m.write(c.h[2], b"\x30"); c.tick(8); jump(c, 700)
        for _ in range(25):
            c.wr(SYM["t_use"], c.rd(SYM["ticks"])); jump(c, rnd.randrange(60, 5 * 86400)); mi = (now() - base) / 60; wo = now() % 604800; soll = any(a <= mi < b for a, b in w) if mi < L_ else not days or (wo // 86400 in (0, 6) and 32 <= wo % 86400 / 900 < 80)
            if min([9] + [abs(mi - x) for x in e + [L_]]) > .02 and min(wo % 900, 900 - wo % 900) > 1: need(c.adv == soll, f"Plan {k}: Minute {mi}, {c.adv}")
    ok("12 zufaellige Plaene, 300 Zeitpunkte, auch nach Ablauf")
    c, p = start(); m = setup(c); m.save(config([mode(20)], trigger=1)); m.cmd(0x31, *struct.pack("<I", T0)); need(plan_cmds(m, T0, D, []), "leerer Plan"); m.write(c.h[2], b"\x30"); c.tick(8); jump(c, 700); need(not c.adv, "Ferien: Ruhe"); c.btn(); need(c.duty, "Taste in den Ferien"); m = setup(c); need(m.status()[15] == 1 and plan_cmds(m, 0, 0, []) and m.status()[15] == 0, "loeschen"); m.write(c.h[2], b"\x30"); c.tick(8); c.btn(); jump(c, 700); need(c.adv, "ohne Plan immer"); ok("Leerer Plan ruht, geloeschter Plan hoert immer zu")
def t_phase():
    """Das gemeldete fx muss genau zu dem passen, was die Lampe zeigt (Rechnung wie in der Mac-App)"""
    c, p = start(); m = setup(c); rnd = random.Random(5)
    for k in range(66):
        lv = [rnd.choice((0, 7, 30, 80)), rnd.choice((0, 0, 45)), 0, rnd.choice((0, 40)), rnd.choice((0, 45))]; f = [k % 11] + [rnd.randrange(11) for _ in range(4)]; fx = [a + 16 * rnd.randrange(16) for a in f]; sp = [rnd.randrange(5, 60) for _ in range(5)]; m.cmd(4); m.cmd(3, *mode(*lv, tuple(fx), sp))
        for _ in range(130):
            c.tick(); t = c.rd(SYM["ticks"]) - c.rd(SYM["t_fx"]) - 1; w = soll(lv, fx, sp, t); need(w == [round(x) for x in c.duty or (0,) * 5], f"Takt {lv} {fx} {sp} t={t}: soll {w}, Lampe {c.duty}")
        n0 = len(m.notes); need(any(len(m.notes) > n0 for _ in range(40) if c.tick()), "Status"); t = struct.unpack_from("<I", m.status(), 16)[0]; need(t == c.rd(SYM["ticks"]) - c.rd(SYM["t_fx"]) - 1, "gemeldeter Takt")
    ok("Alle 11 Muster mit eigenem Tempo und Versatz stimmen Schritt fuer Schritt (8580 Schritte)")
def volt(p): return next(v for v in range(700, 900) if proz(v) >= p)
def proz(v): return max(1, min(100, 98 + (v - 853) * 2 // 21 if v >= 853 else 1 + (v - 725) * 97 // 128))
def zwei(c): c.btn(); c.btn()
def blinks(c, n=400):
    """Liest eine Anzeige mit: Liste (Farbkanaele, Helligkeit, Dauer an, Pause davor), endet bei Ruhe oder normalem Licht"""
    out = []; pause = 0; on = 0; old = None
    for _ in range(n):
        d = c.duty; z = None if d is None or not any(d) else d
        if z and z != old: out.append([z, 0, pause]); pause = 0
        if z: out[-1][1] += 1
        else: pause += 1
        old = z
        if not c.var("show"): break
        c.tick()
    return out
def t_akku():
    A5 = (5, 5, 5, 5, 5); Y = (0, 0, 0, 0, 10)
    for v in [proz_ for proz_ in range(727, 880, 9)]:
        c, p = start(); c.volt = v; c.tick(3 * 32); zwei(c); need(c.var("show") == 1, "Anzeige"); b = blinks(c); P = proz(v); soll_ = max(1, (P + 5) // 10)
        need(len(b) == soll_ and all(x[0] == A5 and 8 <= x[1] <= 10 for x in b), f"{P} %: {len(b)} statt {soll_} {b}"); need(all((x[2] > 20) == (k == 5) for k, x in enumerate(b) if k), f"Pause nach 5: {b}"); c.tick(4)
        warn = P <= 20; need(c.duty is None and c.var("light") == 0, "danach aus")
    ok("Zweimal druecken: alle LEDs blinken mit 5 %, einmal je 10 %, Pause nach 5")
    c, p = start(); m = setup(c); need(m.save(config([mode(20), mode(0, 30, 30, fx=(0, 1, 1, 0, 0)), mode(ring=40)], auto=2)), "speichern"); c.tick(6); m.write(c.h[2], b"\x30"); c.tick(20)
    c.btn(); c.tick(20); c.btn(); c.tick(20); need(c.var("cur_mode") == 1 and c.var("light"), "Modus 2"); a = c.rd(SYM["t_on"]); zwei(c); b = blinks(c); need(len(b) == 10 or len(b) == 11, f"{b}"); c.tick(2); need(c.var("light") == 1 and c.var("cur_mode") == 1 and c.rd(SYM["t_on"]) == a and c.duty and c.duty[1] == 30, "Licht wie vorher"); ok("Beim Fahren: danach geht derselbe Modus weiter")
    c.tick(20); c.btn(); c.tick(16); need(c.var("cur_mode") == 2, "langsam 1"); c.btn(); c.tick(16); need(not c.var("light"), "langsam 2"); c.btn(); c.tick(16); need(c.var("light") and c.var("cur_mode") == 0 and not c.var("show"), "langsam 3"); ok("Langsam druecken schaltet wie bisher durch die Modi")
    zwei(c); c.tick(60); need(c.var("show") == 1, "laeuft"); c.btn(); need(not c.var("show") and c.var("cur_mode") == 0 and c.duty == (20, 0, 0, 0, 0), "abbrechen"); c.tick(20); c.btn(); need(c.var("cur_mode") == 1, "danach normal"); ok("Druecken bricht die Anzeige ab")
    c, p = start(); c.volt = 0; c.tick(400); zwei(c); b = blinks(c); need(len(b) == 1 and b[0][1] >= 60, f"unbekannt {b}"); ok("Akkustand unbekannt: einmal lang")
    for P, lade, warn in ((60, 0, 0), (21, 0, 0), (20, 0, 1), (12, 0, 1), (12, 1, 0)):
        c, p = start(); c.volt = volt(P) + (22 if lade else 0); c.charging = bool(lade); c.tick(14 * 32); c.btn(); b = blinks(c); need((len(b) >= 3 and all(x[0] == Y for x in b[:3])) if warn else not c.var("show"), f"{P} % an: {b}"); c.tick(3); need(c.var("light") and c.duty == (20, 0, 0, 20, 0), f"Licht nach der Warnung {c.duty}")
        c.tick(100); c.btn(); c.tick(20) if c.var("light") else 0
        while c.var("light"): c.btn(); c.tick(20)
        need(c.duty is None, "aus"); any(c.var("show") for _ in range(60) if c.tick()); b = blinks(c); need((len(b) == 5 and all(x[0] == Y for x in b)) if warn else not b, f"{P} % aus: {b}"); c.tick(200); need(c.duty is None, "danach dunkel")
    ok("Warnung ab 20 %: gelber Ring 3 x beim Einschalten, 5 x beim Ausschalten, nicht am Lader")
    c, p = start(); m = setup(c); need(m.save(config([mode(30, ring=30)], trigger=1)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(8); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); need(c.duty, "Training"); zwei(c); c.tick(300); need(c.duty == (30, 0, 0, 30, 0) and c.var("by_watch"), "Uhr-Licht"); w.sub(0x2A5B, 0); c.tick(31 * 32); need(not c.var("light"), "Training aus"); ok("Mit der Uhr: Anzeige stoert das Training nicht")
    c, p = start(); m = setup(c); need(m.save(config([mode(20)], trigger=1, days=1, von=0, bis=4)) and m.cmd(0x31, *struct.pack("<I", 2 * 86400 + 43200)), "Zeiten"); m.write(c.h[2], b"\x30"); jump(c, 700); need(not c.out >> 27 & 1, "Ruhe"); zwei(c); b = blinks(c); need(len(b) in (10, 11), f"aus der Ruhe {b}"); jump(c, 700); need(not c.out >> 27 & 1, "wieder Ruhe"); ok("Anzeige klappt auch in der Ruhezeit")
    c, p = start(); c.volt = volt(15); m = setup(c); need(m.save(config([mode(20)], trigger=1, days=1, von=0, bis=4)) and m.cmd(0x31, *struct.pack("<I", 7 * 86400 + 600)), "Zeiten"); m.write(c.h[2], b"\x30"); c.tick(8); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); need(c.var("light"), "Training"); c.tick(100); jump(c, 2 * 3600); need(c.var("light"), "faehrt noch"); w.sub(0x2A5B, 0); w.drop()
    need(any(c.var("show") == 2 for _ in range(34 * 32) if c.tick()), "Warnung nach der Fahrt"); b = blinks(c); need(len(b) == 5 and c.out >> 27 & 1, f"Warnung in der Ruhezeit {b}"); c.tick(8); need(not c.out >> 27 & 1, "danach Ruhe"); ok("Warnung kommt auch, wenn die Fahrt in der Ruhezeit endet")
    # Montag 2 h mit viel Licht (95 % -> 35 %), Dienstag nur kurz an: Warnung haengt jetzt am Bedarf von morgen
    c, p = start(); m = setup(c); need(m.save(config([mode(100, ring=100)], trigger=1)) and m.cmd(0x31, *struct.pack("<I", 1092 * 86400 + 7 * 3600)), "Montag"); m.write(c.h[2], b"\x30"); c.volt = volt(95); c.tick(40); jump(c, 60); c.btn(); c.tick(20); jump(c, 7200); c.btn(); c.volt = volt(35)
    for _ in range(40): jump(c, 11)
    jump(c, 86400 - 7200); c.volt = volt(95) + 22; c.charging = True
    for _ in range(12): jump(c, 11)
    c.charging = False
    for P, warn in ((85, 0), (76, 0), (64, 1), (50, 1), (30, 1), (90, 0)):
        c.volt = volt(P)
        for _ in range(9): jump(c, 11)
        c.btn(); need(not c.var("show"), "beim Einschalten nur bei 20 %"); c.tick(60); c.btn(); need(not c.var("light"), "aus"); any(c.var("show") for _ in range(60) if c.tick()); b = blinks(c); need(len(b) == 5 * warn and all(x[0] == Y for x in b), f"{P} %, morgen etwa 60 %: {b}"); c.tick(40)
    m = setup(c); u, _ = verbrauch(m); need(55 <= u["need"] <= 65 and u["min"] == 120, f"Bedarf {u}"); ok("Warnung am Abend, wenn der Akku morgen nicht reicht (Bedarf 60 %, Grenze 70 %)")
def spaet(c, m, *cmds):
    """Mehrere Befehle direkt hintereinander, bevor die Lampe trennen kann"""
    for d in cmds: m.ev("WRITE", L["wr_d"] + len(d), conn=b"\0\0", wr_h=struct.pack("<H", c.h[2]), wr_op=b"\1", wr_len=struct.pack("<H", len(d)), wr_d=bytes(d))
    c.tick(1); need(c.var("asleep") and not c.var("preview"), "spaeter Befehl"); c.tick(2)
def verlauf(m):
    out = []
    for s in (2, 3):
        need(m.cmd(0x35, s), "Verlauf"); b = m.read(5); need(len(b) == 96 and b[:4] == b"BAT1" and b[4] == s - 2, "Kennung"); out += b[12:]
    need(all(x == 255 for x in out[b[5]:]), "Rest leer"); return list(out[:b[5]]), b[6], b[7], b[8]
LICHT_MIN = int(os.environ.get('LICHT', 40))
def t_verlauf():
    """Stuendlicher Akkustand, wach, ruhend und ganz aus, gegen eine eigene Liste"""
    for art in ("wach", "ruht", "aus"):
        c, p = start(); c.volt = volt(90); c.tick(14 * 32); m = setup(c); need(m.save(config([mode(20)], trigger=1, days=1, von=2, bis=3)), "speichern")
        if art == "ruht": need(m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Uhr")
        need(verlauf(m)[0] == [], "am Anfang leer"); m.write(c.h[2], b"\x36" if art == "aus" else b"\x30"); c.tick(50 * 32); jump(c, 700); soll_ = []; rnd = random.Random(2)
        h0 = len(soll_); n0 = c.rd(SYM["hist_n"]); need(n0 == 1, f"erster Wert nach 1 min {n0}"); soll_ = [90]
        for k in range(200):
            P = rnd.randrange(8, 99); lade = k % 9 == 4 and art != "aus"; war = c.charging; c.volt = volt(P) + 22 * lade; c.charging = lade; c.tick(400 if war and not lade else 0)
            rest = 3600 * 32 - c.rd(SYM["hist_acc"]); jump(c, (rest - 60) / 32); c.wr(SYM["t_use"], c.rd(SYM["ticks"]))
            if art != "wach" and not lade: need(not c.out >> 27 & 1 and not c.adv, art + ": zwischendurch aus")
            c.tick(56 if art != "wach" else 13); n = c.rd(SYM["hist_n"])
            if art == "wach":
                for _ in range(7): jump(c, 11)
            c.tick(8); soll_.append((P, lade)) if art != "wach" else None
            need(lade or c.duty is None and (art == "wach" or not c.adv), art + ": kein Licht, kein Funk")
        c.charging = False; m = setup(c); got, age, jetzt, _ = verlauf(m); need(len(got) == 168, f"{art}: {len(got)} Werte")
        if art != "wach":
            for g, (P, l) in zip(got, reversed(soll_[-168:])): need(abs((g & 127) - P) <= 6 and g >> 7 >= l, f"{art}: {g & 127} statt {P}, Lader {g >> 7}/{l}")
    c, p = start(); c.volt = volt(50); m = setup(c); m.write(c.h[2], b"\x30"); c.tick(20); jump(c, 3 * 3600 + 1500); m = setup(c); g, age, now_, _ = verlauf(m); need(len(g) == 4 and all(abs(x - 50) <= 2 for x in g) and 24 <= age <= 26 and abs(now_ - 50) <= 2, f"{g} {age} {now_}")
    c, p = start(); c.volt = volt(80); m = setup(c); need(m.save(config([mode(40, ring=40)])), "speichern"); m.write(c.h[2], b"\x30"); c.tick(20)
    for _ in range(9): jump(c, 11); c.tick(12)
    c.btn(); need(c.duty, "Licht")
    for _ in range(LICHT_MIN * 6): jump(c, 9.75)          # unter 12 s, sonst haelt die Lampe den Sprung fuer Dunkelheit
    c.tick(20); c.btn(); need(not c.duty, "Licht aus"); m = setup(c); P = m.status()[2]; m.write(c.h[2], b"\x30"); c.volt = volt(P); c.tick(20); werte = []
    for _ in range(12): jump(c, 11); c.tick(12); m = setup(c); werte.append(m.status()[2]); m.write(c.h[2], b"\x30"); c.tick(20)
    need(70 <= P <= 75 and all(abs(x - P) <= 3 for x in werte), f"nach dem Licht {werte} statt {P}"); ok(f"Nach dem Licht zaehlt nur neu Gemessenes: 80 -> {P}, dann {werte}")
    ok("Akku-Verlauf: 7 Tage stuendlich, auch in der Ruhe und ganz aus, dabei weder Licht noch Funk")
def t_tasten():
    """2 = Akku, 3 = Einstell-Modus, 5 = ganz aus, langsam = Modi; auch mit unterschiedlich schnellen Fingern"""
    A5 = (5, 5, 5, 5, 5); cfg_ = config([mode(20), mode(0, 30, 30), mode(ring=40)])
    def neu(an):
        c, p = start(); m = setup(c); need(m.save(cfg_), "speichern"); m.write(c.h[2], b"\x30"); c.tick(30)
        for _ in range(an): c.btn(); c.tick(20)
        return c, (c.var("light"), c.var("cur_mode") if an else 0, c.duty)
    rnd = random.Random(4)
    for an in (0, 1, 2, 3):
        for k in range(1, 8):
            for schnell in (1, 1, 0):
                c, alt = neu(an)
                for i in range(k):
                    if i: c.pressed = False; c.tick(rnd.randint(1, 11) if schnell else rnd.randint(13, 30))
                    c.pressed = True; c.tick(rnd.randint(1, 20))
                c.pressed = False; c.tick(1); need(c.var("want_role") != 2, "Einstell-Modus zu frueh"); c.tick(14); t = f"{an} Modus an, {k} mal, schnell {schnell}: "
                jetzt = (c.var("light"), c.var("cur_mode") if c.var("light") else 0, c.duty)
                if not schnell or k == 1: z = (an + k) % 4; need(c.var("want_role") != 2 and not c.var("show") and jetzt[0] == (z > 0) and (not z or jetzt[1] == z - 1), t + str(jetzt))
                elif k == 2: need(c.var("show") == 1, t + "Akku"); b = blinks(c); c.tick(2); need(len(b) in (10, 11) and all(x[0] == A5 for x in b[:10]) and c.duty == alt[2] and c.var("light") == alt[0] and c.var("want_role") != 2, t + f"danach {c.duty}")
                elif k == 3: need(c.var("want_role") == 2 and not c.var("show") and jetzt == alt, t + f"{jetzt} statt {alt}"); c.tick(6); m = Guest(c, "mac"); need(m.sees(), t + "Mac sieht sie"); m.connect(); m.sub(3); need(m.read(4) == cfg_, t + "lesen")
                elif k == 4: need(c.var("want_role") != 2 and not c.var("show") and jetzt == alt, t + str(jetzt)); c.tick(60); need(c.var("want_role") != 2, t + "spaeter")
                else: c.tick(60); need(c.var("asleep") and c.duty is None and not c.adv and c.var("want_role") != 2, t + "aus")
    ok("1 bis 7 Druecke, langsam und schnell, aus jedem Modus: 84 Faelle")
    c, p = start(); m = setup(c); drei_ = lambda: (c.btn(), c.btn(), c.btn()); drei_(); c.tick(30); m = Guest(c, "mac"); need(m.sees(), "im Einstell-Modus dreimal: bleibt drin"); m.connect(); m.sub(3); c.btn(); c.tick(30); need(c.var("role") != 2 and not m.conn, "ein Druck beendet"); c.tick(200); need(c.var("want_role") != 2, "bleibt beendet")
    drei_(); c.tick(30); need(c.led() in ("BG", "") and c.var("role") == 2, "tuerkis"); c.tick(121 * 32); need(c.var("role") != 2, "nach 2 min von selbst vorbei"); ok("Einstell-Modus: dreimal bleibt drin, ein Druck beendet, nach 2 min von selbst vorbei")
    c, p = start(); c.btn(); c.btn(); c.btn(); c.pressed = True; r_ = c.tick(5 * 32 + 150); need(r_ == "BOOTLOADER" and c.gpregret == 0xB1, "halten nach 3 Druecken"); c, p = start(); c.btn(); c.btn(); c.btn(); c.btn(70); c.tick(30); need(c.var("role") == 2, "lange gehalten"); ok("Halten geht immer: 2 s Einstell-Modus, 5 s Bootloader")
    c, p = start(); m = setup(c); need(m.save(config([mode(30, ring=30)], trigger=1)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(8); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); need(c.duty, "Training"); drei_(); c.tick(40); need(Guest(c, "mac").sees() and not w.conn and c.duty == (30, 0, 0, 30, 0), "im Training"); ok("Einstell-Modus geht auch mitten im Training, das Licht bleibt an")
def ansage(c):
    """Prozent aus der Lade-Durchsage, None = normale Werbung oder keine"""
    if not c.adv or c.ad[5:7] != b"\x0f\x18": return None
    P = c.sr[-2]; n = b"Firefly %d %%" % P; need(c.ad == bytes.fromhex("020106" "03030f18" "1115" "d0002d121e4b0fa4994eceb531f40579"), "Durchsage " + c.ad.hex())
    need(c.sr == bytes([len(n) + 1, 9]) + n + bytes.fromhex("09ffffff") + b"FFLY" + bytes([P, 1]) and c.address == ADDR0, f"Name {c.sr}"); return P
def pad(c, P=50, t=14): c.charging = True; c.volt = volt(P) + 22; c.tick(t * 32)
def weg(c, P=50, t=14): c.charging = False; c.volt = volt(P); c.tick(t * 32)
def fertig(c, m): m.write(c.h[2], b"\x30"); c.tick(20); jump(c, 130); c.tick(20)
def fahrten(m):
    """Liste der Fahrten: (Tag, Minute, Minuten, Last in 0,1 %h, Uhr, gedimmt, Startminute statt Uhrzeit)"""
    out = []
    for k in range(6):
        need(m.cmd(0x35, 4 + k), "Ansicht"); d = m.read(5); need(len(d) == 96 and d[:8] == b"RID1" + bytes([k, 66, 11, 0]), f"Kopf {d[:8]}")
        for i in range(11):
            t, at, n, l = struct.unpack_from("<4H", d, 8 + 8 * i)
            if n: out.append((t, at & 0x7FF, n, l, at >> 11 & 1, at >> 12 & 1, at >> 13 & 1))
            else: need(not (t or at or l), "leer"); out.append(None)
    voll = [x for x in out if x]; need(out[:len(voll)] == voll, "Luecke in der Liste"); need(not m.cmd(0x35, 10), "Ansicht zu gross"); return voll
def licht(c, sec):
    while sec > 0: jump(c, min(sec, 10) - .25); sec -= 10
def reserve_an(cfg_=None, v=None):
    c, p = start(); c.volt = volt(60); c.tick(14 * 32); m = setup(c); need(m.save(config(cfg_ or [mode(20, ring=20)], trigger=1)), "s"); m.write(c.h[2], b"\x30"); c.tick(20); c.btn(); c.tick(40); need(c.duty, "an"); c.volt = v or c.volt; return c
def t_reserve():
    """Akku-Reserve: langsam dunkler, bevor das Licht ausgeht"""
    an = reserve_an
    c = an(); c.tick(60 * 32); need(c.duty == (20, 0, 0, 20, 0) and c.var("dim") == 100, "genug Akku: volle Helligkeit")
    c.volt = 735; war = 100; zeit = 0                            # 8 %: bei 6 % je Stunde noch 30 min bis zum Abschalten, also halb so hell
    for k in range(80):
        c.tick(64); d = c.var("dim"); need(war - 2 <= d <= war, f"Sprung von {war} auf {d}"); war = d; need(c.duty == (20 * d // 100, 0, 0, 20 * d // 100, 0), f"{c.duty} bei {d}"); zeit += d == 100
    need(war == 50 and 10 <= zeit <= 22, f"Ziel {war}, volle Helligkeit noch {zeit * 2} s"); c.volt = 762; c.tick(60 * 32); need(c.var("dim") == 50 and c.duty == (10, 0, 0, 10, 0), "wird in der Fahrt nicht wieder heller"); ok("Halbe Stunde Rest: in kleinen Schritten auf die Haelfte, bleibt dann so")
    c.volt = 728; n = 0
    while c.var("light") and n < 90: c.tick(32); n += 1; d = c.var("dim"); tief = d if c.var("light") else tief
    need(tief == 30 and 30 <= n <= 75 and c.duty is None and c.var("bat_cut"), f"nach {n} s, zuletzt {tief}"); ok(f"Spannung an der Grenze: erst auf 30 %, nach {n} s ganz aus")
    c = an(v=729); n = 0
    while c.var("light") and n < 90: c.tick(32); n += 1; tief = c.var("dim") if c.var("light") else tief
    need(tief == 30 and 40 <= n <= 90, f"sofort leer: nach {n} s bei {tief}")
    c = an([mode(20, ring=20), mode(3)], 735); c.tick(100 * 32); d = c.var("dim"); need(d < 80, "dimmt"); c.btn(); c.tick(60 * 32); need(c.var("cur_mode") == 1 and c.var("dim") > d + 10 and c.duty[0] >= 2, f"sparsamer Modus {c.var('dim')}"); c.btn(); c.tick(20); need(not c.duty, "aus"); c.volt = volt(60); c.tick(200); c.btn(); c.tick(40)
    need(c.var("dim") == 100 and c.duty == (20, 0, 0, 20, 0), "naechstes Einschalten wieder voll"); ok("Sparsamer Modus wird wieder heller, neu eingeschaltet ist es voll hell")
    c = an(v=735); c.tick(100 * 32); d = c.var("dim"); need(d < 80, "dimmt"); c.charging = True; c.volt += 22; c.tick(60 * 32); need(c.var("dim") > d + 15, "am Lader wieder heller"); c.charging = False; c.tick(3 * 32)
    c = an([mode(1, ring=2)], 731); c.tick(200 * 32); need(c.var("dim") == 30 and c.duty == (1, 0, 0, 1, 0), f"schwaches Licht geht nie ganz aus {c.duty}"); c = an([mode(40, fx=(1, 0, 0, 0, 0))], 733); c.tick(150 * 32); w = {c.duty for _ in range(64) if c.tick() is None or 1}; need(len(w) == 2 and max(x[0] for x in w if x) < 40, f"Muster bleibt {w}"); ok("Laden, schwaches Licht und Blinkmuster")
    c = an(v=735); c.tick(100 * 32); need(c.duty[0] < 20, "dimmt"); m = setup(c); need(m.cmd(3, *mode(50)) and c.duty == (50, 0, 0, 0, 0), "Vorschau ungedimmt"); m.cmd(4); m.cmd(0x35, 0); lg = [x & 255 for x in struct.unpack("<24I", m.read(5))]; need(lg.count(23) == 1, f"Protokoll {lg}"); zwei(c); ok("Vorschau am Mac ist nicht gedimmt, im Protokoll steht es einmal")
def t_reserve_mehr():
    """Akku-Reserve: falsche Messwerte, staendig aus und an, Vorschau, Bootloader"""
    an = reserve_an
    c = an(); c.tick(60 * 32); c.volt = 728; c.tick(20 * 32); c.volt = volt(60); c.tick(90 * 32); need(c.var("dim") == 100, f"zwei falsche Messwerte {c.var('dim')}")
    c = an(v=728); c.tick(25 * 32); need(c.var("dim") < 100, "gleich am Anfang leer"); c.volt = volt(90); c.tick(260 * 32); need(c.var("dim") == 100, f"Akku ist doch gut {c.var('dim')}"); ok("Zwei schlechte Messwerte dimmen nicht, und bei gutem Akku wird es wieder voll hell")
    c = an(v=725); n = 0
    while not c.var("bat_cut") and n < 15: c.tick(16 * 32); c.btn(); c.tick(3 * 32); need(not c.var("light"), "aus"); c.btn(); n += 1
    need(c.var("bat_cut") and n < 15, "leer, trotz staendigem Aus und An"); ok(f"Leerer Akku und staendig aus und an: nach {n}-mal ist Schluss")
    c = an(); c.tick(60 * 32); m = setup(c); need(m.cmd(3, *mode(100, ring=40)), "Vorschau"); c.volt = 735; c.tick(60 * 32); m.cmd(4); c.volt = volt(60); c.tick(40 * 32); need(c.var("light") and c.var("dim") == 100 and c.duty == (20, 0, 0, 20, 0), f"nach heller Vorschau {c.duty} {c.var('dim')}"); ok("Helle Vorschau vom Mac dimmt das Licht dahinter nicht")
    c = an(v=735); c.tick(100 * 32); c.pressed = True; need(c.tick(5 * 32 + 150) == "BOOTLOADER" and c.gpregret == 0xB1, "5 s halten"); ok("5 s halten fuehrt auch gedimmt in den Bootloader")
def t_fahrten():
    """Fahrten: wann, wie lange, wie viel; auch ohne Uhrzeit und nach einem Neustart"""
    T0 = 1092 * 86400; H = 3600
    def neu(uhr=T0 + 7 * H + 30 * 60, modes=None, **k):
        c, p = start(**k); c.volt = volt(80); c.tick(14 * 32); m = setup(c); need(m.save(config(modes or [mode(20, ring=20)], trigger=1)), "s"); need(uhr is None or m.cmd(0x31, *struct.pack("<I", uhr)), "Uhr"); need(fahrten(m) == [], "anfangs leer"); m.write(c.h[2], b"\x30"); c.tick(20); return c
    def aus(c, sec): c.btn(); c.tick(8); need(not c.var("light"), "aus"); jump(c, sec); c.tick(40)
    c = neu(); jump(c, 600); c.btn(); licht(c, 12 * 60); aus(c, 400); m = setup(c); f = fahrten(m); need(len(f) == 1 and f[0][0] == 1092 and f[0][1] in (460, 461) and f[0][2] in (12, 13) and 78 <= f[0][3] <= 88 and f[0][4:] == (0, 0, 0), f"{f}"); m.write(c.h[2], b"\x30"); c.tick(20); ok(f"Eine Fahrt: 7:{f[0][1] - 420} Uhr, {f[0][2]} min, {f[0][3] / 10} %h")
    c.btn(); licht(c, 5 * 60); aus(c, 240); c.btn(); licht(c, 5 * 60); aus(c, 400); c.btn(); licht(c, 4 * 60); aus(c, 400); c.btn(); licht(c, 100); aus(c, 400); m = setup(c); f = fahrten(m); need([x[2] for x in f] in ([4, 10, 12], [4, 10, 13], [4, 11, 12], [4, 11, 13]) and f[0][1] > f[1][1] > f[2][1], f"Pause und Test: {f}"); m.write(c.h[2], b"\x30"); c.tick(20); ok("4 min Pause gehoert dazu, 7 min nicht, unter 3 min zaehlt nicht")
    c.btn(); licht(c, 6 * 60); m = setup(c); g = fahrten(m); need(len(g) == 4 and g[0][2] in (6, 7) and g[1:] == f, f"laufende Fahrt steht sofort da {g}"); c.tick(20); alt = dict(c.flash); m.write(c.h[2], b"\x02\x00\x00"); c.tick(40)
    d = CPU(); d.flash = dict(c.flash); d.boot(); Phone(d); d.volt = volt(80); d.tick(3); m = setup(d); need(fahrten(m) == g and m.read(4)[1] == 1, "nach dem Neustart noch da"); ok("Beim Verbinden steht die letzte Fahrt sofort da und bleibt nach einem Neustart")
    d = CPU(); d.flash = {a: (b if a - BOND < 256 else 0xFF) for a, b in c.flash.items()}; d.boot(); Phone(d); d.tick(3); m = setup(d); need(fahrten(m) == [] and m.read(4)[1] == 1 and m.read(4)[8] == 20, "Speicher von Firmware 13"); d = CPU(); d.flash = dict(c.flash); d.flash[BOND + 300] ^= 4; d.boot(); Phone(d); d.tick(3); m = setup(d); need(fahrten(m) == [] and m.read(4)[8] == 20, "kaputte Liste"); ok("Update von Firmware 13: Einstellungen bleiben, Liste faengt leer an")
    c = neu(None); jump(c, 1200); c.btn(); licht(c, 300); aus(c, 400); c.btn(); licht(c, 480); m = setup(c); f = fahrten(m); need(len(f) == 2 and all(x[6] for x in f), f"ohne Uhrzeit {f}"); m.cmd(2, 0, 0); c.tick(40); d = CPU(); d.flash = dict(c.flash)
    now = T0 + 86400 + 60 * 60; sek = c.rd(SYM["ticks"]) // 32; need(m.cmd(0x31, *struct.pack("<I", now)), "Uhr"); g = fahrten(m); need(all(x[0] == 1093 - (x[1] > 100) and not x[6] and x[2:6] == y[2:6] for x, y in zip(g, f)), f"nachgetragen {g}"); soll_ = [divmod((now - sek) // 60 + x[0] * 0 + y, 1440) for x, y in zip(f, [x[0] for x in f])]; need(all(abs(x[0] * 1440 + x[1] - (a * 1440 + b)) <= 1 for x, (a, b) in zip(g, soll_)), f"{g} {soll_}")
    d.boot(); Phone(d); d.tick(3); m = setup(d); h = fahrten(m); need([x[:2] + x[6:] for x in h] == [(0, 0, 0)] * 2 and [x[2] for x in h] == [x[2] for x in f], f"Zeit unbekannt {h}"); need(m.cmd(0x31, *struct.pack("<I", now)) and fahrten(m) == h, "bleibt unbekannt"); ok("Ohne Uhrzeit: wird beim Verbinden nachgetragen, nach einem Neustart ehrlich unbekannt")
    c = neu(); jump(c, 130); c.tick(20); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(20); need(c.duty, "Uhr schaltet ein"); licht(c, 420); w.drop(); licht(c, 40); c.tick(20); need(not c.var("light"), "Uhr aus"); jump(c, 330); c.tick(40); m = setup(c); f = fahrten(m); need(len(f) == 1 and f[0][4] == 1 and f[0][2] in (7, 8), f"Uhr {f}"); need(m.cmd(2, 1, 0) and c.duty, "Licht vom Mac"); licht(c, 400); need(m.cmd(2, 0, 0) and fahrten(m) == f, "Licht vom Mac ist keine Fahrt"); ok("Rad-Training der Uhr ist markiert, Licht vom Mac aus zaehlt nicht")
    c = neu(); c.btn(); licht(c, 200); c.volt = 735; c.tick(80 * 32); licht(c, 100); need(c.var("dim") < 100, "dimmt"); [c.btn() for _ in range(5)]; c.tick(80); need(c.var("asleep"), "ganz aus"); c.volt = volt(60); d = CPU(); d.flash = dict(c.flash); d.boot(); Phone(d); d.volt = volt(60); d.tick(3); m = setup(d); f = fahrten(m); need(len(f) == 1 and f[0][:2] != (0, 0), f"beim Ausschalten gesichert {f}"); m = setup(c); need(fahrten(m) == f, "gleich nach dem Aufwecken"); need(len(f) == 1 and f[0][5] == 1 and f[0][2] in (6, 7), f"gedimmt {f}"); ok("Ganz aus beendet die Fahrt, gedimmt ist markiert")
    c = neu(T0 + 23 * H + 50 * 60)
    for k in range(70): c.wr(SYM["t_use"], c.rd(SYM["ticks"])); c.btn(); jump(c, 60 * (3 + k % 5) + 5); aus(c, 400)
    m = setup(c); f = fahrten(m); need(len(f) == 66 and [x[2] for x in f] == [3 + k % 5 for k in range(69, 3, -1)] and all(a[0] * 1440 + a[1] > b[0] * 1440 + b[1] for a, b in zip(f, f[1:])) and f[0][0] >= 1093, f"{len(f)} {f[:4]}"); ok("70 Fahrten ueber Mitternacht: die neuesten 66, neueste zuerst")
def t_koppeln():
    """Knopf "iPhone koppeln" in der App"""
    def neu(trig=1, **k):
        c, p = start(); c.volt = volt(60); c.tick(14 * 32); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(40); m = setup(c); need(m.save(config([mode(30)], trigger=trig, **k)), "s"); return c, p, m
    def knopf(c, m): need(not m.cmd(0x37, 1) and m.conn, "falsche Laenge"); m.write(c.h[2], b"\x37"); c.tick(12); need(not m.conn, "Mac getrennt")
    def farbe(c): return {c.led() for _ in range(64) if c.tick()}
    c, p, m = neu(); knopf(c, m); q = Phone(c); w = Guest(c, "uhr"); need(q.sees() and not w.sees(), "sofort bereit, ohne Pad"); need(farbe(c) == {"", "BR"}, f"violett {farbe(c)}")
    q.connect(); need(q.pair(), "neues iPhone trotz alter Kopplung"); q.finish(); need(farbe(c) == {"G"}, "gruen"); need(abs(q.level() - 60) <= 2, "Akku"); q.note(5, "Firefly an"); c.tick(40); need(not c.duty, "kein Licht durch Mitteilung"); c.tick(25 * 32); need(not q.conn and w.sees(), "danach wieder die Uhr")
    pad(c, 60); jump(c, 121); c.tick(20); need(not p.resume(), "altes iPhone vergessen"); p.drop(); c.tick(20); need(q.resume(), "neues bleibt"); ok("Ohne Pad: sofort koppeln, Akku lesen, dann zurueck zur Uhr")
    c, p, m = neu(); c.charging = True; c.volt = volt(60) + 22; c.tick(12 * 32); knopf(c, m); q = Phone(c); need(q.sees(), "am Lader sofort"); q.connect(); need(q.pair(), "k"); q.finish(); [jump(c, 11) for _ in range(30)]; c.tick(20); need(q.conn and not q.kicks and q.level(), "bleibt verbunden"); weg(c, 60); need(not q.conn and Guest(c, "uhr").sees(), "abgenommen: Uhr"); ok("Auf dem Pad: sofort koppeln und verbunden bleiben, auch nach den 3 min")
    c, p, m = neu(); knopf(c, m); jump(c, 170); c.tick(20); need(Phone(c).sees(), "nach 170 s offen"); jump(c, 12); c.tick(20); need(Guest(c, "uhr").sees(), "nach 3 min zu"); need(farbe(c) <= {"", "B"}, "nicht mehr violett"); pad(c, 60); jump(c, 121); c.tick(20); q = Phone(c); q.connect(); need(not q.pair() and q.refused, "Fremder"); q.drop(); c.tick(20); need(p.resume(), "alte Kopplung gilt weiter"); ok("Nach 3 min zu, ohne neues iPhone bleibt die alte Kopplung")
    c, p, m = neu(); knopf(c, m); c.btn(); c.tick(12); need(c.duty == (30, 0, 0, 0, 0) and Guest(c, "uhr").sees(), "Taste bricht ab"); c, p, m = neu(); knopf(c, m); m = setup(c); need(m.conn and m.cmd(0x35, 0), "Einstell-Modus geht vor"); m.write(c.h[2], b"\x30"); c.tick(20); need(Guest(c, "uhr").sees(), "danach Uhr"); c, p, m = neu(); knopf(c, m)
    for _ in range(5): c.btn()
    c.tick(80); need(not c.adv and not c.out >> 27 & 1, "ganz aus"); c, p, m = neu(); knopf(c, m); q = Phone(c); q.connect(); c.pressed = True; r_ = c.tick(5 * 32 + 150); need(r_ == "BOOTLOADER" and c.gpregret == 0xB1, "5 s halten"); ok("Taste, Einstell-Modus, Ganz-aus und Bootloader gehen vor")
    c, p, m = neu(days=1, von=2, bis=3); need(m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Uhr"); m.write(c.h[2], b"\x30"); jump(c, 700); c.tick(40); need(not c.out >> 27 & 1, "Ruhe"); m = setup(c)
    for _ in range(13): jump(c, 50); need(m.cmd(0x35, 0), "bleibt verbunden")
    knopf(c, m); jump(c, 150); c.tick(10); q = Phone(c); q.connect(); need(q.pair(), "Ruhezeit"); q.finish(); c.tick(40); need(q.level(), "Akku"); jump(c, 700); c.tick(80); need(not q.conn and not c.adv and not c.out >> 27 & 1, "wieder Ruhe"); ok("Geht auch in der Ruhezeit")
    c, p, m = neu(trig=0); knopf(c, m); q = Phone(c); q.connect(); need(q.pair(), "k"); q.finish(); c.tick(30 * 32); need(q.conn and not q.kicks, "bleibt"); q.note(6, "Firefly an"); c.tick(20); need(c.duty, "Mitteilung"); ok("iPhone als Ausloeser: neues iPhone bleibt verbunden und schaltet")
    c, p, m = neu(); knopf(c, m); q = Phone(c); q.connect(); c.tick(62 * 32); need(not q.conn and q.kicks == 1, "ohne Koppeln nach 60 s getrennt"); need(q.sees(), "wieder sichtbar"); q.connect(); need(q.pair(), "zweiter Versuch"); q.finish(); need(q.level(), "k"); q.drop(); c.tick(20); need(q.sees(), "noch da"); x = Phone(c); x.connect(); need(not x.pair() and x.refused, "nach dem Koppeln darf kein zweites"); ok("Zweiter Versuch geht, nach dem Erfolg ist sofort zu")
    c, p, m = neu(); knopf(c, m); need(p.resume(), "altes iPhone meldet sich"); need(farbe(c) == {"G"}, "schon gekoppelt: gruen"); p.drop(); c.tick(20); need(farbe(c) == {"", "BR"}, "wieder violett"); q = Phone(c); q.connect(); need(q.pair(), "neues iPhone darf noch"); q.finish(); need(farbe(c) == {"G"} and q.level(), "k"); ok("Altes iPhone meldet sich zuerst: das Fenster bleibt fuer das neue offen")
    c, p, m = neu(); knopf(c, m); q = Phone(c); q.connect(); need(q.pair(), "k"); q.secure(); c.tick(20); need(farbe(c) == {"", "BR"}, "noch nicht gruen"); q.drop(); c.tick(20); q.connect(); need(q.pair(), "zweiter Versuch"); q.finish(); need(farbe(c) == {"G"}, "gruen"); ok("Abbruch mitten im Koppeln: nicht gruen, zweiter Versuch geht")
    c, p, m = neu(); knopf(c, m); jump(c, 172); q = Phone(c); q.connect(); need(q.pair(), "k"); jump(c, 15); c.tick(20); need(q.conn and not q.kicks, "nicht mittendrin trennen"); q.finish(); need(farbe(c) == {"G"} and q.level(), "zu Ende gekoppelt"); c.tick(25 * 32); need(Guest(c, "uhr").sees(), "Uhr")
    c, p, m = neu(); knopf(c, m); jump(c, 172); q = Phone(c); q.connect(); c.tick(62 * 32); need(not q.conn and q.kicks == 1 and Guest(c, "uhr").sees(), "ohne Koppeln trotzdem zu"); ok("Kurz vor Schluss verbunden: darf zu Ende koppeln, sonst ist nach 60 s zu")
def t_iphone():
    """Akkudienst: auf dem Pad gehoert sie dem iPhone, sonst der Uhr"""
    c, p = start(); m = setup(c); need(m.save(config([mode(30)], trigger=1)), "speichern"); fertig(c, m); w = Guest(c, "uhr"); need(w.sees() and not p.sees(), "ohne Pad nur die Uhr")
    pad(c, 40); need(ansage(c) and p.sees() and not w.sees(), "Pad: iPhone sieht sie"); p.connect(); need(p.pair(), "koppeln"); p.finish(); need(abs(p.level() - 40) <= 2, f"Akku {p.level()}")
    p.abo()
    for P in (50, 60, 70):
        c.volt = volt(P) + 22
        for _ in range(7): jump(c, 11)
    need(p.conn and abs(p.akku[-1] - 70) <= 2 and p.akku == sorted(p.akku) and p.level() == p.akku[-1], f"gemeldet {p.akku}"); ok("Uhr als Ausloeser: auf dem Pad koppelt das iPhone, liest den Akku und bekommt Aenderungen")
    c.tick(12 * 32); [p.note(k, "Firefly an") for k in range(3)]; c.tick(64); need(not c.duty and p.nreq == 0, "Mitteilung darf nichts tun"); ok("Mitteilungen werden dabei nicht gelesen und schalten kein Licht")
    k = p.kicks; weg(c, 70); need(not p.conn and p.kicks == k + 1 and w.sees(), "abgenommen: wieder die Uhr"); w.connect(); w.sub(0x2A5B); need(c.duty == (30, 0, 0, 0, 0), "Training"); pad(c, 70, 30); need(w.conn and c.duty, "Training auf dem Pad bleibt"); c.btn(); c.tick(20); need(not c.duty, "Licht aus"); [jump(c, 11) for _ in range(14)]; c.tick(20); need(w.conn, "Training ohne Licht bleibt"); w.sub(0x2A5B, 0); w.drop(); c.tick(45 * 32); need(p.sees(), "danach iPhone"); ok("Abgenommen gehoert sie der Uhr, ein Training wird nie unterbrochen")
    jump(c, 300); c.tick(12 * 32); n = len(p.akku); need(p.resume() and p.level() and 0x2A19 in p.gsub and len(p.akku) == n + 1 and p.akku[-1] == p.level(), "Abo gilt weiter, Stand kommt sofort"); c.volt = volt(80) + 22
    for _ in range(7): jump(c, 11)
    need(abs(p.akku[-1] - 80) <= 2, "meldet weiter"); p.drop(); c.tick(20)
    def fremd(): q = Phone(c); q.connect(); g = bool(q.pair()); need(g or q.refused == 1, "abgelehnt"); return q, g
    q, g = fremd(); need(not g, "Fremder"); q.drop(); weg(c, 80); pad(c, 80); q, g = fremd(); need(not g, "neu auflegen allein reicht nicht"); q.drop(); c.btn(); c.tick(4); c.btn(); c.tick(40); need(not p.sees(), "Pause nach der Taste"); jump(c, 122); c.tick(12 * 32); need(p.sees() and not c.duty, "2 min spaeter"); q, g = fremd(); need(g, "neu koppeln nach der Taste"); q.finish(); need(not q.gsub, "neues iPhone ohne altes Abo"); q.drop(); c.tick(20); need(q.resume() and not q.gsub, "altes Abo vergessen"); q.drop(); jump(c, 245); c.tick(20); x, g = fremd(); need(not g, "Fenster wieder zu"); x.drop(); c.tick(20); need(q.resume(), "q bleibt gekoppelt"); ok("Wiederverbinden mit altem Abo geht, neu koppeln nur nach der Taste")
    c.btn(); c.tick(10); need(c.duty and not q.conn and w.sees(), "Taste: Licht, Uhr"); c.tick(20); c.btn(); c.tick(20); jump(c, 125); c.tick(20); need(q.resume(), "danach wieder iPhone"); m = None
    c.btn(80); c.tick(20); mm = Guest(c, "mac"); need(mm.sees() and not q.conn, "Einstell-Modus"); mm.connect(); mm.sub(3); mm.write(c.h[2], b"\x36"); c.tick(80); need(not c.adv and not c.out >> 27 & 1, "ganz aus: kein Funk"); ok("Taste, Einstell-Modus und Ganz-aus trennen das iPhone")
    # Ruhezeit
    c, p = start(); m = setup(c); need(m.save(config([mode(20)], trigger=1, days=1, von=2, bis=3)) and m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Zeiten"); m.write(c.h[2], b"\x30"); jump(c, 700); c.tick(40); need(not c.out >> 27 & 1 and not c.adv, "Ruhe"); pad(c, 50, 16); need(p.sees(), "Ruhe, Pad"); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(30 * 32); need(p.conn and p.level(), "bleibt verbunden"); weg(c); need(not p.conn and not c.adv and not c.out >> 27 & 1, "wieder Ruhe"); ok("Geht auch in der Ruhezeit, danach wieder Ruhe")
    # iPhone als Ausloeser
    c, p = start(); c.volt = volt(60); c.tick(14 * 32); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(12 * 32); need(abs(p.level() - 60) <= 2, "Akku auch ohne Pad"); k = p.kicks; pad(c, 60); need(p.conn and p.kicks == k, "bleibt verbunden"); p.note(9, "Firefly an"); c.tick(20); need(c.duty, "Mitteilung schaltet"); p.note(10, "Firefly aus"); c.tick(20); weg(c); need(p.conn and p.kicks == k and not c.duty, "bleibt verbunden"); ok("iPhone als Ausloeser: dauernd verbunden, Akku immer lesbar, Mitteilungen gehen weiter")
    m = setup(c); need(m.save(config([mode(20)], trigger=0, days=1, von=2, bis=3)) and m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Zeiten"); m.write(c.h[2], b"\x30"); jump(c, 700); c.tick(40); pad(c, 50, 16); need(p.resume(), "Ruhe, Pad"); c.tick(12 * 32); p.note(20, "Firefly an", date="20261228T150000"); c.tick(40); need(not c.duty, "Ruhezeit: kein Licht"); need(p.nreq, "gelesen"); m = None
    need(c.rd(SYM["store"] + 76 + 5, 1) == 3, "Platz der Zeiten"); c.wr(SYM["store"] + 76 + 5, 1, 1); c.tick(8); need(c.var("awake"), "wach"); c.tick(12 * 32); p.drop(); c.tick(20); need(p.resume(), "neu verbunden"); c.tick(12 * 32); p.note(20, "Firefly an", date="20261228T150000", flags=4); c.tick(64); need(not c.duty, "alte Mitteilung aus der Ruhe schaltet nicht"); p.note(21, "Firefly an", date="20261229T150000"); c.tick(40); need(c.duty, "neue schaltet"); ok("Ruhezeit auf dem Pad: verbunden, aber kein Licht")
    # Dienst laesst sich nicht anlegen
    c = CPU(); c.kein_akku = True; c.boot(); p = Phone(c); c.tick(40); need(c.adv and not c.resets, "startet trotzdem"); p.connect(); need(p.pair(), "k"); p.finish(); pad(c, 50); need(p.conn and not c.resets, "laeuft"); c.btn(); need(c.duty, "Licht geht"); ok("Ohne Akkudienst laeuft alles andere weiter")
def t_ansage():
    """Akkustand beim Laden fuer alle in der Naehe, ohne Kopplung"""
    for trig in (0, 1):
        c, p = start(); c.volt = volt(8); m = setup(c); need(m.save(config([mode(20)], trigger=trig)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(20); normal = c.ad; need(c.adv and ansage(c) is None, "ohne Lader normal")
        jump(c, 130); c.tick(12 * 32); c.charging = True; c.volt = volt(8) + 22; c.tick(25 * 32); need(abs((ansage(c) or 0) - 8) <= 2, f"auflegen {ansage(c)}"); alt = 0
        for P in list(range(10, 101, 9)) + [100]:
            c.volt = min(volt(P), 874) + 22
            for _ in range(7): jump(c, 11)
            c.tick(8); a = ansage(c); need(a is not None and abs(a - P) <= 3 and a >= alt and a == m_(c), f"{P} %: {a}"); alt = a
        c.charging = False; c.volt = volt(99); c.tick(12 * 32); need(c.adv and ansage(c) is None and c.ad == normal, "abgenommen: normale Werbung")
        c.charging = True; c.volt += 22; c.tick(12 * 32); need(ansage(c), "wieder da"); c.btn(); c.tick(8); need(c.adv and c.ad == normal and c.duty, "Taste: Licht und normale Werbung"); c.tick(20); c.btn(); c.tick(20); need(ansage(c) is None and c.ad == normal, "2 min nach der Taste normal"); jump(c, 121); c.tick(12); need(ansage(c), "danach Durchsage")
        c.btn(); jump(c, 130); c.tick(40); need(c.duty and c.adv and c.ad == normal, "Licht an: nie Durchsage"); c.btn(); c.tick(20); jump(c, 121); c.tick(12); need(ansage(c), "Licht aus: Durchsage")
        m = setup(c); need(m.conn and m.read(4), "Einstell-Modus geht am Lader"); m.write(c.h[2], b"\x30"); c.tick(20); need(c.adv and c.ad == normal, "danach normal"); jump(c, 121); c.tick(12); need(ansage(c), "wieder Durchsage")
        for _ in range(5): c.btn()
        c.tick(80); need(not c.adv, "ganz aus: kein Funk")
    ok("Durchsage beim Laden: Prozent und Name stimmen, Taste, Einstell-Modus und Ganz-aus gehen vor")
    c, p = start(); m = setup(c); need(m.save(config([mode(30)], trigger=1)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(8); jump(c, 121); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); need(c.duty, "Training"); c.charging = True; c.tick(24 * 32); need(w.conn and c.duty == (30, 0, 0, 0, 0), "Training bleibt"); w.sub(0x2A5B, 0); w.drop(); c.tick(40 * 32); need(ansage(c), "nach dem Training Durchsage"); c.charging = False; c.tick(12 * 32); need(Guest(c, "uhr").sees(), "Uhr findet sie danach wieder"); ok("Laufendes Training wird nicht gestoert, die Uhr findet sie nach dem Laden wieder")
def m_(c): return proz(c.rd(SYM["bat_v"]))
def t_laden():
    """Auflegen zeigt einmal den Stand, danach zeigt die Status-LED die Stufe"""
    A5 = (5, 5, 5, 5, 5)
    def lege(c, P): c.volt = volt(P) + 22; c.charging = True
    def stufe(P): return "R" if P < 30 else "GR" if P < 80 else "G"
    def pruef(c, P, t):
        f = [None] * 0
        for _ in range(128): c.tick(); f.append(c.led())
        an = [x for x in f if x]; need(set(an) == {stufe(P)} and c.duty is None, f"{t} {P} %: {set(f)} {c.duty}"); need(len(an) == 128 if P >= 95 else 60 <= len(an) <= 68, f"{t} {P} %: {len(an)} von 128 an")
    for P in (5, 20, 28, 32, 50, 77, 82, 93, 96, 100):
        c, p = start(); c.volt = volt(P); c.tick(14 * 32); lege(c, P); any(c.var("show") for _ in range(12 * 32) if c.tick()); need(c.var("show") == 1, f"{P} %: Anzeige beim Auflegen"); b = blinks(c); need(len(b) in {max(1, (P + k + 5) // 10) for k in (-1, 0, 1)} and all(x[0] == A5 for x in b), f"{P} %: {len(b)} mal"); c.tick(8)
        P_ = c.rd(SYM["bat_v"]); P_ = proz(P_); need(abs(P_ - P) <= 2, f"{P_} statt {P}"); pruef(c, P_, "wach")
        for _ in range(3): c.charging = False; c.tick(11 * 32); c.charging = True; c.tick(11 * 32); need(not c.var("show"), "Wackeln zeigt nicht neu")
        c.charging = False; c.volt = volt(P); c.tick(14 * 32); need(set(c.flashes(200)) <= {".", "B"} and not c.var("show"), "abgenommen: wie vorher")
    ok("Ladepad: einmal der Akkustand, danach rot, gelb, gruen, ab 95 % dauernd gruen")
    c, p = start(); c.volt = volt(25); c.tick(14 * 32); lege(c, 25); c.tick(20 * 32); gesehen = []
    for P in range(25, 101, 5):
        c.volt = volt(P) + 22
        for _ in range(7): jump(c, 11)
        c.tick(8); f = {c.led() for _ in range(70) if c.tick()} - {""}; need(len(f) == 1, f"{f}"); gesehen += [x for x in f if not gesehen or gesehen[-1] != x]
    need(gesehen == ["R", "GR", "G"], f"Reihenfolge {gesehen}"); ok("Waehrend des Ladens wechselt die Farbe der Reihe nach")
    # Ruhezeit: Versorgung und LED an, aber kein Funk
    c, p = start(); c.volt = volt(50); c.tick(14 * 32); m = setup(c); need(m.save(config([mode(20)], trigger=1, days=1, von=2, bis=3)) and m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Zeiten"); m.write(c.h[2], b"\x30"); jump(c, 700); c.tick(40); need(not c.out >> 27 & 1 and not c.adv, "Ruhe")
    lege(c, 50); any(c.var("show") for _ in range(16 * 32) if c.tick()); need(c.var("show") == 1, "Ruhe: Anzeige"); blinks(c); c.tick(40); pruef(c, 50, "Ruhe"); need(ansage(c) and c.out >> 27 & 1, "Ruhe: nur die Durchsage"); c.charging = False; c.volt = volt(50); c.tick(14 * 32); need(not c.out >> 27 & 1 and not c.led() and not c.adv, "abgenommen: wieder Ruhe")
    ok("Geht auch in der Ruhezeit, dabei nur die Durchsage")
    # Pin luegt, solange die Versorgung aus ist: hoechstens einmal pro Stunde wecken
    rest_ = 3600 * 32 - c.rd(SYM["hist_acc"]); need(rest_ > 9000, "Zeitpunkt"); jump(c, 3600 * 0.2); an = 0; alt = 0
    for _ in range(60 * 32): c.charging = not c.out >> 27 & 1; c.tick(); v = c.out >> 27 & 1; an += v and not alt; alt = v
    need(an <= 2, f"{an} mal geweckt"); c.charging = False; c.tick(80); ok("Falscher Ladepin weckt nicht dauernd")
    for auf, ab in ((8, 13), (5, 4), (6, 3)):
        c, p = start(); c.volt = volt(50); c.tick(14 * 32); m = setup(c); need(m.save(config([mode(20)], trigger=1, days=1, von=2, bis=3)) and m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Zeiten"); m.write(c.h[2], b"\x30"); jump(c, 700); c.tick(40)
        lege(c, 50); c.tick(auf * 32); c.charging = False; c.volt = volt(50); c.tick(ab * 32); lege(c, 50); c.tick(20 * 32); need(ansage(c), f"kurz abgenommen {auf}/{ab}"); [jump(c, 11) for _ in range(30)]; need(ansage(c), f"nach 5 min {auf}/{ab}")
    ok("Kurz abgenommen und wieder aufgelegt: Anzeige und Durchsage kommen sofort wieder")
    # Licht, Einstell-Modus und Tasten gehen vor
    c, p = start(); c.volt = volt(60); c.btn(); c.tick(40); d = c.duty; lege(c, 60); need(not any(c.var("show") or c.duty != d for _ in range(24 * 32) if c.tick()), "Licht bleibt"); c.tick(10); c.btn(); c.tick(20)
    while c.var("light"): c.btn(); c.tick(20)
    c, p = start(); c.volt = volt(60); lege(c, 60); m = setup(c); c.tick(12 * 32); need(not c.var("show") and c.led() in ("BG",) and m.conn, "Einstell-Modus geht vor " + c.led()); need(m.status()[3] >> 0 is not None and m.cmd(0x35, 2), "Befehle gehen")
    c, p = start(); lege(c, 60); c.tick(30 * 32); c.btn(); need(c.duty, "Taste geht am Lader"); c.pressed = True; r_ = c.tick(5 * 32 + 150); need(r_ == "BOOTLOADER" and c.gpregret == 0xB1, "5 s halten am Lader")
    c, p = start(); lege(c, 60); c.tick(30 * 32)
    for _ in range(5): c.btn()
    c.tick(60); need(set(c.flashes(400)) == {"."} and not c.out >> 27 & 1 and not c.adv, "ganz aus auf dem Lader bleibt dunkel"); jump(c, (3600 * 32 - c.rd(SYM["hist_acc"]) - 40) / 32); need(set(c.flashes(120)) == {"."}, "stuendliche Messung bleibt dunkel")
    ok("Licht, Einstell-Modus, Taste, Bootloader und Ganz-aus gehen vor")
def t_aus():
    """Ganz aus: fuenfmal schnell oder Befehl 0x36"""
    def fuenf(c, k=5):
        for _ in range(k): c.btn()
    def still(c, t="aus"):
        r = 3600 * 32 - c.rd(SYM["hist_acc"])
        if r < 800: c.tick(r + 40)           # die stuendliche Messung ist gewollt
        need(c.duty is None and not c.adv and not c.out >> 27 & 1 and set(c.flashes(300)) == {"."}, f"{t}: Licht {c.duty}, Funk {c.adv}, Versorgung {c.out >> 27 & 1}"); a = c.adc_n; c.svcs.clear(); c.tick(400); need(c.adc_n == a and c.svcs <= {0x48, 0x52, 0x61}, f"{t}: macht noch etwas {c.svcs}")
    c, p = start(); m = setup(c); need(m.save(config([mode(20), mode(0, 30, 30)], trigger=1)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(20); c.btn(); c.tick(20); fuenf(c); b = [c.duty]
    for _ in range(45): c.tick(); b.append(c.duty)
    r_ = [x[3] for x in b if x]; need(r_ and max(r_) <= 10 and r_ == sorted(r_, reverse=True) and all(sum(x) == x[3] for x in b if x) and len(r_) >= 25, f"Zeichen {b}"); c.tick(10); still(c); ok("Fuenfmal schnell: roter Ring geht langsam aus, dann kein Funk, keine LED, Versorgung ab")
    jump(c, 5 * 86400); still(c, "nach 5 Tagen"); w = Guest(c, "uhr"); need(not w.sees(), "Uhr sieht sie"); c.btn(); need(c.duty == (20, 0, 0, 0, 0), "Taste: Licht an"); c.tick(4); need(w.sees() and c.out >> 27 & 1, "hoert wieder zu"); c.tick(20); c.btn(); c.tick(20); c.btn(); need(c.duty is None, "Licht aus"); jump(c, 3600); need(c.adv, "danach normal"); ok("Auch nach Tagen aus; ein Druck: Licht an und die Uhr geht wieder")
    for k in (6, 7, 9): c, p = start(); fuenf(c, k); c.tick(60); still(c, f"{k} mal")
    c, p = start(); c.btn(); c.tick(20); d = c.duty; fuenf(c, 4); c.tick(60); need(not c.var("show") and c.duty == d and not c.var("asleep") and c.var("want_role") != 2, "viermal: nichts"); ok("Zu oft gedrueckt bleibt aus, viermal aendert nichts")
    c, p = start(); fuenf(c); c.tick(60); jump(c, 100); zwei(c); b = blinks(c); need(len(b) == 10, f"Akku aus dem Ganz-aus {b}"); c.tick(12); still(c, "nach der Akku-Anzeige"); zwei(c); c.tick(60); c.btn(); c.tick(12); still(c, "Anzeige abgebrochen"); ok("Akku-Anzeige geht auch ganz aus, danach wieder aus")
    c, p = start(); fuenf(c); c.tick(200); c.charging = True; c.tick(20); c.charging = False; c.tick(80); still(c, "Wackeln"); c.charging = True; c.tick(70); need(c.adv and c.out >> 27 & 1 and c.duty is None, "Ladepad weckt"); fuenf(c); c.tick(400); still(c, "auf dem Ladepad aus"); c.charging = False; c.tick(80); c.charging = True; c.tick(70); need(c.adv, "neu aufgelegt"); ok("Ladepad weckt sie, auf dem Ladepad ausgeschaltet bleibt sie aus")
    c, p = start(); fuenf(c); c.tick(60); m = setup(c); need(m.status()[1] == 14 and not c.var("asleep"), "Einstell-Modus"); need(not m.cmd(0x36, 1) and m.conn and m.cmd(0x31, *struct.pack("<I", 86400 * 1000 + 36000)), "falscher Befehl"); cfg_ = m.read(4); m.cmd(3, *mode(50)); need(c.duty, "Vorschau"); spaet(c, m, b"\x36", b"\x03" + mode(50)); c.tick(80); need(not m.conn, "getrennt"); still(c, "vom Mac aus"); jump(c, 40 * 86400); still(c, "40 Tage"); m = setup(c); need(m.read(4) == cfg_ and m.status()[14] == 1, "Einstellungen und Uhrzeit bleiben"); ok("Ausschalten vom Mac, Einstellungen und Uhrzeit bleiben")
    c, p = start(); m = setup(c); need(m.save(config([mode(30)], trigger=1)), "speichern"); m.write(c.h[2], b"\x30"); c.tick(8); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); need(c.duty, "Training"); fuenf(c); c.tick(70); need(not w.conn, "Uhr getrennt"); c.tick(40 * 32); still(c, "im Training"); c.btn(); need(c.duty, "wieder an"); c.tick(35 * 32); need(c.duty, "bleibt an"); ok("Geht auch mitten im Training")
    c, p = paired(); c.tick(330); fuenf(c); p.note(2, "Kurzbefehle", "Firefly an") if p.conn else 0; c.tick(80); need(c.var("light") == 0 and not p.conn, "iPhone schaltet nicht ein"); still(c, "iPhone"); c.btn(); c.tick(4); need(p.resume(), "iPhone wieder da"); ok("Das iPhone kann sie auch nicht einschalten, danach verbindet es wieder")
    c, p = start(); fuenf(c); c.tick(60); c.pressed = True; r_ = c.tick(5 * 32 + 150); need(r_ == "BOOTLOADER" and c.gpregret == 0xB1, "5 s halten"); ok("5 s halten geht auch ganz aus -> Bootloader")
    c, p = start(); fuenf(c); c.tick(60); jump(c, 89 * 86400); still(c, "89 Tage"); jump(c, 86400); need(c.tick(150) == "BOOTLOADER" and c.gpregret == 0xB1, "Zeitlimit"); c, p = start(); fuenf(c); c.tick(200); jump(c, 60 * 86400); c.charging = True; need(c.tick(150) == "ok" and c.adv and not c.var("quit"), "Ladepad nach 60 Tagen"); jump(c, 29 * 86400); need(not c.var("quit"), "zu frueh"); jump(c, 2 * 86400); need(c.tick(150) == "BOOTLOADER", "danach 30 Tage"); ok("Zeitlimit ganz aus 90 Tage, sonst weiter 30")
    c, p = start(); fuenf(c); c.tick(60); c.rom[SYM["app_poll"] - BASE:SYM["app_poll"] - BASE + 2] = b"\xfe\xe7"; c.cache.clear(); need(c.tick(140) == "BOOTLOADER", "Haenger"); ok("Haengt das Programm im Ganz-aus -> Bootloader")
def verbrauch(m):
    need(m.cmd(0x35, 1), "Verbrauch"); b = m.read(5); need(len(b) == 96 and b[:4] == b"USE1", "Kennung"); k = struct.unpack("<HBBHHHBB", b[4:16]); return dict(zip("rate need mode min tmin tload sure since".split(), k)), [struct.unpack_from("<HHHBB", b, 16 + 8 * i) for i in range(10)]
def t_lernen():
    """Zufaellige Wochen; Vorhersage gegen eine eigene Rechnung in Python"""
    rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1); n = 0
    for runde in range(4):
        c, p = start(); M1, M2 = mode(20, ring=20), mode(0, 30, 30, 30); m = setup(c); need(m.save(config([M1, M2], trigger=1)), "speichern"); d0 = 1092 + rnd.randrange(7); need(m.cmd(0x31, *struct.pack("<I", d0 * 86400 + 6 * 3600)), "Uhr"); t0 = c.rd(SYM["ticks"]); now = lambda: d0 * 86400 + 6 * 3600 + (c.rd(SYM["ticks"]) - t0) / 32
        m.write(c.h[2], b"\x30"); c.tick(8); hist = {}; art = runde % 4; reihenfolge = 0
        for d in range(d0, d0 + 26):
            jump(c, d * 86400 + 7 * 3600 - now()); fahrt = (art == 0) or (art == 1 and d % 7 < 5) or (art == 2 and rnd.random() < .6) or (art == 3 and d % 7 >= 5)
            if fahrt:
                mi = rnd.randrange(10, 80); k = rnd.randrange(2); c.btn(); c.tick(20)
                if k: c.btn()
                c.tick(4); idx = c.var("cur_mode"); jump(c, mi * 60); q = Guest(c, "x"); c.btn(); c.tick(20)
                while c.var("light"): c.btn(); c.tick(20)
                echt = M1 if (idx == 0) != bool(reihenfolge) else M2; hist[d] = (mi, mi / 60 * sum(echt[:5]), rcrc(echt) & 255)
            if d % 5 == 4 or d == d0 + 25:
                c.wr(SYM["t_use"], c.rd(SYM["ticks"])); m = setup(c); u, h = verbrauch(m); z = d + 1; we = lambda x: x % 7 >= 5
                alle = sorted(hist, reverse=True); alt = [x for x in alle if x != d][:10]; grenze = alt[9] if len(alt) == 10 else d0
                tage = [x for x in range(z - 1, max(z - 22, d0 - 1, grenze - 1), -1) if we(x) == we(z) and (x != d or x in hist)]; mit = [x for x in tage if x in hist]
                if not tage: want = None
                elif 2 * len(mit) < len(tage): want = (0, 0)
                else: want = (sum(hist[x][0] for x in mit) / len(mit), sum(hist[x][1] for x in mit) / len(mit) * u["rate"] / 1000)
                if want is None: need(u["need"] == 255, f"Tag {d}: noch nichts gelernt {u}")
                else: need(abs(u["min"] - want[0]) <= 2 and abs(u["need"] - min(100, want[1])) <= 1.5, f"Runde {runde} Tag {d}: {u} statt {want}")
                if want and want[0]: need(u["mode"] == hist[mit[0]][2], "Modus")
                need([x[0] for x in h if x[0]] == alt and all(abs(x[1] - hist[x[0]][0]) <= 1 and abs(x[2] / 10 - hist[x[0]][1]) <= 1.5 and x[3] == hist[x[0]][2] for x in h if x[0]), f"Verlauf {h} statt {hist}"); n += 1
                if rnd.random() < .5: reihenfolge ^= 1; need(m.save(config([M2, M1] if reihenfolge else [M1, M2], trigger=1)), "verschieben")
                need(m.cmd(0x35, 0) and struct.unpack("<I", m.read(5)[:4])[0] != 0x31455355, "Protokoll"); m.write(c.h[2], b"\x30"); c.tick(12)
        jump(c, 86400); c.tick(40); alt = bytes(c.flash[BOND + 164 + k] for k in range(92)); f = dict(c.flash); c = CPU(); c.flash = f; c.boot(); Phone(c); c.tick(3); m = setup(c); _, h2 = verbrauch(m); need([x[0] for x in h2 if x[0]] == sorted(hist, reverse=True)[:10], "Verlauf nach Neustart")
        c = CPU(); c.flash = dict(f); c.flash[BOND + 170] ^= 1; c.boot(); Phone(c); c.tick(3); m = setup(c); need(not any(x[0] for x in verbrauch(m)[1]) and m.read(4)[3] == 2, "beschaedigter Verlauf")
    ok(f"Vorhersage stimmt an {n} Tagen mit eigener Rechnung, auch nach Verschieben, Neustart und Speicherfehler")
def t_live():
    """Gegenstelle fuer die Mac-App: Zeilen W/R/T/M, Antworten A/V/N/L/D/B/C"""
    c, p = start(); m = setup(c); seen = 0; last = None; say = lambda *x: print(*x, flush=True); say("C"); on = True; done = False
    for z in sys.stdin:
        a = z.split(); r = "ok"
        if done: continue
        if a[0] == "W" and a[1][:2] == "31":
            import datetime; d_ = struct.unpack("<I", bytes.fromhex(a[1][2:]))[0] - (datetime.datetime.now() - datetime.datetime(2024, 1, 1)).total_seconds(); need(abs(d_) <= 2, f"Uhrzeit falsch um {d_} s"); say("Uhrzeit der App stimmt")
        if a[0] == "W" and m.conn: m.write(c.h[2], bytes.fromhex(a[1])); say("A")
        elif a[0] == "R" and m.conn: say("V", a[1], m.read(int(a[1])).hex())
        elif a[0] == "T": r = c.tick(int(a[1]))
        elif a[0] == "X": say("X", c.rd(SYM["ticks"]) - c.rd(SYM["t_fx"]) - 1, "-" if c.duty is None else ",".join(f"{round(x)}" for x in c.duty))
        elif a[0] == "P": k_ = c.rd(SYM["plan_n"]) & 0xFF; say("P", c.rd(SYM["plan0"]), c.rd(SYM["plan_len"]) & 0xFFFF, *(f"{v & 0xFFFF}-{v >> 16}" for v in (c.rd(SYM["plan"] + 4 * i) for i in range(k_))))
        elif a[0] == "J": jump(c, float(a[1]))
        elif a[0] == "K": c.btn(); c.tick(20)
        elif a[0] == "U": c.volt = int(a[1])
        elif a[0] == "C": c.charging = a[1] == "1"
        elif a[0] == "M": m = setup(c); seen = 0; on = True; say("C")
        for u, d in m.notes[seen:]:
            if u == 3: say("N", d.hex())
        seen = len(m.notes)
        if on and not m.conn: on = False; say("D")
        if r == "BOOTLOADER": done = True; say("B")
        q = "-" if c.duty is None else ",".join(f"{x:g}" for x in c.duty)
        if q != last: last = q; say("L", q)
if __name__ == "__main__": globals()["t_" + sys.argv[2]]()
