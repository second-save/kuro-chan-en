#!/usr/bin/env python3
"""Kaettekita Cyborg Kuro-chan (SLPM-87174) script tool.

  kuro.py dump    BIN script.json          extract all messages
  kuro.py build   BIN script.json OUT.bin [GFXDIR]  insert "en" lines (+ edited pNN_eK.png), write a patched copy
  kuro.py gfxdump BIN OUTDIR               export every VRAM upload as an editable grayscale PNG (pNN_eK.png)
  kuro.py preview BIN OUTDIR               render every message exactly like the game does (PNG per pack)

Format facts (from the exe, see NOTES.md):
  DATA.FAD = packs listed in the exe table at 0x800d39c4 {u16 sector, u16 count, u32 load=0x8010a000}.
  Pack = {u32 off, u32 type|dest, u32 size}[] + {0,0,0}, blobs follow. Text packs carry:
    0x12 glyphs  -> 0x8017a000, 12x12 4bpp (72 bytes) each, max 0x8000 bytes
    0x13 charmap -> 0x8001f000, u8[2] codes, 00 00 terminated, glyph index = position, max 0x800
    0x14 msgs    -> 0x8001f800, u32 offsets[] + strings, max 0x800 (exe code starts at 0x80020000)
  Renderer FUN_80032fe0 steps 2 bytes at a time: first byte 0 = end, 0x0a = new row, else charmap lookup.
English uses two 6px letters per 12px glyph ("bigram" tiles), so no exe code change is needed.
"""
import json, os, struct, sys
SEC, DATA_LBA, EXE_LBA, OUTDAT_LBA, OUTDAT_SECS = 2352, 395, 24, 22838, 13824
TABLE_OFF = 0x800 + (0x800d39c4 - 0x80020000)  # in SLPM_871.74
NPACKS = 97
MAX_MSG, MAX_MAP, MAX_FONT = 0x800, 0x800, 0x8000
SAFE_GLYPHS = 0x6738 // 72  # largest font the original game loads (367)
MAX_PACK_SECS = 224  # text packs: 0x8010a000 + 224*2048 = 0x8017a000 (font buffer). Others may not grow at all
COLS, ROWS = 21, 4
BLANK = b'\x81\x40'
GFX_TYPES = (0x00, 0x0f)  # raw VRAM uploads: u16 x, y, w, h + pixels

