# Kaettekita Cyborg Kuro-chan — English translation (PS1, SLPM-87174)

A fan translation of *Kaettekita Cyborg Kuro-chan* (帰ってきた サイボーグクロちゃん, Konami 2002) for the PlayStation.

![Kuro-chan in English](docs/kuro-chan-en.gif)

| | | |
|---|---|---|
| ![](docs/02_intro.png) | ![](docs/03_act1.png) | ![](docs/05_gameplay.png) |
| ![](docs/01_options.png) | ![](docs/06_ending.png) | ![](docs/08_staff.png) |
| ![](docs/07_cast.png) | ![](docs/09_seeya.png) | ![](docs/10_save.png) |

## What is translated
- All 181 dialogue lines: the cutscenes, plus the memory-card and save messages.
- The menus, options, pause and save screens, and the results screen (ranks, WIN/LOSE/DRAW).
- The six ACT title cards, the "Please wait" screen and the staff credits.

Not yet translated: the title logo and copyright line, the "Winter 2002 / trial version" promo screen, and small signs in the level backgrounds.

## Applying the patch
You need your own copy of the game: a single-track `.bin`/`.cue` image, MODE2/2352, 86,579,472 bytes, MD5 `c58122e0eba4b96063a488b1806b54e6`.
Download the `.xdelta` file from the Releases page and apply it with [xdelta3](https://github.com/jmacd/xdelta) or [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher):

```
xdelta3 -d -s "Cyborg Cat Kuro-chan [NTSC-J].BIN" kuro-chan-en.xdelta "Kuro-chan (English).bin"
```

Then point your `.cue` at the new `.bin`.

## Building from source
Requires Python 3 with Pillow and numpy. `orig.bin` must be your Japanese disc image.

```
python3 tools/make_gfx.py gfx_orig gfx            # draw the English graphics (gfx_orig from: tools/kuro.py gfxdump orig.bin gfx_orig)
python3 tools/kuro.py build orig.bin script.json out.bin gfx
python3 tools/test_kuro.py orig.bin script.json gfx_orig   # self-checks
```

- `script.json`: every message, with Japanese and English side by side. Edit the `en` fields; `\n` starts a new line (at most 42 characters per line, 4 lines).
- `tools/kuro.py`: dumps the script, builds the patched image and previews messages.
- `tools/make_gfx.py`: draws every English graphic.
- `NOTES.md`: the file formats, as reverse engineered from the executable.

No game data is included in this repository.
