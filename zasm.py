#!/usr/bin/env python3
"""Small two-pass Z80 assembler (enough for this project).

Usage: zasm.py source.asm out.bin [listing.lst] [symbols.txt]
Output is the raw bytes from the first ORG to the highest address written.
"""
import re
import sys

R8 = {'b': 0, 'c': 1, 'd': 2, 'e': 3, 'h': 4, 'l': 5, '(hl)': 6, 'a': 7}
RP = {'bc': 0, 'de': 1, 'hl': 2, 'sp': 3}
RP2 = {'bc': 0, 'de': 1, 'hl': 2, 'af': 3}
CC = {'nz': 0, 'z': 1, 'nc': 2, 'c': 3, 'po': 4, 'pe': 5, 'p': 6, 'm': 7}
ALU = {'add': 0, 'adc': 1, 'sub': 2, 'sbc': 3, 'and': 4, 'xor': 5, 'or': 6, 'cp': 7}
ROT = {'rlc': 0, 'rrc': 1, 'rl': 2, 'rr': 3, 'sla': 4, 'sra': 5, 'sll': 6, 'srl': 7}
SIMPLE = {
    'nop': [0x00], 'halt': [0x76], 'di': [0xF3], 'ei': [0xFB], 'exx': [0xD9],
    'daa': [0x27], 'cpl': [0x2F], 'scf': [0x37], 'ccf': [0x3F], 'rla': [0x17],
    'rra': [0x1F], 'rlca': [0x07], 'rrca': [0x0F], 'neg': [0xED, 0x44],
    'reti': [0xED, 0x4D], 'retn': [0xED, 0x45], 'rld': [0xED, 0x6F],
    'rrd': [0xED, 0x67], 'ldi': [0xED, 0xA0], 'ldd': [0xED, 0xA8],
    'ldir': [0xED, 0xB0], 'lddr': [0xED, 0xB8], 'cpi': [0xED, 0xA1],
    'cpir': [0xED, 0xB1], 'cpd': [0xED, 0xA9], 'cpdr': [0xED, 0xB9],
}


class AsmError(Exception):
    pass


def split_operands(s):
    out, depth, cur, q = [], 0, '', None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in '"\'' and not (ch == "'" and cur.lower().endswith('af')):
            q = ch
            cur += ch
            continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def strip_comment(line):
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
            continue
        if ch in '"\'':
            # af' is not a quote
            if ch == "'" and line[max(0, i - 2):i].lower() == 'af':
                continue
            q = ch
        elif ch == ';':
            return line[:i]
    return line