# ---------- CD sectors (Mode 2 Form 1) ----------
_F = [0] * 256; _B = [0] * 256; _E = [0] * 256
for i in range(256):
    j = ((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF
    _F[i] = j; _B[i ^ j] = i
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    _E[i] = e

def _ecc(src, majc, minc, majm, mini):
    size, out = majc * minc, bytearray(majc * 2)
    for major in range(majc):
        idx = (major >> 1) * majm + (major & 1); a = b = 0
        for _ in range(minc):
            t = src[idx]; idx += mini
            if idx >= size: idx -= size
            a ^= t; b ^= t; a = _F[a]
        a = _B[_F[a] ^ b]
        out[major] = a; out[major + majc] = a ^ b
    return out

def fix_sector(s):
    s = bytearray(s)
    e = 0
    for x in s[16:0x818]:
        e = (e >> 8) ^ _E[(e ^ x) & 0xFF]
    s[0x818:0x81C] = struct.pack('<I', e)
    hdr = s[12:16]; s[12:16] = b'\0\0\0\0'  # Mode 2: address excluded from ECC
    s[0x81C:0x8C8] = _ecc(s[12:], 86, 24, 2, 86)
    s[0x8C8:0x930] = _ecc(s[12:], 52, 43, 86, 88)
    s[12:16] = hdr
    return bytes(s)

def read_secs(img, lba, n):
    return b''.join(img[(lba + i) * SEC + 24:(lba + i) * SEC + 24 + 2048] for i in range(n))

def write_secs(img, lba, data):
    data += b'\0' * (-len(data) % 2048)
    for i in range(len(data) // 2048):
        o = (lba + i) * SEC
        s = bytearray(img[o:o + SEC]); s[24:24 + 2048] = data[i * 2048:(i + 1) * 2048]
        img[o:o + SEC] = fix_sector(s)

# ---------- packs / text ----------
def pack_table(img):
    t = read_secs(img, EXE_LBA, 2 + TABLE_OFF // 2048)[TABLE_OFF:TABLE_OFF + 8 * NPACKS]
    return [struct.unpack_from('<HHI', t, 8 * i) for i in range(NPACKS)]

def parse_pack(raw):
    n = struct.unpack_from('<I', raw, 0)[0] // 12 - 1
    ents = [struct.unpack_from('<III', raw, 12 * i) for i in range(n)]
    return [(t, raw[o:o + sz]) for o, t, sz in ents]

def build_pack(items):
    off, hdr, body = 12 * (len(items) + 1), b'', b''
    for t, blob in items:
        blob += b'\0' * (-len(blob) % 4)
        hdr += struct.pack('<III', off + len(body), t, len(blob)); body += blob
    return hdr + b'\0' * 12 + body

def split_msgs(blob):
    offs = struct.unpack_from(f'<{struct.unpack_from("<I", blob)[0] // 4}I', blob)
    out = []
    for o in offs:
        i = o
        while blob[i] != 0: i += 2  # same walk as the game: pairs until first byte 0
        out.append(blob[o:i])
    return out

def join_msgs(msgs):
    body, offs = b'', []
    for m in msgs:
        offs.append(4 * len(msgs) + len(body))
        m += b'\0'; body += m + b'\0' * (-len(m) % 4)
    return struct.pack(f'<{len(msgs)}I', *offs) + body

def jp_text(m):
    return b''.join(b'\n' if m[i] == 0x0a else m[i:i + 2] for i in range(0, len(m), 2)).decode('cp932')

def text_packs(img):
    for i, (sec, cnt, _) in enumerate(pack_table(img)):
        items = parse_pack(read_secs(img, DATA_LBA + sec, cnt))
        if any(t == 0x14 for t, _ in items):
            yield i, sec, cnt, items

# ---------- English font ----------
_font_cache = {}
def letter(ch):
    if ch not in _font_cache:
        from PIL import Image, ImageDraw, ImageFont
        f = ImageFont.truetype(os.environ.get('KURO_FONT', '/System/Library/Fonts/Monaco.ttf'), 10)
        im = Image.new('L', (6, 12), 0); ImageDraw.Draw(im).text((3, 9), ch, font=f, fill=255, anchor='ms')
        _font_cache[ch] = [[(im.getpixel((x, y)) + 8) // 17 for x in range(6)] for y in range(12)]
    return _font_cache[ch]

def bigram_glyph(pair):
    l, r = letter(pair[0]), letter(pair[1])
    px = [l[y] + r[y] for y in range(12)]
    return bytes(px[y][x] | px[y][x + 1] << 4 for y in range(12) for x in range(0, 12, 2))

def en_lines(en, where):
    lines = en.split('\n')
    bad = [c for c in en if c != '\n' and not (' ' <= c <= '~')]
    if bad: sys.exit(f'{where}: non-ASCII characters {bad!r}')
    if len(lines) > ROWS: print(f'warning {where}: {len(lines)} lines (game uses at most {ROWS})')
    for l in lines:
        if len(l) > 2 * COLS: sys.exit(f'{where}: line longer than {2 * COLS} chars: {l!r}')
    return [l + ' ' * (len(l) % 2) for l in lines]

def rebuild_text(items, msgs_en, where):
    by = dict((t, b) for t, b in items)
    old_map = [by[0x13][i:i + 2] for i in range(0, len(by[0x13]), 2)]
    old_map = old_map[:old_map.index(b'\0\0')]
    old_glyph = {c: by[0x12][i * 72:i * 72 + 72] for i, c in enumerate(old_map)}
    jp = split_msgs(by[0x14])
    if len(msgs_en) != len(jp): sys.exit(f'{where}: expected {len(jp)} messages, got {len(msgs_en)}')
    codes, glyphs, bigram = [BLANK], [bytes(72)], {'  ': BLANK}
    def use(code, g):
        if code not in codes: codes.append(code); glyphs.append(g)
    out = []
    for k, (m, en) in enumerate(zip(jp, msgs_en)):
        if not en:
            for i in range(0, len(m), 2):
                if m[i] != 0x0a: use(m[i:i + 2], old_glyph.get(m[i:i + 2], bytes(72)))
            out.append(m); continue
        enc = []
        for line in en_lines(en, f'{where} msg {k}'):
            s = b''
            for i in range(0, len(line), 2):
                p = line[i:i + 2]
                if p not in bigram:
                    n = sum(1 for c in codes if c[0] >= 0xF0)
                    bigram[p] = bytes([0xF0 + n // 256, n % 256])
                use(bigram[p], bigram_glyph(p) if bigram[p] != BLANK else bytes(72))
                s += bigram[p]
            enc.append(s)
        out.append(b'\n\n'.join(enc))
    font, cmap, mblob = b''.join(glyphs), b''.join(codes) + b'\0\0', join_msgs(out)
    if len(glyphs) > SAFE_GLYPHS: print(f'warning {where}: {len(glyphs)} glyphs > {SAFE_GLYPHS} (original max); hard limit {MAX_FONT // 72}')
    for name, b, lim in (('glyphs', font, MAX_FONT), ('charmap', cmap, MAX_MAP), ('messages', mblob, MAX_MSG)):
        if len(b) > lim: sys.exit(f'{where}: {name} {len(b):#x} bytes > limit {lim:#x}')
    rep = {0x12: font, 0x13: cmap, 0x14: mblob}
    return [(t, rep.get(t, b)) for t, b in items]

# ---------- commands ----------
def cmd_dump(binp, outp):
    img = open(binp, 'rb').read()
    rows = [{'pack': i, 'id': k, 'jp': jp_text(m), 'en': ''}
            for i, sec, cnt, items in text_packs(img) for k, m in enumerate(split_msgs(dict(items)[0x14]))]
    json.dump(rows, open(outp, 'w'), ensure_ascii=False, indent=1)
    print(f'{len(rows)} messages -> {outp}')

def gfx_replace(items, pack, gfxdir):
    """Swap in edited VRAM uploads (type 0 / 0x0f): gfxdir/pNN_eK.png, 4bpp index = round(gray/17)."""
    from PIL import Image
    out, hit = [], False
    for k, (t, b) in enumerate(items):
        f = f'{gfxdir}/p{pack:02d}_e{k}.png'
        if t in GFX_TYPES and os.path.exists(f):
            x, y, w, h = struct.unpack_from('<4H', b)
            im = Image.open(f).convert('L')
            if im.size != (w * 4, h): sys.exit(f'{f}: size {im.size}, expected {(w * 4, h)}')
            v = [(p + 8) // 17 for p in im.tobytes()]
            b = b[:8] + bytes(v[i] | v[i + 1] << 4 for i in range(0, len(v), 2)) + b[8 + w * h * 2:]
            hit = True
        out.append((t, b))
    return out if hit else None

def build_image(img, script, gfxdir=None):
    img = bytearray(img)
    table = pack_table(img)
    mods = {}
    for i, sec, cnt, items in text_packs(img):
        en = [r['en'] for r in sorted((r for r in script if r['pack'] == i), key=lambda r: r['id'])]
        if any(en): mods[i] = rebuild_text(items, en, f'pack {i}')
    if gfxdir:
        for i, (sec, cnt, _) in enumerate(table):
            new = gfx_replace(mods.get(i) or parse_pack(read_secs(img, DATA_LBA + sec, cnt)), i, gfxdir)
            if new: mods[i] = new
    free = OUTDAT_LBA - DATA_LBA  # zero-filled padding file, still addressable from DATA.FAD
    for i, items in sorted(mods.items()):
        sec, cnt, load = table[i]
        raw = build_pack(items)
        need = -(-len(raw) // 2048)
        lim = MAX_PACK_SECS if any(t == 0x12 for t, _ in items) else cnt
        if need > lim: sys.exit(f'pack {i}: {need} sectors > {lim}')
        if need <= cnt:
            write_secs(img, DATA_LBA + sec, raw + b'\0' * ((cnt - need) * 2048))
            table[i] = (sec, need, load)
        else:
            if free + need > OUTDAT_LBA - DATA_LBA + OUTDAT_SECS: sys.exit('out of padding space')
            write_secs(img, DATA_LBA + free, raw)
            print(f'pack {i}: grew {cnt}->{need} sectors, moved to DATA.FAD+{free}')
            table[i] = (free, need, load); free += need
    if mods:
        exe = bytearray(read_secs(img, EXE_LBA, 371))  # 759808 bytes
        exe[TABLE_OFF:TABLE_OFF + 8 * NPACKS] = b''.join(struct.pack('<HHI', *e) for e in table)
        write_secs(img, EXE_LBA, bytes(exe))
    print(f'{len(mods)} packs changed')
    return img

def cmd_build(binp, scriptp, outp, gfxdir=None):
    img = build_image(open(binp, 'rb').read(), json.load(open(scriptp)), gfxdir)
    open(outp, 'wb').write(img)
    print(f'wrote {outp}')

def cmd_gfxdump(binp, outdir):
    """Every VRAM upload as grayscale PNG, 1 pixel per 4bpp index (8/16bpp art looks scrambled but round-trips)."""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    img = open(binp, 'rb').read()
    for i, (sec, cnt, _) in enumerate(pack_table(img)):
        for k, (t, b) in enumerate(parse_pack(read_secs(img, DATA_LBA + sec, cnt))):
            if t in GFX_TYPES:
                x, y, w, h = struct.unpack_from('<4H', b)
                px = bytes(v * 17 for c in b[8:8 + w * h * 2] for v in (c & 15, c >> 4))
                Image.frombytes('L', (w * 4, h), px).save(f'{outdir}/p{i:02d}_e{k}.png')
    print(f'graphics -> {outdir}')

def render(items):
    """Pixel-exact model of FUN_80032fe0 into a 256-px wide 4bpp area -> list of row-major images."""
    by = dict((t, b) for t, b in items)
    cmap = [by[0x13][i:i + 2] for i in range(0, len(by[0x13]), 2)]
    cmap = cmap[:cmap.index(b'\0\0')]
    out = []
    for m in split_msgs(by[0x14]):
        px = [[0] * 256 for _ in range(12 * ROWS + 12)]
        col = row = 0
        for i in range(0, len(m), 2):
            if m[i] == 0x0a: row += 1; col = 0; continue
            g = by[0x12][cmap.index(m[i:i + 2]) * 72:][:72] if m[i:i + 2] in cmap else by[0x12][:72]
            for y in range(12):
                for x in range(12):
                    if col * 12 + x < 256 and row * 12 + y < len(px):
                        px[row * 12 + y][col * 12 + x] = g[y * 6 + x // 2] >> (4 * (x & 1)) & 15
            col += 1
        out.append(px)
    return out

def cmd_preview(binp, outdir):
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    img = open(binp, 'rb').read()
    for i, sec, cnt, items in text_packs(img):
        msgs = render(items)
        h = len(msgs[0])
        im = Image.new('L', (256, h * len(msgs)), 40)
        for k, px in enumerate(msgs):
            for y, r in enumerate(px):
                for x, v in enumerate(r):
                    if v: im.putpixel((x, k * h + y), v * 17)
        im.resize((512, im.height * 2), Image.NEAREST).save(f'{outdir}/pack{i:02d}.png')
    print(f'previews -> {outdir}')

if __name__ == '__main__':
    cmd, *a = sys.argv[1:] or ['?']
    {'dump': cmd_dump, 'build': cmd_build, 'preview': cmd_preview, 'gfxdump': cmd_gfxdump}.get(cmd, lambda *_: sys.exit(__doc__))(*a)
