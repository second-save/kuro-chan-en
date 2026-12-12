# Kaettekita Cyborg Kuro-chan (SLPM-87174): text format notes

Disc: single MODE2/2352 track. Files: SLPM_871.74 (LBA 24), DATA.FAD (LBA 395), KURO_XA.STR (XA audio), OUTDAT.BIN (LBA 22838, 28 MB of zeros used as padding).

## Text is NOT compressed
- DATA.FAD = 97 "packs". The pack table is in the exe at 0x800d39c4: `{u16 sector (relative to DATA.FAD), u16 sector_count, u32 load=0x8010a000}` x 97.
- Pack = `{u32 offset, u32 type_or_dest, u32 size}[]` + a zero entry, then the data blobs. `FUN_80030718` handles each entry: a 0x80xxxxxx dest is a raw copy, otherwise it calls the handler for that type from the table at 0x800200fc.
- 16 packs carry text (indexes 34 = memory-card/system messages; 36..63 = cutscenes):
  - type 0x12: glyphs, copied to 0x8017a000. Each glyph is 12x12 4bpp anti-aliased (72 bytes), with values 0..15 where 15 = ink. The buffer holds at most 0x8000 bytes (455 glyphs); the original game uses up to 367.
  - type 0x13: charmap, copied to 0x8001f000. A list of 2-byte codes ending in `00 00`; a code's position is its glyph index. At most 0x800 bytes.
  - type 0x14: messages, copied to 0x8001f800. `u32 offsets[]` followed by Shift-JIS strings. At most 0x800 bytes, because the exe code starts at 0x80020000.
- Renderer `FUN_80032fe0` (called through `FUN_80032f2c(msg_index)`) reads 2 bytes at a time. A first byte of 0 ends the string. 0x0a starts a new row (JP data uses `\n\n`). Any other code is looked up linearly in the charmap and blitted to VRAM at (0x340 + col*3, 0x100 + row*12). The text area is 256 px wide (it is cleared as the rect 0x340,0x100,64,256), so a row holds at most 21 cells; the JP script uses up to 4 rows.

## English approach (no exe code changes)
Codes are arbitrary, so each 12 px cell holds two 6 px letters ("bigram" tiles, Monaco 10px). New codes are `F0 xx` / `F1 xx`. Each pack gets its own font, built from the bigrams it uses. That gives 42 letters per line and 4 lines.

## Reinsertion
`tools/kuro.py build` rebuilds the 0x12/0x13/0x14 blobs of every pack that has a translated line. A pack is rewritten in place if it still fits its sectors. Otherwise it moves into the zero padding of OUTDAT.BIN, which is still reachable from DATA.FAD because the u16 sector is relative to DATA.FAD. Either way the exe pack table is updated and EDC/ECC is regenerated. No file sizes change and no ISO rebuild is needed.

## Text drawn as graphics
Images are entry types 0x00 and 0x0f: uncompressed VRAM uploads (`u16 x, y, w, h` followed by the pixels). `kuro.py gfxdump BIN DIR` writes each one as `pNN_eK.png`. Each gray level is one 4bpp index (index × 17). 8bpp art (cutscene backgrounds, pack 58) shows each pixel as two nibbles; it still round-trips. Edit the PNG at the same size and pass the folder to `build` as its 4th argument. With every PNG untouched, `build` reproduces the original disc byte for byte (checked by `test_kuro.py`).

`tools/make_gfx.py gfx_orig gfx` regenerates the English art for:
- p29_e0: options menu words. These use a hand-drawn blocky font in index 1, so they match the existing START/OPTION letters.
- p34_e0: the 6 stage names, the "Save your game?" box and "Continue?".
- p35_e0: results screen: SCORE, BONUS, DAMAGE (destruction rate), the DRAW/LOSE/WIN plates and the 6 rank titles.
- p58_e0: the "Please wait..." sign. It is 8bpp, drawn at byte resolution in bytes 0xFF and 0x00.
- ACT title cards in p41/43/48/50/55/61 (e0). Each is a 320x160 8bpp picture at VRAM x=640: a 240x160 block plus the right 80 columns stored as two 80x80 tiles below it (`card_get`/`card_put`). Each card has its own palette. The Japanese line is erased by borrowing pixels from the other cards, through palette maps learnt on text-free rows. Spots that every card covers are filled from the art below. The original "ACT.n" label is kept.

Still Japanese:
- p29_e0: title logo and copyright line.
- p28_e0: "2002年冬 発売予定 / 体験版" (Winter 2002 / trial version) promo screen. It is 8bpp.
- p64–p67: staff credits.
- Kanji signs in level backgrounds, such as 危 (danger).
