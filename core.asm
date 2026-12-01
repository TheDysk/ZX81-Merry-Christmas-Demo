; =====================================================================
;  ZX81 WRX hi-res Christmas tree demo  (Chroma 81 aware)
;  256x192 WRX display, needs a WRX-capable 16K RAM pack.
;  If a Chroma 81 is detected, attribute colour mode is used.
;
;  Display driver timing is the WRX / Chroma81 code used by z88dk
;  (HRG_Tool by Matthias Swatosch, after Wilf Rigter's WRX trick).
; =====================================================================

HBUF:     equ 0x6000          ; 6144 byte hi-res bitmap 0x6000-0x77FF
WORK:     equ 0x7800          ; variables / tables (stack grows down from 0x8000)
FRAMES:   equ 0x4034
MARGIN:   equ 0x4028

NFL:      equ 36              ; snow flakes
MAXB:     equ 24              ; max baubles
MAXL:     equ 24              ; max fairy lights

; spiral parameters (see build.py for the values)
; CX, YTOP, YBOT, RMAX, NSTEP, DTH, DY, DR, PHASE  are generated

; ---------------- work area layout ----------------
flakes:   equ WORK            ; NFL * 4 : x, y, type, spare
bx:       equ WORK+0x100      ; bauble x
by:       equ WORK+0x120      ; bauble y
lx:       equ WORK+0x140      ; light x
ly:       equ WORK+0x160      ; light y
ltim:     equ WORK+0x180      ; light timer
lst:      equ WORK+0x1A0      ; light state 0/1
rowbuf:   equ WORK+0x1C0

          org 16514

; =====================================================================
start:
          ld sp,0x8000
          ld bc,0x7FEF        ; Chroma 81 present?  IN $7FEF bit 5 = 0
          in a,(c)
          and 0x20
          ld a,0
          jr nz,st_nochr
          inc a
st_nochr: ld (chroma),a

          ld hl,HBUF          ; clear bitmap
          ld de,HBUF+1
          ld bc,6143
          ld (hl),0
          ldir

          ld hl,WORK          ; clear work area
          ld de,WORK+1
          ld bc,0x01FF
          ld (hl),0
          ldir

          ld hl,hr_wrx        ; pick display handler
          ld a,(chroma)
          or a
          jr z,st_h1
          ld hl,hr_chr
st_h1:    ld (hvec),hl

          call sync_frame     ; switch at the start of the top margin
          ld ix,(hvec)        ; ROM NMI code does JP (IX) after the margin

          ld a,(chroma)
          or a
          jr z,st_noc2
          call attr_init
          ld a,0x30+PAPER     ; colour on, attribute-file mode, border colour
          ld bc,0x7FEF
          out (c),a
st_noc2:

; ---------------- draw the scene ----------------
          ld a,0xB6           ; OR
          call set_op

          ld hl,txt_merry     ; "Merry"
          ld de,MERRY_Y*256+MERRY_X
          ld bc,MERRY_H*256+MERRY_W
          call blit
          ld hl,txt_xmas      ; "Christmas"
          ld de,XMAS_Y*256+XMAS_X
          ld bc,XMAS_H*256+XMAS_W
          call blit

          call draw_trunk

          ld hl,spr_star
          ld de,STAR_Y*256+STAR_X
          ld bc,STAR_H*256+STAR_W
          call blit
          ld de,STAR_Y*256+STAR_X
          ld bc,STAR_H*256+STAR_W/8*8+8
          ld a,ATTR_STAR
          call attr_box

          call draw_spiral
          call draw_baubles
          call init_lights
          call init_snow

; ---------------- main loop ----------------
mainloop:
          call wait_frame
          ld hl,fcount
          inc (hl)
          ld a,(hl)
          and 1
          call snow_half
          ld a,(fcount)
          and 3
          cp 1
          call z,lights_tick
          ld a,(fcount)
          and 7
          cp 3
          call z,text_colours
          ld a,(fcount)
          and 31
          cp 7
          call z,star_twinkle
          jp mainloop

; =====================================================================
;  frame sync: wait until FRAMES changes (happens just before VSYNC)
; =====================================================================
sync_frame:
          ld hl,FRAMES
          ld a,(hl)
sf_1:     cp (hl)
          jr z,sf_1
          ret

; wait_frame: wait for the next frame unless we are already late
wait_frame:
          ld hl,FRAMES
          ld a,(lastf)
wf_1:     cp (hl)
          jr z,wf_1
          ld a,(hl)
          ld (lastf),a
          ret

; =====================================================================
;  Display handlers.  Entered by JP (IX) from the ROM NMI routine
;  at the end of the top margin.
; =====================================================================
hr_wrx:
          ld b,6              ; delay sets the left edge of the screen
hrw_w:    djnz hrw_w
          ld hl,0             ; fine tuning
          nop
          dec b               ; Z flag = 0
          ld hl,(hbufp)
          ld de,32
          ld b,192
hrw_l:    ld a,h
          ld i,a
          ld a,l
          call lbuf_wrx+0x8000
          add hl,de
          dec b
          jp nz,hrw_l
hr_post:  ld ix,vhook         ; after the bottom margin go to vhook
          ld a,(MARGIN)
          ld c,a
          and a               ; NZ
          jp 0x029B           ; ROM: start bottom margin NMIs, pop regs, RET

hr_chr:
          ld bc,0             ; fine tuning (Chroma 81 version)
          ld bc,0
          ld bc,0
          nop
          ld hl,(hbufp)
          ld (save_sp),sp
          ld sp,hr_stack
          ld ix,ls00+0x8000
          ret                 ; -> hrgra ...

hrgra:    ld de,32            ; 60 T-states + line = 207
          ld de,32
          nop
          ld a,h
          ld i,a
          ld a,l
          add hl,de
          jp (ix)

hrgrb:    pop ix
          ld de,32
          ld a,h
          ld i,a
          ld a,l
          add hl,de
          jp (ix)

hr_cpost: ld sp,(save_sp)
          jp hr_post

; called (via JP (IX)) at the end of the bottom margin
vhook:    call 0x0220         ; ROM: FRAMES, keyboard, VSYNC, top margin
          ld ix,(hvec)
          jp 0x02A4           ; ROM: pop registers and return

; WRX line: LD R,A + 32 display bytes + RET NZ  (bit7 set = inverse video)
lbuf_wrx: ld r,a
          ds 32,0x80
          ret nz

; =====================================================================
;  Graphics primitives
; =====================================================================
; scr_addr: D=y E=x -> HL = byte address.  Clobbers A.
scr_addr:
          ld a,d
          rrca
          rrca
          rrca
          ld l,a
          and 0x1F
          add a,HBUF/256
          ld h,a
          ld a,l
          and 0xE0
          ld l,a
          ld a,e
          rrca
          rrca
          rrca
          and 0x1F
          or l
          ld l,a
          ret

; plot: D=y E=x, operation set by set_op.  Clobbers A,BC,HL.
plot:     ld a,d
          cp 192
          ret nc
          call scr_addr
          ld a,e
          and 7
          ld c,a
          ld b,masktab/256
          ld a,(bc)
plot_op:  or (hl)
          ld (hl),a
          ret

; set_op: A = 0xB6 (OR) or 0xAE (XOR)
set_op:   ld (plot_op),a
          ld (bl_op1),a
          ld (bl_op2),a
          ret

; blit: HL=src  D=y E=x  B=rows C=bytes per row.  Clobbers everything.
blit:     ld (bl_src),hl
          ld a,c
          ld (bl_w),a
          ld a,e
          and 7
          ld (bl_sh),a
bl_row:   push bc
          push de
          ld a,d
          cp 192
          jr nc,bl_skip
          call scr_addr
          ld a,e
          rrca
          rrca
          rrca
          and 0x1F
          ld (bl_col),a
          ld de,(bl_src)
          ld a,(bl_w)
          ld b,a
          xor a
          ld (bl_cy),a
bl_byte:  push bc
          ld a,(de)
          inc de
          push de
          ld d,a
          ld e,0
          ld a,(bl_sh)
          or a
          jr z,bl_ns
          ld b,a
bl_s1:    srl d
          rr e
          djnz bl_s1
bl_ns:    ld a,(bl_cy)
          or d
          ld c,a
          ld a,e
          ld (bl_cy),a
          ld a,(bl_col)
          cp 32
          jr nc,bl_nw
          ld a,c
bl_op1:   or (hl)
          ld (hl),a
bl_nw:    inc hl
          ld a,(bl_col)
          inc a
          ld (bl_col),a
          pop de
          pop bc
          djnz bl_byte
          ld (bl_src),de
          ld a,(bl_sh)
          or a
          jr z,bl_next
          ld a,(bl_col)
          cp 32
          jr nc,bl_next
          ld a,(bl_cy)
bl_op2:   or (hl)
          ld (hl),a
bl_next:  pop de
          pop bc
          inc d
          djnz bl_row
          ret
bl_skip:  ld hl,(bl_src)
          ld a,(bl_w)
          add a,l
          ld l,a
          jr nc,bl_sk1
          inc h
bl_sk1:   ld (bl_src),hl
          jr bl_next

; =====================================================================
;  Chroma 81 attribute helpers (do nothing without a Chroma 81)
; =====================================================================
; attr_ptr: D=y E=x -> HL = attribute address.  Clobbers A.
attr_ptr: push de
          ld a,d
          rrca
          rrca
          rrca
          and 0x1F
          add a,a
          ld l,a
          ld h,0
          ld de,attrrow
          add hl,de
          ld a,(hl)
          inc hl
          ld h,(hl)
          ld l,a
          pop de
          ld a,e
          rrca
          rrca
          rrca
          and 0x1F
          add a,l
          ld l,a
          ret nc
          inc h
          ret

; set_attr: A=colour D=y E=x.  Preserves everything except F.
set_attr: push hl
          push bc
          ld c,a
          ld a,(chroma)
          or a
          jr z,sa_x
          ld a,d
          cp 192
          jr nc,sa_x
          call attr_ptr
          ld (hl),c
sa_x:     ld a,c
          pop bc
          pop hl
          ret

; set_attr_if: as set_attr, but only if the cell still holds ATTR_BG
set_attr_if:
          push hl
          push bc
          ld c,a
          ld a,(chroma)
          or a
          jr z,sai_x
          ld a,d
          cp 192
          jr nc,sai_x
          call attr_ptr
          ld a,(hl)
          cp ATTR_BG
          jr nz,sai_x
          ld (hl),c
sai_x:    ld a,c
          pop bc
          pop hl
          ret

; attr_box: fill attribute cells covering D=y E=x, B=height(px) C=width(px)
;           with colour A.
attr_box: ld (ab_col),a
          ld a,(chroma)
          or a
          ret z
ab_row:   push bc
          push de
ab_cell:  ld a,(ab_col)
          call set_attr
          ld a,e
          add a,8
          ld e,a
          ld a,c
          sub 8
          ld c,a
          jr z,ab_r2
          jr nc,ab_cell
ab_r2:    pop de
          pop bc
          ld a,d
          add a,8
          ld d,a
          ld a,b
          sub 8
          ld b,a
          ret z
          ret c
          jr ab_row

; attr_init: whole attribute file = ATTR_BG
attr_init:
          ld hl,attrrow
          ld b,24
ai_r:     push bc
          ld e,(hl)
          inc hl
          ld d,(hl)
          inc hl
          ld b,32
ai_c:     ld a,ATTR_BG
          ld (de),a
          inc de
          djnz ai_c
          pop bc
          djnz ai_r
          ret

; =====================================================================
;  Maths
; =====================================================================
; umul: HL = B * E (unsigned).  Clobbers A,B,D.
umul:     ld hl,0
          ld d,0
          ld a,b
          ld b,8
um_1:     add hl,hl
          rla
          jr nc,um_2
          add hl,de
um_2:     djnz um_1
          ret

; smul: HL = B (unsigned) * A (signed).  Clobbers A,B,D,E.
smul:     ld e,a
          bit 7,a
          jr z,umul
          neg
          ld e,a
          call umul
          xor a
          sub l
          ld l,a
          sbc a,a
          sub h
          ld h,a
          ret

; rand: A = pseudo random byte (xorshift).  Preserves HL.
rand:     push hl
          ld hl,(seed)
          ld a,h
          rra
          ld a,l
          rra
          xor h
          ld h,a
          ld a,l
          rra
          ld a,h
          rra
          xor l
          ld l,a
          xor h
          ld h,a
          ld (seed),hl
          pop hl
          ret

; =====================================================================
;  Trunk (central pole + tub)
; =====================================================================
draw_trunk:
          ld d,POLE_TOP
dt_1:     push de
          ld e,CX-1
          call plot
          ld e,CX
          call plot
          ld a,ATTR_TRUNK
          call set_attr
          pop de
          inc d
          ld a,d
          cp TUB_Y
          jr c,dt_1
          ld hl,spr_tub
          ld de,TUB_Y*256+TUB_X
          ld bc,TUB_H*256+TUB_W
          call blit
          ld de,TUB_Y*256+TUB_X
          ld bc,TUB_H*256+TUB_W*8
          ld a,ATTR_TUB
          jp attr_box

; =====================================================================
;  The spiral (a helix wound round a cone, seen slightly from above)
; =====================================================================
draw_spiral:
          ld hl,PHASE*256
          ld (sp_th),hl
          ld hl,YTOP*256
          ld (sp_y),hl
          ld hl,0
          ld (sp_r),hl
          ld hl,NSTEP
          ld (sp_cnt),hl
          ld a,1
          ld (sp_m3),a
          xor a
          ld (sp_k),a
          ld (nbaub),a
          ld (nlight),a

ds_loop:  ld a,(sp_th+1)      ; angle
          ld l,a
          ld h,sintab/256
          ld a,(hl)
          ld (sp_s),a
          ld a,l
          add a,64
          ld l,a
          ld a,(hl)
          ld (sp_c),a
          ; x = CX + r*sin/128
          ld a,(sp_r+1)
          ld b,a
          ld a,(sp_s)
          call smul
          add hl,hl
          ld a,h
          add a,CX
          ld (sp_x),a
          ; ys = y + r*cos/512
          ld a,(sp_r+1)
          ld b,a
          ld a,(sp_c)
          call smul
          ld a,h
          sra a
          ld b,a
          ld a,(sp_y+1)
          add a,b
          ld (sp_ys),a

          ld a,(sp_r+1)       ; nothing at the very tip
          cp 2
          jr c,ds_next
          ld a,(sp_c)
          bit 7,a
          jr nz,ds_back

          ; ---- front of the tree: 2x2 brush ----
          ld a,(sp_ys)
          ld d,a
          ld a,(sp_x)
          ld e,a
          call plot
          inc e
          call plot
          inc d
          call plot
          dec e
          call plot
          ld a,ATTR_FRONT
          call set_attr
          call ds_mark
          jr ds_next

          ; ---- back of the tree: dotted ----
ds_back:  ld a,(sp_m3)
          dec a
          jr nz,ds_b1
          ld a,(sp_ys)
          ld d,a
          ld a,(sp_x)
          ld e,a
          call plot
          ld a,ATTR_BACK
          call set_attr_if
          ld a,3
ds_b1:    ld (sp_m3),a

ds_next:  ld hl,(sp_th)
          ld de,DTH
          add hl,de
          ld (sp_th),hl
          ld hl,(sp_y)
          ld de,DY
          add hl,de
          ld (sp_y),hl
          ld hl,(sp_r)
          ld de,DR
          add hl,de
          ld (sp_r),hl
          ld hl,sp_k
          inc (hl)
          ld hl,(sp_cnt)
          dec hl
          ld (sp_cnt),hl
          ld a,h
          or l
          jp nz,ds_loop
          ret

; every MARKSTEP steps on the front: alternately record a bauble / a light
ds_mark:  ld a,(sp_k)
          and MARKSTEP-1
          ret nz
          ld a,(sp_c)
          cp MARKCOS
          ret c
          ld a,(sp_r+1)
          cp MINR
          ret c
          ld hl,sp_alt
          inc (hl)
          bit 0,(hl)
          jr z,dm_light
          ld a,(sp_r+1)
          cp MINRB
          jr c,dm_light
          ld a,(nbaub)
          cp MAXB
          ret nc
          ld c,a
          ld b,0
          inc a
          ld (nbaub),a
          ld hl,bx
          add hl,bc
          ld a,(sp_x)
          ld (hl),a
          ld hl,by
          add hl,bc
          ld a,(sp_ys)
          ld (hl),a
          ret
dm_light: ld a,(nlight)
          cp MAXL
          ret nc
          ld c,a
          ld b,0
          inc a
          ld (nlight),a
          ld hl,lx
          add hl,bc
          ld a,(sp_x)
          ld (hl),a
          ld hl,ly
          add hl,bc
          ld a,(sp_ys)
          ld (hl),a
          ret

; =====================================================================
;  Baubles: 7x7 balls hanging under the front strand
; =====================================================================
draw_baubles:
          ld a,(nbaub)
          or a
          ret z
          ld b,a
          ld c,0
db_1:     push bc
          ld b,0
          ld hl,bx
          add hl,bc
          ld a,(hl)
          sub 3
          ld e,a
          ld hl,by
          add hl,bc
          ld a,(hl)
          add a,2
          ld d,a
          push de
          ld hl,spr_baub
          ld bc,BAUB_H*256+1
          call blit
          pop de
          ; colour: cycle through the bauble palette
          pop bc
          push bc
          ld a,c
          and 3
          ld l,a
          ld h,0
          push de
          ld de,baubcol
          add hl,de
          pop de
          ld a,(hl)           ; colour the cells under the ball
          inc d               ; D = sprite top + 5 (middle of the ball)
          inc d
          inc d
          inc d
          inc d
          inc e               ; E = left edge of the ball
          call set_attr
          inc e               ; right edge
          inc e
          inc e
          inc e
          inc e
          call set_attr
          pop bc
          inc c
          djnz db_1
          ret

; =====================================================================
;  Fairy lights: drawn with XOR, blink at random
; =====================================================================
init_lights:
          ld a,0xAE           ; XOR from now on
          call set_op
          ld a,(nlight)
          or a
          ret z
          ld b,a
          ld c,0
il_1:     push bc
          ld b,0
          ld hl,ltim
          add hl,bc
          call rand
          and 15
          inc a
          ld (hl),a
          call light_pos
          ld hl,spr_loff
          ld bc,7*256+1
          call blit
          pop bc
          inc c
          djnz il_1
          ret

; light_pos: C = light index -> D=y E=x of the 7x7 sprite top-left.  Keeps C.
light_pos:
          ld b,0
          ld hl,lx
          add hl,bc
          ld a,(hl)
          sub 3
          ld e,a
          ld hl,ly
          add hl,bc
          ld a,(hl)
          add a,LIGHT_DY
          ld d,a
          ret

lights_tick:
          ld a,(nlight)
          or a
          ret z
          ld b,a
          ld c,0
lt_1:     push bc
          ld b,0
          ld hl,ltim
          add hl,bc
          dec (hl)
          jr nz,lt_next
          call rand
          and 7
          add a,3
          ld (hl),a
          ld hl,lst
          add hl,bc
          ld a,(hl)
          xor 1
          ld (hl),a
          push af
          call light_pos
          push de
          ld hl,spr_ltog
          ld bc,7*256+1
          call blit
          pop de
          pop af
          ; colour of the light's cell
          ld b,ATTR_FRONT
          or a
          jr z,lt_c
          call rand
          and 7
          ld l,a
          ld h,0
          push de
          ld de,lightcol
          add hl,de
          pop de
          ld b,(hl)
lt_c:     ld a,d
          add a,3
          ld d,a
          ld a,e
          add a,3
          ld e,a
          ld a,b
          call set_attr
lt_next:  pop bc
          inc c
          djnz lt_1
          ret

; =====================================================================
;  Star twinkle (XOR a ring of sparkles round the star)
; =====================================================================
star_twinkle:
          ld hl,spr_spark
          ld de,SPARK_Y*256+SPARK_X
          ld bc,SPARK_H*256+SPARK_W
          call blit
          ld a,(chroma)
          or a
          ret z
          ld hl,starc
          ld a,(hl)
          xor ATTR_STAR^ATTR_STAR2
          ld (hl),a
          ld de,STAR_Y*256+STAR_X
          ld bc,STAR_H*256+STAR_W/8*8+8
          jp attr_box

; =====================================================================
;  Snow.  Each flake: addrL, addrH, mask, y, x, type(0/1), dir(-1/0/1)
;  The bitmap is linear (32 bytes per line) so falling = address + 32.
; =====================================================================
FLSZ:     equ 7

init_snow:
          ld hl,flakes
          ld b,NFL
is_1:     push bc
          push hl
          call rand           ; y 1..189
          cp 189
          jr c,is_2
          sub 100
is_2:     inc a
          ld d,a
          call new_flake      ; fills in the flake at HL (y in D)
          pop hl
          push hl
          call fl_load
          call fl_xor         ; draw
          pop hl
          ld de,FLSZ
          add hl,de
          pop bc
          djnz is_1
          ret

; new_flake: HL = flake, D = y.  Random x, type and drift.  Keeps HL.
new_flake:
          push hl
          call rand           ; x 2..253
          cp 252
          jr c,nf_1
          sub 128
nf_1:     add a,2
          ld e,a
          push hl
          call scr_addr
          ld b,h
          ld c,l
          pop hl
          ld (hl),c           ; +0 +1 address
          inc hl
          ld (hl),b
          inc hl
          ld a,e
          and 7
          ld c,a
          ld b,masktab/256
          ld a,(bc)
          ld (hl),a           ; +2 mask
          inc hl
          ld (hl),d           ; +3 y
          inc hl
          ld (hl),e           ; +4 x
          inc hl
          call rand
          and 3
          ld a,0
          jr nz,nf_2
          inc a
nf_2:     ld (hl),a           ; +5 type: 1 in 4 is a big flake
          inc hl
          call rand
          and 3
          dec a               ; -1, 0, 1, 2
          cp 2
          jr nz,nf_3
          xor a
nf_3:     ld (hl),a           ; +6 drift direction
          pop hl
          ret

; fl_load: HL = flake -> HL = screen address, C = mask, (fl_type) set.
fl_load:  ld e,(hl)
          inc hl
          ld d,(hl)
          inc hl
          ld c,(hl)
          inc hl
          inc hl
          inc hl
          ld a,(hl)
          ld (fl_type),a
          ex de,hl
          ret

; snow_half: A = 0 or 1 -> update the first or the second half of the flakes
snow_half:
          ld hl,flakes
          or a
          jr z,sh_0
          ld hl,flakes+NFL/2*FLSZ
sh_0:     ld b,NFL/2
sh_1:     push bc
          push hl
          ld e,(hl)           ; DE = address
          inc hl
          ld d,(hl)
          inc hl
          ld c,(hl)           ; C = mask
          inc hl
          ld b,(hl)           ; B = y
          inc hl
          ld a,(hl)
          ld (f_x),a
          inc hl
          ld a,(hl)
          ld (fl_type),a
          inc hl
          ld a,(hl)
          ld (f_dir),a
          ex de,hl            ; HL = address
          push bc
          call fl_xor         ; erase
          pop bc
          ld a,(fl_type)      ; speed 1 or 2
          inc a
          ld d,a
          add a,b             ; fall
          ld b,a
          cp 190
          jr nc,sh_new
          ld a,b              ; drift sideways now and then
          and 3
          cp d
          jr nc,sh_pos
          ld a,(f_dir)
          or a
          jr z,sh_pos
          ld e,a
          ld a,(f_x)
          add a,e
          cp 2
          jr c,sh_rev
          cp 254
          jr nc,sh_rev
          ld (f_x),a
          jr sh_pos
sh_rev:   ld a,e
          neg
          ld (f_dir),a
sh_pos:   ld d,b              ; address and mask from (x,y)
          ld a,(f_x)
          ld e,a
          call scr_addr
          ld a,e
          and 7
          ld c,a
          push bc
          ld b,masktab/256
          ld a,(bc)
          pop bc
          ld c,a
sh_store: ex de,hl            ; DE = address
          pop hl
          push hl
          ld (hl),e
          inc hl
          ld (hl),d
          inc hl
          ld (hl),c
          inc hl
          ld (hl),b
          inc hl
          ld a,(f_x)
          ld (hl),a
          inc hl
          inc hl
          ld a,(f_dir)
          ld (hl),a
          ex de,hl            ; HL = address, C = mask
          call fl_xor         ; draw
          jr sh_next
sh_new:   pop hl              ; recycle the flake at the top
          push hl
          ld d,1
          call new_flake
          call fl_load
          call fl_xor
sh_next:  pop hl
          ld de,FLSZ
          add hl,de
          pop bc
          dec b
          jp nz,sh_1
          ret

; fl_xor: HL = address, C = mask, (fl_type) 0 = dot, 1 = small cross
fl_xor:   ld a,(hl)
          xor c
          ld (hl),a
          ld a,(fl_type)
          or a
          ret z
          push hl
          ld de,-32
          add hl,de
          ld a,(hl)
          xor c
          ld (hl),a
          ld de,64
          add hl,de
          ld a,(hl)
          xor c
          ld (hl),a
          pop hl
          push hl
          ld a,c
          rlca
          ld b,a
          jr nc,fx_1
          dec hl
fx_1:     ld a,(hl)
          xor b
          ld (hl),a
          pop hl
          push hl
          ld a,c
          rrca
          ld b,a
          jr nc,fx_2
          inc hl
fx_2:     ld a,(hl)
          xor b
          ld (hl),a
          pop hl              ; HL preserved for the caller
          ret

; =====================================================================
;  Text colour cycling (Chroma only): copy 32 colours from a pattern
; =====================================================================
text_colours:
          ld a,(chroma)
          or a
          ret z
          ld hl,tphase
          inc (hl)
          ld a,(hl)
          and 15
          ld (tc_ph),a
          ld b,MERRY_R0
tc_m:     push bc
          ld a,(tc_ph)
          call tc_row
          pop bc
          inc b
          ld a,b
          cp MERRY_R1+1
          jr c,tc_m
          ld b,XMAS_R0
tc_x:     push bc
          ld a,(tc_ph)
          cpl
          and 15
          call tc_row
          pop bc
          inc b
          ld a,b
          cp XMAS_R1+1
          jr c,tc_x
          ret

; tc_row: B = character row, A = pattern offset 0..15
tc_row:   ld e,a
          ld d,0
          ld hl,textpat
          add hl,de
          push hl
          ld a,b
          add a,a
          ld l,a
          ld h,0
          ld de,attrrow
          add hl,de
          ld e,(hl)
          inc hl
          ld d,(hl)
          pop hl
          ld bc,32
          ldir
          ret

; =====================================================================
;  Variables
; =====================================================================
chroma:   db 0
hvec:     dw hr_wrx
hbufp:    dw HBUF
save_sp:  dw 0
fcount:   db 0
lastf:    db 0
tphase:   db 0
starc:    db ATTR_STAR
seed:     dw 0x5A3C
fl_type:  db 0
tc_ph:    db 0
f_x:      db 0
f_dir:    db 0
bl_src:   dw 0
bl_w:     db 0
bl_sh:    db 0
bl_col:   db 0
bl_cy:    db 0
ab_col:   db 0
sp_th:    dw 0
sp_y:     dw 0
sp_r:     dw 0
sp_cnt:   dw 0
sp_s:     db 0
sp_c:     db 0
sp_x:     db 0
sp_ys:    db 0
sp_m3:    db 0
sp_k:     db 0
sp_alt:   db 0
nbaub:    db 0
nlight:   db 0
