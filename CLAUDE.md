# CLAUDE.md

Guidance for working on this project: a ZX81 WRX hi-res Christmas demo in Z80
machine code, with optional Chroma 81 colour.

## Build and check

```
python3 build.py                          # -> xmas.asm/.bin/.lst/.sym/.p
python3 checkasm.py xmas.lst xmas.sym     # must report 0 problems
python3 runtest.py 7                      # mono WRX run -> shot_mono.png
python3 runtest.py 7 --chroma             # Chroma 81 run -> shot_chroma.png
python3 leak.py                           # snow must leave 0 leftovers
python3 gif.py 100 [--chroma]             # timings + preview GIF
```

- Edit `core.asm` (code) and `build.py` (layout constants, sprites, text,
  generated tables, .p packing). **Never edit `xmas.asm`**: it is generated.
- `zasm.py` is our own assembler. It aborts on out-of-range `jr`/`djnz`;
  use `jp` when that happens. It has no macros: generate repetitive code
  from `build.py` instead.
- After any change, run `checkasm.py`, then `runtest.py` in both modes. A good
  run reports `lines: 192`, equal `first_pos_min`/`first_pos_max`,
  `bytes_per_line: [32]` and `bad writes: 0`.
- Test scripts need `pip install z80` and the ROM as `zx81.rom` in this folder (not shipped).
- `zx81emu.py` is our own simplified model, not a real emulator. The user
  tests in EightyOne (edition 3 ROM, protected ROM, 16K/32K, WRX, Chroma).
  A clean run in the model is necessary but not sufficient.

## Program layout

- The .p file holds `1 REM <machine code>`, `10 REM (C) 2026 SIMON ROUND
  (THEDYSK AT GMAIL.COM)` and `20 RAND USR VAL "16514"`. NXTLIN points at
  line 1 (0x407D) for autorun, with a collapsed display file.
- Line 1 must stay first so the code starts at 16514 (`org 16514`).
- The ZX81 character set has no lower case, `@` or ©. Map REM text with the
  `zx()` helper in `make_p()`; `AT` is token 0xC1.

## Memory map (16K)

| Range         | Use                                                     |
|---------------|---------------------------------------------------------|
| 0x4082-~0x52FF| Code and data (asserted `< 0x5C00`)                     |
| 0x6000-0x77FF | Hi-res bitmap (`HBUF`), linear, 32 bytes per pixel row  |
| 0x7800-0x79FF | `WORK`: flakes, bauble/light tables (cleared at start)  |
| up to 0x8000  | Stack (`ld sp,0x8000`; the program never returns)       |
| 0xC000+       | Chroma 81 attribute RAM. Write here **only** when `chroma` is set: on a plain 16K pack it mirrors onto code |

`sintab` and `masktab` must be 256-byte aligned (`align 256` in `build.py`).

## Display drivers: do not touch the timing

- `hr_wrx` / `lbuf_wrx` (mono) and `hr_chr` / `hrgra` / `hrgrb` / `ls00-ls23`
  / `hr_stack` (Chroma) are cycle-counted to 207 T-states per line. They
  follow z88dk's `zx81_hrg.asm`. Do not add, remove or reorder instructions,
  including the "delay" loads.
- Hand-over: the ROM NMI does `JP (IX)`. `hr_post` sets IX=`vhook` and jumps
  to ROM `0x029B`; `vhook` calls ROM `0x0220` (FRAMES, keyboard, VSYNC) then
  reloads IX from `hvec` and jumps to `0x02A4`.
- Mono uses inverse video (`ds 32,0x80` in `lbuf_wrx`): white on black.
  Chroma line buffers use `0x00`, with colour from attributes.
- Chroma attribute for column c of character row r is at `attrrow[r] + c`
  (`ls_r + 2 + c + 0x8000`). Format: paper in the high nibble, ink in the low,
  GRB + bright. Detection: `IN $7FEF`, bit 5 = 0 means present.

## Register rules for main-loop code

- **IX** belongs to the display hand-over. Never use it in main code.
- **IY** must stay 0x4000 (the ROM reads sysvars through it).
- **AF'** is the ROM NMI line counter. No `ex af,af'`.
- Never `ei`. Interrupts must stay off or R-register INTs will crash the display.
- Main code runs only in the top and bottom margins (~15K T-states per
  frame). `wait_frame` skips its wait when already late; `sync_frame` is the
  strict version, used only when installing the handler.

## Animation

- Snow, lights and star sparkle are drawn with **XOR**, so they can overlap
  freely. Any routine that draws must leave the screen state exactly matching
  its table entry.
- Flake record (7 bytes): address lo/hi, mask, y, x, type, dir. The address
  and mask are **recomputed from x,y on every move**. Never update them
  incrementally.
- Helpers like `fl_xor` must preserve HL. A past bug let `fl_xor` bump HL,
  which made addresses drift until flakes overwrote the flake table, leaving
  stray dots in EightyOne.
- `leak.py` compares the screen against the flake table, so it **cannot
  catch** bugs that corrupt both together. Also check that each flake's
  stored address equals `0x6000 + y*32 + x/8` at `mainloop`.
- Half the flakes update each frame (`snow_half`). Lights tick every 4 loops,
  text colours every 8 (Chroma only), star twinkle every 32.
