# ZX81 Christmas Tree Demo (WRX hi-res, Chroma 81 aware)

A festive demo for the Sinclair ZX81, written in Z80 machine code.

(C) 2026 Simon Round (thedysk@gmail.com)

## What it does

- Switches the ZX81 into a full 256 x 192 WRX high-resolution display.
- Draws a Christmas tree as a spiral wound round a cone, seen slightly from
  above. The spiral loops get smaller towards the top and have gaps between
  them. The front of each loop is drawn solid and the back dotted, with a
  central trunk and a small tub at the base.
- Hangs baubles under the front of the spiral and adds fairy lights that
  blink at random. The star on top twinkles.
- "Merry" appears above the tree and "Christmas" below it.
- 36 snowflakes (dots and small crosses) fall at two speeds and drift
  sideways.
- **Chroma 81 support:** at start-up the program checks for a Chroma 81
  interface. If one is found with colour switched on, it uses attribute
  colour mode: blue sky, green tree, yellow star, coloured baubles, lights
  that change colour as they blink, and a rainbow that sweeps across the text.
  Without a Chroma 81 the demo runs as white on a black night sky.

The tree takes about 5 seconds to draw. After that the animation runs until
the machine is reset.

## Requirements

- A ZX81 (or TS1000) with a **WRX-capable 16K RAM pack**. A Chroma 81 with
  its WRX switch on also works.
- Optional: a Chroma 81 interface with colour enabled.
- 50 Hz and 60 Hz machines both work.

### EightyOne emulator settings

- Machine: ZX81, 16K (or 32K) RAM
- High resolution: **WRX**
- Colour: **Chroma** for the colour version, or disabled for mono

## Loading

Load `xmas.p` as normal (`LOAD ""`). It runs automatically.

The BASIC program is:

```
1 REM <machine code>
10 REM (C) 2026 SIMON ROUND (THEDYSK AT GMAIL.COM)
20 RAND USR VAL "16514"
```

The ZX81 has no `@` character, so the e-mail address uses the `AT` keyword.

## Building from source

You need Python 3 and Pillow. The text is rendered from the Lora Bold Italic
font; its path is set in `text_bitmap()` in `build.py`.

```
python3 build.py
```

This produces:

| File       | Contents                                         |
|------------|--------------------------------------------------|
| `xmas.asm` | Full generated source (constants + code + data)  |
| `xmas.bin` | Assembled machine code (loads at 16514)          |
| `xmas.lst` | Assembly listing                                 |
| `xmas.sym` | Symbol table                                     |
| `xmas.p`   | The ZX81 program file                            |

`zasm.py` is a small two-pass Z80 assembler written for this project. It uses
standard Zilog mnemonics.

## Source files

| File          | Purpose                                                      |
|---------------|--------------------------------------------------------------|
| `core.asm`    | Hand-written Z80 code: display drivers, drawing, animation   |
| `build.py`    | Generates data tables, assembles, and writes `xmas.p`        |
| `zasm.py`     | Z80 assembler                                                |
| `checkasm.py` | Cross-checks the assembler output against a disassembler     |
| `zx81emu.py`  | Minimal ZX81 + WRX + Chroma 81 test model (not an emulator for general use) |
| `runtest.py`  | Runs the demo in the test model and saves a screenshot       |
| `gif.py`      | Measures timings and records an animated GIF preview         |
| `leak.py`     | Checks the snow leaves no stray pixels behind                |
| `prof.py`     | Rough per-routine time profile                               |
| `drvtime.py`  | Measures the display driver's timing (174 T to first byte, 207 T per line) |

The test scripts need the `z80` Python package (`pip install z80`) and a ZX81
ROM image saved as `zx81.rom` in the project folder (not included).

## Credits

The display driver is original code written for this demo. It uses the WRX
hi-res technique devised by Wilf Rigter: the RAM pack supplies pixel data
during the Z80's refresh cycle. Chroma 81 port and attribute details are from
Paul Farrow's Chroma 81 technical description.
