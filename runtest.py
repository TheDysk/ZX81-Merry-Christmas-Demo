import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zx81emu import ZX81, load_p

chroma = '--chroma' in sys.argv
secs = float([a for a in sys.argv[1:] if not a.startswith('--')][0]) if len(sys.argv) > 1 and any(not a.startswith('--') for a in sys.argv[1:]) else 3
out = 'shot_%s' % ('chroma' if chroma else 'mono')
rom = open('zx81.rom', 'rb').read()
zx = ZX81(rom, chroma=chroma)
load_p(zx, open('xmas.p', 'rb').read())
T = 3250000
t0 = time.time()
step = T // 10
shots = []
while zx.t < secs * T:
    zx.run_until(zx.t + step)
    if zx.frames and zx.frames[-1][1]:
        pass
el = time.time() - t0
print('emulated %.2fs in %.1fs, frames=%d, pc=%04X ix=%04X sp=%04X' % (zx.t / T, el, zx.frame_count, zx.m.pc, zx.m.ix, zx.m.sp))
print('bad writes:', zx.bad_writes[:5], len(zx.bad_writes))
print('vsync lengths (last):', zx.vsync_lengths[-3:])
for i in (-1,):
    img, st = zx.render(i)
    print(st)
    if img:
        img.save(out + '.png')
