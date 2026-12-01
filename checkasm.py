"""Cross-check zasm output against the z80 package disassembler."""
import re
import sys
import z80

REGS = r"\b(af'|af|bc|de|hl|sp|ix|iy|a|b|c|d|e|h|l|i|r|nz|z|nc|po|pe|p|m)\b"
lst = open(sys.argv[1]).read().splitlines()
syms = {}
for ln in open(sys.argv[2]):
    k, v = ln.split()
    syms[k] = int(v)
bad = 0
n = 0
for ln in lst:
    addr = int(ln[:4], 16)
    hexb = ln[6:30].split()
    src = ln[31:].split(';')[0].strip()
    src2 = re.sub(r'^[A-Za-z_]\w*:\s*', '', src) if re.match(r'^[A-Za-z_]\w*:', src) else src
    m = re.match(r'^()(\w+)\s*(.*)$', src2)
    if not m:
        continue
    mn = m.group(2).lower()
    if mn in ('db', 'dw', 'ds', 'defb', 'defw', 'defs', 'equ', 'org', 'align', 'assert') or not hexb:
        continue
    ops = m.group(3).lower()
    bs = bytes(int(x, 16) for x in hexb) + b'\0\0\0\0'
    text, size = z80.Z80Machine._disasm(bs)
    n += 1
    if size != len(hexb):
        print('SIZE', ln, '->', text, size)
        bad += 1
        continue
    t = re.sub(r'[A-Z]', '', text).lower()
    dmn = t.split()[0]
    alias = {'ret': 'ret'}
    if dmn != mn:
        print('MN  ', ln, '->', text)
        bad += 1
        continue
    # compare register/condition tokens (ignore numeric operands)
    sregs = re.findall(REGS, re.sub(r'\b0x[0-9a-f]+\b|\b\d+\b', '', ops))
    sregs = [x for x in sregs if x in re.findall(REGS, ops)]
    # drop label names that happen to look like registers: only keep if appear as words
    dregs = re.findall(REGS, t[len(dmn):])
    if [x for x in sregs] != [x for x in dregs]:
        # labels may contain register-like words; only report clear mismatches
        if not re.search(r'[a-z_]{3,}', ops.replace('af\'', '')):
            print('OPS ', ln, '->', text, sregs, dregs)
            bad += 1
print('checked', n, 'instructions,', bad, 'problems')
