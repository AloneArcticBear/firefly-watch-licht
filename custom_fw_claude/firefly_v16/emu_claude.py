#claude
"""Fuehrt firefly_v16.bin Befehl fuer Befehl aus (Cortex-M4-Teilmenge) und spielt SoftDevice,
Hardware, Watchdog und iPhone nach, dazu Mac und Uhr. Jeder unerlaubte Zugriff ist ein Fehler. Flasht nichts.
Aufruf: ../../.venv/bin/python emu_claude.py firefly_v16.elf [Teil]"""
import os, binascii, re, struct, subprocess, sys, zipfile, random
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import *
M = 0xFFFFFFFF
STORE = 1440
LIGHTS = 1 << 9 | 1 << 10 | 1 << 8 | 1 << 12 | 1 << 13
ADDR0 = bytes([1, 0x55, 0x66, 0x77, 0x88, 0x99, 0xC1])
BASE, RAM0, RAM1, BOND = 0x1C000, 0x20002080, 0x20005670, 0x27000
BOOT, BOOT_SP, BOOT_PC = 0x3C000, 0x20002C00, 0x3C5B5
L = dict((k, int(v)) for k, v in (z.strip().split("=") for z in open("layout_claude.txt")))
SYM = {p[2]: int(p[0], 16) for p in (z.split() for z in subprocess.check_output(["arm-none-eabi-nm", sys.argv[1]], text=True).splitlines()) if len(p) == 3}
FW = zipfile.ZipFile("Firefly-Firmware-1.16.zip").read("Chip_nRF52810_application.bin")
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
    ruf = b"Firefly"; gap = None; gap_n = 0      # so soll sie heissen; Geraetename im SoftDevice und wie oft er gesetzt wurde
    kein_akku = False; loesch = 0; stoer = None; streng = True      # stoer(Nummer, Art) liefert einen Fehlercode; streng: Bedienfehler sind sofort ein Testfehler
    def __init__(c, uicr=BOOT, vec=(BOOT_SP, BOOT_PC)):
        c.flash = {BOND + k: 0xFF for k in range(4096)}; c.cache = {}; c.rom = bytearray(FW); c.uicr = uicr; c.vec = vec
        c.reason = 0; c.pressed = False; c.charging = False; c.volt = 850; c.n = 0; c.stackmin = RAM1; c.resets = []; c.svcs = set(); c.evq = []; c.socq = []
        c.phone = None; c.enable_err = 0; c.ppi_err = 0; c.rnd = random.Random(1); c.boot()
    # ---- Speicher
    def boot(c):
        c.ram = bytearray(c.rnd.randbytes(RAM1 - RAM0)); c.per = {}; c.out = 0; c.cnf = {}; c.gpregret = 0; c.sd = False; c.address = ADDR0; c.hnd = 14; c.db = {}; c.cccd = {}; c.h = {}; c.ad = c.sr = b'';
        c.wdt = None; c.pwm = 0; c.tmr = False; c.gte = 0; c.ppi = {}; c.ppi_on = 0; c.miss = False; c.cnt = 0; c.duty4 = None; c.irq = 0; c.rtc = False; c.evq.clear(); c.socq.clear(); c.pend = None; c.adv = c.scan = False; c.horch = c.horch_n = 0; c.flut = None; c.adv_int = c.scan_int = 0; c.adv_n = c.scan_n = c.daten_n = 0; c.vtor = None; c.adc_n = 0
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
        elif a == 0x5000050C: need(v & ~(0xE8000000 | LIGHTS) == 0, f"OUTCLR {v:#x}"); c.out &= ~v; need(c.out >> 27 & 1 or (c.out >> 29 == 7 and c.duty is None and not c.adv and not c.scan and not c.horch and not (c.phone and c.phone.conn)), "Versorgung aus, aber nicht in Ruhe")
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
        elif m in ("uxtab", "uxtah"): R[o[0][1]] = (R[o[1][1]] + (c.val(o[2])[0] & (0xFF if m[-1] == "b" else 0xFFFF))) & M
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
        elif n == 0x7C:
            need(1 <= r[2] <= 12 and c.buf(r[0], 1) == b"\0", "Name: Laenge oder Rechte"); g_ = c.buf(r[1], r[2]); g_.decode(); ret = c.stoer(n, 0) if c.stoer else 0
            if not ret: c.gap = g_; c.gap_n += 1
        elif n == 0x63: u = c.buf(r[0], 16); c.uuids = getattr(c, "uuids", {}); c.uuids[u] = 2 + len(c.uuids) if u not in c.uuids else c.uuids[u]; c.put(r[1], bytes([c.uuids[u]]))
        elif n in (0x72, 0x73, L["S_STOP"]):
            art = c.buf(r[0], 1)[0] if n == 0x73 else 0
            ret = c.stoer(n, art) if c.stoer else 0
            if not ret: ret = c.funk(n, r)
        elif n in (L["S_SCAN"], L["S_SCANOFF"]):
            ret = c.stoer(n, 0) if c.stoer else 0
            if not ret: ret = c.horchen(n, r)
        elif n == L["S_AGET"]: c.put(r[0], c.address)
        elif n == L["S_ASET"]: need(r[0] == 0 and not c.adv and not c.scan and not c.horch and not (P and P.conn), "Adresse"); c.address = c.buf(r[1], 7); need(c.address[0] == 1 and c.address[2:] == ADDR0[2:], "Adresse")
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
        elif n == L["S_HVX"] and P and not P.conn and any(x[0] == L["DISCONNECTED"] for x in c.evq): ret = 0x3002      # Verbindung schon weg, das Ereignis steht noch in der Schlange
        elif n == L["S_HVX"]:
            b = c.buf(r[1], 16); h = struct.unpack_from("<H", b, L["hx_h"])[0]; need(P and P.conn and r[0] == 0 and b[L["hx_t"]] == 1 and h in c.db, "hvx"); ln = c.rd(struct.unpack_from("<I", b, L["hx_n"])[0], 2); need(ln <= 20, "hvx-Laenge"); d = c.buf(struct.unpack_from("<I", b, L["hx_d"])[0], ln)
            if c.db[h][0] in P.gsub: c.db[h][1] = bytearray(d); P.got_note(c.db[h][0], d)
            else: ret = 8
        elif n == 0x48: c.state = "sleep"
        elif n == 0x52:
            if c.socq: c.wr(r[0], c.socq.pop(0))
            else: ret = 5
        elif n == 0x61:
            if not c.evq and c.flut and c.horch: c.evq.append(c.bericht(c.flut()))
            if not c.evq: ret = 5
            else:
                e = c.evq.pop(0); need(c.rd(r[1], 2) >= len(e) and r[0] % 4 == 0, "Ereignispuffer"); c.put(r[0], e); c.wr(r[1], len(e), 2)
        elif n == 0x28: need(r[0] == 0x27, "falsche Flash-Seite!"); need(not c.horch, "Loeschen beim Zuhoeren"); c.pend = ("e",)
        elif n == 0x29: need(not c.horch, "Schreiben beim Zuhoeren"); need(r[0] == BOND and r[2] * 4 == STORE and r[1] % 4 == 0, "falsches Flash-Ziel!"); c.buf(r[1], STORE, True); c.pend = ("w", r[1])
        else: need(P is not None, f"SVC {n:#x}"); ret = P.svc(n, r)
        c.R["r0"] = ret
        for k in ("r1", "r2", "r3", "r12"): c.R[k] = c.rnd.getrandbits(32)
    def patzer(c, code, t): need(not c.streng, t); return code
    def funk(c, n, r):
        """Werbung wie in ble_gap.h beschrieben: nur eine zur gleichen Zeit, neben einer Verbindung nur eine nicht verbindbare"""
        P = c.phone; conn = bool(P and P.conn)
        if n == L["S_STOP"]:
            if not (c.adv or c.scan): return c.patzer(8, "adv_stop ohne Werbung")
            c.adv = c.scan = False; return 0
        if n == 0x72:
            neu = []
            for a, k, sr in ((r[0], r[1], 0), (r[2], r[3], 1)):
                if not a: need(k == 0, "Laenge ohne Daten"); neu.append(c.sr if sr else c.ad); continue
                if k > 31: return c.patzer(9, f"Werbedaten {k} Bytes")
                d = c.buf(a, k); i = 0; art = []
                while i < k:
                    if d[i] < 1 or i + 1 + d[i] > k: return c.patzer(11, "Werbedaten kaputt " + d.hex())
                    art.append(d[i + 1]); i += 1 + d[i]
                if len(set(art)) != len(art) or (sr and 1 in art): return c.patzer(11, "Werbedaten doppelt " + d.hex())
                neu.append(d)
            need(b"\x09Firefly" not in neu[0], "Name doppelt"); c.ad, c.sr = neu; c.daten_n += 1; return 0
        e = c.buf(r[0], L["adv_ch"] + 1); art = e[0]; iv, to = struct.unpack_from("<HH", e, L["adv_int"])
        need(not any(e[4:16]) and to == 0 and not any(e[L["adv_ch"]:]) and c.out >> 27 & 1 and art in (0, 2), f"adv_start {e.hex()}")
        if c.adv or c.scan: return c.patzer(8, "adv doppelt")
        if art == 0:
            need(iv in (338, 874), "Intervall"); need(len(c.ad) >= 11, f"verbindbar, aber mit den Daten zum Mithoeren: {c.ad.hex()}")
            if conn: return c.patzer(18, "verbindbare Werbung neben einer Verbindung")
            c.adv = True; c.adv_int = iv; c.adv_n += 1
        else:
            need(iv == 1636 and (conn or any(x[0] == L["DISCONNECTED"] for x in c.evq)) and c.ad == b"\2\1\6", f"Werbung zum Mithoeren {iv} {conn} {c.ad.hex()}"); c.scan = True; c.scan_int = iv; c.scan_n += 1
        return 0
    def horchen(c, n, r):
        """Zuhoeren wie in ble_gap.h: starten nur, wenn es nicht laeuft, beenden nur, wenn es laeuft"""
        conn = bool(c.phone and c.phone.conn)
        if n == L["S_SCANOFF"]:
            if not c.horch: return c.patzer(8, "scan_stop ohne Zuhoeren")
            c.horch = 0; return 0
        p = c.buf(r[0], L["sc_sz"]); g = lambda k: struct.unpack_from("<H", p, L[k])[0]
        need(p[0] & 3 == 0 and not any(p[L["sc_wl"]:L["sc_wl"] + 4]) and g("sc_int") == 208 and g("sc_to") == 0 and c.out >> 27 & 1, f"scan_start {p.hex()}")
        need(not c.pend and c.var("fl") & 0xFF == 0 and not c.var("w_lost") and not c.var("quit") and not c.var("asleep"), "Zuhoeren zur falschen Zeit")
        if c.horch: return c.patzer(8, "scan_start doppelt")
        need(g("sc_win") == (60 if conn or any(struct.unpack_from("<H", x)[0] == L["DISCONNECTED"] for x in c.evq) else 96), f"Fenster {g('sc_win')}")
        c.horch = g("sc_win"); c.horch_n += 1; return 0
    def bericht(c, d, rssi=-50):
        """Ereignis fuer ein empfangenes Werbepaket"""
        e = bytearray(L["evt_sz"]); struct.pack_into("<HHH", e, 0, L["ADV_REPORT"], 4 + L["ar"] + L["ar_sz"] - 8, 0xFFFF); e[L["ar"]:L["ar"] + 7] = c.rnd.randbytes(7)
        need(len(d) <= 31, "Paket zu lang"); e[L["ar_rssi"]] = rssi & 255; e[L["ar_rssi"] + 1] = len(d) << 3 | c.rnd.choice((0, 6)); e[L["ar_data"]:] = d + c.rnd.randbytes(31 - len(d)); return bytes(e)
    def funkt(c, d, rssi=-50):
        """Jemand in der Naehe sendet; nur wenn die Lampe zuhoert, kommt es an"""
        if c.horch: c.evq.append(c.bericht(d, rssi))
        return bool(c.horch)
    def flutlauf(c, n, quelle, schritte=6000):
        """So viele Pakete, dass die Schlange nie leer wird: die Uhr laeuft trotzdem weiter"""
        c.flut = quelle
        for _ in range(n):
            if c.state != "run": c.state = "run"
            for _ in range(schritte):
                if c.state != "run": break
                c.step()
            if c.state in ("BOOTLOADER", "SOFTRESET", "HANG"): break
            while c.it: c.step()
            if c.wdt is not None: c.wdt += 1; need(c.wdt <= 100, "Watchdog wird knapp")
            if c.pend or c.socq: c.flut = None; c.tick(); c.flut = quelle; continue
            c.per[0x40011100] = 1; c.state = "run"; c.intr(33)
        c.flut = None; return c.tick()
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
                if c.pend[0] == "e": c.flash = {a: 0xFF for a in c.flash}; c.loesch += 1
                else:
                    for q in range(STORE): b = c.rd(c.pend[1] + q, 1); need(c.flash[BOND + q] == 0xFF, "nicht geloescht"); c.flash[BOND + q] = b
                c.pend = None; c.socq.append(2)
            if c.horch and c.streng and not c.evq: need(c.horch == (60 if c.phone and c.phone.conn else 96) and not c.var("w_lost"), "hoert mit dem falschen Fenster oder statt der Uhr zu")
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
    s = m.status(); need(len(s) == 20 and s[:3] == bytes([1, 16, 95]) and s[3] == 8 and s[5] == 1 and s[6] | s[7] << 8 == 850, "Status " + s.hex()); need(m.read(4) == bytes(c.rom[SYM["cfg_default"] - BASE:SYM["cfg_default"] - BASE + 83]), "Einstellungen lesen"); ok("Status und Einstellungen lesbar, Akku 95 %")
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
    P = c.sr[-2]; n = c.ruf + b" %d %%" % P; need(c.ad == bytes.fromhex("020106" "03030f18" "1115" "d0002d121e4b0fa4994eceb531f40579"), "Durchsage " + c.ad.hex())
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
    voll = [x for x in out if x]; need(out[:len(voll)] == voll, "Luecke in der Liste"); need(not m.cmd(0x35, 20), "Ansicht zu gross"); return voll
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
    c, p = start(); fuenf(c); c.tick(60); m = setup(c); need(m.status()[1] == 16 and not c.var("asleep"), "Einstell-Modus"); need(not m.cmd(0x36, 1) and m.conn and m.cmd(0x31, *struct.pack("<I", 86400 * 1000 + 36000)), "falscher Befehl"); cfg_ = m.read(4); m.cmd(3, *mode(50)); need(c.duty, "Vorschau"); spaet(c, m, b"\x36", b"\x03" + mode(50)); c.tick(80); need(not m.conn, "getrennt"); still(c, "vom Mac aus"); jump(c, 40 * 86400); still(c, "40 Tage"); m = setup(c); need(m.read(4) == cfg_ and m.status()[14] == 1, "Einstellungen und Uhrzeit bleiben"); ok("Ausschalten vom Mac, Einstellungen und Uhrzeit bleiben")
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
# ===== 1.15: Akku-Signal bei Licht =====
def modi(m):
    """MOD1: Statistik je Modus als Liste (Kennung, Tag, Minute, Minuten, gemessene Minuten, 0,1 % Akku, Uhr, gedimmt, ohne Uhrzeit)"""
    need(m.cmd(0x35, 10), "Ansicht 10"); d = m.read(5); need(len(d) == 96 and d[:8] == b"MOD1" + bytes([6, 14, 0, 0]) and d[92:] == bytes(4), f"Kopf {d[:8]}"); out = []
    for i in range(6):
        k, t, at, n, mm, mu, z = struct.unpack_from("<7H", d, 8 + 14 * i); need(z == 0 and not at & 0xC000 and at & 0x7FF < 1440, "Felder")
        if n: out.append((k, t, at & 0x7FF, n, mm, mu, at >> 11 & 1, at >> 12 & 1, at >> 13 & 1))
        else: need(not (k or t or at or mm or mu), "leer"); out.append(None)
    voll = [x for x in out if x]; need(out[:len(voll)] == voll and len({x[0] for x in voll}) == len(voll), f"Luecke oder doppelt {out}"); return voll
def stuecke(m, erste=0):
    """SEG1: welcher Modus wann an war: (Tag, Minute, Minuten, Kennung, Platz, Uhr, gedimmt, ohne Uhrzeit), neueste zuerst"""
    out = []
    for k in range(6):
        need(m.cmd(0x35, 11 + k), "Ansicht"); d = m.read(5); need(len(d) == 96 and d[:8] == b"SEG1" + bytes([k, 66, 11, 0]), f"Kopf {d[:8]}")
        for i in range(11):
            t, at, n, e, pl = struct.unpack_from("<HHHBB", d, 8 + 8 * i)
            if n: need(pl < 5 and at & 0x7FF < 1440 and not at & 0xC000, "Felder"); out.append((t, at & 0x7FF, n, e, pl, at >> 11 & 1, at >> 12 & 1, at >> 13 & 1))
            else: need(not (t or at or e or pl), "leer"); out.append(None)
    voll = [x for x in out if x]; need(out[:len(voll)] == voll, "Luecke in der Liste"); need(not m.cmd(0x35, 20), "Ansicht zu gross"); return voll
def t_schnitt():
    """Schnittstelle: beide neuen Ansichten, Name und Nummer der Firmware"""
    A, B = mode(20, ring=20), mode(0, 30, 30)
    c, p = start(); c.volt = volt(80); c.tick(14 * 32); m = setup(c); need(m.save(config([A, B], trigger=1)) and m.cmd(0x31, *struct.pack("<I", 1092 * 86400 + 8 * 3600)), "s"); need(modi(m) == [] and stuecke(m) == [], "am Anfang leer"); m.write(c.h[2], b"\x30"); c.tick(20)
    c.btn(); licht(c, 300); c.btn(); licht(c, 600); m = setup(c); g = modi(m); s_ = stuecke(m)
    need([x[0] for x in g] == [rcrc(B), rcrc(A)] and [x[3] for x in g] in ([10, 5], [10, 4], [9, 5]), f"{g}"); need([x[3:5] for x in s_] == [(rcrc(B) & 255, 1), (rcrc(A) & 255, 0)] and all(x[0] == 1092 and 480 <= x[1] <= 490 for x in s_), f"{s_}")
    need(bytes(c.db[c.h[0x2A26]][1]) == b"1.16" and m.status()[1] == 16, "Name der Firmware"); ok("MOD1 und SEG1 lesbar, Firmware nennt sich 1.16 (Statusbyte 16)")
CSC = bytes.fromhex("020106" "03031618" "03198304"); ANCS_AD = bytes.fromhex("020106" "1115" "d0002d121e4b0fa4994eceb531f40579"); NAME = b"\x08\x09Firefly"
def signal(c):
    """Akku-Signal bei Licht: (Prozent, Stand, neben einer Verbindung?), None = keins. Die verbindbare Werbung muss dabei genau die normale sein"""
    need(not (c.adv and c.scan), "zwei Werbungen"); conn = bool(c.phone and c.phone.conn)
    if not (c.adv or c.scan) or ansage(c) is not None: return None
    if c.scan: need(conn and c.ad == b"\2\1\6" and c.scan_int == 1636, f"Mithoer-Werbung {c.ad.hex()}")
    else: need(not conn and c.ad in (CSC, ANCS_AD) or c.address[1] == 0x75, f"Werbung {c.ad.hex()}")
    if b"FFLY" not in c.sr: need(not c.scan and c.sr == bytes([len(c.ruf) + 1, 9]) + c.ruf, f"Name {c.sr}"); return None
    P, st = c.sr[-2:]; n = c.ruf + b" %d %%" % P; need(c.sr == bytes([len(n) + 1, 9]) + n + b"\x09\xff\xff\xffFFLY" + bytes([P, st]) and st in (2, 3) and c.address[1] != 0x75, f"Signal {c.sr}")
    need(abs(P - c.db[c.h[0x2A19]][1][0]) <= (1 if c.stoer else 0), f"Signal {P} %, Akkudienst {c.db[c.h[0x2A19]][1][0]} %"); return P, st, c.scan
def trainer(P=80, trig=1, **k):
    """Lampe mit gemessenem Akku, ohne Einstell-Modus; bei trig=1 wartet sie auf die Uhr"""
    c, p = start(); c.volt = volt(P); c.tick(14 * 32); m = setup(c); need(m.save(config(k.pop("modes", [mode(30, ring=30), mode(5)]), trigger=trig, **k)), "s"); m.write(c.h[2], b"\x30"); c.tick(20); need(signal(c) is None and c.adv and c.sr == NAME, "Licht aus: kein Signal"); return c, p