class Assembler:
    def __init__(self):
        self.sym = {}
        self.mem = {}
        self.lst = []

    # ---------------- expressions ----------------
    def ev(self, expr, need=True):
        e = expr.strip()
        e = re.sub(r"'(.)'", lambda m: str(ord(m.group(1))), e)
        e = re.sub(r'\$([0-9A-Fa-f]+)', r'0x\1', e)
        e = re.sub(r'(?<![\w$])\$(?![\w])', '__pc__', e)
        e = re.sub(r'%([01]+)\b', r'0b\1', e)
        env = dict(self.sym)
        env['__pc__'] = self.pc
        try:
            v = eval(e, {'__builtins__': {}}, _Env(env, need))
        except NameError as ex:
            raise AsmError('undefined symbol in %r (%s)' % (expr, ex))
        return int(v)

    # ---------------- operand classification ----------------
    def idx(self, op):
        m = re.fullmatch(r'\(\s*(ix|iy)\s*([+-].*)?\)', op, re.I)
        if not m:
            return None
        reg = m.group(1).lower()
        d = self.ev(m.group(2)) if m.group(2) else 0
        if self.final and not -128 <= d <= 127:
            raise AsmError('index offset out of range')
        return (0xDD if reg == 'ix' else 0xFD), d & 0xFF

    def is_mem(self, op):
        return op.startswith('(') and op.endswith(')') and _balanced(op[1:-1])

    # ---------------- encoding ----------------
    def encode(self, mn, ops):
        lo = [o.lower().replace(' ', '') for o in ops]
        n = len(ops)
        if mn in SIMPLE and n == 0:
            return SIMPLE[mn]
        if mn == 'ex':
            if lo == ["af,af'".split(',')[0], "af'"] or lo == ['af', "af'"]:
                return [0x08]
            if lo == ['de', 'hl']:
                return [0xEB]
            if lo == ['(sp)', 'hl']:
                return [0xE3]
            if lo == ['(sp)', 'ix']:
                return [0xDD, 0xE3]
            if lo == ['(sp)', 'iy']:
                return [0xFD, 0xE3]
        if mn == 'im':
            return [0xED, {0: 0x46, 1: 0x56, 2: 0x5E}[self.ev(ops[0])]]
        if mn == 'rst':
            v = self.ev(ops[0])
            return [0xC7 | v]
        if mn == 'ret':
            if n == 0:
                return [0xC9]
            return [0xC0 | CC[lo[0]] << 3]
        if mn in ('push', 'pop'):
            base = 0xC5 if mn == 'push' else 0xC1
            if lo[0] in ('ix', 'iy'):
                return [0xDD if lo[0] == 'ix' else 0xFD, base | 0x20]
            return [base | RP2[lo[0]] << 4]
        if mn == 'jp':
            if n == 1:
                if lo[0] == '(hl)':
                    return [0xE9]
                if lo[0] == '(ix)':
                    return [0xDD, 0xE9]
                if lo[0] == '(iy)':
                    return [0xFD, 0xE9]
                return [0xC3] + self.w(ops[0])
            return [0xC2 | CC[lo[0]] << 3] + self.w(ops[1])
        if mn == 'call':
            if n == 1:
                return [0xCD] + self.w(ops[0])
            return [0xC4 | CC[lo[0]] << 3] + self.w(ops[1])
        if mn in ('jr', 'djnz'):
            if mn == 'djnz':
                op, tgt = 0x10, ops[0]
            elif n == 1:
                op, tgt = 0x18, ops[0]
            else:
                op, tgt = {'nz': 0x20, 'z': 0x28, 'nc': 0x30, 'c': 0x38}[lo[0]], ops[1]
            d = self.ev(tgt, self.final) - (self.pc + 2)
            if self.final and not -128 <= d <= 127:
                raise AsmError('relative jump out of range (%d)' % d)
            return [op, d & 0xFF]
        if mn in ALU:
            if n == 2:
                if mn in ('add', 'adc', 'sbc') and lo[0] in ('hl', 'ix', 'iy'):
                    if lo[0] in ('ix', 'iy'):
                        pre = 0xDD if lo[0] == 'ix' else 0xFD
                        r = lo[1]
                        rr = {'bc': 0, 'de': 1, 'sp': 3}.get(r, 2 if r == lo[0] else None)
                        return [pre, 0x09 | rr << 4]
                    if mn == 'add':
                        return [0x09 | RP[lo[1]] << 4]
                    return [0xED, (0x4A if mn == 'adc' else 0x42) | RP[lo[1]] << 4]
                if lo[0] != 'a':
                    raise AsmError('bad alu operand')
                ops, lo, n = ops[1:], lo[1:], 1
            a = ALU[mn]
            if lo[0] in R8:
                return [0x80 | a << 3 | R8[lo[0]]]
            ix = self.idx(lo[0]) if lo[0].startswith('(i') else None
            if ix:
                return [ix[0], 0x86 | a << 3, ix[1]]
            return [0xC6 | a << 3] + self.b(ops[0])
        if mn in ('inc', 'dec'):
            d = 1 if mn == 'dec' else 0
            if lo[0] in R8:
                return [0x04 | R8[lo[0]] << 3 | d]
            if lo[0] in RP:
                return [0x03 | RP[lo[0]] << 4 | d << 3]
            if lo[0] in ('ix', 'iy'):
                return [0xDD if lo[0] == 'ix' else 0xFD, 0x23 | d << 3]
            ix = self.idx(lo[0])
            if ix:
                return [ix[0], 0x34 | d, ix[1]]
        if mn in ROT or mn in ('bit', 'set', 'res'):
            if mn in ROT:
                base, tgt = ROT[mn] << 3, lo[0]
            else:
                bitn = self.ev(ops[0])
                base = {'bit': 0x40, 'res': 0x80, 'set': 0xC0}[mn] | bitn << 3
                tgt = lo[1]
            if tgt in R8:
                return [0xCB, base | R8[tgt]]
            ix = self.idx(tgt)
            if ix:
                return [ix[0], 0xCB, ix[1], base | 6]
        if mn == 'in':
            if lo[1] == '(c)':
                return [0xED, 0x40 | R8[lo[0]] << 3]
            return [0xDB] + self.b(ops[1][1:-1])
        if mn == 'out':
            if lo[0] == '(c)':
                return [0xED, 0x41 | R8[lo[1]] << 3]
            return [0xD3] + self.b(ops[0][1:-1])
        if mn == 'ld':
            return self.enc_ld(ops, lo)
        raise AsmError('cannot encode %s %s' % (mn, ','.join(ops)))

    def enc_ld(self, ops, lo):
        a, b = lo
        if a in R8 and b in R8:
            if a == '(hl)' and b == '(hl)':
                raise AsmError('ld (hl),(hl)')
            return [0x40 | R8[a] << 3 | R8[b]]
        if a == 'i' and b == 'a':
            return [0xED, 0x47]
        if a == 'r' and b == 'a':
            return [0xED, 0x4F]
        if a == 'a' and b == 'i':
            return [0xED, 0x57]
        if a == 'a' and b == 'r':
            return [0xED, 0x5F]
        if a == 'sp' and b in ('hl', 'ix', 'iy'):
            return {'hl': [0xF9], 'ix': [0xDD, 0xF9], 'iy': [0xFD, 0xF9]}[b]
        if a == 'a' and b in ('(bc)', '(de)'):
            return [0x0A if b == '(bc)' else 0x1A]
        if b == 'a' and a in ('(bc)', '(de)'):
            return [0x02 if a == '(bc)' else 0x12]
        if a in R8 and b.startswith('(i') and self.idx(b):
            p, d = self.idx(b)
            return [p, 0x46 | R8[a] << 3, d]
        if b in R8 and a.startswith('(i') and self.idx(a):
            p, d = self.idx(a)
            return [p, 0x70 | R8[b], d]
        if a.startswith('(i') and self.idx(a):
            p, d = self.idx(a)
            return [p, 0x36, d] + self.b(ops[1])
        if a in R8 and a != '(hl)' or a == '(hl)':
            if a == 'a' and self.is_mem(ops[1]):
                return [0x3A] + self.w(ops[1][1:-1])
            return [0x06 | R8[a] << 3] + self.b(ops[1])
        if b == 'a' and self.is_mem(ops[0]):
            return [0x32] + self.w(ops[0][1:-1])
        if a in RP or a in ('ix', 'iy'):
            pre = [] if a in RP else [0xDD if a == 'ix' else 0xFD]
            if self.is_mem(ops[1]):
                addr = self.w(ops[1][1:-1])
                if a in ('hl', 'ix', 'iy'):
                    return pre + [0x2A] + addr
                return [0xED, 0x4B | RP[a] << 4] + addr
            if a in RP:
                return [0x01 | RP[a] << 4] + self.w(ops[1])
            return pre + [0x21] + self.w(ops[1])
        if self.is_mem(ops[0]) and (b in RP or b in ('ix', 'iy')):
            addr = self.w(ops[0][1:-1])
            if b == 'hl':
                return [0x22] + addr
            if b in ('ix', 'iy'):
                return [0xDD if b == 'ix' else 0xFD, 0x22] + addr
            return [0xED, 0x43 | RP[b] << 4] + addr
        raise AsmError('cannot encode ld %s' % ','.join(ops))

    def b(self, e):
        v = self.ev(e, self.final)
        if self.final and not -128 <= v <= 255:
            raise AsmError('byte out of range: %s = %d' % (e, v))
        return [v & 0xFF]

    def w(self, e):
        v = self.ev(e, self.final)
        if self.final and not -32768 <= v <= 65535:
            raise AsmError('word out of range: %s' % e)
        return [v & 0xFF, (v >> 8) & 0xFF]

    # ---------------- passes ----------------
    def run(self, lines):
        for final in (False, True, True):
            self.final = final
            self.pc = 0
            self.mem = {}
            self.lst = []
            self.cond = []
            for no, raw in enumerate(lines, 1):
                try:
                    self.line(raw)
                except AsmError as ex:
                    if final:
                        raise AsmError('line %d: %s\n  %s' % (no, ex, raw.rstrip()))
                except Exception as ex:
                    if final:
                        raise AsmError('line %d: %s: %s\n  %s' % (no, type(ex).__name__, ex, raw.rstrip()))
                    # in pass 1 just guess sizes; still advance
        return self

    def emit(self, bs, raw):
        start = self.pc
        for x in bs:
            if self.final and self.pc in self.mem:
                raise AsmError('overlapping output at %04X' % self.pc)
            self.mem[self.pc] = x & 0xFF
            self.pc += 1
        self.lst.append((start, bs, raw))

    def line(self, raw):
        s = strip_comment(raw).rstrip()
        if not s.strip():
            return
        # conditionals
        t = s.strip().lower()
        if t.startswith('if '):
            self.cond.append(bool(self.ev(s.strip()[3:])))
            return
        if t == 'else':
            self.cond[-1] = not self.cond[-1]
            return
        if t == 'endif':
            self.cond.pop()
            return
        if self.cond and not all(self.cond):
            return
        label = None
        m = re.match(r'^([A-Za-z_.][\w.]*):?(\s+|$)', s) if not s[0].isspace() else None
        if m:
            label = m.group(1)
            s = s[m.end():]
        m2 = re.match(r'^\s*(equ)\s+(.*)$', s, re.I)
        if label and m2:
            try:
                self.sym[label] = self.ev(m2.group(2))
            except AsmError:
                if self.final:
                    raise
            return
        if label:
            if self.final and label in self.sym and self.sym[label] != self.pc and not self.redef_ok:
                raise AsmError('label %s moved %04X -> %04X' % (label, self.sym[label], self.pc))
            self.sym[label] = self.pc
        s = s.strip()
        if not s:
            return
        parts = s.split(None, 1)
        mn = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ''
        ops = split_operands(rest)
        if mn == 'org':
            self.pc = self.ev(rest)
            return
        if mn == 'align':
            a = self.ev(rest)
            self.pc = (self.pc + a - 1) // a * a
            return
        if mn in ('db', 'defb', 'defm', 'dm'):
            out = []
            for o in ops:
                if len(o) >= 2 and o[0] == '"' and o[-1] == '"':
                    out += [ord(c) for c in o[1:-1]]
                else:
                    out += self.b(o)
            self.emit(out, raw)
            return
        if mn in ('dw', 'defw'):
            out = []
            for o in ops:
                out += self.w(o)
            self.emit(out, raw)
            return
        if mn in ('ds', 'defs'):
            cnt = self.ev(ops[0])
            fill = self.ev(ops[1]) & 0xFF if len(ops) > 1 else 0
            self.emit([fill] * cnt, raw)
            return
        if mn == 'assert':
            if self.final and not self.ev(rest):
                raise AsmError('assertion failed: ' + rest)
            return
        try:
            bs = self.encode(mn, ops)
        except (KeyError, TypeError, IndexError) as ex:
            raise AsmError('bad instruction %s %s (%s)' % (mn, rest, ex))
        self.emit(bs, raw)

    redef_ok = True


