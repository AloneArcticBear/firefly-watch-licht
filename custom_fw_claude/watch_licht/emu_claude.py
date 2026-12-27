#claude
"""Fuehrt watch_licht.bin Befehl fuer Befehl aus (Cortex-M4-Teilmenge) und spielt SoftDevice,
Hardware, Watchdog und iPhone nach. Jeder unerlaubte Zugriff ist ein Fehler. Flasht nichts.
Aufruf: ../../.venv/bin/python emu_claude.py watch_licht.elf"""
import re, struct, subprocess, sys, zipfile, random
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import *
M = 0xFFFFFFFF
BASE, RAM0, RAM1, BOND = 0x1C000, 0x20002080, 0x20005670, 0x27000
BOOT, BOOT_SP, BOOT_PC = 0x3C000, 0x20002C00, 0x3C5B5
L = dict((k, int(v)) for k, v in (z.strip().split("=") for z in open("layout_claude.txt")))
SYM = {p[2]: int(p[0], 16) for p in (z.split() for z in subprocess.check_output(["arm-none-eabi-nm", sys.argv[1]], text=True).splitlines()) if len(p) == 3}
FW = zipfile.ZipFile("watch_licht_v2_dfu.zip").read("Chip_nRF52810_application.bin")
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
    def __init__(c, uicr=BOOT, vec=(BOOT_SP, BOOT_PC)):
        c.flash = {BOND + k: 0xFF for k in range(4096)}; c.cache = {}; c.rom = bytearray(FW); c.uicr = uicr; c.vec = vec
        c.reason = 0; c.pressed = False; c.charging = False; c.volt = 850; c.n = 0; c.stackmin = RAM1; c.resets = []; c.svcs = set(); c.evq = []; c.socq = []
        c.phone = None; c.enable_err = 0; c.rnd = random.Random(1); c.boot()
    # ---- Speicher
    def boot(c):
        c.ram = bytearray(c.rnd.randbytes(RAM1 - RAM0)); c.per = {}; c.out = 0; c.cnf = {}; c.gpregret = 0; c.sd = False
        c.wdt = None; c.pwm = 0; c.duty = None; c.irq = 0; c.rtc = False; c.evq.clear(); c.socq.clear(); c.pend = None; c.adv = False; c.vtor = None; c.adc_n = 0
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
        if a in (0x40011100, 0x40007100, 0x40007104, 0x40007114, 0x4001C104, 0xE000E100, 0xE000E410, 0xE000E414): return c.irq if a == 0xE000E100 else c.per.get(a, 0)
        raise Fehler(f"unerlaubtes Lesen {a:#x}")
    def wr(c, a, v, n=4):
        v &= (1 << 8 * n) - 1
        if RAM0 <= a and a + n <= RAM1: c.ram[a - RAM0:a - RAM0 + n] = v.to_bytes(n, "little"); return
        need(n == 4 and a % 4 == 0, f"Schreiben {n} Byte bei {a:#x}")
        if a == 0x50000508: need(v & ~0xE8000000 == 0, f"OUTSET {v:#x}"); c.out |= v
        elif a == 0x5000050C: need(v & ~0xE0001200 == 0, f"OUTCLR {v:#x}"); c.out &= ~v
        elif 0x50000700 <= a < 0x50000780:
            pin = (a - 0x50000700) // 4; need((pin in (9, 12, 27, 29, 30, 31) and v == 3) or (pin in (4, 7) and v == 0xC), f"Pin {pin} = {v}"); c.cnf[pin] = v
        elif a == 0x40000400: c.reason &= ~v
        elif a == 0x4000051C: c.gpregret = v
        elif a == 0x4001050C: need(c.wdt is None and v == 1, "WDT CONFIG")
        elif a == 0x40010504: need(v == 131071, "WDT CRV")
        elif a == 0x40010508: need(v == 1, "WDT RREN")
        elif a == 0x40010000: c.wdt = 0
        elif a == 0x40010600: need(v == 0x6E524635, "WDT RR"); c.wdt = 0
        elif 0x4001C000 <= a < 0x4001D000: c.pwm_wr(a - 0x4001C000, v)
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
    def pwm_wr(c, r, v):
        c.per[0x4001C000 + r] = v
        if r == 4: c.per[0x4001C104] = 1; c.duty = None
        elif r == 0x500:
            c.pwm = v
            if not v: c.duty = None
        elif r == 8:
            g = lambda x: c.per.get(0x4001C000 + x)
            need(c.pwm == 1 and [g(x) for x in (0x560, 0x564, 0x568, 0x56C, 0x504, 0x508, 0x50C, 0x510, 0x514, 0x524, 0x528, 0x52C)] == [9, 12, M, M, 0, 1000, 4, 0, 0, 1, 0, 0], "PWM-Einstellung")
            w = c.rd(g(0x520), 2); need(w & 0x8000 == 0 and w <= 1000, "PWM-Wert"); c.duty = (1000 - w) / 10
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
        if n >= 0x60 or n in (0x28, 0x29, 0x48, 0x52): need(c.sd, f"SVC {n:#x} ohne SoftDevice")
        if n == 0x11: c.sd = False
        elif n == 0x13: c.vtor = r[0]; need(r[0] in (BASE, c.uicr) and not c.sd, "Vektortabelle")
        elif n == 0x10: need(c.buf(r[0], 4) == bytes([0, 16, 2, 0]) and c.vtor == BASE and r[1] & 1, "sd_enable"); c.sd = True
        elif n == 0x60:
            e = c.buf(r[0], L["en_sz"]); need(e[L["en_vs"]] == 4 and e[L["en_per"]] == 1 and e[L["en_cen"]] == 0 and struct.unpack_from("<I", e, L["en_tab"])[0] == 0 and c.rd(r[1]) == RAM0, "ble_enable"); ret = c.enable_err
        elif n == 0x7C: need(c.buf(r[1], r[2]) == b"Firefly", "Name")
        elif n == 0x63: u = c.buf(r[0], 16); c.uuids = getattr(c, "uuids", {}); c.uuids[u] = 2 + len(c.uuids) if u not in c.uuids else c.uuids[u]; c.put(r[1], bytes([c.uuids[u]]))
        elif n == 0x72: a, b = c.buf(r[0], r[1]), c.buf(r[2], r[3]); need(a[:5] == bytes([2, 1, 6, 17, 0x15]) and a[5:].hex() == "d0002d121e4b0fa4994eceb531f40579" and b == b"\x08\x09Firefly", "Werbedaten")
        elif n == 0x73: e = c.buf(r[0], L["adv_ch"] + 1); need(struct.unpack_from("<HH", e, L["adv_int"]) == (338, 0), "Intervall"); need(not c.adv and not (P and P.conn), "adv doppelt"); c.adv = True
        elif n == 0x48: c.state = "sleep"
        elif n == 0x52:
            if c.socq: c.wr(r[0], c.socq.pop(0))
            else: ret = 5
        elif n == 0x61:
            if not c.evq: ret = 5
            else:
                e = c.evq.pop(0); need(c.rd(r[1], 2) >= len(e) and r[0] % 4 == 0, "Ereignispuffer"); c.put(r[0], e); c.wr(r[1], len(e), 2)
        elif n == 0x28: need(r[0] == 0x27, "falsche Flash-Seite!"); c.pend = ("e",)
        elif n == 0x29: need(r[0] == BOND and r[2] * 4 == 36 and r[1] % 4 == 0, "falsches Flash-Ziel!"); c.buf(r[1], 36, True); c.pend = ("w", r[1])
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
                    for q in range(36): b = c.rd(c.pend[1] + q, 1); need(c.flash[BOND + q] == 0xFF, "nicht geloescht"); c.flash[BOND + q] = b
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
class Phone:
    """iPhone: Dienst 40..52, NS 42/43, CP 46, DS 49/50"""
    def __init__(p, c): p.c = c; c.phone = p; p.conn = False; p.ltk = None; p.sub = set(); p.req = None; p.cp = 0; p.refused = 0; p.kicks = 0; p.keys = None; p.notes = {}; p.silent = 0; p.nreq = 0
    def lost(p): p.conn = False; p.sub = set()
    def ev(p, name, size=48, **f):
        e = bytearray(max(size, 48)); struct.pack_into("<HH", e, 0, L[name], len(e) - 4)
        for k, v in f.items(): e[L[k]:L[k] + len(v)] = v
        p.c.evq.append(bytes(e))
    def connect(p): need(p.c.adv, "Lampe wirbt nicht"); p.c.adv = False; p.conn = True; p.sub = set(); p.ev("CONNECTED"); p.c.tick()
    def drop(p): p.lost(); p.ev("DISCONNECTED", conn=b"\0\0"); p.c.tick(2)
    def pair(p): p.keys = None; p.ev("SEC_PARAMS"); p.c.tick(); return p.keys
    def finish(p):
        c = p.c; own, _ = p.keys; p.ltk = (bytes(range(1, 17)), 0x1234, b"ZUFALL!!")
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
        if n == 0xA9: need(r[1:] == [0, 0, 0], "sys_attr")
        elif n == 0x7E: s = c.buf(r[1], L["sp_sz"]); need(s == bytes([s[0], 7, 16, 1, 2]) and s[0] & 1, "sec_params"); p.asked = True
        elif n == 0x7F:
            if r[1]: need(r[1] == 0x85 and r[2] == r[3] == 0, "Ablehnung"); p.refused += 1
            else: s = c.buf(r[2], L["sp_sz"]); need(s[1:] == bytes([7, 16, 1, 2]), "sec_params"); p.keys = (c.rd(r[3] + L["k_own_enc"]), c.rd(r[3] + L["k_peer_id"])); need(all(p.keys), "Schluesselspeicher")
        elif n == 0x86: need(r[2] == r[3] == 0, "sec_info"); p.got = c.buf(r[1], 16) if r[1] else None
        elif n == 0x76: need(r[1] == 0x13, "Trenngrund"); p.kicks += 1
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
def main():
    c, p = start(); need(c.adv and c.wdt is not None and c.duty is None and set(c.cnf) == {4, 7, 9, 12, 27, 29, 30, 31} and c.out >> 27 & 1 and not c.out & 0x1200, "Start"); ok("Start, Pins, Funk an")
    f = c.flashes(); need(set(f) == {"B", "."} and f.count("B") == 8, "blau: " + f); ok("blauer Blitz alle 2 s")
    p.connect(); c.tick(40); need(p.asked and c.flashes(64).count("R") == 2, "rot"); need(p.pair(), "Kopplung abgelehnt"); p.finish(); c.tick(8)
    need(p.sub == {42, 49} and c.flashes(64).count("G") == 2, "gruen"); need(bytes(c.flash[BOND + k] for k in range(4)) == struct.pack("<I", 0x46463031), "Flash"); ok("Koppeln, Schluessel im Flash, Mitteilungen abonniert, gruen")
    p.note(1, "Firefly an", date="20261227T100000", flags=4); need(c.duty is None, "alter Befehl"); c.tick(330); need(p.cp == 1, "Strom sparen")
    p.note(2, "Kurzbefehle", "Firefly an"); need(c.duty == 20.0, "an"); p.note(3, "Kurzbefehle", "Firefly aus"); need(c.duty is None and not c.out & 0x1200, "aus"); p.note(4, "Firefly", "Anzeige"); need(c.duty is None, "Anzeige"); ok("Firefly an = 20 % Weiss + Ring, Firefly aus = dunkel")
    p.silent = 1; k = p.nreq; p.note(5, "Firefly an"); need(c.duty is None, "?"); c.tick(200); need(c.duty == 20.0 and p.nreq == k + 2, "Wiederholung"); ok("Verlorene Antwort neu angefragt")
    p.drop(); need(c.adv and c.duty == 20.0, "Trennung"); need(p.resume(), "Schluessel"); p.note(6, "Firefly aus", date="20261227T160000", flags=4); need(c.duty is None, "nachholen"); ok("Trennen, neu verbinden, verpassten Befehl nachholen")
    p.drop(); need(not p.resume(0x9999), "fremd"); need(p.pair() is None and p.refused == 1, "Fremdkopplung"); c.tick(61 * 32); need(p.kicks == 1, "Rauswurf"); c.btn(); need(c.duty == 20.0 and p.pair(), "Taste"); c.btn(); need(c.duty is None, "Taste aus"); ok("Fremde abgelehnt, nach Tastendruck koppelbar")
    c.btn(); c.volt = 745; c.tick(11 * 32); f = c.flashes(64); need(c.duty and f.replace(".", "") == "RRRR" and "RR........RR" in f, "Doppelblitz " + f); c.volt = 700; c.tick(31 * 32); need(c.duty is None and c.var("bat_cut"), "Akku leer"); c.btn(); need(c.duty is None, "Sperre"); c.charging = True; c.tick(11 * 32); c.btn(); need(c.duty == 20.0, "Laden"); ok("Akkuwarnung, Abschaltung, Laden")
    saved = dict(c.flash); c.pressed = True; need(c.tick(3 * 32 + 3) == "ok" and c.led() == "BGR" and c.duty is None, "halten"); c.pressed = False; r = c.tick(140)
    need(r == "BOOTLOADER" and c.resets == ["WDT"] and c.gpregret == 0xB1 and c.R["sp"] == BOOT_SP and c.R["lr"] == M and c.wdt is None and c.vtor == BOOT and c.irq == 0, "Rueckweg " + r); ok("Taste 3 s halten -> Watchdog -> Bootloader (0xB1)")
    print("     Stack max.", RAM1 - c.stackmin, "Byte, SVCs:", " ".join(hex(x) for x in sorted(c.svcs)), "|", c.n, "Befehle")
    c, p = start(); c.flash = saved; c.boot(); p.lost(); c.tick(3); p.ltk = (bytes(range(1, 17)), 0x1234, b"ZUFALL!!"); need(p.resume(), "Kopplung nach Neustart"); ok("Kopplung ueberlebt Neustart")
    for name, t, b in (("60 min", 3600, 0), ("12 h", 43200, 1)):
        c, p = start()
        if b: c.btn(); c.btn(); c.wr(SYM["ticks"], 3601 * 32); need(c.tick(200) == "ok" and not c.var("quit"), "zu frueh")
        c.wr(SYM["ticks"], t * 32 - 20); need(c.tick(15) == "ok" and not c.var("quit"), "zu frueh"); need(c.tick(150) == "BOOTLOADER", name); ok(f"Zeitlimit {name} -> Bootloader")
    c = CPU(); c.pressed = True; need(c.tick(1) == "BOOTLOADER" and c.gpregret == 0xB1, "Taste beim Start"); ok("Taste beim Einschalten -> Bootloader")
    c = CPU(); c.enable_err = 4; need(c.tick(140) == "BOOTLOADER" and c.resets == ["WDT"], "Bluetooth-Fehler"); ok("Bluetooth startet nicht -> Bootloader")
    c, p = start(); c.rom[SYM["app_poll"] - BASE:SYM["app_poll"] - BASE + 2] = b"\xfe\xe7"; c.cache.clear(); need(c.tick(140) == "BOOTLOADER", "Haenger"); ok("Programm haengt -> Bootloader")
    for name, u, v in (("UICR leer", M, (0, 0)), ("Bootloader-Vektor leer", BOOT, (M, M))): c = CPU(u, v); c.pressed = True; need(c.tick(1) == "SOFTRESET" and c.gpregret == 0xB1, name); ok(name + " -> normaler Reset mit 0xB1")
    print("ALLE OK")
if __name__ == "__main__": main()
