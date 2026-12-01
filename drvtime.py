import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zx81emu import ZX81, load_p, LINE
chroma = '--chroma' in sys.argv
zx = ZX81(open('zx81.rom', 'rb').read(), chroma=chroma)
load_p(zx, open('xmas.p', 'rb').read())
syms = dict((l.split()[0], int(l.split()[1])) for l in open('xmas.sym'))
m = zx.m
res = []
while len(res) < 5 and zx.t < 20 * 3250000:
    if m.pc == syms['hr_drv']:
        t0 = zx.t
        zx.first_byte_t = None
        n0 = len(zx.events)
        while zx.first_byte_t is None:
            zx.run_until(zx.t + 1)
        # wait for the whole frame's display bytes
        while m.pc != syms['hr_end']:
            zx.run_until(zx.t + 1)
        ev = zx.events[n0:]
        starts = [ev[i][0] for i in range(0, len(ev), 32)]
        gaps = set(b - a for a, b in zip(starts, starts[1:]))
        inline = set(ev[i + 1][0] - ev[i][0] for i in range(len(ev) - 1) if (i + 1) % 32)
        res.append((zx.first_byte_t - t0, len(ev), sorted(gaps), sorted(inline)))
    zx.run_until(zx.t + 1)
for r in res:
    print('entry->first byte %d T, bytes %d, line spacing %s, byte spacing %s' % r)
