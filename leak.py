import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zx81emu import ZX81, load_p
zx=ZX81(open('zx81.rom','rb').read(), chroma='--chroma' in sys.argv)
zx.ntsc='--ntsc' in sys.argv
load_p(zx, open('xmas.p','rb').read())
syms=dict((l.split()[0],int(l.split()[1])) for l in open('xmas.sym'))
m=zx.m; T=3250000
def snap():
    # bitmap with all flakes and lights removed (XOR footprints) at a main-loop boundary
    while m.pc!=syms['mainloop']: zx.run_until(zx.t+1)
    bm=bytearray(m.memory[0x6000:0x7800])
    for i in range(36):
        b=0x7800+i*7
        a=m.memory[b]|m.memory[b+1]<<8; c=m.memory[b+2]; t=m.memory[b+5]
        pts=[(a,c)]
        if t:
            pts+=[(a-32,c),(a+32,c)]
            l=(c<<1|c>>7)&255; pts.append((a-1 if c==0x80 else a,l))
            r=(c>>1|c<<7)&255; pts.append((a+1 if c==1 else a,r))
        for aa,mm in pts: bm[aa-0x6000]^=mm
    return bm
zx.run_until(8*T); s0=snap()
for k in range(0):
    zx.run_until(zx.t+5*T); s=snap()
    diff=[i for i in range(6144) if s[i]!=s0[i]]
    print('t=%.0fs differing bytes:'%(zx.t/T), len(diff), [(i//32, i%32*8) for i in diff[:8]])
print('--- excluding light / star boxes')
def excl():
    ex=set()
    n=m.memory[syms['nlight']]
    for i in range(n):
        x=m.memory[0x7940+i]-3; y=m.memory[0x7960+i]+2
        for yy in range(y,y+7):
            for xx in (x, x+7): ex.add(yy*32+xx//8)
    for yy in range(syms.get('SPARK_Y',32)-1, 60):
        for xx in range(100,160,8): ex.add(yy*32+xx//8)
    return ex
s0=snap()
for k in range(8):
    zx.run_until(zx.t+4*T); s=snap(); ex=excl()
    diff=[i for i in range(6144) if s[i]!=s0[i] and i not in ex]
    print('t=%.0fs leftovers:'%(zx.t/T), len(diff), [(i//32, i%32*8, bin(s[i]^s0[i])) for i in diff[:6]])