def halten(c, t): c.pressed = True; need(c.tick(5 * 32 + 150) == "BOOTLOADER" and c.gpregret == 0xB1 and c.resets[-1:] == ["WDT"], "5 s halten: " + t)
def t_signal():
    """Akkustand bei Licht: ohne Verbindung in der normalen Werbung, mit Verbindung als Werbung zum Mithoeren"""
    c, p = trainer(); w = Guest(c, "uhr"); a, d = c.adv_n, c.daten_n; c.btn(); c.tick(8); P = signal(c); need(P and abs(P[0] - 80) <= 1 and P[1:] == (2, False) and c.ad == CSC and w.sees() and c.adv_n == a and c.daten_n == d + 1, f"Licht an: {P}, Werbung {c.adv_n - a} mal neu, {c.daten_n - d} mal Text")
    c.tick(16); c.btn(); c.tick(20); need(c.var("cur_mode") == 1 and signal(c) and c.adv_n == a, "zweiter Modus"); c.btn(); c.tick(4); need(not c.duty and signal(c) is None and c.sr == NAME and w.sees() and c.adv_n == a and c.daten_n == d + 2, "Licht aus: sofort wieder normal"); ok("Niemand verbunden: nur die Scan-Antwort aendert sich, die Werbung laeuft ohne Neustart weiter")
    w.connect(); c.tick(5 * 32); need(not c.scan and not c.adv, "ohne Licht nichts"); w.sub(0x2A5B); c.tick(4); need(c.duty and c.scan and signal(c)[2], "Training: Signal"); n0 = len(w.notes); alt = signal(c)[0]; s0 = c.scan_n; c.tick(320); need(9 <= len(w.notes) - n0 <= 11, "Uhr bekommt weiter jede Sekunde einen Wert"); werte = {alt}
    for _ in range(60): licht(c, 60); c.tick(3); q = signal(c); need(q and q[0] <= alt and q[2], f"{q} nach {alt}"); alt = q[0]; werte.add(alt)
    need(len(werte) >= 4 and c.scan_n == s0 and w.conn, f"{sorted(werte)}, {c.scan_n - s0} mal neu"); ok(f"Uhr verbunden: Signal laeuft neben der Verbindung, eine Stunde {max(werte)} -> {min(werte)} %, ohne Neustart")
    w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); a = c.adv_n; c.tick(1); need(c.adv and not c.scan and c.ad == CSC and c.adv_int == 338 and c.adv_n == a + 1 and signal(c) == (alt, 2, False), "Abriss: im selben Schritt wieder verbindbar"); c.tick(20 * 32); need(c.duty and c.adv_n == a + 1, "Licht bleibt"); w.connect(); w.sub(0x2A5B); c.tick(64); need(not c.scan, "erst in Ruhe verbinden"); c.tick(48); need(signal(c)[2] and c.duty, "Signal wieder da"); c.tick(40 * 32); need(c.duty, "Licht bleibt an"); ok("Uhr reisst ab: im selben Schritt wieder zu finden, kommt sie in 30 s wieder, geht alles weiter")
    w.sub(0x2A5B, 0); c.tick(29 * 32); need(c.duty and signal(c), "noch an"); c.tick(2 * 32); need(not c.duty and not c.scan and w.conn, "Training aus: Licht und Signal aus"); w.drop(); need(c.adv and c.ad == CSC and c.sr == NAME, "danach normale Werbung"); ok("Training zu Ende: Signal hoert mit dem Licht auf")
    c.btn(); c.tick(8); need(signal(c), "von Hand an"); w.connect(); c.tick(4 * 32); need(signal(c)[2] and c.duty, "Uhr verbindet spaeter"); w.sub(0x2A5B); c.tick(64); need(c.duty and signal(c), "Training dazu"); c.btn(); c.tick(20); c.btn(); c.tick(4); need(not c.duty and not c.scan, "von Hand aus"); c.tick(64); c.btn(); c.tick(4); need(signal(c) and c.duty, "und wieder an"); w.drop(); need(c.adv and signal(c)[1:] == (2, False), "Abriss"); ok("Licht von Hand, dann verbindet die Uhr; an und aus waehrend der Verbindung")
    c, p = trainer(60, 0); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(12 * 32); p.note(5, "Firefly an"); c.tick(8); need(c.duty and signal(c) == (p.level(), 2, True), "iPhone"); p.note(6, "Firefly aus"); c.tick(8); need(not c.duty and not c.scan and p.conn, "aus"); p.note(7, "Firefly an"); c.tick(8); need(signal(c), "an"); p.drop(); need(p.sees() and c.ad == ANCS_AD and signal(c)[1:] == (2, False), "iPhone weg"); need(p.resume(), "wieder da"); c.tick(4 * 32); need(signal(c)[2] and not p.kicks, "geht weiter"); ok("iPhone als Ausloeser: genauso, Mitteilungen gehen weiter")
    c, p = trainer(50); c.btn(); c.charging = True; c.volt += 22; c.tick(12 * 32); need(signal(c)[1:] == (3, False) and Guest(c, "uhr").sees(), f"am Lader {signal(c)}"); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(4 * 32); need(signal(c)[1:] == (3, True), "am Lader verbunden"); c.charging = False; c.volt -= 22; c.tick(12 * 32); need(signal(c)[1:] == (2, True), "abgenommen"); ok("Mit Licht am Lader: Stand 3, danach wieder 2")
    c, p = start(); c.volt = 0; c.tick(400); m = setup(c); m.save(config([mode(30)], trigger=1)); m.write(c.h[2], b"\x30"); c.tick(20); c.btn(); c.tick(20); need(c.duty and signal(c) is None and c.sr == NAME, "unbekannt"); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(200); need(c.duty and not c.scan and w.conn, "unbekannt verbunden"); c.volt = volt(70); c.tick(11 * 32); need(signal(c)[2], "ab der ersten Messung"); ok("Akkustand unbekannt: kein Signal, sonst alles normal")
def t_signal_mehr():
    """Akku-Signal: Einstell-Modus, Ladepad, Ganz-aus, Ruhezeit, Koppeln, Rueckweg, ungluecklicher Zeitpunkt"""
    def fahrt(**k): c, p = trainer(**k); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(4 * 32); need(signal(c)[2] and c.duty, "Fahrt"); return c, w
    c, w = fahrt(); c.pressed = True; c.tick(60); need(signal(c), "noch gehalten"); c.pressed = False; c.tick(1); need(not c.scan, "Einstell-Modus: Signal sofort aus"); c.tick(8); m = Guest(c, "mac"); need(m.sees() and c.sr == NAME and signal(c) is None and c.duty and not w.conn, "wartet auf den Mac"); c.tick(5 * 32); need(signal(c) is None, "wartet weiter"); m.connect(); m.sub(3); c.tick(6 * 32); need(not c.scan and not c.adv and c.duty, "Mac verbunden: kein Signal"); need(m.cmd(3, *mode(50)) and m.cmd(4) and m.cmd(0x35, 0), "Befehle"); m.drop(); c.tick(4); need(m.sees() and signal(c) is None, "Mac weg"); m.connect(); m.write(c.h[2], b"\x30"); c.tick(12); need(Guest(c, "uhr").sees() and c.duty and signal(c)[1:] == (2, False), "danach wieder Uhr und Signal"); c, w = fahrt(); [c.btn() for _ in range(3)]; c.tick(24); need(Guest(c, "mac").sees() and signal(c) is None and c.duty, "dreimal"); ok("Einstell-Modus mitten in der Fahrt: Signal sofort aus, danach geht es weiter")
    c, w = fahrt(trig=1); pad(c, 70, 14); need(w.conn and c.duty and signal(c)[1:] == (3, True), "Fahrt auf dem Pad"); w.sub(0x2A5B, 0); c.tick(32 * 32); need(not c.var("light") and not c.scan, "aus"); w.drop(); c.tick(140 * 32); need(ansage(c), "danach die Durchsage beim Laden"); c.btn(); c.tick(8); need(c.duty and ansage(c) is None and Guest(c, "uhr").sees() and signal(c)[1:] == (3, False), "Taste auf dem Pad"); c.tick(20); c.btn(); c.tick(20); c.btn(); c.tick(8); need(not c.duty and c.sr == NAME and c.ad == CSC, "aus"); jump(c, 122); c.tick(20); need(ansage(c), "wieder Durchsage"); weg(c, 70); need(c.adv and c.sr == NAME and c.ad == CSC, "abgenommen")
    c, p = trainer(50, 0); pad(c, 50); jump(c, 130); c.tick(20); need(ansage(c), "iPhone, Pad"); a = c.adv_n; c.btn(); c.tick(8); need(signal(c)[1:] == (3, False) and c.ad == ANCS_AD and p.sees(), "Licht auf dem Pad"); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(12 * 32); need(signal(c)[1:] == (3, True), "verbunden"); p.note(3, "Firefly aus"); c.tick(8); need(not c.scan and not c.duty, "aus"); jump(c, 130); c.tick(20); p.drop(); c.tick(8); need(ansage(c), "getrennt: Durchsage"); ok("Ladepad: mit Licht Stand 3, ohne Licht die Durchsage wie bisher")
    c, w = fahrt(); [c.btn() for _ in range(5)]; c.tick(70); need(not w.conn and not c.adv and not c.scan and not c.out >> 27 & 1 and not c.duty, "ganz aus"); c.btn(); c.tick(8); need(c.duty and signal(c)[1:] == (2, False) and Guest(c, "uhr").sees(), "wieder an"); ok("Ganz aus mitten in der Fahrt: kein Funk, Versorgung ab")
    c, w = fahrt(days=1, von=2, bis=3); m = setup(c); need(m.cmd(0x31, *struct.pack("<I", 2 * 86400)), "Uhr"); m.write(c.h[2], b"\x30"); c.tick(12); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(4 * 32); jump(c, 700); need(signal(c) and c.duty and w.conn, "Fahrt in der Ruhezeit laeuft weiter"); w.drop(); need(signal(c)[1:] == (2, False), "Abriss"); c.tick(33 * 32); need(not c.duty and not c.adv and not c.out >> 27 & 1, "danach Ruhe"); c.btn(); c.tick(4); need(c.duty and signal(c) and Guest(c, "uhr").sees(), "Taste weckt mit Signal"); ok("Ruhezeit: nie mitten in der Fahrt, danach Funk und Versorgung aus")
    c, p = trainer(); c.btn(); c.tick(20); m = setup(c); m.write(c.h[2], b"\x37"); c.tick(12); q = Phone(c); need(q.sees() and c.ad == ANCS_AD and signal(c)[1:] == (2, False), "koppeln mit Licht"); q.connect(); need(q.pair(), "k"); q.finish(); c.tick(4 * 32); need(signal(c)[2] and q.level(), "gekoppelt"); c.tick(25 * 32); need(not q.conn and Guest(c, "uhr").sees() and signal(c)[1:] == (2, False), "zurueck zur Uhr"); ok("iPhone koppeln geht auch mit Licht und Signal")
    c, w = fahrt(auto=2); c.tick(118 * 32); need(not c.duty and not c.scan and w.conn, "Abschaltzeit"); c, w = fahrt(); c.volt = 700; c.tick(90 * 32); need(c.var("bat_cut") and not c.duty and not c.scan and w.conn, "Akku leer"); ok("Abschaltzeit und leerer Akku beenden auch das Signal")
    for name, k in (("verbunden", 0), ("Abriss", 1), ("von Hand", 2), ("Einstell-Modus", 3), ("Pad", 4), ("iPhone", 5)):
        if k == 5: c, p = trainer(60, 0); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(12 * 32); p.note(5, "Firefly an"); c.tick(8)
        elif k == 2: c, p = trainer(); c.btn(); c.tick(8)
        else: c, w = fahrt()
        if k == 1: w.drop()
        if k == 3: setup(c); c.tick(20)
        if k == 4: pad(c, 60)
        need(c.duty and bool(signal(c)) == (k != 3), name); halten(c, name)
        for _ in range(3): c.pressed = False; c.tick(1)
    c, w = fahrt(); c.rom[SYM["app_poll"] - BASE:SYM["app_poll"] - BASE + 2] = b"\xfe\xe7"; c.cache.clear(); need(c.tick(140) == "BOOTLOADER", "Haenger"); ok("5 s halten fuehrt aus jedem Zustand in den Bootloader, ein Haenger auch")
def t_signal_zeit():
    """Verbindung kommt oder geht genau dann, wenn die Lampe am Funk arbeitet"""
    def weg_(w): w.lost(); w.ev("DISCONNECTED", conn=b"\0\0")
    n = 0
    for svc, art, wann in ((0x73, 2, "vor dem Start"), (0x72, 0, "beim Text"), (L["S_STOP"], 0, "beim Beenden")):
        c, p = trainer(); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); hit = []
        def stoer(q, a):
            if q == svc and a == art and w.conn and not hit: hit.append(1); weg_(w)
            return 0
        if svc == 0x74: c.tick(4 * 32); need(c.scan, "laeuft"); c.stoer = stoer; w.sub(0x2A5B, 0); c.tick(31 * 32)
        else: c.stoer = stoer; c.tick(3 * 32)
        for _ in range(3):
            if hit: break
            c.tick(1)
        need(hit, f"{wann}: nicht getroffen"); c.stoer = None; c.tick(1); need(c.adv and not c.scan and c.ad == CSC and w.sees(), f"{wann}: verbindbar {c.adv} {c.scan} {c.ad.hex()}"); c.tick(1); need((signal(c) is not None) == bool(c.duty), f"{wann}: {signal(c)}"); w.connect(); w.sub(0x2A5B); c.tick(4 * 32); need(c.duty and signal(c)[2], wann); n += 1
    ok(f"Verbindung reisst mitten in der Arbeit am Funk ab: {n} Zeitpunkte, im naechsten Schritt wieder zu finden")
    for svc in (0x72, L["S_STOP"]):                       # Uhr verbindet, waehrend die Lampe den Text aendert oder langsamer funken will
        c, p = trainer(); w = Guest(c, "uhr"); c.btn(); c.tick(8); hit = []
        def stoer(q, a):
            if q == svc and c.adv and not hit: hit.append(1); need(w.sees(), "sieht sie"); c.phone = w; c.adv = False; w.conn = True; w.ev("CONNECTED")
            return 0
        c.streng = False; c.stoer = stoer
        for _ in range(60):
            if hit: break
            licht(c, 60) if svc == 0x72 else c.tick(96)
        need(hit, "nicht getroffen"); c.stoer = None; c.tick(2); c.streng = True; w.sub(0x2A5B); c.tick(4 * 32); need(w.conn and c.duty and signal(c)[2], f"{svc:#x}: Uhr verbunden"); w.drop(); need(w.sees() and signal(c), "Abriss danach")
    ok("Uhr verbindet genau beim Aendern von Text oder Tempo: nichts geht verloren")
    rnd = random.Random(11); c, p = trainer(); w = Guest(c, "uhr"); t_an = 0
    for k in range(120):                                  # zufaellige Abrisse, immer sofort wieder zu finden
        if w.conn: weg_(w); c.tick(1); need(w.sees() and not c.scan, f"Runde {k}: Abriss"); signal(c)
        elif rnd.random() < .7: w.connect(); rnd.random() < .8 and w.sub(0x2A5B)
        if rnd.random() < .3: c.btn(rnd.randint(1, 8))
        for _ in range(rnd.choice((1, 3, 20, 90, 110, 300))): c.tick(); a = signal(c); need(not a or c.duty, "Signal ohne Licht"); t_an += bool(a)
        need(c.adv or w.conn, "weder verbunden noch zu finden")
    ok(f"120 zufaellige Wechsel aus Verbinden, Abriss und Taste ({t_an} Schritte mit Signal)")
def t_funkfehler():
    """Der SoftDevice lehnt ab: Licht, Verbindung und verbindbare Werbung duerfen davon nichts merken"""
    def fahrt(c): w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); return w
    for code in (4, 7, 8, 11, 17, 18, 19, 0x3000):
        c, p = trainer(); w = fahrt(c); z = []; c.stoer = lambda n, a: (z.append(c.rd(SYM["ticks"])), code)[1] if n == 0x73 and a == 2 else 0; c.streng = False; n0 = len(w.notes); c.tick(60 * 32)
        need(c.duty == (30, 0, 0, 30, 0) and w.conn and 58 <= len(w.notes) - n0 <= 61 and not c.scan, f"Fehler {code}: Licht und Uhr"); need(5 <= len(z) <= 7 and all(b - a >= 320 for a, b in zip(z, z[1:])), f"Fehler {code}: {len(z)} Versuche {z}"); w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(1); need(w.sees() and c.ad == CSC, f"Fehler {code}: sofort verbindbar")
        w.connect(); w.sub(0x2A5B); c.stoer = None; c.streng = True; c.tick(12 * 32); need(signal(c)[2], f"Fehler {code}: danach geht es wieder")
    ok("Werbung zum Mithoeren geht nicht (8 Fehlercodes): Licht und Uhr merken nichts, hoechstens alle 10 s ein neuer Versuch")
    ffly = lambda c, n: n == 0x72 and b"FFLY" in c.buf(c.R["r2"], c.R["r3"])
    c, p = trainer(); z = []; c.stoer = lambda n, a: (z.append(1), 11)[1] if ffly(c, n) else 0; a = c.adv_n; w = Guest(c, "uhr"); c.btn(); need(all(w.sees() and c.sr == NAME for _ in range(60 * 32) if c.tick()), "bleibt normal zu finden"); need(c.adv_n == a and 5 <= len(z) <= 7, f"{c.adv_n - a} Neustarts, {len(z)} Versuche")
    w.connect(); w.sub(0x2A5B); z.clear(); c.tick(60 * 32); need(c.duty and w.conn and not c.scan and 5 <= len(z) <= 7, f"verbunden, {len(z)} Versuche"); w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(1); need(w.sees() and c.sr == NAME, "sofort verbindbar, ohne Akkustand"); c.stoer = None; c.tick(11 * 32); need(signal(c), "danach mit Akkustand"); ok("Text mit Akkustand geht nicht: normale Werbung ohne Akkustand, ohne Neustart")
    for bleibt in (1, 2, 5):                               # Beenden schlaegt fehl, die alte Werbung laeuft weiter
        c, p = trainer(); w = fahrt(c); c.tick(4 * 32); need(signal(c)[2], "laeuft"); k = [bleibt]; c.streng = False
        def stoer(n, a):
            if n == L["S_STOP"] and k[0]: k[0] -= 1; return 17
            return 0
        c.stoer = stoer; w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(max(1, bleibt - 1)); need(c.adv and not c.scan and w.sees(), f"Beenden {bleibt} mal abgelehnt: {c.adv} {c.scan}"); c.stoer = None; w.connect(); w.sub(0x2A5B); c.tick(4 * 32); need(signal(c)[2] and c.duty, "geht weiter")
    ok("Beenden abgelehnt: die Lampe raeumt selbst auf und ist sofort wieder zu finden")
    c, p = trainer(); w = fahrt(c); c.tick(4 * 32); k = [3]
    def stoer(n, a):
        if n == 0x72 and k[0]: k[0] -= 1; return 17
        return 0
    c.stoer = stoer; w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(1); need(not c.adv, "Text fehlt noch"); c.tick(2); need(w.sees(), "drei Fehler: 2 Schritte spaeter da"); c.stoer = None; w.connect(); w.sub(0x2A5B); c.tick(12 * 32); need(signal(c)[2], "Signal wieder da"); k = [4]
    c.stoer = lambda n, a: (k.__setitem__(0, k[0] - 1), 17)[1] if n == 0x73 and a == 0 and k[0] else 0; w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(1); need(not c.adv, "Start abgelehnt"); c.tick(4); need(w.sees() and signal(c), "Start klappt beim 5. Mal"); ok("Fehler der normalen Werbung: wie bisher jeden Schritt neu, kein Haenger")
    rnd = random.Random(3); c, p = trainer(); w = Guest(c, "uhr"); c.streng = False; c.stoer = lambda n, a: rnd.choice((4, 8, 9, 17, 18, 19)) if rnd.random() < .3 else 0; taub = lang = 0
    for k in range(400):
        if not w.conn and w.sees() and rnd.random() < .5: w.connect(); w.sub(0x2A5B)
        elif w.conn and rnd.random() < .2: w.lost(); w.ev("DISCONNECTED", conn=b"\0\0")
        if rnd.random() < .05: c.btn()
        for _ in range(rnd.choice((2, 40, 130))): c.tick(); taub = 0 if w.conn or c.adv else taub + 1; lang = max(lang, taub); need(not c.scan or w.conn or c.evq or taub < 40, "Werbung zum Mithoeren haengt")
    need(lang < 40, f"{lang} Schritte nicht zu finden"); c.stoer = None; c.tick(11 * 32); w.conn and w.drop(); c.tick(8); c.var("light") or c.btn(); c.tick(8); need(signal(c) and w.sees() and not c.resets, "danach alles wieder normal"); ok(f"30 % zufaellige Fehler, 400 Runden: hoechstens {lang} Schritte nicht zu finden, danach alles normal")