def _balanced(s):
    d = 0
    for ch in s:
        if ch == '(':
            d += 1
        elif ch == ')':
            d -= 1
            if d < 0:
                return False
    return d == 0


class _Env(dict):
    def __init__(self, d, need):
        super().__init__(d)
        self.need = need

    def __missing__(self, k):
        if self.need:
            raise NameError(k)
        return 0


def main():
    src, out = sys.argv[1], sys.argv[2]
    lines = open(src).read().splitlines()
    a = Assembler().run(lines)
    lo, hi = min(a.mem), max(a.mem) + 1
    data = bytes(a.mem.get(i, 0) for i in range(lo, hi))
    open(out, 'wb').write(data)
    if len(sys.argv) > 3:
        with open(sys.argv[3], 'w') as f:
            for addr, bs, raw in a.lst:
                f.write('%04X  %-24s %s\n' % (addr, ' '.join('%02X' % x for x in bs[:8]), raw.rstrip()))
    if len(sys.argv) > 4:
        with open(sys.argv[4], 'w') as f:
            for k, v in sorted(a.sym.items(), key=lambda kv: kv[1]):
                f.write('%s %d\n' % (k, v))
    print('assembled %d bytes at %04X-%04X' % (len(data), lo, hi - 1))


if __name__ == '__main__':
    main()
