import os
"""Run the demo in the test harness, report timings, save stills and a GIF."""
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zx81emu import ZX81, load_p

chroma = '--chroma' in sys.argv
name = 'chroma' if chroma else 'mono'
rom = open('zx81.rom', 'rb').read()
zx = ZX81(rom, chroma=chroma)
load_p(zx, open('xmas.p', 'rb').read())
syms = dict((l.split()[0], int(l.split()[1])) for l in open('xmas.sym'))
T = 3250000
m = zx.m

# 1) run until the main loop is first reached
t0 = time.time()
first_main = None
draw_start = None
while zx.t < 30 * T:
    pc = m.pc
    if pc == syms['draw_spiral'] and draw_start is None:
        draw_start = zx.t
    if pc == syms['mainloop']:
        first_main = zx.t
        break
    zx.run_until(zx.t + 1)
print('spiral starts at %.2fs, scene complete at %.2fs (real %.1fs)' % (draw_start / T, first_main / T, time.time() - t0))
print('baubles', m.memory[syms['nbaub']], 'lights', m.memory[syms['nlight']])

# 2) measure main-loop rate
f0 = zx.frame_count
c0 = m.memory[syms['fcount']]
zx.run_until(zx.t + 2 * T)
print('main loop iterations per TV frame: %.2f' % (((m.memory[syms['fcount']] - c0) % 256) / (zx.frame_count - f0)))

# 3) capture frames for a GIF
frames = []
nshots = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 60
for i in range(nshots):
    target = zx.frame_count + 2
    while zx.frame_count < target:
        zx.run_until(zx.t + 2000)
    img, st = zx.render(-1, scale=1)
    if i == 0:
        print(st)
    frames.append(img)
frames[0].resize((frames[0].width * 2, frames[0].height * 2)).save('still_%s.png' % name)
frames[0].save('anim_%s.gif' % name, save_all=True, append_images=frames[1:], duration=40, loop=0)
print('bad writes', len(zx.bad_writes))