def zehntel(v): return max(1, min(1000, 980 + (v - 853) * 20 // 21 if v >= 853 else 10 + int((v - 725) * 970 / 128)))
def geh(c, j):
    """Mit der Taste zu Modus j durchschalten, None = aus; jeder Druck einzeln, also nicht als Mehrfachdruck"""
    for _ in range(12):
        if (c.var("cur_mode") if c.var("light") else None) == j: return
        c.tick(12); c.btn()
    raise Fehler(f"Modus {j} nicht erreicht")
def auf(uhr=1092 * 86400 + 7 * 3600, modes=None, P=80, trig=1, **k):
    c, p = start(); c.volt = volt(P); c.tick(14 * 32); m = setup(c); need(m.save(config(modes, trigger=trig, **k)), "s"); need(uhr is None or m.cmd(0x31, *struct.pack("<I", uhr)), "Uhr"); m.write(c.h[2], b"\x30"); c.tick(20); return c
def liste(c):
    """Beide Listen lesen und den Einstell-Modus wieder verlassen; das Licht bleibt, wie es ist"""
    m = setup(c); s_, g = stuecke(m), modi(m); m.write(c.h[2], b"\x30"); c.tick(12); return g, s_
MO = [mode(20, ring=20), mode(0, 30, 30), mode(ring=40), mode(5), mode(0, 0, 0, 0, 30, (0, 0, 0, 0, 1)), mode(50, speed=30), mode(8, ring=8, fx=(1, 0, 0, 5, 0)), mode(0, 10, 0, 10), mode(12, yel=9)]
def t_modi(runden=9):
    """Zufaellige Wochen: Statistik und Liste gegen eine eigene Buchfuehrung, auch nach Verschieben und Aendern der Modi"""
    rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 5); T0 = 1092 * 86400 + 6 * 3600; plan_ = [0, 1, 2, 3, 4]; c = auf(T0, [MO[i] for i in plan_]); t0 = c.rd(SYM["ticks"]) - 20 * 1; jetzt = lambda: T0 + (c.rd(SYM["ticks"]) - t0) / 32
    alles = []; mru = []; verdraengt = 0; ruhig = True         # alles: neueste zuerst; mru: [Modus, Sekunden, Beginn]
    for rd_ in range(runden):
        for _ in range(rnd.randrange(5, 10)):
            c.wr(SYM["t_use"], c.rd(SYM["ticks"])); j = rnd.randrange(len(plan_)); geh(c, None if not alles or rnd.random() < .3 else j)
            if not c.var("light"): jump(c, rnd.choice((30, 200, 500, 4000, 40000))); ruhig = True; geh(c, j)
            a = jetzt(); d = 60 * rnd.choice((1, 2, 3, 5, 9, 17)) + 30; licht(c, d); i = plan_[j]; weiter = not ruhig and alles[0][2:] == [i, j]
            if weiter: alles[0][1] += d; a = alles[0][0]          # in weniger als 2 bis 3 s aus und wieder an: ein Stueck
            else: alles.insert(0, [a, d, i, j])
            e = next((x for x in mru if x[0] == i), None); e = e or [i, 0, 0]; e[1] += d; e[2] = a; mru = [e] + [x for x in mru if x is not e]; verdraengt += len(mru) > 6; mru = mru[:6]
            geh(c, None); ruhig = rnd.random() < .5; c.tick(100 if ruhig else 8)
        c.tick(100); ruhig = True; m = setup(c); f = stuecke(m); g = modi(m); need(len(f) == min(66, len(alles)), f"{len(f)} Eintraege statt {len(alles)}")
        for x, (a, d, i, j) in zip(f, alles): need(abs(x[0] * 1440 + x[1] - a / 60) <= 1.1 and x[2] == d // 60 and x[3] == rcrc(MO[i]) & 255 and x[4] == j and x[5:] == (0, 0, 0), f"Runde {rd_}: {x} statt {a / 86400} {d} {i} {j}")
        need([x[0] for x in g] == [rcrc(MO[e[0]]) for e in mru], f"Runde {rd_}: Reihenfolge {g} statt {mru}")
        for x, e in zip(g, mru): need(abs(x[3] - e[1] / 60) <= 1.1 + rd_ * .3 and abs(x[1] * 1440 + x[2] - e[2] / 60) <= 1.1 and x[6:] == (0, 0, 0), f"Runde {rd_}: {x} statt {e}")
        neu = rnd.sample(range(9), rnd.randrange(3, 6)) if rd_ % 3 == 2 else rnd.sample(plan_, len(plan_)); need(m.save(config([MO[i] for i in neu], trigger=1)), "speichern"); plan_ = neu; m.write(c.h[2], b"\x30"); c.tick(12)
    need(verdraengt >= 1 and len(alles) > 45, f"{verdraengt} verdraengt, {len(alles)} Eintraege"); d = CPU(); jump(c, 400); c.tick(40); d.flash = dict(c.flash); d.boot(); Phone(d); d.tick(3); m = setup(d); need(stuecke(m) == f and modi(m) == g, "nach dem Neustart gleich")
    ok(f"{len(alles)} Benutzungen von 9 Modi in {runden} Runden: Liste, Minuten, Reihenfolge und Platz stimmen, {verdraengt} mal flog der aelteste raus")
def t_modi_faelle():
    """Statistik je Modus: Sonderfaelle"""
    A, B, C = MO[:3]; ids = [rcrc(x) for x in (A, B, C)]
    c = auf(modes=[A, B, C]); jump(c, 5); c.btn(); licht(c, 300); zwei(c); c.tick(400); need(not c.var("show") and c.var("light"), "Akku angezeigt"); licht(c, 300)
    for _ in range(4): c.tick(14); c.btn()
    need(c.var("light") and c.var("cur_mode") == 0, "einmal rundherum"); licht(c, 300); g, s_ = liste(c); need(len(s_) == 1 and s_[0][2] in (15, 16, 17) and [x[0] for x in g] == ids[:1], f"{s_} {g}"); ok("Akku-Anzeige und einmal Durchschalten unterbrechen den Eintrag nicht, dabei entstehen keine falschen")
    n = s_[0][2]; geh(c, None); jump(c, 60)
    for k in range(4): geh(c, 1); licht(c, 30); geh(c, None); c.tick(100)
    g, s_ = liste(c); need([x[0] for x in g] == [ids[1], ids[0]] and g[0][3] == 2 and len(s_) == 1 + 0 or len(s_) == 2, f"4 x 30 s {g} {s_}"); a = [x for x in s_ if x[3] == ids[1] & 255]; need(not a and g[0][3] in (1, 2), f"kurze stehen nicht in der Liste {s_}"); geh(c, 2); licht(c, 25); geh(c, None); c.tick(100); g, s2 = liste(c); need([x[0] for x in g] == [ids[1], ids[0]] and s2 == s_, "25 s: noch gar nicht"); ok("Unter 60 s: nicht in der Liste, zaehlt aber zusammen in der Statistik")
    alt = g; geh(c, 0); licht(c, 20); geh(c, None); c.tick(100); g, _ = liste(c); need([x[0] for x in g] == [ids[0], ids[1]] and g[0][3] - alt[1][3] in (0, 1) and g[0][1:3] > alt[1][1:3], f"kurz benutzt rueckt nach vorn {g}"); ok("Auch kurz benutzt ist zuletzt benutzt")
    # Mac: Vorschau und Licht zaehlen nicht, Einstell-Modus teilt
    m = setup(c); g0, s0 = modi(m), stuecke(m); need(m.cmd(2, 1, 1), "Licht vom Mac"); licht(c, 400); need(m.cmd(3, *mode(60)), "Vorschau"); licht(c, 400); m.cmd(4); need(m.cmd(2, 0, 0) and modi(m) == g0 and stuecke(m) == s0, "Mac zaehlt nicht"); m.write(c.h[2], b"\x30"); c.tick(12); geh(c, 1); licht(c, 200); m = setup(c); licht(c, 300); m.write(c.h[2], b"\x30"); c.tick(12); need(c.var("light"), "an"); licht(c, 260); g, s_ = liste(c); need([x[2:5] for x in s_[:2]] == [(4, ids[1] & 255, 1), (3, ids[1] & 255, 1)] and len(s_) == len(s0) + 2 and g[0][3] - next(x for x in g0 if x[0] == ids[1])[3] in (7, 8), f"{s_[:3]} {g}"); ok("Licht und Vorschau vom Mac zaehlen nicht, der Einstell-Modus teilt die Benutzung")
    # verschoben und geaendert
    g0 = g; geh(c, None); m = setup(c); D = mode(21, ring=20); need(m.save(config([C, B, D], trigger=1)), "s"); m.write(c.h[2], b"\x30"); c.tick(12); geh(c, 1); licht(c, 130); geh(c, 0); licht(c, 130); geh(c, 2); licht(c, 130); g, s_ = liste(c); need([x[0] for x in g] == [rcrc(D), ids[2], ids[1], ids[0]] and [x[4] for x in s_[:3]] == [2, 0, 1] and g[3] == next(x for x in g0 if x[0] == ids[0]) and 1 <= g[2][3] - next(x for x in g0 if x[0] == ids[1])[3] <= 3, f"{g}"); ok("Verschoben behaelt die Kennung, geaendert bekommt eine neue, die alte bleibt stehen")
    # Uhr und gedimmt
    c = auf(modes=[A, B]); jump(c, 130); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); licht(c, 200); w.drop(); c.tick(20 * 32); w.connect(); w.sub(0x2A5B); licht(c, 200); w.sub(0x2A5B, 0); c.tick(32 * 32); need(not c.var("light"), "aus"); g, s_ = liste(c); need(len(s_) == 1 and s_[0][2] == 7 and s_[0][5:] == (1, 0, 0) and g[0][6:] == (1, 0, 0), f"Uhr {s_} {g}"); geh(c, 1); licht(c, 100); g, s_ = liste(c); need(s_[0][5:] == (0, 0, 0) and s_[1][5] == 1, "Marke nur beim richtigen"); geh(c, None); c.volt = volt(60); c.tick(400); geh(c, 0); c.volt = 735; c.tick(130 * 32); need(c.var("dim") < 100, "dimmt"); g, s_ = liste(c); need(s_[0][5:] == (0, 1, 0) and g[0][6:] == (0, 1, 0), f"gedimmt {s_[0]}"); ok("Marken fuer Uhr und gedimmt, ein kurzer Abriss teilt nicht")
    # ohne Uhrzeit
    c = auf(None, [A, B]); jump(c, 1200); c.btn(); licht(c, 300); geh(c, 1); licht(c, 200); m = setup(c); g, s_ = modi(m), stuecke(m); need(len(s_) == 2 and all(x[7] and x[1] == 0 for x in s_) and all(x[8] for x in g) and 25 >= s_[0][0] > s_[1][0] >= 20, f"ohne Uhrzeit {s_} {g}"); fahrten(m); m.cmd(2, 0, 0); c.tick(40); f = dict(c.flash); now = 1093 * 86400 + 200; sek = c.rd(SYM["ticks"]) // 32; need(m.cmd(0x31, *struct.pack("<I", now)), "Uhr"); g2, s2 = modi(m), stuecke(m); soll_ = [(now - sek) // 60 + x[0] for x in s_]; need(all(abs(x[0] * 1440 + x[1] - z) <= 1 and not x[7] and x[2:5] == y[2:5] for x, y, z in zip(s2, s_, soll_)) and [x[0:3] + x[6:] for x in g2] == [(ids[1],) + s2[0][:2] + (0, 0, 0), (ids[0],) + s2[1][:2] + (0, 0, 0)], f"nachgetragen {s2} {g2} {soll_}")
    d = CPU(); d.flash = f; d.boot(); Phone(d); d.tick(3); m = setup(d); h, k = modi(m), stuecke(m); need([x[:2] + x[5:] for x in k] == [(0, 0, 0, 0, 0)] * 2 and [x[2:5] for x in k] == [x[2:5] for x in s_] and all(x[1:3] == (0, 0) and not x[8] for x in h) and [x[3] for x in h] == [x[3] for x in g], f"{k} {h}"); need(m.cmd(0x31, *struct.pack("<I", now)) and stuecke(m) == k and modi(m) == h, "bleibt unbekannt"); ok("Ohne Uhrzeit: wird nachgetragen, nach einem Neustart ehrlich unbekannt")
    # Anschlag
    c = auf(modes=[A, B]); jump(c, 5); c.btn(); licht(c, 120); geh(c, None); c.tick(100); q = SYM["store"] + 788; need(c.rd(q, 2) == ids[0] and c.rd(q + 6, 2) == 2, "Platz"); c.wr(q + 6, 65530, 2); geh(c, 0); licht(c, 600); geh(c, None); c.tick(100); g, _ = liste(c); need(g[0][3] == 65535, f"Anschlag {g}"); geh(c, 0); licht(c, 100); c.wr(SYM["p_sec"], 70000 * 60); g, s_ = liste(c); need(g[0][3] == 65535 and s_[0][2] == 65535, f"{g} {s_[0]}"); ok("Minuten bleiben bei 65535 stehen")
    c = auf(modes=[A, B])
    for k in range(70): c.wr(SYM["t_use"], c.rd(SYM["ticks"])); geh(c, k % 2); licht(c, 60 * (1 + k % 4) + 20); geh(c, None); c.tick(100)
    g, s_ = liste(c); need(len(s_) == 66 and [(x[2], x[4]) for x in s_] == [(1 + k % 4, k % 2) for k in range(69, 3, -1)] and abs(g[0][3] + g[1][3] - sum(60 * (1 + k % 4) + 20 for k in range(70)) // 60) <= 3, f"{len(s_)} {s_[:4]} {g}"); ok("70 Benutzungen: die neuesten 66, die Statistik zaehlt alle")
    for k in range(5): c.btn()
    c.tick(100); need(c.var("asleep"), "ganz aus"); c.btn(); licht(c, 200); [c.btn() for _ in range(5)]; c.tick(20); d = CPU(); d.flash = dict(c.flash); d.boot(); Phone(d); d.tick(3); m = setup(d); need(stuecke(m)[0][2] == 3 and modi(m)[0][0] == ids[0], "Ganz aus sichert auch das laufende Stueck"); c = auf(modes=[A]); jump(c, 5); c.btn(); licht(c, 200); halten(c, "in der Fahrt"); ok("Ganz aus sichert das laufende Stueck, 5 s halten geht wie immer")
def t_messen():
    """Gemessener Verbrauch je Modus: nur Strecken zwischen zwei ruhigen Messungen mit genau einem Modus"""
    A, B = MO[:2]; ia, ib = rcrc(A), rcrc(B)
    def ruhe(c, v=None, t=330):
        if c.var("light"): geh(c, None)
        c.volt = v or c.volt; c.tick(100); jump(c, t); c.tick(40); [jump(c, 10.5) for _ in range(5)]
    def wert(c, i): g, _ = liste(c); return next((x[4:6] for x in g if x[0] == i), None)
    def neu(v=840, **k): c = auf(modes=[A, B], P=80, **k); c.volt = v; ruhe(c); return c
    c = neu(840); c.btn(); licht(c, 3600); geh(c, None); c.volt = 805; c.tick(100); jump(c, 200); c.tick(40); need(wert(c, ia) == (0, 0), "nach 200 s noch nicht ruhig"); ruhe(c); a = zehntel(840) - zehntel(805); w = wert(c, ia); need(w and 60 <= w[0] <= 61 and w[1] == a, f"{w} statt 60, {a}"); ok(f"Eine Stunde ein Modus: {w[0]} min, {w[1] / 10} % gemessen, aber erst nach 5 min Dunkelheit")
    ruhe(c); need(wert(c, ia) == w, "Ruhe allein aendert nichts"); ruhe(c, t=3700); c.volt = 800; ruhe(c); geh(c, 0); licht(c, 1200); geh(c, None); c.tick(100); jump(c, 60); geh(c, 0); licht(c, 1200); ruhe(c, 790); a2 = zehntel(800) - zehntel(790); z = wert(c, ia); need(40 <= z[0] - w[0] <= 42 and z[1] - w[1] == a2, f"{z} nach {w}, {a2}"); ok("Kurze Pause gehoert dazu, Selbstentladung davor nicht")
    geh(c, 0); licht(c, 1200); geh(c, 1); licht(c, 1200); ruhe(c, 770); need(wert(c, ia) == z and wert(c, ib) == (0, 0), "zwei Modi: zaehlt nicht"); geh(c, 1); licht(c, 1800); ruhe(c, 764); y = wert(c, ib); need(30 <= y[0] <= 31 and y[1] == zehntel(770) - zehntel(764) and wert(c, ia) == z, f"danach wieder {y}"); ok("Zwei Modi in einer Strecke zaehlen nicht, die naechste mit einem schon")
    c = neu(840); geh(c, 0); licht(c, 600); m = setup(c); licht(c, 600); m.cmd(2, 0, 0); m.write(c.h[2], b"\x30"); c.tick(12); ruhe(c, 820); need(wert(c, ia) == (0, 0), "Licht im Einstell-Modus"); m = setup(c); m.cmd(3, *mode(80)); licht(c, 600); m.cmd(4); m.write(c.h[2], b"\x30"); c.tick(12); geh(c, 0); licht(c, 600); ruhe(c, 800); need(wert(c, ia) == (0, 0), "Vorschau davor"); geh(c, 0); licht(c, 600); ruhe(c, 797); w = wert(c, ia); need(w[0] in (10, 11) and w[1] == zehntel(800) - zehntel(797), f"danach {w}"); ok("Licht und Vorschau vom Mac verderben die Strecke, danach geht es richtig weiter")
    c = neu(840); geh(c, 0); licht(c, 900); c.charging = True; c.volt += 22; licht(c, 200); c.charging = False; c.volt = 830; licht(c, 300); ruhe(c, 820); need(wert(c, ia) == (0, 0), "geladen"); c.charging = True; c.volt = 872; c.tick(30 * 32); jump(c, 3600); c.charging = False; c.volt = 850; c.tick(12 * 32); geh(c, 0); licht(c, 900); ruhe(c, 840); need(wert(c, ia) == (0, 0), "nach dem Laden nie ruhig gemessen"); geh(c, 0); licht(c, 900); ruhe(c, 835); need(wert(c, ia)[0] in (15, 16) and wert(c, ia)[1] == zehntel(840) - zehntel(835), f"danach {wert(c, ia)}"); ok("Laden verdirbt die Strecke, auch kurz und mitten in der Fahrt")
    c = neu(840); geh(c, 0); c.volt = 735; c.tick(130 * 32); need(c.var("dim") < 100, "dimmt"); licht(c, 600); ruhe(c, 800); need(wert(c, ia) == (0, 0), "gedimmt"); geh(c, 0); licht(c, 600); ruhe(c, 830); need(wert(c, ia) == (0, 0), "ueber 3 % mehr: unbemerkt geladen"); geh(c, 0); licht(c, 600); ruhe(c, 832); w = wert(c, ia); need(w[0] in (10, 11) and w[1] == 0, f"etwas mehr zaehlt als 0 {w}"); geh(c, 0); licht(c, 40); ruhe(c, 800); need(wert(c, ia) == w, "unter 60 s"); ok("Gedimmt, unbemerkt geladen und unter 60 s zaehlen nicht, der Verbrauch wird nie negativ")
    q = SYM["store"] + 788; need(c.rd(q, 2) == ia, "Platz"); c.wr(q + 8, 59990, 2); c.wr(q + 10, 30000, 2); geh(c, 0); licht(c, 3600); ruhe(c, 790); u = zehntel(800) - zehntel(790); w = wert(c, ia); need(w[0] in (30025, 30026) and w[1] == (30000 + u) // 2, f"halbiert {w}"); c.wr(q + 8, 20000, 2); c.wr(q + 10, 59999, 2); geh(c, 0); licht(c, 600); ruhe(c, 780); w = wert(c, ia); need(w[0] in (10005,) and w[1] == (59999 + zehntel(790) - zehntel(780)) // 2, f"halbiert {w}"); ok("Vor dem Ueberlauf werden beide zusammen halbiert")
    # Ruhezeit: danach ist die Versorgung aus, gemessen wird einmal in der Stunde
    c = neu(840, days=1, von=0, bis=1, uhr=1092 * 86400 + 86400 * 2 + 3600); jump(c, 3700); c.tick(80); need(not c.out >> 27 & 1, "Ruhe"); c.btn(); licht(c, 1200); geh(c, None); c.volt = 815; c.tick(100); jump(c, 700); c.tick(40); need(not c.out >> 27 & 1, "Ruhe"); l0 = c.loesch
    for _ in range(9): jump(c, 450); c.tick(40)
    w = wert(c, ia); need(w[0] in (20, 21) and abs(w[1] - (zehntel(840) - zehntel(815))) <= 1, f"in der Ruhezeit {w}"); ok("Auch in der Ruhezeit wird die Strecke ausgewertet")
    # Neustart: Gemessenes steht spaetestens mit der naechsten Fahrt im Flash
    c = neu(840); geh(c, 0); licht(c, 1200); ruhe(c, 820); w = wert(c, ia); need(w[1], "gemessen"); geh(c, 1); licht(c, 300); ruhe(c, 819); d = CPU(); d.flash = dict(c.flash); d.boot(); Phone(d); d.volt = 819; d.tick(3); need(wert(d, ia) == w, f"{wert(d, ia)} statt {w}"); ok("Nach der naechsten Fahrt ueberlebt das Gemessene einen Neustart")
class Alt:
    """Andere Firmware im selben Simulator: with Alt(14): ..."""
    def __init__(s, v): s.o = f"../firefly_v{v}/"; s.v = v
    def __enter__(s):
        global FW, SYM, STORE
        s.alt = FW, SYM, STORE; n = s.o + f"firefly_v{s.v}"; need(os.path.exists(n + ".elf"), f"{n}.elf fehlt, dort build.sh ausfuehren"); STORE = {12: 256, 13: 256, 14: 788, 15: 1420}[s.v]
        FW = zipfile.ZipFile(n + "_dfu.zip" if s.v < 15 else s.o + "Firefly-Firmware-1.15.zip").read("Chip_nRF52810_application.bin"); SYM = {p[2]: int(p[0], 16) for p in (z.split() for z in subprocess.check_output(["arm-none-eabi-nm", n + ".elf"], text=True).splitlines()) if len(p) == 3}
    def __exit__(s, *a):
        global FW, SYM, STORE
        FW, SYM, STORE = s.alt
def leben(v, wieder=0):
    """Dieselbe Geschichte fuer jede Firmware: koppeln, einstellen, fahren, laden, naechster Tag. Liefert die Lampe und das iPhone"""
    Phone.zahl = 0; c, p = start(); c.volt = volt(85); c.tick(14 * 32); p.connect(); need(p.pair(), "k"); p.finish(); c.tick(40); m = setup(c); need(m.save(config([MO[0], MO[1], MO[4]], trigger=1, auto=0, start_mode=1)) and m.cmd(0x31, *struct.pack("<I", 1092 * 86400 + 7 * 3600)), "s"); m.write(c.h[2], b"\x30"); c.tick(20); jump(c, 330); c.tick(330)
    for k in range(4):
        c.btn(); licht(c, 700)
        if k & 1: c.btn(); licht(c, 300)
        while c.var("light"): c.tick(20); c.btn()
        c.volt = volt(80 - 5 * k); c.tick(100); jump(c, 400); c.tick(330); jump(c, 3600 * 5); c.tick(40)
    pad(c, 90, 30); jump(c, 3000); weg(c, 88); jump(c, 86400); c.tick(100); return c, p
def ansehen(c, p=None):
    """Was die Lampe weiss: Einstellungen, Verbrauch und Gewohnheit, Fahrten, Kopplung"""
    m = setup(c); r_ = m.read(4), verbrauch(m)[1], m.status()[5]; f = fahrten(m) if STORE >= 788 else None; m.write(c.h[2], b"\x30"); c.tick(20); return r_ + (f,)
def neustart(c): d = CPU(); d.flash = dict(c.flash); d.boot(); Phone(d); d.volt = volt(85); d.tick(14 * 32); return d
def t_update():
    """Von Firmware 12, 13 und 14 hoch und wieder zurueck: nichts geht verloren, und es wird nicht oefter geschrieben"""
    n16, p16 = leben(16); bild = lambda c, a, b: bytes(c.flash[BOND + k] for k in range(a, b))
    for v in (12, 13, 14):
        with Alt(v): c, p = leben(v); d = neustart(c); alt = ansehen(d); need(alt[1][0][0] and alt[2] == 1, f"Firmware {v}: Verlauf {alt}")
        if v == 14: need(bild(c, 0, 788) == bild(n16, 0, 788) and c.loesch <= n16.loesch <= c.loesch + 4 and alt[3] and len(alt[3]) == 4, f"dieselbe Geschichte: die ersten 788 Bytes gleich, {c.loesch} und {n16.loesch} mal geschrieben")
        d = neustart(c); neu = ansehen(d); need(neu[:3] == alt[:3] and neu[3] == (alt[3] or []), f"Firmware {v} -> 1.16: {neu} statt {alt}"); need(liste(d) == ([], []), "Statistik faengt leer an"); q = Phone(d); q.ltk = p.ltk; pad(d, 85, 14); jump(d, 130); d.tick(20); need(q.resume(), f"Firmware {v}: Kopplung gilt weiter"); q.drop(); weg(d, 85)
        d.btn(); licht(d, 400); d.tick(20)
        while d.var("light"): d.btn(); d.tick(20)
        jump(d, 400); d.tick(330); e = neustart(d); g = liste(e); need([x[3] for x in g[0]] == [6] and len(g[1]) == 1 and len(ansehen(e)[3]) == 1 + len(alt[3] or []), f"nach dem Update gefahren {g}")
    ok("Update von 12, 13 und 14: Einstellungen, Kopplung, Gewohnheit und Fahrten bleiben; die alten 788 Bytes sind Bit fuer Bit dieselben, hoechstens einmal je gemessener Fahrt mehr geschrieben")
    voll = ansehen(neustart(n16)); st = liste(neustart(n16)); need(len(st[0]) == 2 and len(st[1]) == 6 and st[0][1][4] and voll[3], f"{st}")
    with Alt(14): d = neustart(n16); need(ansehen(d) == voll, f"zurueck zu 14: {ansehen(d)} statt {voll}"); m = setup(d); fremd_ = neustart(n16); need(m.save(config([MO[2]], trigger=1)), "14 speichert"); d.tick(10); m.write(d.h[2], b"\x30"); d.tick(10)
    need(liste(neustart(fremd_)) == st, "14 hat nichts geschrieben: Statistik noch da"); e = neustart(d); need(bild(d, 788, 1408) == b"\xff" * 620 and liste(e) == ([], []) and ansehen(e)[3] == voll[3] and ansehen(e)[0][8:23] == MO[2], "nach 14: Statistik leer, Rest da")
    with Alt(12): d = neustart(n16); m = setup(d); need(m.read(4) == voll[0] and verbrauch(m)[1] == voll[1], "zurueck zu 12")
    ok("Zurueck zu 14 oder 12 geht, Fahrten und Einstellungen bleiben; schreibt die alte Firmware, faengt nur die Statistik neu an")
    for name, a in (("Modi", 790), ("Modi-Summe", 873), ("Liste", 900), ("Listen-Summe", 1405), ("Fahrten", 300), ("Verlauf", 180), ("Einstellungen", 90)):
        d = neustart(n16); d.flash[BOND + a] ^= 0x10; e = neustart(d); g, l_ = liste(e); x = ansehen(e); need((g == st[0]) == (not name.startswith("Modi")) and (l_ == st[1]) == (not name.startswith("List")) and (x[3] == voll[3]) == (name != "Fahrten") and (x[1] == voll[1]) == (name != "Verlauf") and (x[0] == voll[0]) == (name != "Einstellungen") and x[2] == 1, f"{name}: {g} {l_} {x}"); need(g in (st[0], []) and l_ in (st[1], []), name)
    ok("Kaputte Bytes: nur der betroffene Teil faengt neu an")
    a, b = [], []                                          # kurze Fahrten und Statistik allein loesen kein Schreiben aus
    for v in (14, 16):
        def lauf():
            c = auf(modes=MO[:3]); l0 = c.loesch
            for k in range(6): geh(c, k % 3); licht(c, 100); geh(c, None); c.tick(100); jump(c, 400); c.tick(330)
            l1 = c.loesch; geh(c, 1); licht(c, 200); geh(c, 2); licht(c, 200); geh(c, None); c.tick(100); jump(c, 400); c.tick(330); m = setup(c); [m.cmd(0x35, i) for i in range(17)]; m.write(c.h[2], b"\x30"); c.tick(330); return l1 - l0, c.loesch - l1
        if v == 14:
            with Alt(14): a = lauf()
        else: b = lauf()
    need(a == b == (0, 1) or a == b, f"geschrieben: 14 {a}, 16 {b}"); need(a[1] == 1, f"einmal je Fahrt {a}"); ok(f"Schreiben: {b[0]} mal bei kurzem Licht, {b[1]} mal je Fahrt, genau wie Firmware 14")
def t_finden():
    """Nach einem Abriss ist die Lampe so schnell wieder zu finden wie mit Firmware 14, Schritt fuer Schritt verglichen"""
    def lauf(v):
        c, p = trainer(); w = Guest(c, "uhr"); out = []; rnd = random.Random(9)
        def mit(n):
            for _ in range(n): c.tick(); out.append((c.adv, c.adv_int if c.adv else 0, c.ad if c.adv else 0, bool(w.conn), c.duty, c.address, c.out >> 27 & 1, c.led()))
        for k in range(40):
            z = rnd.randrange(6)
            if z < 3 and not w.conn and w.sees(): w.conn = True; c.phone = w; c.adv = False; w.ev("CONNECTED"); mit(3); w.ev("WRITE", L["wr_d"] + 2, conn=b"\0\0", wr_h=struct.pack("<H", c.cccd[0x2A5B]), wr_op=b"\1", wr_len=b"\2\0", wr_d=b"\1\0"); w.gsub.add(0x2A5B); mit(rnd.choice((2, 90, 100, 400)))
            elif z < 5 and w.conn: w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); mit(rnd.choice((1, 2, 40, 500, 1100)))
            elif z == 5: c.pressed = True; mit(rnd.randint(1, 20)); c.pressed = False; mit(rnd.choice((13, 30, 200)))
            else: mit(100)
        mit(190 * 32); return out, c.scan_n
    with Alt(14): a, _ = lauf(14)
    b, n = lauf(16); i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None); need(len(a) == len(b) and i is None, f"Schritt {i}: 14 {a[i or 0]}, 16 {b[i or 0]}"); need(n > 3 and sum(x[0] for x in a) > 1000, "Signal lief"); ok(f"{len(a)} Schritte mit Abrissen und Taste: verbindbare Werbung, Licht und LEDs auf den Schritt genau wie Firmware 14")
# ===== 1.15: Signale (Bremse, Blinker, Gruppe) =====
NID = bytes.fromhex("11223344"); FREMD = bytes.fromhex("11223345"); M1, M2 = mode(30, ring=20), mode(10, 5, 5, yel=40)
def lumos(typ, wert=None, nid=NID, geraet=0x42, stufe=0, vorn=b"\3\x19\0\0\2\1\6", hinten=b"\4\x09LMM"):
    """Ganzes Paket, wie es unsere Fernbedienung sendet"""
    d = bytes([0xFF, 4, 0x0F, typ, 0xCC]) + nid + bytes([stufe, geraet]) + (b"" if wert is None else bytes([wert])); return vorn + bytes([len(d)]) + d + hinten
def sicht(m, roh=False):
    """Ansicht 17"""
    need(m.cmd(0x35, 17), "Ansicht 17"); d = m.read(5); need(len(d) == 96 and d[:4] == b"LMM1" and not d[13] and not any(d[20:32]), f"Kopf {d[:32].hex()}"); li = []
    for i in range(8):
        a, w, r_, e, s_, n = struct.unpack_from("<BBbBHH", d, 32 + 8 * i); need(n or not any(d[32 + 8 * i:40 + 8 * i]), "leerer Eintrag"); li.append((a, w, r_, e, s_, n) if n else None)
    voll = [x for x in li if x]; need(li[:len(voll)] == voll and [x[4] for x in voll] == sorted(x[4] for x in voll), f"Reihenfolge {li}")
    return dict(flags=d[4], seite=d[5], nid=d[6:10], st=d[10], rest=d[11], zeigt=d[12], alle=d[14] | d[15] << 8, eigen=d[16] | d[17] << 8, schwach=d[18] | d[19] << 8, liste=voll)
def stell(m, flags=7, seite=3, nid=NID): return m.cmd(0x38, flags, seite, *nid)
def funk(flags=7, seite=3, nid=NID, P=80, trig=1, an=True, **k):
    """Lampe, die auf ihre Fernbedienung hoert, Licht von Hand an"""
    c, p = start(); c.volt = volt(P); c.tick(14 * 32); m = setup(c); need(m.save(config(k.pop("modes", [M1, M2]), trigger=trig, **k)) and stell(m, flags, seite, nid), "stellen"); m.write(c.h[2], b"\x30"); c.tick(80)
    if an: c.btn(); c.tick(24)
    return c, p
def ruhig(c, typ=7):
    """Blitzgrenze abwarten: was als naechstes heller wird, war es zuletzt vor mindestens 11 Schritten, letzter Gruppen-Modus vor einer Sekunde"""
    if typ in (8, 9): c.tick(32)
    while any((c.rd(SYM["ticks"]) - c.rd(SYM["t_rise"] + 4 * g)) & 0xFFFFFFFF < 11 for g in ((0, 1, 2), (0,), (1,), (2,))[c.var("sig_s")]): c.tick()
def sende(c, wert, n=1, typ=7, **k):
    """n gleiche Pakete, alle 0,1 s eines"""
    ruhig(c, typ)
    for i in range(n): need(c.funkt(lumos(typ, wert, **k)), "hoert nicht zu"); c.tick(3 if i < n - 1 else 1)
def zeit(c, f, hoechst):
    """Schritte, bis f() nicht mehr gilt"""
    for i in range(hoechst):
        if not f(): return i
        c.tick()
    return hoechst
def bremst(c): return bool(c.duty) and c.duty[1:] == (100, 100, 100, 0)
def ringe(c, n=32):
    out = []
    for _ in range(n): c.tick(); out.append(c.duty or (0,) * 5)
    return out
def blinkt(c, w):
    """Gelb im Takt 8 an, 8 aus; w: so sieht der Modus sonst aus"""
    x = ringe(c, 48); g = [d[4] for d in x]; k = next((i for i in range(17) if g[i] and not g[i - 1]), -1)
    return k >= 0 and all((d[4] == (99 if (i - k) // 8 % 2 == 0 else 0)) and d[3] == (0 if d[4] else w[3]) and d[:3] == w[:3] for i, d in enumerate(x) if i >= k)
def t_funk_stellen():
    """Befehle 38, 39, 3A und Ansicht 17"""
    c, p = start(); c.volt = volt(80); c.tick(14 * 32); m = setup(c); s = sicht(m); need(s == dict(flags=0, seite=0, nid=bytes(4), st=0, rest=0, zeigt=0, alle=0, eigen=0, schwach=0, liste=[]), f"ab Werk {s}"); need(m.save(config([M1, M2], trigger=1)), "s"); c.tick(10); m.cmd(2, 1, 0); c.tick(400); need(not c.horch_n, "ab Werk hoert sie nie zu")
    for d in ((16, 0), (128, 3), (7, 4), (7, 255)): need(not m.cmd(0x38, *d, *NID), f"abgelehnt {d}")
    need(not m.cmd(0x38, 7, 0, 1, 2, 3) and not m.cmd(0x38, 7, 0, *NID, 0) and not m.cmd(0x38) and not m.cmd(0x39) and not m.cmd(0x39, 2) and not m.cmd(0x39, 1, 1) and not m.cmd(0x3A) and not m.cmd(0x3A, 0x10, 0) and not m.cmd(0x3A, 0x40) and not m.cmd(0x3A, 0xF1), "falsche Laenge oder Werte"); need(sicht(m) == s and not c.horch_n and c.duty == (30, 0, 0, 20, 0), "nichts geaendert"); ok("Ab Werk alles aus, unsinnige Befehle abgelehnt")
    n0 = c.loesch; need(stell(m, 15, 2) and not m.status()[3] & 8, "gestellt, noch nicht gespeichert"); c.tick(20); need(stell(m, 7, 1), "nochmal"); need(c.horch == 60, "hoert sofort zu"); c.tick(50); need(c.loesch == n0, "wartet 2 s"); c.tick(30); need(c.loesch == n0 + 1 and m.status()[3] & 8 and c.horch == 60, "einmal gespeichert, hoert wieder zu"); need(stell(m, 7, 1), "gleich"); c.tick(100); need(c.loesch == n0 + 1, "unveraendert: nicht schreiben"); ok("Einstellungen: einmal schreiben, 2 s nach der letzten Aenderung")
    s = sicht(m); need((s["flags"], s["seite"], s["nid"], s["st"]) == (7, 1, NID, 1), f"{s}"); need(stell(m, 7, 1, bytes(4)) and sicht(m)["flags"] == 6 and sicht(m)["st"] == 0 and not c.horch, "NETID 0 loescht die Kopplung"); need(stell(m, 7, 1, b"\xff" * 4) and sicht(m)["st"] == 0 and not c.horch, "FFFFFFFF ist keine"); need(stell(m, 6, 1) and not c.horch and stell(m, 7, 1) and c.horch, "Schalter"); ok("NETID 0 und FFFFFFFF: hoert nicht zu")
    m.write(c.h[2], b"\x30"); c.tick(4); need(c.duty and c.horch == 96, "ohne Verbindung groesseres Fenster"); n1 = c.loesch; c.tick(8); need(c.loesch == n1, "schon gespeichert"); m = setup(c); stell(m, 5, 2); m.write(c.h[2], b"\x30"); c.tick(8); d = neustart(c); d.btn(); d.tick(8); need(d.horch == 96 and sicht(setup(d))["flags"] == 5, "beim Beenden sofort gespeichert"); ok("Ende des Einstell-Modus speichert sofort, ueberlebt den Neustart")
    c, p = funk(an=False); need(not c.horch_n, "Licht aus: hoert nicht zu"); m = setup(c); c.tick(200); need(not c.horch_n, "auch im Einstell-Modus nicht"); sicht(m); c.tick(3); need(c.horch == 60, "Seite offen: zuhoeren"); need(c.funkt(lumos(7, 0x10)), "Paket"); c.tick(1); need(not c.duty and sicht(m)["liste"][0][:4] == (7, 16, -50, 1), "ohne Licht nur in der Liste"); c.tick(5 * 32 + 2); need(not c.horch, "5 s spaeter nicht mehr"); sicht(m); c.tick(3); m.cmd(0x35, 0); c.tick(2); need(not c.horch, "andere Ansicht"); ok("Einstell-Modus ohne Licht: zuhoeren nur, solange die Seite offen ist")
def t_funk_liste():
    """Zaehler und Liste der gehoerten Nachrichten"""
    c, p = funk(); m = setup(c); m.cmd(0x35, 0); z = lambda *a, r=-50, **k: (c.funkt(lumos(*a, **k), r), c.tick(1)); [z(7, 0) for _ in range(20)]; c.tick(32); z(7, 0x10, r=-90); s = sicht(m); need([x[:4] + x[5:] for x in s["liste"]] == [(7, 16, -90, 1, 1), (7, 0, -50, 1, 20)] and s["liste"][1][4] in (1, 2) and s["alle"] == 21 == s["eigen"], f"{s}"); c.tick(96); z(7, 0); need([x[5] for x in sicht(m)["liste"]] == [1, 1, 20], "nach 3 s ein neuer Eintrag")
    z(3, 55, nid=FREMD); z(1); z(6, 0, geraet=0xB1); z(8, 9, geraet=0); z(9, 1, geraet=0x77); z(5, 1); z(7, 0, nid=FREMD); s = sicht(m); need([x[:2] + x[3:4] for x in s["liste"]] == [(7, 0, 0), (5, 1, 1), (9, 1, 1), (8, 9, 1), (6, 0, 1), (1, 0, 1), (3, 55, 0), (7, 0, 1)] and s["alle"] == 29 and s["eigen"] == 27, f"{s}")
    z(3, 55, nid=FREMD); s = sicht(m); need([x[0] for x in s["liste"]] == [3, 7, 5, 9, 8, 6, 1, 7] and s["liste"][0][5] == 2, "gleiche Nachricht rueckt nach vorn"); ok("Liste: neueste zuerst, gleiche zusammengefasst, 8 Plaetze")
    n = s["alle"]; alt = s["liste"]
    for d in (lumos(7, 1, geraet=0x52), lumos(7, 1, geraet=0x02), lumos(1, geraet=0xC2), lumos(7, 1).replace(b"\xcc", b"\xcd"), lumos(7, 1).replace(b"\x04\x0f", b"\x05\x0f"), lumos(7, 1).replace(b"\x04\x0f", b"\x04\x0e"), b"", b"\0" * 31, b"\x1f" + b"\xff" * 30, b"\x1e\xff\x04\x0f\x07\xcc", b"\x02\xff\x04", b"\x03\xff\x04\x0f", b"\x0a\xff\x04\x0f\x07\xcc" + NID + b"\0", lumos(7, 1)[:-6], b"\xff" * 31, b"\x01", b"\x03\x19\0\0\2\1\6\x0b"): need(c.funkt(d), "?"); c.tick(1)
    s = sicht(m); need(s["alle"] == n and [x[:4] for x in s["liste"]] == [x[:4] for x in alt], f"Unsinn zaehlt nicht {s}")
    for d in (lumos(7, 1, vorn=b"", hinten=b""), lumos(7, 1, vorn=b"\0\0\0"), lumos(7, 1, vorn=b"\x05\xff\x4c\0\x10\0"), lumos(7, 1, vorn=b"\x03\xff\x04\x0f\2\1\6"), lumos(7, 1, geraet=0xBF)): n += 1; need(c.funkt(d), "?"); c.tick(1); need(bremst(c) and sicht(m)["alle"] == n, d.hex()); sende(c, 0); n += 1; need(not bremst(c), "aus")
    c.wr(SYM["hrd_all"], 65534); c.wr(SYM["hrd_own"], 65535); [z(7, 0) for _ in range(4)]; s = sicht(m); need(s["alle"] == 65535 == s["eigen"], "Zaehler bleiben stehen"); c.tick(1); jump(c, 70000); need(sicht(m)["liste"][0][4] == 65535, "Sekunden bleiben stehen") if m.conn else None; ok("Unsinn und fremde Geraete zaehlen nicht, die Reihenfolge der Teile ist egal")
def t_funk_zeigt():
    """Was die Lampe zeigt: Bremse, Blinker, Seiten, Zeiten, Wiederholungen, Taste"""
    c, p = funk(); need(c.duty == (30, 0, 0, 20, 0) and c.horch == 96, "Anfang"); need(c.funkt(bytes.fromhex("031900000201060cff040f07cc1122334400420104094c4d4d")), "hoert"); c.tick(); need(c.duty == (30, 100, 100, 100, 0), f"Bremse {c.duty}"); k = zeit(c, lambda: bremst(c), 200); need(79 <= k <= 81 and c.duty == (30, 0, 0, 20, 0), f"2,5 s: {k}")
    sende(c, 1, 60); need(bremst(c), "bremst lange"); k = zeit(c, lambda: bremst(c), 200); need(79 <= k <= 81, f"ab dem letzten Paket {k}"); sende(c, 1); c.tick(10); need(bremst(c), "an"); sende(c, 0); need(c.duty == (30, 0, 0, 20, 0), "sofort aus"); sende(c, 0x0F); need(bremst(c), "jeder Wert ausser 0"); sende(c, 0); ok("Bremse: drei rote LEDs voll, Weiss wie im Modus, 2,5 s nach dem letzten Paket aus, bei 0 sofort")
    need(c.funkt(bytes.fromhex("031900000201060cff040f07cc1122334400421004094c4d4d")), "hoert"); c.tick(); need(c.duty == (30, 0, 0, 0, 99), f"beginnt mit an {c.duty}"); need([d[4] for d in ringe(c, 40)] == [99] * 7 + [0] * 8 + [99] * 8 + [0] * 8 + [99] * 8 + [0], "1/4 s an, 1/4 s aus"); need(blinkt(c, (30, 0, 0, 20)), "Takt"); sende(c, 0); need(c.duty == (30, 0, 0, 20, 0), "aus"); ok("Blinker: gelber Ring 1/4 s an, 1/4 s aus, der Rest wie im Modus")
    g = lambda: any(d[4] for d in ringe(c, 17))
    for w, sek in ((0x10, 45), (0x20, 45), (0x30, 600)):
        c.tick(100); sende(c, w, 20); jump(c, sek - 2 - 58 / 32); need(g(), "noch da"); c.tick(80 - 17); need(not g() and c.duty == (30, 0, 0, 20, 0), f"{w:#x} endet nach {sek} s"); c.tick(100)
    sende(c, 0x10); [(sende(c, 0x10), c.tick(63)) for _ in range(21)]; need(g(), "44 s"); [(sende(c, 0x10), c.tick(31)) for _ in range(6)]; need(not g(), "Wiederholungen verlaengern nicht"); sende(c, 0x10, 5); need(not g(), "und fangen nicht neu an"); c.tick(98); sende(c, 0x10); need(g(), "nach 3 s Pause neu"); sende(c, 0); ok("Links und rechts 45 s, Warnblinker 10 min, Wiederholungen verlaengern nichts")
    sende(c, 1); sende(c, 0x11); need(blinkt(c, (30, 0, 0, 20)), "Blinker schlaegt Bremse"); sende(c, 1); need(bremst(c), "nur Bremse"); sende(c, 0x20); need(blinkt(c, (30, 0, 0, 20)), "beendet die Bremse"); sende(c, 1); sende(c, 0x41, 3); sende(c, 0xF0); need(bremst(c), "Blinker 4 und 15 gibt es nicht"); k = zeit(c, lambda: bremst(c), 100); need(k < 74, f"und sie verlaengern nicht {k}"); ok("Blinker geht vor Bremse, unbekannte Blinker werden uebergangen")
    for seite, links, rechts in ((0, 0, 0), (1, 1, 0), (2, 0, 1), (3, 1, 1)):
        c, p = funk(7, seite)
        for w, soll_ in ((0x10, links), (0x20, rechts), (0x30, 1)): sende(c, 1); sende(c, w); need(blinkt(c, (30, 0, 0, 20)) if soll_ else set(ringe(c, 40)) == {(30, 0, 0, 20, 0)}, f"Seite {seite}, {w:#x}"); sende(c, 0)
        sende(c, 0x21 if seite == 1 else 0x11); need(bremst(c) if not links or seite == 1 else blinkt(c, (30, 0, 0, 20)), f"Seite {seite}: Bremse mit fremdem Blinker")
    ok("Seiten: Mitte nur Warnblinker, links, rechts, beide; der andere Blinker beendet die Bremse")
    for flags, br, bl in ((1, 0, 0), (3, 1, 0), (5, 0, 1), (6, None, None)):
        c, p = funk(flags)
        if br is None: need(not c.horch_n and c.duty, "Empfang aus"); continue
        sende(c, 1); need(bremst(c) == bool(br), "Schalter Bremse"); sende(c, 0x30); need(blinkt(c, (30, 0, 0, 20)) == bool(bl), "Schalter Blinker")
    ok("Schalter fuer Bremslicht, Blinker und Empfang")
def t_funk_taste():
    """Taste, Licht aus, fremde Nachrichten, Modus laeuft im Takt weiter"""
    c, p = funk()
    for w in (1, 0x10, 0x30):
        c.tick(100); sende(c, w, 3); need(bremst(c) or c.duty[4], "Signal"); m0 = c.var("cur_mode"); c.btn(); need(c.var("cur_mode") != m0 if m0 == 0 else not c.duty, "Taste tut, was sie soll"); soll_ = (10, 5, 5, 0, 40)
        if m0 == 0: sende(c, w, 20); need(set(ringe(c, 40)) == {soll_}, f"Taste beendet {w:#x}, Wiederholungen bringen nichts zurueck {set(ringe(c, 40))}"); sende(c, 0); sende(c, w); need(set(ringe(c, 30)) != {soll_}, "neues Signal wieder da"); sende(c, 0)
        else: c.tick(16); need(not c.horch and set(ringe(c, 20)) == {(0,) * 5}, "Licht aus: alles aus")
        c.tick(30)
        while not c.duty or c.var("cur_mode"): c.btn(); c.tick(30)
    ok("Taste: naechster Modus oder aus, das Signal ist beendet und kommt mit denselben Paketen nicht wieder")
    c, p = funk(); sende(c, 1, 2); c.btn(); sende(c, 1, 60); need(not bremst(c), "stumm, solange dieselben Pakete kommen"); c.tick(97); sende(c, 1); need(bremst(c), "nach 3 s Stille ein neues Bremsen"); c.pressed = True; c.tick(60); c.pressed = False; c.tick(8); need(c.duty and not bremst(c), "langes Halten beendet es auch"); ok("Nach 3 s ohne Paket gilt es als neues Signal")
    c, p = funk(15); sende(c, 1); zw = c.duty; [need(c.funkt(d), "?") or c.tick(1) for d in (lumos(7, 0, nid=FREMD), lumos(7, 0x30, nid=NID[::-1]), lumos(6, 0), lumos(6, 1), lumos(1, nid=FREMD), lumos(3, 0), lumos(5, 0), lumos(0, 0), lumos(10, 0), lumos(255, 0), lumos(7, 0, geraet=0x32), lumos(7), lumos(9))]; need(c.duty == zw and bremst(c), "nichts davon wirkt"); m = setup(c); need(sicht(m)["nid"] == NID and c.var("cur_mode") == 0, "gleiche NETID"); ok("Fremde NETID, Nachricht 6 (Gruppe aus) und alle anderen wirken nicht")
    a, b = (funk(modes=[mode(80, 0, 0, 0, 0, fx=(5,) * 5, speed=20), mode(20, 60, 60, 30, 0, fx=(3, 1, 0x81, 6, 0), speed=13)])[0] for _ in range(2)); [x.btn() for x in (a, b)]; gleich = 0
    for i in range(700):
        if i in (50, 130): a.funkt(lumos(7, 1))
        if i in (100, 330): a.funkt(lumos(7, 0x31 if i == 100 else 0))
        a.tick(); b.tick(); x, y = a.duty or (0,) * 5, b.duty or (0,) * 5; need(x[0] == y[0], "Weiss immer wie im Modus"); gleich += x == y; need(i < 331 or x == y, f"Schritt {i}: danach im Takt {x} {y}")
    need(gleich < 600, "Signal war zu sehen"); need(a.var("t_fx") == b.var("t_fx"), "Takt"); ok("Der Modus laeuft unter dem Signal weiter und ist danach genau im Takt")
def t_funk_gruppe():
    """Modus der Gruppe: Nachrichten 8 und 9"""
    MO5 = [mode(10 * (i + 1)) for i in range(4)]; c, p = funk(15, modes=MO5); cm = lambda: c.var("cur_mode"); t = c.var("t_on")
    sende(c, 2, typ=9, geraet=0); need(cm() == 2 and c.duty[0] == 30, "Nachricht 9"); sende(c, None, typ=8, geraet=0x91, stufe=0x3F); need(cm() == 1, "Nachricht 8: Bit 5 und 6"); sende(c, 9, typ=8, stufe=0xFF); need(cm() == 3, "Bit 7 zaehlt nicht"); sende(c, 4, typ=9); sende(c, 255, typ=9); need(cm() == 3 and c.duty[0] == 40, "gibt es nicht"); sende(c, 0, typ=9, nid=FREMD); need(cm() == 3, "fremde Gruppe"); need(c.var("t_on") == t, "Abschaltzeit laeuft weiter"); ok("Modus der Gruppe aus den Nachrichten 8 und 9, unbekannte Nummern uebergangen")
    c.tick(100); sende(c, 1, 3, typ=9); need(cm() == 1, "1"); c.btn(); need(cm() == 2, "selbst weiter"); sende(c, 1, 40, typ=9); need(cm() == 2, "Wiederholungen aendern nichts"); c.tick(97); sende(c, 1, typ=9); need(cm() == 1, "spaeter wieder"); sende(c, 0x10, 2); need(blinkt(c, (20, 0, 0, 0)), "Blinker"); sende(c, 3, typ=9); c.tick(11); need(blinkt(c, (40, 0, 0, 0)) and cm() == 3, "Modus wechselt unter dem Blinker"); sende(c, 0); ok("Wiederholungen stoeren die eigene Wahl nicht, ein Signal laeuft weiter")
    c.btn(); c.tick(30); need(not c.duty and not c.horch and not c.funkt(lumos(9, 1)), "Licht aus: hoert nichts"); c, p = funk(7, modes=MO5); sende(c, 2, typ=9); sende(c, 0, typ=8, stufe=0x40); need(cm() == 0, "Schalter aus"); c, p = funk(15, modes=[M1]); sende(c, 0, typ=9); sende(c, 1, typ=9); need(cm() == 0 and c.duty, "nur ein Modus"); ok("Schalter aus oder Licht aus: kein Wechsel, das Licht geht nie an oder aus")
    c, p = funk(15, modes=MO5, auto=2); [(c.funkt(lumos(9, i % 4)), c.tick(32)) for i in range(118)]; need(c.duty, "an"); c.tick(3 * 32); need(not c.duty, "Abschaltzeit trotz Gruppe"); ok("Staendig neue Gruppen-Modi verlaengern die Abschaltzeit nicht")
def t_funk_lernen():
    """Fernbedienung koppeln"""
    def an(flags=0, seite=0, nid=bytes(4)): c, p = start(); m = setup(c); need(stell(m, flags, seite, nid) and m.cmd(0x39, 1), "lernen"); c.tick(3); return c, m
    EIN = lambda c: [x & 255 for x in struct.unpack("<24I", c.ram[SYM["log_buf"] - RAM0:SYM["log_buf"] - RAM0 + 96])]
    c, m = an(); s = sicht(m); need(c.horch == 60 and s["st"] == 2 and s["rest"] == 60 and s["flags"] == 0, f"{s}"); c.tick(32 * 5); need(sicht(m)["rest"] in (54, 55), "Rest"); need(c.funkt(bytes.fromhex("031900000201060bff040f01cc11223344004204094c4d4d"), -65), "?"); c.tick(1); s = sicht(m); need((s["st"], s["flags"], s["seite"], s["nid"], s["rest"], s["alle"]) == (3, 7, 0, NID, 0, 1) and s["liste"][0][3] == 1, f"gelernt {s}"); need(EIN(c).count(24) == 1 and not c.duty, "Protokoll"); c.tick(8); need(not c.horch or c.horch == 60, "?"); c.tick(80); need(c.flash[BOND + 1408] == 7 and bytes(c.flash[BOND + 1410 + i] for i in range(4)) == NID, "Flash"); ok("Lernen: -65 dBm reicht, NETID gespeichert, Empfang, Bremse und Blinker an")
    need(stell(m, 7, 2) and sicht(m)["st"] == 1, "38 beendet die Anzeige"); need(m.cmd(0x39, 1), "nochmal"); c.tick(2); c.funkt(lumos(1, nid=FREMD)); c.tick(1); need(sicht(m)["nid"] == FREMD, "neue ersetzt alte"); m.write(c.h[2], b"\x30"); c.tick(5); m = setup(c); s = sicht(m); need(s["st"] in (0, 1) and s["nid"] == FREMD and s["flags"] == 7, f"nach dem Ende {s}"); ok("Neue Fernbedienung ersetzt die alte, Ende des Einstell-Modus loescht die Anzeige")
    c, m = an(8, 1); c.funkt(lumos(1)); c.tick(1); need(sicht(m)["flags"] == 9, "Schalter bleiben, nur Empfang dazu"); c, m = an()
    for d, r_ in ((lumos(1), -66), (lumos(1), -100), (lumos(1), -128), (lumos(1, nid=bytes(4)), -40), (lumos(1, nid=b"\xff" * 4), -40), (lumos(1, geraet=0x12), -40), (lumos(1, geraet=0xC1), -40), (lumos(7, 1), -40), (lumos(6, 1), -40), (lumos(9, 1), -40)): need(c.funkt(d, r_), "?"); c.tick(1)
    s = sicht(m); need(s["st"] == 2 and s["schwach"] == 3 and s["nid"] == bytes(4) and s["flags"] == 0, f"{s}"); need(not c.duty, "dunkel"); c.funkt(lumos(1, geraet=0xB0), 5); c.tick(1); need(sicht(m)["st"] == 3, "Geraet B, starkes Signal"); need(m.cmd(0x39, 1) and sicht(m)["schwach"] == 0, "Zaehler beginnt neu"); ok("Zu schwach, leere NETID, falsches Geraet und andere Nachrichten: lernt nicht")
    c, m = an(); c.tick(59 * 32 - 8); need(sicht(m)["st"] == 2 and sicht(m)["rest"] <= 1, f"{sicht(m)}"); c.tick(40); s = sicht(m); c.tick(2); need(s["st"] == 4 and not c.horch and s["rest"] == 0 and EIN(c).count(25) == 1, f"Zeit um {s}"); c.tick(300); need(sicht(m)["st"] == 4 and m.cmd(0x39, 0) and sicht(m)["st"] == 0, "Stopp loescht die Anzeige"); c.funkt(lumos(1)); c.tick(2); need(sicht(m)["nid"] == bytes(4), "nichts gelernt"); ok("60 s ohne Fernbedienung: Zeit abgelaufen")
    c, m = an(); need(m.cmd(0x39, 0), "Stopp"); c.tick(2); need(not c.horch and sicht(m)["st"] == 0, "aus"); c, m = an(); m.drop(); c.tick(2); need(not c.horch, "Abriss beendet das Lernen"); c.tick(100); m = Guest(c, "mac"); m.connect(); m.sub(3); need(sicht(m)["st"] == 0 and not c.horch, "bleibt beendet"); c, m = an(); m.write(c.h[2], b"\x30"); c.tick(3); need(not c.horch and not c.var("learn_st") & 255, "Ende des Einstell-Modus"); c, m = an(); c.btn(); c.tick(3); need(not c.horch, "Taste beendet beides"); ok("Stopp, Abriss, Ende und Taste beenden das Lernen")
    c, m = an(); need(stell(m, 15, 1, bytes(4)), "stellen"); s = sicht(m); need(s["st"] == 2 and s["flags"] == 14, "38 beim Lernen: laeuft weiter"); c.tick(90); need(c.horch == 60 and sicht(m)["st"] == 2, "nach dem Speichern wieder"); c.funkt(lumos(1)); c.tick(1); need(sicht(m)["flags"] == 15 and sicht(m)["seite"] == 1, "gelernt"); c, m = an(); c.pressed = True; r_ = c.tick(5 * 32 + 150); need(r_ == "BOOTLOADER", "5 s halten"); ok("Einstellen waehrend des Lernens geht, 5 s halten auch")
def t_funk_test():
    """Test-Befehl 3A"""
    c, p = start(); m = setup(c); need(m.cmd(0x3A, 1) and c.duty == (0, 100, 100, 100, 0), f"ohne Licht nur das Signal {c.duty}"); need(sicht(m)["zeigt"] == 1 and not c.horch_n, "Anzeige"); k = zeit(c, lambda: bremst(c), 100); need(70 <= k <= 80 and c.duty is None and sicht(m)["zeigt"] == 0, f"{k}"); need(m.cmd(0x3A, 0x10) and c.duty is None, "Seite Mitte: Links zeigt sie nicht"); need(m.cmd(0x3A, 0x30) and blinkt(c, (0,) * 4) and sicht(m)["zeigt"] == 0x30, "Warnblinker"); need(m.cmd(0x3A, 0) and c.duty is None, "aus"); need(not m.cmd(0x3A, 0x50), "gibt es nicht"); ok("Test ohne Licht, ohne Empfang und ohne Fernbedienung")
    need(stell(m, 0, 1) and m.cmd(0x3A, 0x10) and blinkt(c, (0,) * 4) and m.cmd(0x3A, 0x20) and c.duty is None and m.cmd(0x3A, 0x11) and sicht(m)["zeigt"] == 0x11, "Seite links"); m.write(c.h[2], b"\x30"); c.tick(4); need(c.duty is None, "Ende: Test aus"); m = setup(c); m.cmd(0x3A, 0x30); c.tick(3); need(c.duty, "an"); m.drop(); c.tick(2); need(c.duty is None, "Abriss: Test aus"); ok("Test endet mit dem Einstell-Modus und bei Abriss")
    m = Guest(c, "mac"); m.connect(); m.sub(3); need(m.save(config([M1, M2])) and m.cmd(2, 1, 1), "Licht"); need(m.cmd(0x3A, 1) and c.duty == (10, 100, 100, 100, 0), "ueber dem Modus"); need(m.cmd(2, 0, 0) and c.duty is None and sicht(m)["zeigt"] == 0, "Licht aus beendet es"); need(m.cmd(3, *mode(50, yel=30)) and m.cmd(0x3A, 0x30), "Vorschau"); need(blinkt(c, (50, 0, 0, 0)), "ueber der Vorschau"); need(m.cmd(4) and m.cmd(0x3A, 0) and c.duty is None, "aus"); m.cmd(0x3A, 0x30); c.tick(3); need(m.cmd(2, 1, 0) and blinkt(c, (30, 0, 0, 20)), "Licht an waehrend des Tests"); m.cmd(0x3A, 0); c.volt = 700; c.tick(90 * 32); need(c.var("bat_cut") and not c.duty and not m.cmd(0x3A, 1) and c.duty is None, "bei leerem Akku abgelehnt"); ok("Test ueber Modus und Vorschau, bei leerem Akku abgelehnt")
    c, p = start(); m = setup(c); m.cmd(0x3A, 0x30); c.tick(3); m.write(c.h[2], b"\x36"); c.tick(60); need(not c.duty and not c.out >> 27 & 1, "ganz aus"); c, p = start(); m = setup(c); m.cmd(0x3A, 0x30); m.write(c.h[2], b"\x20DFU"); c.tick(3); need(c.duty is None and c.tick(150) == "BOOTLOADER", "Update-Modus"); ok("Ganz aus und Update-Modus beenden den Test")
def uhr_an(c, sek=0): w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(4 + 32 * sek); return w
def eintraege(c): return [x & 255 for x in struct.unpack("<24I", c.ram[SYM["log_buf"] - RAM0:SYM["log_buf"] - RAM0 + 96])]
def t_funk_uhr():
    """Zuhoeren neben der Uhr und dem iPhone; Abriss, Training zu Ende, Einstell-Modus, Ladepad"""
    c, p = funk(an=False); w = uhr_an(c, 5); need(c.duty and c.horch == 60 and signal(c)[2], "Training: hoert mit kleinem Fenster zu, Akku-Signal laeuft daneben"); n0 = len(w.notes); sende(c, 0x30); c.tick(320); need(9 <= len(w.notes) - n0 <= 11 and w.conn, "Uhr bekommt ihre Werte"); a = c.horch_n; c.tick(600); need(c.horch_n == a, "ohne Neustarts")
    w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(1); need(w.sees() and not c.horch and c.adv_int == 338, "Abriss: sofort auffindbar, hoert nicht zu"); need(not c.funkt(lumos(7, 0)), "taub"); c.tick(5 * 32); need(blinkt(c, (30, 0, 0, 20)) and not c.horch, "der Warnblinker laeuft weiter"); w.connect(); c.tick(20); need(not c.horch, "noch kein Abo"); w.sub(0x2A5B); c.tick(4); need(c.horch == 60, "Uhr wieder da"); ok("Uhr und Zuhoeren zusammen; bei einem Abriss geht das Wiederfinden vor")
    w.drop(); c.tick(29 * 32); need(c.duty and c.var("sig_turn") == 3, "noch da"); c.tick(2 * 32); need(not c.duty and not c.horch and not c.var("sig_turn"), "Uhr kommt nicht wieder: Licht und Signal aus"); w.connect(); w.sub(0x2A5B); c.tick(4); need(c.duty == (30, 0, 0, 20, 0), "neues Training ohne altes Signal"); sende(c, 0x30); w.sub(0x2A5B, 0); c.tick(4); need(not c.horch and c.duty, "Training zu Ende"); c.tick(31 * 32); need(not c.duty and w.conn and not c.var("sig_turn"), "aus"); ok("Training zu Ende waehrend des Warnblinkens: Licht und Signal gehen zusammen aus")
    c, p = funk(trig=0); p.connect(); need(p.pair(), "k"); c.tick(4); need(c.horch == 60, "iPhone"); p.finish(); c.tick(12 * 32); need(c.horch == 60 and c.flash[BOND] == 0x31, "Kopplung bei Licht gespeichert, hoert wieder zu"); sende(c, 1); p.note(5, "Firefly aus"); need(not c.duty and not c.horch and not c.var("sig_brake"), "aus"); p.note(6, "Firefly an"); c.tick(4); need(c.duty == (30, 0, 0, 20, 0) and c.horch == 60, "an"); p.drop(); c.tick(2); need(p.sees() and c.horch == 96, "iPhone weg: groesseres Fenster"); ok("Mit dem iPhone genauso")
    c, p = funk(); sende(c, 0x30); m = setup(c); need(c.duty == (30, 0, 0, 20, 0) and c.horch == 60, "Einstell-Modus: Signal aus, Licht bleibt"); sende(c, 1); need(m.cmd(3, *mode(50, yel=20)) and c.duty == (50, 100, 100, 100, 0), "Bremse ueber der Vorschau"); m.drop(); c.tick(2); need(c.horch == 96 and c.duty == (30, 0, 0, 20, 0), "Mac weg"); c.tick(121 * 32); need(c.horch == 96 and Guest(c, "uhr").sees(), "wieder Uhr"); ok("Einstell-Modus und zurueck")
    c, p = funk(auto=1); sende(c, 0x30); c.tick(61 * 32); need(not c.duty and not c.horch, "Abschaltzeit"); c.btn(); c.tick(4); need(c.duty == (30, 0, 0, 20, 0), "danach normal"); sende(c, 0x30); [c.btn() for _ in range(5)]; need(not c.horch and not c.var("sig_turn"), "ganz aus"); c.tick(60); need(not c.duty and not c.out >> 27 & 1 and not c.adv, "Versorgung ab"); c.btn(); c.tick(4); need(c.duty == (30, 0, 0, 20, 0) and c.horch == 96, "wieder an"); pad(c, 60); need(c.duty and c.horch == 96, "Licht auf dem Pad"); c.btn(); c.tick(20); c.btn(); jump(c, 130); c.tick(20); need(not c.duty and ansage(c) and not c.horch, "Durchsage beim Laden"); ok("Abschaltzeit, ganz aus und Ladepad")
    c, p = funk(); alt = c.loesch; sende(c, 0x30); c.btn(); c.tick(20); c.btn(); c.btn(); need(c.var("show") & 255 == 1, "Akku-Anzeige"); c.tick(40); c.btn() if not c.var("light") else None; c, p = funk(); c.btn(); c.btn(); c.tick(30); need(c.var("show") & 255 == 1 and c.duty and c.var("light"), "Akku-Anzeige"); need(c.funkt(lumos(7, 1)), "hoert"); c.tick(); need(c.duty[1:4] == (100, 100, 100), "Bremse geht vor"); sende(c, 0); need(max(c.duty or (0,)) <= 5, "Anzeige laeuft weiter"); c.tick(400); need(c.duty == (30, 0, 0, 20, 0), "danach das Licht"); ok("Bremse waehrend der Akku-Anzeige geht vor, die Anzeige laeuft darunter weiter")
def t_funk_faelle():
    """Fehler vom SoftDevice, Flash, 5 s halten"""
    AN, AUS = L["S_SCAN"], L["S_SCANOFF"]; tk = lambda c: c.rd(SYM["ticks"])
    for code in (4, 7, 8, 16, 17, 19, 0x3000):
        c, p = funk(an=False); c.streng = False; z = []; c.stoer = lambda n, a: (z.append(tk(c)), code)[1] if n == AN else 0; w = uhr_an(c); n0 = len(w.notes); c.tick(60 * 32); need(c.duty == (30, 0, 0, 20, 0) and w.conn and 58 <= len(w.notes) - n0 <= 62 and signal(c)[2], f"Fehler {code}: Licht, Uhr, Akku-Signal"); need(6 <= len(z) <= 7 and all(b - a >= 320 for a, b in zip(z, z[1:])), f"Fehler {code}: {z}")
        w.lost(); w.ev("DISCONNECTED", conn=b"\0\0"); c.tick(1); need(w.sees(), "sofort auffindbar"); w.connect(); w.sub(0x2A5B); need(eintraege(c).count(26) == 1, f"einmal im Protokoll {eintraege(c)}"); m = setup(c); c.tick(31 * 32); m.cmd(2, 1, 0); c.tick(2); s = sicht(m); need(s["st"] == 5, f"Ansicht {s['st']}"); c.stoer = None; c.tick(11 * 32); need(c.horch and sicht(m)["st"] == 1, "danach geht es wieder")
    ok("Zuhoeren geht nicht (7 Fehlercodes): Licht, Uhr und Akku-Signal merken nichts, hoechstens alle 10 s ein Versuch, ein Eintrag im Protokoll")
    c, p = funk(an=False); c.streng = False; c.horch = 96; c.btn(); c.tick(4); need(not c.horch, "altes Zuhoeren beendet"); c.tick(11 * 32); need(c.horch == 96, "neu gestartet"); c.stoer = lambda n, a: 8 if n == AUS else 0; w = uhr_an(c); need(c.duty and w.conn, "Beenden geht nicht"); c.stoer = None; c.horch = 0; c.tick(12 * 32); need(c.horch == 60, "erholt sich"); c.streng = True; c.horch = 0; c.evq.append(struct.pack("<HHHH", 27, 8, 0xFFFF, 0) + bytes([2]) + bytes(39)); c.tick(3); need(c.horch == 60, "Zeitablauf vom SoftDevice"); ok("Laeuft noch ein altes, laesst es sich nicht beenden oder laeuft es ab: erholt sich")
    c, p = funk(); w = uhr_an(c); c.streng = False; c.stoer = lambda n, a: 19 if n == 0x73 and a == 0 and c.horch else 0; w.drop(); need(w.sees(), "Abriss"); c.wr(SYM["w_lost"], 0); c.tick(6); need(c.horch == 96, "hoert zu"); c.wr(SYM["t_adv"], tk(c) - 181 * 32); c.wr(SYM["adv_slow"], 0); c.tick(4); need(w.sees() and not c.horch and c.adv_int == 874, "Werbung bekommt den Platz"); c.stoer = None; c.tick(12 * 32); need(c.horch == 96 and w.sees(), "danach beides"); ok("Werbung startet neben dem Zuhoeren nicht: das Zuhoeren weicht")
    c, p = funk(); m = setup(c); c.tick(4); n = c.loesch; need(m.save(config([M1, M2, M1], trigger=1)), "s"); c.tick(1); need(c.loesch == n + 1 or c.pend or c.horch == 60, "Flash"); c.tick(20); need(c.horch == 60, "danach weiter"); m.cmd(0x12); m.save(config([M1], trigger=1)); a = 0
    for _ in range(12):                          # Loeschen misslingt mehrmals (Ereignis 3), dabei wird nie zugehoert
        if c.pend: c.pend = None; c.socq.append(3); a += 1; need(not c.horch, "hoert beim Speichern zu")
        c.tick()
    need(a >= 3 or c.horch == 60, f"{a}"); c.tick(20); need(c.horch == 60 and bytes(c.flash[BOND + 1408 + i] for i in range(6)) == bytes([7, 3]) + NID, "gespeichert"); ok("Speichern: solange hoert sie nicht zu, auch wenn das Loeschen misslingt")
    def lage(k):
        c, p = funk(an=k != 1)
        if k == 1: uhr_an(c, 5)
        if k == 2: sende(c, 0x30, 3)
        if k == 3: sende(c, 1, 3)
        if k == 4: uhr_an(c, 4); sende(c, 0x30); c.phone.drop()
        if k == 5: m = setup(c); m.cmd(0x39, 1); c.tick(5)
        if k == 6: m = setup(c); m.cmd(2, 0, 0); m.cmd(0x3A, 0x30); c.tick(5)
        if k == 7: c.streng = False; c.stoer = lambda n, a: 19 if n == AN else 0; c.btn(); c.tick(30)
        if k == 8: c.evq += [c.bericht(lumos(7, 1))] * 300
        return c
    for k, name in enumerate(("hoert zu", "hoert neben der Uhr zu", "Warnblinker", "Bremse", "Uhr weg, Warnblinker", "Lernen", "Test ohne Licht", "Fehler beim Zuhoeren", "viele Pakete")): c = lage(k); need(k in (4, 7) or c.horch or k == 6, name); halten(c, name)
    ok("5 s halten fuehrt aus jedem neuen Zustand in den Bootloader"); c = lage(2); c.rom[SYM["app_poll"] - BASE:SYM["app_poll"] - BASE + 2] = b"\xfe\xe7"; c.cache.clear(); need(c.tick(140) == "BOOTLOADER", "Haenger"); c = lage(0); m = setup(c); m.write(c.h[2], b"\x20DFU"); need(c.tick(150) == "BOOTLOADER", "Update-Modus"); ok("Haenger und Update-Modus auch")
def t_funk_flut():
    """Stadtverkehr: hunderte fremde Pakete je Sekunde, dazu kaputte, mitten drin die eigene Fernbedienung, die Uhr und die Taste"""
    rnd = random.Random(5)
    def fremd():
        a = rnd.randrange(12); r = rnd.randbytes
        return (b"", bytes(31), r(31), r(rnd.randrange(32)), b"\2\1\6\x1a\xff\x4c\0\2\x15" + r(21), b"\x1f\xff" + r(29), b"\x03\xff\x04\x0f", b"\2\1\6\x0b\xff\x04\x0f\7", lumos(7, 1, nid=r(4)), lumos(rnd.randrange(256), rnd.randrange(256), nid=FREMD, geraet=rnd.randrange(256)), lumos(7, 1)[:rnd.randrange(8, 20)], b"\x1e\xff\x04\x0f\7\xcc" + NID + b"\0")[a][:31]
    c, p = funk(15, an=False); w = uhr_an(c, 4); n0, t0 = len(w.notes), c.rd(SYM["ticks"]); nr = 0; z0 = c.n
    for i in range(60 * 32):
        for _ in range(16): nr += c.funkt(fremd(), rnd.randrange(-100, 0))
        if i % 320 == 100: c.evq.insert(rnd.randrange(len(c.evq) + 1), c.bericht(lumos(7, 1))) if c.horch else None
        c.tick(); need((c.duty == (30, 0, 0, 20, 0)) == (not 1 <= (i - 100) % 320 <= 79 or i < 100) or (i - 100) % 320 in (0, 1, 79, 80, 81), f"Schritt {i} {c.duty}")
    need(nr >= 30000 and 59 <= len(w.notes) - n0 <= 61 and w.conn and c.rd(SYM["ticks"]) - t0 == 1920 and c.var("cur_mode") == 0, f"{nr} Pakete, {len(w.notes) - n0} Werte fuer die Uhr"); ok(f"500 fremde Pakete je Sekunde, eine Minute: Uhr, Licht und Bremse normal, {(c.n - z0) // nr if c.n > z0 else '?'} Befehle je Paket")
    for k in range(25):                          # Uhr reisst ab und kommt wieder, waehrend die Schlange voll ist
        [c.funkt(fremd()) for _ in range(40)]; w.lost(); e = L["DISCONNECTED"]; w.ev("DISCONNECTED", conn=b"\0\0"); c.evq.insert(rnd.randrange(len(c.evq)), c.evq.pop()); [c.funkt(fremd()) for _ in range(20)]; c.tick(1); need(w.sees() and not c.horch and c.duty, f"Abriss {k}"); c.tick(rnd.randrange(60)); w.connect(); w.sub(0x2A5B); c.tick(3); need(c.horch == 60 and c.duty, f"wieder da {k}")
    m = setup(c)
    for k in range(40): [c.funkt(fremd()) for _ in range(30)]; need(m.cmd(0x38, 7, k % 4, *NID) and sicht(m)["seite"] == k % 4, "Befehl"); m.cmd(0x3A, 0)
    ok("Abriss, Abo und Befehle vom Mac kommen zwischen den Paketen sofort an")
    c, p = funk(); c.flutlauf(200, fremd); need(c.horch and c.duty == (30, 0, 0, 20, 0), "Schlange nie leer: laeuft"); t = c.rd(SYM["ticks"]); c.flutlauf(96, fremd); need(c.rd(SYM["ticks"]) - t >= 96, "Uhr"); c.pressed = True; c.flutlauf(5, fremd); c.pressed = False; c.flutlauf(5, fremd); need(c.var("cur_mode") == 1 and c.duty == (10, 5, 5, 0, 40), "Taste"); c.flutlauf(20, lambda: lumos(7, 1)); need(bremst(c), "Bremse"); c.pressed = True; r = c.flutlauf(5 * 32 + 8, fremd); need(c.var("quit") and c.duty is None, "5 s halten"); c.pressed = False; need(c.tick(150) == "BOOTLOADER", "Bootloader"); ok("Schlange nie leer: Uhr, Taste, Licht und Watchdog laufen weiter, 5 s halten geht")
    need(c.stackmin >= RAM1 - 2048, f"Stack {RAM1 - c.stackmin}"); ok(f"Stack hoechstens {RAM1 - c.stackmin} Bytes")
def t_funk_akku():
    """Eine kurze Bremse darf die Messung nicht verfaelschen, der Schutz kommt hoechstens 10 s spaeter"""
    def lauf(c, sek, v, vs, f):
        """Spannung v, mit Signal vs; f(i) sagt, was die Fernbedienung bei Schritt i sendet"""
        for i in range(int(sek * 32)):
            w = f(i)
            if w is not None and c.horch: c.funkt(lumos(7, w))
            c.volt = vs if c.var("sig_turn") or c.var("sig_brake") else v; c.tick()
            if c.var("bat_cut"): return i / 32
        return None
    c, p = funk(); need(lauf(c, 300, 800, 690, lambda i: 1 if i % 105 == 0 else None) is None and c.var("dim") == 100 == c.var("dim_to") and c.duty and not c.var("bat_low"), "jede 3. Sekunde gebremst"); need(lauf(c, 200, 800, 690, lambda i: (0x10, 0)[i // 128 % 2] if i % 128 < 3 else None) is None and c.var("dim_to") == 100, "oft geblinkt"); ok("Acht Minuten Stop and Go mit einbrechender Spannung: nicht gedimmt, nicht abgeschaltet")
    ohne = lauf(funk()[0], 200, 700, 700, lambda i: None); need(ohne, "ohne Signal"); zeiten = [lauf(funk()[0], 200, 700, 700, f) for f in (lambda i: 1 if i % 32 == 0 else None, lambda i: 1 if i % 100 == 0 else None, lambda i: 0x30 if i % 32 == 0 else None, lambda i: (1, 0)[i // 64 % 2] if i % 64 < 2 else None, lambda i: 1 if i % 96 == 40 else None)]; need(all(z and z <= ohne + 10.5 for z in zeiten), f"{ohne} s, mit Signalen {zeiten}"); ok(f"Leerer Akku: aus nach {ohne:.0f} s, mit Dauerbremse, Blinker, Stop and Go nach {', '.join(f'{z:.0f}' for z in zeiten)} s")
    c, p = funk(); sende(c, 0x30); lauf(c, 100, 700, 700, lambda i: None); need(c.var("bat_cut") and not c.duty and not c.horch and not c.var("sig_turn"), "Abschaltung beendet das Signal"); c, p = funk(); c.wr(SYM["dim"], 50); c.wr(SYM["dim_to"], 50); sende(c, 1); need(c.duty == (15, 50, 50, 50, 0), f"gedimmt {c.duty}"); sende(c, 0x30); need(c.duty == (15, 0, 0, 0, 50), f"gedimmt {c.duty}"); ok("Akku-Reserve dimmt die Signale mit, die Abschaltung beendet sie")
    c, p = funk(P=80); a = c.db[c.h[0x2A19]][1][0]; c.btn(); c.btn(); c.tick(8); c.funkt(lumos(7, 1)); c.volt = 740; c.tick(2); need(bremst(c), "Bremse"); c.tick(10); sende(c, 0); c.volt = volt(80); c.tick(40); need(abs(c.db[c.h[0x2A19]][1][0] - a) <= 1, "Akku-Anzeige misst nicht unter der Bremse"); ok("Bremse waehrend der Akku-Anzeige verfaelscht den Akkustand nicht")
def t_funk_strecke():
    """Statistik je Modus, wenn unterwegs Signale kamen"""
    def strecke(anteil):
        c = auf(modes=[M1, M2], P=80); m = setup(c); need(stell(m), "s"); m.write(c.h[2], b"\x30"); c.tick(10); c.volt = 840; c.tick(100); jump(c, 330); c.tick(40); [jump(c, 10.5) for _ in range(5)]; geh(c, 0)
        for i in range(600 * 32 // 64):
            if i % 50 < anteil * 50: c.funkt(lumos(7, 1))
            else: c.funkt(lumos(7, 0))
            c.tick(64)
        geh(c, None); c.volt = 820; c.tick(100); jump(c, 330); c.tick(40); [jump(c, 10.5) for _ in range(5)]; return liste(c)
    g, s_ = strecke(.02); need(len(g) == 1 and g[0][0] == rcrc(M1) and g[0][3] in (9, 10) and g[0][4] in (9, 10, 11) and g[0][5] == zehntel(840) - zehntel(820) and len(s_) == 1 and s_[0][2] in (9, 10), f"selten gebremst {g} {s_}"); g, s_ = strecke(.3); need(len(g) == 1 and g[0][3] in (9, 10) and g[0][4:6] == (0, 0) and len(s_) == 1 and s_[0][2] in (9, 10), f"viel gebremst {g} {s_}"); ok("Statistik: Signale teilen keinen Eintrag; wurde viel gebremst, zaehlt die Verbrauchsmessung nicht")
def t_funk_speicher():
    """Neuer Block im Flash: Update, kaputt, zurueck zu 14"""
    bild = lambda c: bytes(c.flash[BOND + k] for k in range(4096)); L_ = 1408
    def lampe_(f): d = CPU(); d.flash = {BOND + k: b for k, b in enumerate(f)}; d.boot(); Phone(d); d.volt = volt(85); d.tick(14 * 32); return d
    def lmm(d): m = setup(d); s = sicht(m); m.write(d.h[2], b"\x30"); d.tick(12); return s["flags"], s["seite"], s["nid"]
    n16, p16 = leben(16); f = bild(n16); need(f[L_:L_ + 8] == bytes(8) and f[STORE:] == b"\xff" * (4096 - STORE), "Anfang: alles 0, Rest der Seite leer"); a = f[:L_] + b"\xff" * (4096 - L_); d = lampe_(a); e = lampe_(f); need(ansehen(d) == ansehen(e) and liste(d) == liste(e) and lmm(d) == (0, 0, bytes(4)), "Seite ohne den neuen Block"); d.btn(); d.tick(200); need(d.duty and not {L["S_SCAN"], L["S_SCANOFF"]} & d.svcs, "hoert nicht zu"); ok("Seite von 1.16 ohne Signale: alles andere bleibt, Signale aus")
    for v in (12, 13, 14):
        with Alt(v): c, p = leben(v)
        need(lmm(lampe_(bild(c))) == (0, 0, bytes(4)), f"Seite von {v}")
    d = lampe_(f); m = setup(d); need(stell(m, 13, 2), "s"); d.tick(90); m.write(d.h[2], b"\x30"); d.tick(12); g = bild(d); need(g[L_:L_ + 6] == bytes([13, 2]) + NID and g[1440:] == b"\xff" * 2656 and g[1420:1436] == bytes(16), "gespeichert"); need(g[:L_] == f[:L_], "der Rest ist Bit fuer Bit gleich"); need(lmm(lampe_(g)) == (13, 2, NID), "gelesen")
    for k in range(12): h = bytearray(g); h[L_ + k] ^= 1 << k % 8; x = lampe_(bytes(h)); need(lmm(x) == (0, 0, bytes(4)) and ansehen(x) == ansehen(lampe_(g)), f"Byte {k} kaputt")
    ok("Update von 12, 13, 14; kaputter Block: Signale aus, alles andere bleibt")
    with Alt(14): x = lampe_(g); alt = ansehen(x); m = setup(x); need(m.save(config([MO[2]], trigger=1)), "14 speichert"); x.tick(10)
    need(alt == ansehen(lampe_(g)), "14 liest dieselbe Seite"); y = lampe_(bild(x)); need(lmm(y) == (0, 0, bytes(4)) and ansehen(y)[0][8:23] == MO[2], "nach 14: Signale aus"); ok("Zurueck zu 14 und wieder her: nichts geht kaputt")
    d = lampe_(g); m = setup(d); n = d.loesch
    for k in range(60): need(stell(m, k & 15, k % 4), "s"); d.tick(6)
    need(d.loesch == n, "waehrend des Schiebens nicht schreiben"); d.tick(90); need(d.loesch == n + 1, "einmal"); m.cmd(0x3A, 0x30); [m.cmd(0x39, k % 2) for k in range(20)]; d.tick(200); need(d.loesch == n + 1, "Test und Lernen schreiben nicht"); need(stell(m, 1, 1) and m.save(config([MO[1]], trigger=1)), "s"); d.tick(100); need(d.loesch == n + 2, "zusammen mit anderen Einstellungen nur einmal"); ok("60 Aenderungen nacheinander: einmal schreiben")
STUFEN = [0]
def blitze(c, folge, takt, schritte):
    """Zwei Sender abwechselnd, alle takt Schritte ein Paket; gemessen am Ausgang der LEDs: Blitze in 32 Schritten je Gruppe (hoechstens; ein Blitz ist: dunkler, dann wieder heller. 0, 20, 100 ohne Abfall ist einer), jede einzelne Zunahme (STUFEN), laengste Zeit mit Signal am Stueck (Pause unter 3 s zaehlt nicht), letzte Zeit mit Gelb"""
    an = [[], [], []]; st = [[], [], []]; tief = [1, 1, 1]; alt = c.duty; mx = [0, 0, 0]; gelb = -1; j = 0; anf = None; lang = 0; letzt = -999
    for i in range(schritte):
        while j * takt <= i: c.funkt(lumos(7, folge[j % len(folge)])); j += 1
        c.tick(); d = c.duty or (0,) * 5
        for g, k in enumerate((1, 3, 4)):
            if d[k] < alt[k]: tief[g] = 1
            if d[k] > alt[k]:
                st[g].append(i)
                if tief[g]: an[g].append(i); tief[g] = 0
            for li in (an[g], st[g]):
                while li and li[0] <= i - 32: li.pop(0)
            mx[g] = max(mx[g], len(an[g])); STUFEN[0] = max(STUFEN[0], len(st[g]))
        if d[4]:
            gelb = i
            if i - letzt >= 96: anf = i
            letzt = i; lang = max(lang, i - anf)
        alt = d
    return mx, lang, gelb
WERTE = (0, 1, 0x10, 0x20, 0x30)
def blitz(paare, sek):
    for x, y in paare:
        for takt in (2, 5.12):
            c, p = funk(); mx, lang, gelb = blitze(c, (x, y), takt, sek * 32); need(max(mx) <= 3, f"{x:#x}/{y:#x} alle {takt} Schritte: {mx} Blitze in einer Sekunde"); t = {x >> 4, y >> 4} - {0}; grenze = 600 if 3 in t or len(t) == 2 else 45
            need(lang <= grenze * 32 + 16, f"{x:#x}/{y:#x} blinkt {lang / 32:.0f} s am Stueck"); need(not t or gelb >= 40, "Blinker war zu sehen")
            if t and 3 not in t and sek > 60: need(gelb <= 46 * 32, f"{x:#x}/{y:#x} Gelb noch nach {gelb / 32:.0f} s")
PAARE = [(a, b) for i, a in enumerate(WERTE) for b in WERTE[i + 1:]] + [(1, 0x11), (0x11, 0x20)]
def t_funk_blitz1(): blitz(PAARE[:6], 60); ok(f"Zwei Sender abwechselnd, Paare 1 bis 6, 60 s: hoechstens 3 Blitze je Sekunde und LED-Gruppe, einzelne Zunahmen hoechstens {STUFEN[0]}")
def t_funk_blitz2(): blitz(PAARE[6:], 60); ok(f"Zwei Sender abwechselnd, Paare 7 bis 12, 60 s: hoechstens 3 Blitze je Sekunde und LED-Gruppe, einzelne Zunahmen hoechstens {STUFEN[0]}")
def lang(k):
    x, y = PAARE[k]; c, p = funk(); mx, lg, gelb = blitze(c, (x, y), 5.12, 720 * 32); t = {x >> 4, y >> 4} - {0}; need(max(mx) <= 3, f"{mx}")
    if t: need(gelb <= (601 if 3 in t else 46) * 32, f"{x:#x}/{y:#x}: Gelb zuletzt nach {gelb / 32:.0f} s"); need(gelb >= (590 if 3 in t else 44) * 32, f"zu frueh zu Ende {gelb / 32:.0f} s")
    ok(f"12 Minuten {x:#x}/{y:#x}: Gelb zuletzt nach {gelb / 32:.0f} s, hoechstens {max(mx)} Blitze je Sekunde, einzelne Zunahmen {STUFEN[0]}")
for _k in range(12): globals()[f"t_funk_lang{_k}"] = (lambda k: lambda: lang(k))(_k)
def t_funk_bremsen():
    """Bremse, aus, Bremse: jedes neue Bremsen leuchtet sofort, auch aus dem Blinker heraus; Blinker von Hand"""
    for pause in (1, 2, 3, 5, 8, 11, 12, 20, 40, 100):
        c, p = funk(); an = 0
        for i in range(12):
            need(c.funkt(lumos(7, 1)), "hoert"); c.tick(); need(bremst(c), f"Bremse {i} nach {pause} Schritten Pause sofort an {c.duty}"); c.tick(pause - 1 if pause > 1 else 0); need(c.funkt(lumos(7, 0)), "hoert"); c.tick(pause)
        c.tick(12); need(c.duty == (30, 0, 0, 20, 0), "aus")
    ok("Bremse, aus, Bremse mit 0,03 bis 3 s Abstand: jedes Bremsen leuchtet im naechsten Schritt")
def t_funk_vorrang():
    """Bremse aus dem laufenden Blinker heraus, der Blinker bleibt im Takt der Blitzgrenze"""
    sp = 0
    for w in (0x10, 0x30):
        for v in range(1, 33):
            c, p = funk(); sende(c, w); c.tick(v); c.funkt(lumos(7, 1)); k = zeit(c, lambda: not bremst(c), 40); sp = max(sp, k); need(k <= 3, f"Bremse {k} Schritte nach dem Paket")
    ok(f"Bremse aus dem Blinker heraus: spaetestens nach {sp} Schritten ({sp / 32:.2f} s)")
def t_funk_hand():
    """Blinker von Hand, Gruppen-Modus im Wechsel"""
    c, p = funk(); sende(c, 0x10, 3); c.tick(100); need(c.var("sig_turn") == 1, "links"); sende(c, 0, 3); c.tick(100); need(c.duty == (30, 0, 0, 20, 0), "aus"); a = c.var("ticks"); sende(c, 0x10, 3); need(blinkt(c, (30, 0, 0, 20)), "links wieder"); jump(c, 42 - (c.var("ticks") - a) / 32); need(c.var("sig_turn") == 1, "volle 45 s"); c.tick(5 * 32); need(not c.var("sig_turn"), "45 s"); ok("Links, aus, nach 3 s wieder links: volle 45 s")
    c, p = funk(); sende(c, 0x10); jump(c, 40); sende(c, 0); c.tick(32); sende(c, 0x10); need(c.duty[4] == 99, "auch gleich wieder"); c.tick(6 * 32); need(not c.var("sig_turn"), "die 45 s laufen weiter"); ok("Links, aus, gleich wieder links: blinkt, aber zusammen hoechstens 45 s")
    c, p = funk(15, modes=[mode(10 * (i + 1), ring=20 * i, yel=0) for i in range(4)]); n = 0; alt = c.var("cur_mode"); z = []
    for i in range(640):
        c.funkt(lumos(9, i % 4, geraet=0)); c.tick(); m = c.var("cur_mode")
        if m != alt: z.append(i); alt = m
    need(5 <= len(z) <= 21 and all(b - a >= 32 for a, b in zip(z, z[1:])), f"Gruppen-Modus wechselt zu oft {z}"); ok("Staendig andere Gruppen-Modi: hoechstens ein Wechsel je Sekunde")
def t_funk_luecke():
    """Der Mac beendet ein Signal mitten im Blitz (Befehl 38 mit neuen Werten): das naechste Paket darf nicht sofort wieder blitzen"""
    for v in range(1, 6):
        c, p = funk(); m = setup(c); m.cmd(0x35, 0); c.tick(20); H = []; an = lambda: H.append((c.var("ticks"), (c.duty or (0,) * 5)[4] > 50))
        c.funkt(lumos(7, 0x30)); c.tick(); an(); c.tick(v); c.funkt(lumos(7, 1)); c.tick(); an(); need(stell(m, 7, 1), "38")
        for _ in range(30):
            if c.horch: c.funkt(lumos(7, 0x30))
            c.tick(); an()
        r_ = [t for (t, x), (_, y) in zip(H[1:], H) if x and not y]; need(H[0][1] and r_ and r_[0] - H[0][0] >= 11, f"{v}: Gelb wieder nach {r_[0] - H[0][0] if r_ else None} Schritten")
    ok("Signal vom Mac mitten im Blitz beendet: der naechste Blitz kommt trotzdem fruehestens nach 11 Schritten")
def t_funk_kette():
    """Links, rechts, Warnblinker nacheinander, jeder Wert fuer sich immer wieder neu: nach 10 min ist eine Pause faellig"""
    c, p = funk(); weg = None; wieder = None
    for i in range(640 * 32):
        if i % 32 == 0: c.funkt(lumos(7, (0x10, 0x20, 0x30)[i // 320 % 3]))
        c.tick(); an = c.var("sig_turn")
        if weg is None and not an: weg = i
        if weg is not None and wieder is None and an: wieder = i
    need(weg and 599 * 32 <= weg <= 601 * 32, f"zu Ende nach {(weg or 0) / 32:.0f} s"); need(wieder is None or wieder - weg >= 95, "Pause zu kurz"); ok(f"Blinker im Wechsel ohne Pause: Schluss nach {weg / 32:.0f} s, Pause mindestens 3 s")
def t_funk_werbung():
    """Akku-Signal oder Werbung wird abgelehnt: das Zuhoeren leidet nicht, ein Eintrag je Verbindung"""
    AN = L["S_SCAN"]
    for wen, soll_ in (("signal", 95), ("hoeren", 0), ("beide", 0)):
        c, p = funk(an=False); c.streng = False; v = [0]; c.stoer = lambda n, a: (v.__setitem__(0, v[0] + 1), 19)[1] if (wen != "hoeren" and n == 0x73 and a == 2) or (wen != "signal" and n == AN) else 0; w = uhr_an(c, 40); a0 = c.horch_n; v[0] = 0; h = 0
        if wen != "signal": c.wr(SYM["scan_on"], 0); c.horch = 0
        for _ in range(120 * 32): c.tick(); h += bool(c.horch)
        need(c.duty and w.conn and 100 * h // 3840 >= soll_, f"{wen}: hoert {100 * h // 3840} %"); need(eintraege(c).count(26) == (wen != "signal"), f"{wen}: {eintraege(c).count(26)} Eintraege"); need(v[0] >= 10, "wird immer wieder versucht"); need(wen != "signal" or c.horch_n == a0, f"{c.horch_n - a0} Neustarts")
    ok("Akku-Signal neben der Verbindung abgelehnt: hoert die ganze Zeit weiter, kein Eintrag; Zuhoeren abgelehnt: ein Eintrag in 2 Minuten")
    w.drop(); c.stoer = lambda n, a: 19 if n == AN else 0; c.wr(SYM["w_lost"], 0); w.connect(); w.sub(0x2A5B); c.tick(25 * 32); need(eintraege(c).count(26) == 2, "naechste Verbindung: ein neuer Eintrag"); ok("Je Verbindung ein Eintrag")
    c, p = funk(); w = uhr_an(c); c.streng = False; ok_ = [0]; c.stoer = lambda n, a: (ok_.__setitem__(0, ok_[0] + 1), 19)[1] if n == 0x73 and a == 0 else 0; w.drop(); c.wr(SYM["w_lost"], 0); h = 0; a0 = c.horch_n
    for _ in range(60 * 32): c.tick(); h += bool(c.horch)
    need(h >= 0.95 * 1920 and ok_[0] >= 10 and c.horch_n - a0 <= 8, f"Werbung geht auch ohne Zuhoeren nicht: hoert {h} von 1920, {ok_[0]} Versuche, {c.horch_n - a0} Neustarts"); c.stoer = lambda n, a: 19 if n == 0x73 and a == 0 and c.horch else 0; c.tick(12 * 32); need(w.sees(), "liegt es doch am Zuhoeren, wird es spaetestens nach 10 s erkannt"); ok("Werbung geht mit und ohne Zuhoeren nicht: das Zuhoeren laeuft gleich weiter, hoechstens alle 10 s ein Versuch ohne")
def t_funk_aus():
    """Ab Werk: kein einziger Aufruf zum Zuhoeren, egal was passiert, und nichts zeigt ein Signal"""
    AN, AUS = L["S_SCAN"], L["S_SCANOFF"]; c, p = trainer(); w = uhr_an(c, 5); c.btn(); c.tick(60); w.drop(); c.tick(50); w.connect(); w.sub(0x2A5B); c.tick(99); m = setup(c); m.cmd(2, 1, 0); [sicht(m) for _ in range(20) if c.tick(20)]; m.cmd(0x35, 1); stell(m, 14, 3); c.tick(100); m.write(c.h[2], b"\x30"); c.tick(40 * 32); m = setup(c); m.cmd(2, 1, 0); stell(m, 14, 2); c.tick(200); need(c.duty and not c.var("w_lost"), "Licht an, nur der Empfang ist aus"); sicht(m); c.tick(20); stell(m, 0, 0, bytes(4)); m.write(c.h[2], b"\x30"); c.tick(90); pad(c); weg(c); c.btn(); c.tick(99)
    need(not {AN, AUS} & c.svcs, "Zuhoeren aufgerufen"); c.evq += [c.bericht(lumos(7, 1)), c.bericht(lumos(9, 1))]; d = c.duty; c.tick(3); need(c.duty == d and not c.var("hrd_all"), "verirrtes Paket"); ok("Empfang aus: nie zugehoert, ein verirrtes Paket wirkt nicht")
def t_erholen():
    """Nach dem Licht erholt sich der Akku: der gemessene Verbrauch wird im Dunkeln berichtigt und danach gespeichert"""
    import math; ia = rcrc(M1); wert = lambda c: next((x[4:6] for x in liste(c)[0] if x[0] == ia), None)
    def roh(c): q = SYM["store"] + 788; return c.rd(q + 8, 2), c.rd(q + 10, 2)
    def imflash(c): return struct.unpack("<HH", bytes(c.flash[BOND + 788 + 8 + k] for k in range(4)))
    def dunkel(c, sek, ende, rest, t0=0):
        for t in range(0, int(sek), 10): c.volt = round(ende - rest * math.exp(-(t0 + t) / 900)); jump(c, 9.75)
    def fahrt(rest, dauer=3600):
        c = auf(modes=[M1, M2], P=80); c.volt = 840; c.tick(100); jump(c, 330); c.tick(40); [jump(c, 10.5) for _ in range(5)]; geh(c, 0); licht(c, dauer); geh(c, None); return c
    soll_ = zehntel(840) - zehntel(820)
    for rest in (3, 8):
        c = fahrt(rest); n = c.loesch; dunkel(c, 420, 820, rest); a = roh(c); need(60 <= a[0] <= 61 and a[1] >= soll_ and c.loesch == n + 1, f"nach 7 min {a}, Fahrt gespeichert"); dunkel(c, 3300, 820, rest, 420); b = roh(c); need(b[0] == a[0] and soll_ - 8 <= b[1] <= soll_ + 8 and (rest == 0 or b[1] < a[1]), f"nach einer Stunde {b}, richtig {soll_}, vorher {a}")
        need(c.loesch == n + 2 and imflash(c) == b, f"einmal mehr gespeichert {c.loesch - n}, {imflash(c)}"); dunkel(c, 9000, 815, 0); need(roh(c) == b and c.loesch == n + 2, "danach fest, kein weiteres Schreiben"); d = neustart(c); need(wert(d) == b, "ueberlebt den Neustart")
    ok(f"Akku erholt sich um bis zu 8 Schritte: nach 7 min {a[1] / 10} %, nach einer Stunde {b[1] / 10} % (richtig {soll_ / 10} %), einmal gespeichert, ueberlebt den Neustart")
    c = fahrt(6); n = c.loesch; dunkel(c, 1500, 820, 6); a = roh(c); x = zehntel(840) - a[1]; geh(c, 0); need(roh(c) == a and c.loesch == n + 1, "Licht: abgeschlossen, nicht extra geschrieben"); licht(c, 1200); geh(c, None); dunkel(c, 3700, 800, 0); b = roh(c); need(b[0] - a[0] in (20, 21) and abs(b[1] - a[1] - (x - zehntel(800))) <= 8, f"{b} nach {a}: beginnt beim letzten ruhigen Wert"); need(c.loesch == n + 3 and imflash(c) == b, f"zwei Fahrten, eine Messung: {c.loesch - n}"); ok("Vor einer Stunde wieder Licht: die naechste Strecke faengt beim letzten ruhigen Wert an, gespeichert wird mit der naechsten Fahrt")
    c = fahrt(4); n = c.loesch; dunkel(c, 700, 820, 4); a = roh(c); c.charging = True; c.volt = 850; c.tick(40 * 32); need(roh(c) == a and imflash(c) == a and c.loesch == n + 2, "Laden: fest und gespeichert"); jump(c, 3700); c.charging = False; c.volt = 850; jump(c, 400); c.tick(700); need(roh(c) == a, "nach dem Laden unveraendert"); ok("Aufs Ladepad: Messung abgeschlossen und gespeichert")
    c = fahrt(0); dunkel(c, 700, 820, 0); need(roh(c)[0], "eingetragen"); dunkel(c, 400, 850, 0); need(roh(c) == (0, 0), "ueber 3 % mehr als vor der Fahrt: unbemerkt geladen, zurueckgenommen"); c = fahrt(0); dunkel(c, 700, 820, 0); a = roh(c); m = setup(c); m.cmd(3, *mode(90)); licht(c, 60); m.cmd(4); m.write(c.h[2], b"\x30"); c.tick(12); dunkel(c, 4000, 790, 0); need(roh(c) == a, f"Licht vom Mac danach zaehlt nicht dazu {roh(c)}"); ok("Unbemerkt geladen wird zurueckgenommen, spaeteres Licht vom Mac zaehlt nicht dazu")
# ===== 1.16: eigener Name und Messwerte =====
def fnv32(d):
    h = 0x811C9DC5
    for b in d: h = (h ^ b) * 16777619 & M
    return h
def name_seite(n, s): k = bytes([n]) + s.ljust(15, b"\0"); return k + struct.pack("<I", fnv32(k))
def bild(c): return bytes(c.flash[BOND + k] for k in range(4096))
def aus_bild(f, p=None, t=14 * 32, stoer=None):
    d = CPU(); d.flash = {BOND + k: b for k, b in enumerate(f)}; d.boot(); q = Phone(d); d.volt = volt(85); d.stoer = stoer
    if p: q.ltk = p.ltk; q.nr = p.nr
    d.tick(t); return d, q
def name_sicht(m):
    """Ansicht 18: jedes Byte"""
    need(m.cmd(0x35, 18), "Ansicht 18"); d = m.read(5); n = d[4]; need(len(d) == 96 and d[:4] == b"NAM1" and d[5:8] == b"\x0c\0\0" and n <= 12 and not any(d[8 + n:]), f"NAM1 {d.hex()}"); return d[8:8 + n]
def taufe(m, s):
    """Umbenennen; danach muss die Lampe ueberall so heissen"""
    s = s.encode() if isinstance(s, str) else s; g = m.cmd(0x3B, *s)
    if g: m.c.ruf = s or b"Firefly"
    return g
def heisst(c, t=""):
    """Scan-Antwort und Geraetename, mit oder ohne Akkustand"""
    need(c.gap == c.ruf, f"{t}: Geraetename {c.gap} statt {c.ruf}"); need(len(c.sr) <= 31 and len(c.ad) <= 31, "zu lang")
    if c.adv or c.scan: k = c.sr[2:2 + len(c.ruf)]; need(k == c.ruf and (len(c.sr) == 2 + len(c.ruf) or c.sr[2 + len(c.ruf)] == 32), f"{t}: Werbung {c.sr}")
def ende(c, m): m.write(c.h[2], b"\x30"); c.tick(20)
NAMEN = ("Renner", "A", "Rad von Omi", "Bl\u00e4uli \u00df\u00e9", "\U0001F6B2\U0001F525\U0001F984", "\u65e5\u672c\u8a9e", "123456789012", "\u00fc" * 6, "Du 50 %", "a b")
def t_name():
    """Umbenennen: ueberall der neue Name, die Verbindung bleibt, gespeichert wird einmal"""
    c, p = trainer(); need(c.gap == b"Firefly" and c.sr == NAME, "ab Werk"); m = setup(c); need(name_sicht(m) == b"", "kein Name")
    for s in NAMEN:
        g = s.encode(); n0, k0 = c.loesch, c.gap_n; need(taufe(m, s) and m.conn, s); st = m.status()[3]; need(not st & 8, "noch nicht gespeichert"); need(name_sicht(m) == g and c.gap == g and c.gap_n == k0 + 1, "sofort in Ansicht 18 und als Geraetename"); c.tick(40); need(c.loesch == n0, "wartet 2 s"); c.tick(50); need(c.loesch == n0 + 1 and m.status()[3] & 8 and m.conn, "einmal gespeichert"); need(bild(c)[1420:1440] == name_seite(len(g), g), "Speicher")
        need(taufe(m, s), "gleicher Name"); need(m.status()[3] & 8, "gleicher Name: schon gespeichert"); c.tick(100); need(c.loesch == n0 + 1 and c.gap_n == k0 + 1, "gleicher Name: kein Schreiben"); m.drop(); need(m.sees(), "wieder zu finden"); heisst(c, "Einstell-Modus"); need(c.sr == bytes([len(g) + 1, 9]) + g, "nur der Name"); m.connect(); m.sub(3)
        need(bytes(c.db[c.h[0x2A24]][1]) == b"Firefly", "Modell bleibt")
    ok(f"{len(NAMEN)} Namen, auch Umlaute, Emoji und genau 12 Bytes: Verbindung bleibt, sofort sichtbar, je einmal gespeichert, gleicher Name gar nicht")
    n0 = c.loesch
    for k in range(30): need(taufe(m, f"Nr {k}"), "s"); c.tick(8)
    need(c.loesch == n0, "waehrend des Tippens nicht"); ende(c, m); heisst(c, "nach dem Verlassen"); need(c.loesch == n0 + 1, "beim Verlassen gleich gespeichert"); need(c.sr == b"\x06\x09Nr 29", "Name"); ok("30 Namen schnell nacheinander: einmal gespeichert, der letzte gilt beim Verlassen")
    m = setup(c); need(taufe(m, "") and name_sicht(m) == b"" and c.gap == b"Firefly", "leer = zurueck"); need(taufe(m, ""), "noch einmal leer"); ende(c, m); need(c.sr == NAME and bild(c)[1420:1436] == bytes(16), "wieder Firefly"); d = neustart(c); need(d.sr == NAME and d.gap == b"Firefly", "auch nach dem Neustart"); ok("Leerer Name: wieder Firefly, auch nach einem Neustart")
    c, p = paired(); w = Guest(c, "mac"); w.write(c.h[2], b"\x3bBoese"); c.tick(80); need(c.gap == b"Firefly" and p.conn and not any(c.rd(SYM["store"] + 1420 + k, 1) for k in range(16)), "ohne Einstell-Modus"); ok("Ohne Einstell-Modus (Taste) laesst sich der Name nicht aendern")
def t_name_falsch():
    """Alles, was der Vertrag verbietet; nichts davon aendert oder schreibt etwas"""
    c, p = trainer(); m = setup(c); need(taufe(m, "Gut"), "s"); c.tick(100); n0, k0 = c.loesch, c.gap_n; n = 0
    def nein(b, t):
        nonlocal n
        n += 1; need(not m.cmd(0x3B, *b) and m.status()[12:14] == b"\x3b\0" and m.status()[3] & 8, f"{t}: {b!r} angenommen")
    for b in (b"1234567890123", b"x" * 19, "\u00fc".encode() * 6 + b"x", "\U0001F6B2".encode() * 4): nein(b, "zu lang")
    for b in (b"\x80", b"a\xbf", b"\xc3", b"ab\xc3", b"\xc3a", b"\xe2\x82", b"\xf0\x9f\x9a", b"\xf0\x9f\x9ab", b"\xff", b"\xfe", b"\xc3\xbc\xbc", b"12345678901\xc3", b"1234567890\xe2\x82"): nein(b, "kaputtes UTF-8")
    for b in (b"\xc0\x80", b"\xc1\xbf", b"\xc1\x81", b"\xe0\x80\x80", b"\xe0\x9f\xbf", b"\xf0\x80\x80\x80", b"\xf0\x8f\xbf\xbf", b"\xe0\x81\x81"): nein(b, "ueberlang")
    for b in (b"\xed\xa0\x80", b"\xed\xbf\xbf", b"\xed\xa0\xbd\xed\xb0\x80", b"\xf4\x90\x80\x80", b"\xf5\x80\x80\x80", b"\xf8\x88\x80\x80\x80"): nein(b, "Surrogat oder zu gross")
    for k in list(range(32)) + [127]: nein(bytes([k]), "Steuerzeichen"); nein(b"a" + bytes([k]) + b"b", "Steuerzeichen")
    for k in range(0x80, 0xA0): nein(b"a" + chr(k).encode(), "C1")
    for b in (b" ", b" a", b"a ", b"  ", b" a "): nein(b, "Leerzeichen")
    rnd = random.Random(4)
    for w in ("ffpvt", "dfu", "lumos", "lmm"):
        for pos in range(13 - len(w)):
            for art in range(3): t = "".join(ch.upper() if (art == 1 or art == 2 and rnd.random() < .5) else ch for ch in w); nein(b"x" * pos + t.encode() + b"y" * rnd.randrange(13 - len(w) - pos), "verboten")
        nein("\u00fc".encode() + w.encode(), "hinter einem Umlaut"); nein((w + " 1").encode(), "mit Zahl")
    need(name_sicht(m) == b"Gut" and c.gap == b"Gut" and c.gap_n == k0, "unveraendert"); c.tick(100); need(c.loesch == n0, "nichts geschrieben"); ok(f"{n} falsche Namen abgelehnt (last_ok 0), nichts geaendert, nichts geschrieben")
    for t in ("DF U", "D-FU", "lumo", "Lum os", "FFPV", "lm m", "ffpv t", "du", "a  b", "\u00a0x", "\u07ff\u0800\uffff", "\U00010000\U0010ffff", "\ud7ff\ue000", "~!#", "\u00a0"): need(taufe(m, t) and name_sicht(m) == t.encode(), f"{t!r} ist erlaubt")
    ok("Knapp daneben ist erlaubt, auch die Raender der Kodierung")
def t_name_rolle():
    """Der Name in jeder Rolle, beim Laden, bei Licht mit und ohne Verbindung; Uhr, iPhone und Mac finden sie weiter"""
    laengste = 0
    for s in ("\U0001F6B2 Berta 7", "123456789012", "X"):
        c, p = trainer(modes=[mode(30, ring=30), mode(5)], trig=1); m = setup(c); need(taufe(m, s), s); ende(c, m); w = Guest(c, "uhr"); need(w.sees() and c.ad == CSC and signal(c) is None, "Uhr"); heisst(c, "Uhr"); c.btn(); c.tick(8); need(signal(c)[1:] == (2, False) and w.sees(), "Licht"); heisst(c, "Licht"); w.connect(); w.sub(0x2A5B); c.tick(4 * 32); need(signal(c)[2] and c.duty, "Licht und Uhr"); heisst(c, "Licht und Uhr"); w.drop(); need(w.sees() and signal(c)[1:] == (2, False), "Abriss"); w.connect(); w.sub(0x2A5B); c.tick(20); c.btn(); c.tick(20); c.btn(); c.tick(20); need(not c.duty and w.conn, "aus"); w.drop(); heisst(c, "wieder dunkel"); need(c.sr[1:] == b"\x09" + s.encode(), "ohne Akku")
        jump(c, 130)
        for P in (5, 50, 100):
            c.charging = True; c.volt = min(volt(P), 874) + 22
            for _ in range(8): jump(c, 11)
            c.tick(8); a = ansage(c); need(a is not None and abs(a - P) <= 3, f"Laden {a}"); heisst(c, "Laden"); laengste = max(laengste, len(c.sr))
        need(a == 100 and len(c.sr) == 2 + len(s.encode()) + 6 + 10, f"{len(c.sr)}"); c.btn(); c.tick(8); need(signal(c)[1:] == (3, False), "Licht am Lader"); heisst(c, "Licht am Lader"); laengste = max(laengste, len(c.sr)); c.tick(20); c.btn(); c.tick(20); c.btn(); c.tick(20); weg(c, 80); need(c.adv and c.sr[1:] == b"\x09" + s.encode() and c.ad == CSC, "abgenommen")
        m = setup(c); m.write(c.h[2], b"\x37"); c.tick(12); q = Phone(c); need(q.sees() and c.ad == ANCS_AD, "iPhone koppeln"); heisst(c, "koppeln"); q.connect(); need(q.pair(), "k"); q.finish(); c.tick(25 * 32); need(Guest(c, "uhr").sees(), "zurueck zur Uhr")
        c, p = trainer(60, 0); p.connect(); need(p.pair(), "k"); p.finish(); m = setup(c); need(taufe(m, s), s); ende(c, m); need(p.resume(), "iPhone findet sie wieder"); c.tick(12 * 32); p.note(5, "Firefly an"); c.tick(8); need(c.duty and signal(c)[2], "Firefly an"); heisst(c, "iPhone"); p.note(6, "Firefly aus"); c.tick(8); need(not c.duty and p.conn, "Firefly aus"); p.note(7, "Kurzbefehle", "Firefly an"); need(c.duty, "an"); p.note(8, "Kurzbefehle", "Firefly aus"); need(not c.duty, "aus"); p.note(9, s + " an"); c.tick(8); need(not c.duty, "der eigene Name ist kein Befehl"); p.drop(); need(p.sees(), "Abriss"); heisst(c, "iPhone weg")
        for _ in range(5): c.btn()
        c.tick(80); need(not c.adv, "ganz aus"); c.btn(); c.tick(8); heisst(c, "wieder an"); need(c.adv and signal(c), "wieder an"); halten(c, "mit Namen")
    need(laengste == 30, f"laengste Scan-Antwort {laengste}"); ok("Uhr, iPhone, Mac, Laden, Licht mit und ohne Verbindung: ueberall der eigene Name; laengste Scan-Antwort 30 von 31 Bytes"); ok("'Firefly an' und 'Firefly aus' schalten weiter, egal wie sie heisst")
    c, p = trainer(); c.btn(); c.tick(20); w = Guest(c, "uhr"); w.connect(); w.sub(0x2A5B); c.tick(4 * 32); c.pressed = True; c.tick(64); c.pressed = False; c.tick(8); m = Guest(c, "mac"); m.connect(); m.sub(3); need(c.duty and taufe(m, "Unterwegs"), "Licht an"); need(m.conn and c.duty == (30, 0, 0, 30, 0), "Licht bleibt"); ende(c, m); need(signal(c)[1:] == (2, False), "Signal"); heisst(c, "Umbenannt bei Licht"); ok("Umbenennen mitten in der Fahrt: Licht und Verbindung bleiben")
    c, p = trainer(); m = setup(c); need(taufe(m, "Schlaf"), "s"); m.write(c.h[2], b"\x36"); c.tick(200); need(not c.adv and bild(c)[1420:1440] == name_seite(6, b"Schlaf"), "ganz aus: gespeichert"); c.btn(); c.tick(8); heisst(c, "geweckt"); c, p = trainer(); m = setup(c); need(taufe(m, "Flash"), "s"); m.write(c.h[2], b"\x20DFU"); need(c.tick(150) == "BOOTLOADER" and bild(c)[1420:1440] == name_seite(5, b"Flash"), "Update-Modus gleich danach"); ok("Direkt danach ganz aus oder Update-Modus: der Name ist trotzdem gespeichert")
def t_name_speicher():
    """Speicher: Neustart, Update von 1.15 und zurueck, kaputte Bytes, Stromausfall"""
    with Alt(15): c, p = leben(15); m = setup(c); need(stell(m, 13, 2), "s"); ende(c, m); c.tick(100); f15 = bild(c); d, q = aus_bild(f15, p); alt = ansehen(d); st = liste(d)
    need(f15[1420:] == b"\xff" * 2676 and alt[3] and st[0], "Seite von 1.15"); d, q = aus_bild(f15, p); need(d.sr == NAME and d.gap == b"Firefly" and ansehen(d) == alt and liste(d) == st, "Update von 1.15: alles bleibt"); m = setup(d); need(name_sicht(m) == b"", "Name leer"); s = sicht(m); need((s["flags"], s["seite"], s["nid"]) == (13, 2, NID), "Signale bleiben"); need(taufe(m, "R\u00e4dli"), "s"); ende(d, m); d.tick(100); f16 = bild(d); g = "R\u00e4dli".encode()
    need(f16[:1420] == f15[:1420] and f16[1420:1440] == name_seite(len(g), g) and f16[1440:] == b"\xff" * 2656, "nur der Name ist neu"); need(q.ltk == p.ltk, "?"); pad(d, 85); jump(d, 130); d.tick(20); need(q.resume(), "Kopplung gilt weiter"); ok("Update von 1.15: alles bleibt, Name leer; nach dem Umbenennen sind die ersten 1420 Bytes Bit fuer Bit gleich")
    e, _ = aus_bild(f16); e.ruf = g; heisst(e, "Neustart"); need(name_sicht(setup(e)) == g and ansehen(aus_bild(f16)[0]) == alt, "Neustart behaelt alles"); ok("Neustart behaelt den Namen")
    with Alt(15): d, q = aus_bild(f16, p); need(ansehen(d) == alt and liste(d) == st and bild(d) == f16 and b"Firefly" in d.sr, "zurueck zu 1.15"); m = setup(d); s = sicht(m); need((s["flags"], s["seite"], s["nid"]) == (13, 2, NID), "Signale"); need(not m.cmd(0x3B, 65) and not m.cmd(0x35, 18), "kennt 1.15 nicht"); need(m.save(config([MO[2]], trigger=1)), "1.15 speichert"); ende(d, m); f = bild(d)
    need(f[1420:] == b"\xff" * 2676, "1.15 loescht den Namen"); d, _ = aus_bild(f); need(d.sr == NAME and ansehen(d)[0][8:23] == MO[2] and ansehen(d)[3] == alt[3], "und wieder her: Name leer, Rest da"); ok("Zurueck zu 1.15 und wieder her: Einstellungen, Kopplung, Fahrten, Statistik und Signale bleiben; schreibt 1.15, ist nur der Name weg")
    for k in range(20):
        h = bytearray(f16); h[1420 + k] ^= 1 << k % 8; d, _ = aus_bild(bytes(h)); need(d.sr == NAME and d.gap == b"Firefly", f"Byte {k} kaputt: {d.sr}")
        if k in (0, 3, 15, 19): need(ansehen(d) == alt and liste(d) == st, "Rest bleibt")
    n = 0
    for z, s in ((3, b"DFU"), (5, b"Lumos"), (13, b"1234567890123"), (15, b"123456789012345"), (255, b"x"), (200, b""), (2, b"\xc3("), (1, b"\xff"), (2, b"a\n"), (2, b" a"), (4, b"abc\0")): h = f16[:1420] + name_seite(z, s) + f16[1440:]; d, _ = aus_bild(h); need(d.sr == NAME and d.gap == b"Firefly" and not d.resets, f"verbotener Inhalt {z} {s}"); n += 1
    h = f16[:1420] + name_seite(2, b"AB\0\0rest") + f16[1440:]; d, _ = aus_bild(h); need(d.sr == b"\x03\x09AB", "Rest egal"); m = setup(d); need(name_sicht(m) == b"AB" and m.cmd(0x3B, 65, 66) and m.status()[3] & 8, "sauber aufgefuellt"); ok(f"20 gekippte Bytes und {n} verbotene Inhalte mit richtiger Pruefsumme: kein Name, alles andere bleibt")
    for art in ("vor dem Loeschen", "nach dem Loeschen", "mitten im Schreiben"):                         # Stromausfall
        for wo in ((0,) if art != "mitten im Schreiben" else (4, 100, 800, 1420, 1424, 1432, 1436, 1438)):
            d, q = aus_bild(f16, p); m = setup(d); h = bytearray(); svc = d.svc
            def weg_da(n):
                if n == (0x28 if art == "vor dem Loeschen" else 0x29) and not h: h.extend(bild(d)); h[:wo] = d.buf(d.R["r1"], wo) if wo else b""
                svc(n)
            d.svc = weg_da; need(taufe(m, "Neu"), "s"); d.tick(100); need(len(h) == 4096, "schreibt nicht")
            e, q = aus_bild(bytes(h), p); need(e.adv and not e.resets, art); soll_ = g if art == "vor dem Loeschen" else b"Neu" if wo > 1438 else b"Firefly"; e.ruf = soll_; heisst(e, f"{art} {wo}"); m = setup(e); need(taufe(m, "Danach"), "s"); ende(e, m); e.tick(60); need(bild(e)[1420:1440] == name_seite(6, b"Danach"), "danach geht es wieder"); need(wo < 1420 or ansehen(aus_bild(bytes(h))[0]) == alt, "Rest schon geschrieben")
    ok("Stromausfall vor, zwischen und mitten im Schreiben (8 Stellen): startet immer, Name alt oder Firefly, nie Unsinn, danach geht es wieder")
    d, _ = aus_bild(f16); m = setup(d); a = 0; svc2 = d.svc
    def scheitert(n):
        nonlocal a
        svc2(n)
        if d.pend and a < 4: d.pend = None; d.socq.append(3); a += 1
    d.svc = scheitert; need(taufe(m, "Zaeh"), "s"); d.tick(400)
    need(a == 4 and bild(d)[1420:1440] == name_seite(4, b"Zaeh") and m.conn and m.status()[3] & 8, "Speichern scheitert viermal"); ok("Speichern scheitert viermal: wird wiederholt, die Verbindung bleibt")
def t_name_fehler():
    """SoftDevice lehnt Name oder Werbetext ab: Finden und Verbinden gehen vor"""
    lang = b"123456789012"; eigen = lambda c, n: n == 0x72 and lang in c.buf(c.R["r2"], c.R["r3"]); gap = lambda c, n: n == 0x7C and c.buf(c.R["r1"], c.R["r2"]) == lang
    for code in (7, 9, 10, 11, 12, 17, 19, 0x3000):
        c, p = trainer(); c.streng = False; z = []; c.stoer = lambda n, a: (z.append(c.rd(SYM["ticks"])), code)[1] if eigen(c, n) or gap(c, n) else 0; m = setup(c); need(m.cmd(0x3B, *lang) and m.conn, "Befehl gilt"); c.tick(100); need(m.conn and m.status()[3] & 8 and name_sicht(m) == lang, "gespeichert"); m.drop(); need(m.sees() and c.sr == NAME, f"Fehler {code}: Mac findet sie als Firefly"); m.connect(); m.sub(3); ende(c, m); w = Guest(c, "uhr"); need(w.sees() and c.sr == NAME and c.gap == b"Firefly", f"Fehler {code}: Uhr findet sie")
        z.clear(); a = c.adv_n; need(all(w.sees() for _ in range(60 * 32) if c.tick()) and c.adv_n == a and 5 <= len(z) <= 14, f"{len(z)} Versuche in 60 s"); c.btn(); c.tick(8); need(c.duty and w.sees(), "Licht"); w.connect(); w.sub(0x2A5B); c.tick(5 * 32); need(w.conn and c.duty, "Uhr"); w.drop(); need(w.sees(), "Abriss"); c.stoer = None; c.tick(32 * 12); c.ruf = lang; heisst(c, "danach mit Namen"); need(signal(c), "Signal")
        d = neustart(c); d.ruf = lang; heisst(d, "Neustart"); d = CPU(); d.flash = dict(c.flash); d.boot(); q = Phone(d); d.streng = False; d.stoer = lambda n, a: code if eigen(d, n) or gap(d, n) else 0; d.tick(3); need(d.adv and d.sr == NAME and d.gap == b"Firefly" and not d.resets, f"Fehler {code} beim Start"); d.tick(200); need(d.adv, "bleibt"); d.stoer = lambda n, a: code if n == 0x7C else 0; d.tick(400); need(d.adv and not d.resets, "Geraetename geht nie"); d.stoer = None; d.tick(12 * 32); d.ruf = lang; heisst(d, "spaeter")
        d = CPU(); d.flash = dict(c.flash); d.boot(); Phone(d); d.stoer = lambda n, a: code if n == 0x7C else 0; d.tick(5); need(d.adv and not d.resets, "Start ganz ohne Geraetename")
    ok("Name wird abgelehnt (8 Fehlercodes, Geraetename und Werbung, im Betrieb und beim Start): sie heisst so lange Firefly, bleibt immer zu finden, spaeter klappt es von selbst")
    c, p = trainer(); m = setup(c); k = [6]; c.stoer = lambda n, a: (k.__setitem__(0, k[0] - 1), 17)[1] if n == 0x72 and k[0] else 0; need(taufe(m, "Oh"), "s"); m.lost(); m.ev("DISCONNECTED", conn=b"\0\0"); c.tick(2); need(m.sees(), "Text geht gar nicht: sofort wieder da, mit altem Text"); c.stoer = None; c.tick(12 * 32); heisst(c, "danach"); ok("Kein Werbetext geht: die alte Werbung laeuft sofort weiter, der Name kommt nach")
    rnd = random.Random(8); c, p = trainer(); c.streng = False; c.stoer = lambda n, a: rnd.choice((4, 9, 11, 17)) if n in (0x72, 0x73, 0x7C) and rnd.random() < .3 else 0; taub = lang_ = 0; w = Guest(c, "uhr"); k = 0
    for j in range(60):
        if j % 6 == 0:
            if w.conn: w.lost(); w.ev("DISCONNECTED", conn=b"\0\0")
            c.btn(64); m = Guest(c, "mac")
            for _ in range(200):
                if m.sees(): break
                c.tick()
            m.connect(); m.sub(3); need(taufe(m, rnd.choice(NAMEN)), "taufen"); k += 1; m.write(c.h[2], b"\x30"); w = Guest(c, "uhr")
        elif not w.conn and w.sees() and rnd.random() < .5: w.connect(); w.sub(0x2A5B)
        elif w.conn and rnd.random() < .4: w.lost(); w.ev("DISCONNECTED", conn=b"\0\0")
        for _ in range(rnd.choice((40, 130, 300))): c.tick(); taub = 0 if (c.phone and c.phone.conn) or c.adv else taub + 1; lang_ = max(lang_, taub)
    need(lang_ < 60, f"{lang_} Schritte nicht zu finden"); c.stoer = None; w.conn and w.drop(); c.tick(12 * 32); heisst(c, "am Ende"); need(c.adv and not c.resets, "?"); ok(f"30 % zufaellige Fehler, {k} mal umbenannt: hoechstens {lang_} Schritte nicht zu finden, am Ende stimmt der Name")
def mess(m):
    """Ansicht 19: 46 Zahlen"""
    need(m.cmd(0x35, 19), "Ansicht 19"); d = m.read(5); need(len(d) == 96 and d[:4] == b"MES1", "Kopf"); v = struct.unpack("<46H", d[4:]); need(not any(v[12:]), "Rest 0"); return v
def t_messwerte():
    """Ansicht 19: genau das, was gemessen wurde, und keine Messung mehr als sonst"""
    c, p = start(); c.volt = 0; c.tick(400); m = setup(c); v = mess(m); need(v[:11] == (0,) * 11 and v[11] <= 11, f"noch keine Messung {v}")
    c, p = start(); folge = []; alt = c.adc_wr; quelle = [840]
    def adc(r_, x):
        if r_ == 4: c.volt = quelle[0] + (len(folge) * 7) % 11; folge.append((c.rd(SYM["ticks"]), c.volt))
        alt(r_, x)
    c.adc_wr = adc; c.tick(14 * 32); m = setup(c); c.tick(5)
    def pruefe(t):
        n0 = len(folge); v = mess(m); need(len(folge) == n0 or folge[n0][0] % 320 == folge[0][0] % 320, "Ansicht misst nicht"); f = folge[-4:]; need([x[0] for x in f] == [f[0][0]] * 4, "vier auf einmal"); need(v[1:5] == tuple(x[1] for x in f) and v[0] == (sum(v[1:5]) + 2) // 4 == c.var("bat_raw") and v[5] == c.var("bat_v"), f"{t}: {v[:12]} statt {f}")
        n = c.var("rest_n"); need(v[6:11] == tuple(c.rd(SYM["rest_v"] + 4 * i) for i in range(n)) + (0,) * (5 - n), f"{t}: Ruhe {v[6:11]}, {n}"); need(0 <= (c.rd(SYM["ticks"]) - f[0][0]) // 32 - v[11] <= 1, f"{t}: {v[11]} s"); return v
    need(m.status()[6] | m.status()[7] << 8 == mess(m)[0], "wie im Status"); pruefe("Anfang"); alter = set()
    for k in range(30): c.tick(32); alter.add(pruefe("ruhig")[11])
    need(alter >= set(range(1, 9)) and max(alter) <= 10, f"Alter {alter}"); c.tick(60 * 32); v = pruefe("voll"); need(all(v[6:11]) and v[5] and v[6] == v[0], f"fuenf Ruhewerte {v[:12]}"); ok(f"Messwerte: {v[:12]}, Mittelwert und Einzelwerte passen zusammen, Alter 0 bis {max(alter)} s")
    need(m.cmd(2, 1, 0), "Licht"); c.tick(3 * 32); quelle[0] = 800; c.tick(12 * 32); v = pruefe("Licht"); need(v[5] and not any(v[6:11]) and v[0] < 815, f"mit Licht: alte Ruhewerte leer {v[:12]}"); m.cmd(2, 0, 0); c.tick(30 * 32); v = pruefe("danach"); need(1 <= sum(x > 0 for x in v[6:11]) <= 3, f"{v[:12]}"); c.charging = True; quelle[0] = 862; c.tick(40 * 32); v = pruefe("Laden"); need(v[0] - v[6] == 22, "am Lader ist der Messwert 22 hoeher"); ok("Mit Licht keine Ruhewerte, danach neue; am Lader stimmen beide")
    quelle[0] = -11; c.volt = 0; c.adc_wr = lambda r_, x: (setattr(c, "volt", 0), alt(r_, x)); c.tick(12 * 32); v = mess(m); need(v[:5] == (0,) * 5 and v[5], f"Messung unbrauchbar {v[:12]}"); folge_ = [840, 841, 300, 842]; i_ = [0]
    def halb(r_, x):
        if r_ == 4: c.volt = folge_[i_[0] % 4]; i_[0] += 1
        alt(r_, x)
    c.adc_wr = halb; t = c.adc_n
    while c.adc_n == t: c.tick()
    v = mess(m); need(v[:5] == (0, 840, 841, 0, 0), f"dritte Messung unbrauchbar {v[:12]}"); c.adc_wr = alt; c.volt = 840; c.tick(12 * 32); need(mess(m)[:5] == (840,) * 5, "danach wieder"); t_ = c.adc_n; [mess(m) for _ in range(20)]; need(c.adc_n - t_ <= 4, "zwanzigmal gelesen, hoechstens die normale Messung"); ok("Unbrauchbare Messung: Mittelwert 0; Lesen loest keine Messung aus")
    c.wr(SYM["t_bat"], c.rd(SYM["ticks"]) + 70000 * 32); c.wr(SYM["t_raw"], (c.rd(SYM["ticks"]) - 70000 * 32) & M); need(mess(m)[11] == 65535, "Alter hoechstens 65535"); need(all(not m.cmd(0x35, k) for k in (20, 21, 99, 255)) and not m.cmd(0x35) and not m.cmd(0x35, 18, 0), "ab 20 abgelehnt"); need(m.cmd(0x35, 0) and len(m.read(5)) == 96, "Protokoll"); ok("Alter endet bei 65535, Ansichten ab 20 abgelehnt")
    c, p = trainer(); m = setup(c); c.volt = 840; m.cmd(2, 1, 0); c.tick(64); n0 = c.adc_n
    while c.adc_n == n0: c.tick()
    need(c.var("bat_raw") == 840, "Messung"); m.cmd(2, 0, 0); c.volt = 836; n0 = c.adc_n; c.tick(60); need(c.adc_n == n0 + 4 and c.rd(SYM["adc_four"], 2) == 836, "Pruefung nach dem Licht hat gemessen"); v = mess(m); need(v[:5] == (840,) * 5, f"nebenbei gemessen, gehoert nicht dazu {v[:6]}"); ok("Die Pruefung des Akkus nach dem Licht vermischt sich nicht mit den Einzelwerten")
def horcher(c):
    """Schreibt jeden Aufruf des SoftDevice mit Inhalt auf, dazu je Schritt alles, was man von aussen sieht"""
    out = []; alt = c.svc
    def svc(n):
        r_ = [c.R[f"r{k}"] for k in range(4)]; d = ()
        if n in (0x48, 0x52, 0x61): return alt(n)
        if n == 0x72: d = tuple(c.buf(a, k) if a else b"" for a, k in ((r_[0], r_[1]), (r_[2], r_[3]))); d = (d[0], d[1].replace(b"\x0e\x09Firefly Setup", b"\x08\x09Firefly"))
        elif n == 0x7C: d = (c.buf(r_[0], 1), c.buf(r_[1], r_[2]))
        elif n == 0x73: d = c.buf(r_[0], L["adv_ch"] + 1)
        elif n == L["S_ASET"]: d = c.buf(r_[1], 7)
        elif n == L["S_SCAN"]: d = c.buf(r_[0], L["sc_sz"])[:14]
        elif n == L["S_VSET"]: b = c.buf(r_[2], 8); ln = struct.unpack_from("<H", b, L["v_len"])[0]; w = bytearray(c.buf(struct.unpack_from("<I", b, L["v_p"])[0], ln)); d = (r_[1], bytes(w[:1] + b"\0" + w[2:] if r_[1] == c.h.get(3) else w))
        elif n == L["S_HVX"]: b = c.buf(r_[1], 16); h = struct.unpack_from("<H", b, L["hx_h"])[0]; ln = c.rd(struct.unpack_from("<I", b, L["hx_n"])[0], 2); w = bytearray(c.buf(struct.unpack_from("<I", b, L["hx_d"])[0], ln)); d = (h, bytes(w[:1] + b"\0" + w[2:] if h == c.h.get(3) else w))
        elif n in (0x76, 0x28): d = r_[:2] if n == 0x76 else r_[:1]
        elif n == L["S_CHR"]: at = c.buf(r_[2], L["at_val"] + 4); g4 = lambda o: struct.unpack_from("<I", at, o)[0]; d = c.buf(g4(L["at_val"]), struct.unpack_from("<H", at, L["at_il"])[0]).replace(b"1.15", b"1.16")
        out.append((n, d)); alt(n); out.append(c.R["r0"])
    c.svc = svc; return out
def t_vergleich(saat=None):
    """Ohne eigenen Namen: jeder Aufruf des SoftDevice, Licht, LEDs, Messungen und Speicher genau wie 1.15, Schritt fuer Schritt"""
    saat = saat or int(sys.argv[3]) if len(sys.argv) > 3 or saat else 1; zahl = [0, 0, 0]
    def lauf():
        c = CPU(); c.streng = False; Phone.zahl = 0; p = Phone(c); out = horcher(c); rnd = random.Random(saat); erg = []; nid = NID; ann = [0]
        def mit(n):
            for _ in range(n):
                z = c.tick(); erg.append((z, tuple(map(repr, out)), c.duty, c.led(), c.out, c.adc_n, c.adv, c.scan, c.horch, c.address, c.loesch, len(c.resets), hash(bytes(c.flash[BOND + k] for k in range(1420))) if out and c.loesch else 0)); out.clear()
                if z != "ok": c.pressed = False; c.phone.lost()
        fehl = random.Random(saat + 99); quote = 0
        c.stoer = lambda n, a: fehl.choice((4, 17, 19)) if quote and n not in (L["S_STOP"], L["S_SCANOFF"]) and fehl.random() < quote else 0
        c.volt = 845; mit(14 * 32); gast = p; uhr = 1092 * 86400
        for k in range(260):
            z = rnd.random(); jetzt = c.phone if c.phone and c.phone.conn else None; quote = .1 if k % 50 > 40 else 0
            if z < .2: c.pressed = True; mit(rnd.choice((2, 3, 5, 60, 60))); c.pressed = False; mit(rnd.choice((2, 6, 14, 40)))
            elif (z < .45 or c.var("role") == 2 and z < .75) and not jetzt:
                for art in ("mac", "uhr", "iphone"):
                    g = p if art == "iphone" else Guest(c, art)
                    if g.sees():
                        c.phone = g; c.adv = False; g.conn = True; g.ev("CONNECTED"); mit(3)
                        if art == "iphone":
                            g.sub = set(); g.got = None
                            if g.ltk and rnd.random() < .7: g.ev("SEC_INFO", ediv=struct.pack("<H", g.ltk[1]), rand=g.ltk[2]); mit(1)
                            if g.got: g.ev("CONN_SEC", lvbyte=b"\x21\x10"); mit(9)
                            else:
                                g.keys = None; g.ev("SEC_PARAMS"); mit(1)
                                if g.keys and g.conn: o = g.keys[0]; g.ltk = (bytes(range(1, 17)), 0x1234, b"ZUFALL!!"); b = bytearray(L["ek_sz"]); b[:16] = g.ltk[0]; b[16] = 0x40; struct.pack_into("<H", b, L["ek_ediv"], 0x1234); b[L["ek_rand"]:L["ek_rand"] + 8] = g.ltk[2]; c.put(o, bytes(b)); g.ev("CONN_SEC", lvbyte=b"\x21\x10"); mit(1); g.ev("AUTH", auth_status=bytes([0, 4, 2, 0, 1, 2])); mit(8)
                        else:
                            u = 3 if art == "mac" else 0x2A5B; g.gsub.add(u); g.ev("WRITE", L["wr_d"] + 2, conn=b"\0\0", wr_h=struct.pack("<H", c.cccd[u]), wr_op=b"\1", wr_len=b"\2\0", wr_d=b"\1\0"); mit(4)
                        break
            elif z < .52 and jetzt: jetzt.lost(); jetzt.ev("DISCONNECTED", conn=b"\0\0"); mit(rnd.choice((1, 3, 60)))
            elif z < .8 and jetzt and getattr(jetzt, "kind", "") == "mac":
                for _ in range(8):
                    if not jetzt.conn: break
                    a = rnd.choice((2, 3, 4, 0x35, 0x35, 0x35, 0x31, 0x38, 0x39, 0x3A, 0x3B, 0x12, 0x21, 0x10, 0x11, 0x37, 0x36, 0x30, 0x77, 0x32, 0x33)); b = {2: [rnd.randrange(2), rnd.randrange(3)], 3: list(mode(rnd.randrange(101), ring=rnd.randrange(90), yel=rnd.randrange(90))), 0x35: [rnd.choice([*range(18), 20, 21, 255])], 0x31: list(struct.pack("<I", uhr + k * 3600)), 0x38: [rnd.randrange(17), rnd.randrange(4), *nid], 0x39: [rnd.randrange(3)], 0x3A: [rnd.choice((0, 1, 0x10, 0x30))], 0x3B: list(rnd.choice((b"DFU", b" x", b"\xff", b"1234567890123"))), 0x33: [0] * 9}.get(a, [])
                    if a in (0x36, 0x21, 0x12) and rnd.random() < .7: continue
                    if a == 0x11: q = config([mode(rnd.randrange(60), ring=rnd.randrange(50)), mode(5), mode(9, yel=20)], trigger=rnd.randrange(2), auto=rnd.choice((0, 2))); x = rcrc(q); st = [bytes([0x10, i]) + q[i:i + 18] for i in range(0, 83, 18)] + [bytes([0x11, x & 255, x >> 8])]
                    else: st = [bytes([a, *b])]
                    zahl[0] += 1
                    for d in st: jetzt.ev("WRITE", L["wr_d"] + len(d), conn=b"\0\0", wr_h=struct.pack("<H", c.h[2]), wr_op=b"\1", wr_len=struct.pack("<H", len(d)), wr_d=d); mit(rnd.choice((1, 2, 6)))
            elif z < .8 and jetzt is p and 42 in p.sub: p.notes[k] = (b"Firefly an" if rnd.random() < .6 else b"Firefly aus", b"", b"20261227T150000"); p.hvx(42, struct.pack("<BBBBI", 0, 0, 0, 1, k)); mit(8); zahl[1] += 1
            elif z < .86: c.charging = not c.charging; c.volt = rnd.randrange(760, 880) + 22 * c.charging; mit(rnd.choice((30, 400)))
            elif z < .9: c.volt = rnd.choice((0, 700, 740, 780, 830, 860)); mit(330)
            elif z < .95: t = c.rd(SYM["ticks"]); c.wr(SYM["ticks"], (t + rnd.choice((130, 700, 4000, 90000)) * 32) & M); mit(20)
            else:
                for _ in range(20): c.funkt(lumos(rnd.choice((1, 7, 8, 9)), rnd.choice((0, 1, 0x10, 0x20, 0x30)))); mit(3)
            mit(rnd.choice((1, 20, 90)))
        zahl[2] = len(c.svcs); return erg, c.gap, bytes(c.flash[BOND + k] for k in range(1420))
    with Alt(15): a = lauf()
    b = lauf(); i = next((i for i, (x, y) in enumerate(zip(a[0], b[0])) if x != y), None)
    need(i is None and len(a[0]) == len(b[0]), f"Schritt {i}: 1.15 {a[0][i or 0]}\n1.16 {b[0][i or 0]}"); need(a[1:] == b[1:] and b[1] == b"Firefly", "Name oder Speicher")
    n = sum(len(x[1]) for x in a[0]) // 2; ok(f"Saat {saat}: {len(a[0])} Schritte, {n} Aufrufe des SoftDevice, {zahl[0] // 2} Mac-Befehle, {zahl[1] // 2} Mitteilungen, {a[0][-1][10]} mal gespeichert, {sum(x[2] is not None for x in a[0])} Schritte Licht: 1.16 ohne Namen genau wie 1.15")
def t_live():
    """Gegenstelle fuer die Mac-App: Zeilen W/R/T/M/F, Antworten A/V/N/L/D/B/C/F"""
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
        elif a[0] == "F":                        # Funk-Nachricht: F Art Wert|- NETID Staerke Anzahl, alle 0,1 s eine; Antwort F gehoert
            w_ = None if a[2] == "-" else int(a[2], 16); say("F", sum(c.funkt(lumos(int(a[1], 16), w_, bytes.fromhex(a[3])), int(a[4])) + 0 * len(c.tick(3)) for _ in range(int(a[5]))))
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
