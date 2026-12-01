"""Minimal ZX81 + WRX + Chroma 81 model for testing (not a general emulator).

Models: ROM, 16K RAM, NMI generator (207 T lines), VSYNC via IN/OUT,
ULA display fetch (M1 at >=0x8000 with bit6=0 -> NOP, pixels latched from
the refresh address: ROM char pattern, or RAM at I*256+R for WRX),
INT on A6 low during refresh, Chroma 81 port $7FEF and attribute file.
"""
import sys
import z80
from PIL import Image

LINE = 207
HLK = z80.Z80Machine().index_rp_kind


class ZX81:
    def __init__(self, rom, chroma=False):
        self.m = m = z80.Z80Machine()
        mem = bytearray(0x10000)
        mem[0:0x2000] = rom
        mem[0x2000:0x4000] = rom
        m.set_memory_block(0, bytes(mem))
        self.chroma = chroma
        self.chroma_reg = 0
        self.t = 0
        self.nmi_on = False
        self.nmi_phase = 0
        self.next_nmi = LINE
        self.vsync = False
        self.vsync_start = 0
        self.lcntr = 0
        self.frames = []          # list of (vsync_end_t, events)
        self.events = []
        self.keep_frames = 3
        self.frame_count = 0
        self.bad_writes = []
        self.rom_writes = []
        self.first_byte_t = None
        self.vsync_lengths = []
        m.set_input_callback(self.inp)
        m.set_output_callback(self.outp)
        m.set_write_callback(self.wr)
        m.mark_addrs(0x0000, 0x4000, m.WRITE_MARK)
        m.mark_addrs(0x8000, 0x8000, m.WRITE_MARK)

    # -------------------------------------------------- io
    def wr(self, addr, val):
        if addr < 0x4000:
            self.rom_writes.append((addr, val, self.m.pc))
            return                      # ROM
        if addr >= 0x8000:
            if self.chroma and addr >= 0xC000:
                self.m.memory[addr] = val
            else:
                self.bad_writes.append((addr, val, self.m.pc))
            return

    def inp(self, port):
        if (port & 0xFF) == 0xEF and (port >> 8) == 0x7F:
            return 0x00 if self.chroma else 0xFF
        if (port & 1) == 0:
            if not self.nmi_on and not self.vsync:
                self.vsync = True
                self.vsync_start = self.t
            self.lcntr = 0
            return 0xBF if getattr(self, 'ntsc', False) else 0xFF
        return 0xFF

    def outp(self, port, val):
        if self.vsync:
            self.vsync = False
            self.vsync_lengths.append(self.t - self.vsync_start)
            self.end_frame()
        lo = port & 0xFF
        if lo == 0xEF and (port >> 8) == 0x7F:
            self.chroma_reg = val
            return
        if (port & 1) == 0:
            self.nmi_on = True
        elif (port & 2) == 0:
            self.nmi_on = False

    def end_frame(self):
        self.frame_count += 1
        self.frames.append((self.t, self.events))
        self.frames = self.frames[-self.keep_frames:]
        self.events = []

    # -------------------------------------------------- cpu helpers
    def push(self, v):
        m = self.m
        m.sp = (m.sp - 2) & 0xFFFF
        m.memory[m.sp] = v & 0xFF
        m.memory[(m.sp + 1) & 0xFFFF] = v >> 8

    def pop(self):
        m = self.m
        v = m.memory[m.sp] | m.memory[(m.sp + 1) & 0xFFFF] << 8
        m.sp = (m.sp + 2) & 0xFFFF
        return v

    def inc_r(self, n=1):
        r = self.m.r
        self.m.r = (r & 0x80) | ((r + n) & 0x7F)

    def take_int(self):
        m = self.m
        m.halted = False
        self.push(m.pc)
        m.pc = 0x38
        m.iff1 = 0
        m.iff2 = 0
        self.t += 13
        self.inc_r()
        self.lcntr = (self.lcntr + 1) & 7

    def take_nmi(self):
        m = self.m
        m.halted = False
        self.push(m.pc)
        m.pc = 0x66
        m.iff1 = 0
        self.t += 11
        self.inc_r()
        self.lcntr = (self.lcntr + 1) & 7

    # -------------------------------------------------- main step
    def run_until(self, t_end):
        m = self.m
        mem = m.memory
        while self.t < t_end:
            # NMI generator (free running 207 T clock)
            if self.t >= self.next_nmi:
                while self.next_nmi <= self.t:
                    self.next_nmi += LINE
                if self.nmi_on:
                    self.take_nmi()
                    continue
            if m.halted:
                r0 = m.r
                if m.iff1 and (r0 & 0x40) == 0:
                    self.take_int()
                    continue
                if not m.iff1:
                    # skip to next NMI
                    dt = max(4, (self.next_nmi - self.t + 3) // 4 * 4)
                    self.inc_r(dt // 4)
                    self.t += dt
                else:
                    self.inc_r()
                    self.t += 4
                continue
            pc = m.pc
            if pc >= 0x8000:
                b = mem[pc & 0x7FFF]
                if b & 0x40 == 0:
                    r0 = m.r
                    self.display_byte(b, pc, r0)
                    m.pc = (pc + 1) & 0xFFFF
                    self.inc_r()
                    self.t += 4
                    if m.iff1 and (r0 & 0x40) == 0:
                        self.take_int()
                    continue
                if b == 0x76:
                    m.pc = pc + 1
                    m.halted = True
                    self.inc_r()
                    self.t += 4
                    continue
                if b == 0xED and mem[(pc + 1) & 0x7FFF] == 0x4F:
                    m.pc = pc + 2
                    self.inc_r(2)
                    m.r = m.a
                    self.t += 9
                    continue
                if b == 0xE9:                   # JP (HL)
                    self.inc_r()
                    m.pc = m.hl
                    self.t += 4
                    continue
                if b == 0xC9:
                    self.inc_r()
                    m.pc = self.pop()
                    self.t += 10
                    continue
                if b == 0xC0:
                    self.inc_r()
                    if m.f & 0x40:
                        m.pc = pc + 1
                        self.t += 5
                    else:
                        m.pc = self.pop()
                        self.t += 11
                    continue
                raise RuntimeError('unexpected opcode %02X executed at %04X' % (b, pc))
            f0 = m.frame_tick
            m.ticks_to_stop = 1
            m.run()
            while m.index_rp_kind is not HLK:      # finish DD/FD prefixed instruction
                m.ticks_to_stop = 1
                m.run()
            self.t += (m.frame_tick - f0) % 100000

    def display_byte(self, b, pc, r):
        m = self.m
        mem = m.memory
        a = (m.i << 8) | r
        if a >= 0x4000:
            pix = mem[a & 0x7FFF]               # WRX: RAM at refresh address
        else:
            pix = mem[((m.i & 0xFE) << 8) | ((b & 0x3F) << 3) | self.lcntr]
        if b & 0x80:
            pix ^= 0xFF
        att = mem[pc | 0x8000] if self.chroma else 0
        self.events.append((self.t, pix, att, pc))
        if self.first_byte_t is None:
            self.first_byte_t = self.t

    # -------------------------------------------------- picture
    def render(self, frame=-1, scale=2):
        vend, ev = self.frames[frame]
        if not ev:
            return None, {}
        # group into lines using the 207 T grid
        lines = {}
        for (t, pix, att, pc) in ev:
            k = (t - self.nmi_phase) // LINE
            pos = (t - self.nmi_phase) % LINE
            lines.setdefault(k, []).append((pos, pix, att))
        ks = sorted(lines)
        first = ks[0]
        firstpos = [lines[k][0][0] for k in ks]
        stats = dict(lines=len(ks), first_pos_min=min(firstpos), first_pos_max=max(firstpos),
                     bytes_per_line=sorted(set(len(lines[k]) for k in ks)))
        x0 = min(firstpos)
        W = 2 * (max(p for k in ks for (p, _, _) in lines[k]) - x0 + 4) + 16
        img = Image.new('RGB', (W + 32, len(ks) + 32), self.border_rgb())
        pal = PALETTE
        for row, k in enumerate(ks):
            for (pos, pix, att) in lines[k]:
                x = 16 + (pos - x0) * 2
                if self.chroma and (self.chroma_reg & 0x20):
                    ink = pal[att & 15]
                    paper = pal[att >> 4]
                else:
                    ink, paper = (0, 0, 0), (255, 255, 255)
                for bit in range(8):
                    img.putpixel((x + bit, 16 + row), ink if pix & (0x80 >> bit) else paper)
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
        return img, stats

    def border_rgb(self):
        if self.chroma and (self.chroma_reg & 0x20):
            return PALETTE[self.chroma_reg & 15]
        return (255, 255, 255)


def _pal():
    p = []
    for i in range(16):
        lvl = 255 if i & 8 else 190
        b = lvl if i & 1 else 0
        r = lvl if i & 2 else 0
        g = lvl if i & 4 else 0
        p.append((r, g, b))
    return p


PALETTE = _pal()


def load_p(zx, pdata):
    m = zx.m
    mem = m.memory
    sysv = bytes([0xFF, 0x80, 0xFC, 0x7F, 0x00, 0x80, 0x00, 0xFE, 0xFF])
    m.set_memory_block(0x4000, sysv)
    m.set_memory_block(0x4009, pdata)
    m.set_memory_block(0x7FFC, bytes([0x76, 0x06, 0x00, 0x3E]))
    m.a = 0x0B
    m.f = 0x85
    m.bc = 0x00FF
    m.de = 0x4399
    m.hl = 0xC399
    m.alt_af = 0xE2A1
    m.alt_bc = 0x8102
    m.alt_de = 0x002B
    m.alt_hl = 0x0000
    m.i = 0x1E
    m.r = 0xDD
    m.ix = 0x0281
    m.iy = 0x4000
    m.sp = 0x7FFC
    m.pc = 0x0207
    m.iff1 = 0
    m.iff2 = 0
    zx.nmi_on = True
