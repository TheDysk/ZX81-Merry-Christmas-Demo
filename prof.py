import os
import sys, collections, bisect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zx81emu import ZX81, load_p
chroma='--chroma' in sys.argv
zx=ZX81(open('zx81.rom','rb').read(), chroma=chroma)
load_p(zx, open('xmas.p','rb').read())
syms=dict((l.split()[0],int(l.split()[1])) for l in open('xmas.sym'))
m=zx.m
while m.pc!=syms['mainloop']: zx.run_until(zx.t+1)
# routine table: label -> start
labs=sorted((v,k) for k,v in syms.items() if 0x4082<=v<0x6000 and not k.startswith(('sh_','nf_','bl_','fx_','tc_','tr_','lt_','il_','is_','ab_','sa','ds_','dm_','db_','um_','hrw','wf_','st_','tr','sp_','f_','fl_type')))
starts=[v for v,k in labs]
cost=collections.Counter()
# attribute time to the routine on top of a simple call stack: approximate with "current routine" by PC
T0=zx.t
while zx.t<T0+3*3250000:
    pc=m.pc; t=zx.t
    zx.run_until(zx.t+1)
    if 0x4082<=pc<0x6000:
        i=bisect.bisect_right(starts,pc)-1
        cost[labs[i][1]]+=zx.t-t
    elif pc<0x4000: cost['ROM']+=zx.t-t
    else: cost['display']+=zx.t-t
tot=sum(cost.values())
frames=3*50
for k,v in cost.most_common(16): print('%-14s %7d T/frame'%(k,v/frames))
