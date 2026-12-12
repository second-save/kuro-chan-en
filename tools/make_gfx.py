#!/usr/bin/env python3
"""Draw the English versions of the Japanese graphics.  python3 tools/make_gfx.py gfx_orig gfx
Works in 4bpp index space (PNG gray = index*17). In every edited area the palette is a dark->light ramp,
so anti-aliased text maps brightness straight to an index. Coordinates come from inspecting gfx_orig.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
SUP = '/System/Library/Fonts/Supplemental/'

def load(src, name):
    return (np.asarray(Image.open(f'{src}/{name}.png').convert('L'), dtype=np.int32) + 8) // 17

def save(a, dst, name):
    Image.fromarray((a * 17).astype(np.uint8)).save(f'{dst}/{name}.png')

def inpaint_rows(a, x0, y0, x1, y1):
    """Replace a[y0:y1, x0:x1] by per-row interpolation between the clean columns x0-1 and x1."""
    for y in range(y0, y1):
        l, r = a[y, x0 - 1], a[y, x1]
        a[y, x0:x1] = np.rint(l + (r - l) * (np.arange(1, x1 - x0 + 1) / (x1 - x0 + 1)))

def inpaint_dark(a, x0, y0, x1, y1, below):
    """Within the box, replace pixels with index < below (dark text) by interpolating the remaining pixels of each row."""
    xs = np.arange(x0, x1)
    for y in range(y0, y1):
        row = a[y, x0:x1]; keep = row >= below
        if keep.any() and not keep.all():
            a[y, x0:x1] = np.rint(np.interp(xs, xs[keep], row[keep]))

def text_layers(text, font, stroke, size, track=0):
    """-> (alpha 0..1 of glyph+outline, tone 0..1 where 0 = fill, 1 = outline), cropped to ink.
    track > 0 adds pixels between letters (single line only)."""
    f = ImageFont.truetype(font, size)
    w, h = 4 * size * max(len(l) for l in text.split('\n')) + 8, 3 * size * (text.count('\n') + 1) + 8
    al, fi = Image.new('L', (w, h)), Image.new('L', (w, h))
    kw = dict(font=f, spacing=max(1, size // 6), align='center', stroke_width=stroke)
    if track or '\u25c6' in text:  # per-letter drawing; ◆ comes from Arial Unicode (missing from the bold fonts)
        x, dia = 4, ImageFont.truetype(SUP + 'Arial Unicode.ttf', size)
        for ch in text:
            fc = dia if ch == '\u25c6' else f
            ImageDraw.Draw(al).text((x, 4), ch, fill=255, stroke_fill=255, font=fc, stroke_width=stroke)
            ImageDraw.Draw(fi).text((x, 4), ch, fill=255, font=fc)
            x += fc.getlength(ch) + track
    else:
        ImageDraw.Draw(al).multiline_text((4, 4), text, fill=255, stroke_fill=255, **kw)
        ImageDraw.Draw(fi).multiline_text((4, 4), text, fill=255, **{**kw, 'stroke_width': 0})
    box = al.getbbox()
    al, fi = np.asarray(al.crop(box)) / 255, np.asarray(fi.crop(box)) / 255
    tone = np.where(al > 0, 1 - np.clip(fi / np.maximum(al, 1e-6), 0, 1), 0)
    return al, tone

def draw_text(a, box, text, font, fill, outline=None, stroke=0, max_size=40, align='center'):
    """Largest size that fits box=(x0,y0,x1,y1); blend in index space."""
    x0, y0, x1, y1 = box
    for size in range(max_size, 5, -1):
        al, tone = text_layers(text, font, stroke, size)
        if al.shape[1] <= x1 - x0 and al.shape[0] <= y1 - y0: break
    else:
        sys.exit(f'{text!r} does not fit {box}')
    h, w = al.shape
    ox = x0 if align == 'left' else x1 - w if align == 'right' else x0 + (x1 - x0 - w) // 2
    oy = y0 + (y1 - y0 - h) // 2
    ink = fill + (0 if outline is None else (outline - fill) * tone)
    reg = a[oy:oy + h, ox:ox + w]
    a[oy:oy + h, ox:ox + w] = np.rint(reg * (1 - al) + ink * al)
    return size

# ---------- 8bpp (one byte per pixel; the PNG shows it as two nibbles) ----------
def load8(src, name):
    a = load(src, name)
    return a[:, 0::2] | a[:, 1::2] << 4

def save8(b, dst, name):
    a = np.zeros((b.shape[0], b.shape[1] * 2), np.int32)
    a[:, 0::2], a[:, 1::2] = b & 15, b >> 4
    save(a, dst, name)

def draw8(b, box, text, font, fill_idx, outline_idx, stroke, max_size, bg=None, align='center', track=0):
    """Crisp (no anti-aliasing: the 8bpp palettes are unknown) text with optional outline, fitted to box."""
    x0, y0, x1, y1 = box
    if bg is not None: b[y0:y1, x0:x1] = bg
    for size in range(max_size, 5, -1):
        al, tone = text_layers(text, font, stroke, size, track)
        if al.shape[1] <= x1 - x0 and al.shape[0] <= y1 - y0: break
    else:
        sys.exit(f'{text!r} does not fit {box}')
    h, w = al.shape
    ox = x0 if align == 'left' else x0 + (x1 - x0 - w) // 2
    oy = y0 + (y1 - y0 - h) // 2
    on = al > 0.5
    reg = b[oy:oy + h, ox:ox + w]
    reg[on] = np.where(tone[on] > 0.5, outline_idx, fill_idx)

CARD_PACKS = ['p41_e0', 'p43_e0', 'p48_e0', 'p50_e0', 'p55_e0', 'p61_e0']

def card_get(b):
    """320x160 card stored at VRAM x=640: 240x160 block + right 80 columns as two 80x80 tiles below it."""
    c = b[:, b.shape[1] - 256:]
    f = np.zeros((160, 320), np.int32)
    f[:, :240] = c[:160, :240]; f[:80, 240:] = c[160:240, 0:80]; f[80:, 240:] = c[160:240, 96:176]
    return f

def card_put(b, f):
    c = b[:, b.shape[1] - 256:]
    c[:160, :240] = f[:, :240]; c[160:240, 0:80] = f[:80, 240:]; c[160:240, 96:176] = f[80:, 240:]

def act_cards(src, dst, titles, font):
    """Each card has its own palette but the same art. Erase the Japanese line by borrowing the pixels from
    cards whose text does not cover that spot (indices translated through palette maps learnt on text-free rows)."""
    bs = [load8(src, n) for n in CARD_PACKS]
    st = [card_get(b) for b in bs]
    clean = np.zeros((160, 320), bool); clean[:35] = clean[118:] = True
    def pmap(s, d):
        m = np.full(256, -1)
        for v in np.unique(s[clean]): m[v] = np.bincount(d[(s == v) & clean], minlength=256).argmax()
        return m
    def wb(c):
        z = c[35:118, 5:315]; vals, cnt = np.unique(z, return_counts=True)
        return max(vals[cnt > 200]), min(vals[cnt > 200])
    def dil(m, r=2):  # text edges are anti-aliased: take a margin
        o = m.copy()
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1): o |= np.roll(np.roll(m, dy, 0), dx, 1)
        return o
    holes, lines = [], []
    for c in st:
        W, B = wb(c)
        text = np.zeros_like(c, bool); text[35:118, 5:315] = ((c == W) | (c == B))[35:118, 5:315]
        rows = np.nonzero(text.sum(1) > 3)[0]
        gaps = np.nonzero(np.diff(rows) > 2)[0]
        top = rows[gaps[-1] + 1] if len(gaps) else rows[0]  # last row cluster = the Japanese line ("ACT.n" stays)
        holes.append(dil(text) & (np.arange(160)[:, None] >= top - 1))
        lines.append((top, rows[-1] + 1))
    for t, (b, name, title) in enumerate(zip(bs, CARD_PACKS, titles)):
        out, maps = st[t].copy(), [pmap(st[j], st[t]) for j in range(6)]
        todo = holes[t].copy()
        for y, x in zip(*np.nonzero(holes[t])):
            cand = [maps[j][st[j][y, x]] for j in range(6) if j != t and not holes[j][y, x] and maps[j][st[j][y, x]] >= 0]
            if cand: out[y, x] = np.bincount(cand).argmax(); todo[y, x] = False
        for y, x in sorted(zip(*np.nonzero(todo)), reverse=True):  # every card has text here: extend the art below upwards
            out[y, x] = out[y + 1, x] if y + 1 < 160 else out[y - 1, x]
        W, B = wb(st[t])
        top, bot = lines[t]
        x0 = int(np.nonzero(holes[t].any(0))[0][0]) + 1
        draw8(out, (x0, top - 3, 318, bot + 3), title, font, W, B, 2, 24, align='left', track=1)
        card_put(b, out)
        save8(b, dst, name)

CREDITS = {  # sheet: [(erase box = original ink, draw box = sprite rect width, English, align)]
    'p64_e0': [
        ((19, 2, 145, 13), (0, 1, 168, 14), '"Cyborg Kuro-chan"', 'center'),
        ((51, 14, 111, 25), (0, 13, 168, 26), 'Naoki Yokouchi', 'center'),
        ((1, 26, 163, 38), (0, 25, 168, 39), '(Kodansha Comic BomBom)', 'center'),
        ((260, 2, 378, 13), (260, 1, 384, 14), 'Masami Iwasaki', 'left'),
        ((261, 18, 367, 29), (261, 17, 368, 30), 'Ryo Naito', 'left'),
        ((260, 34, 359, 46), (260, 33, 360, 47), 'Makoto Ueki', 'left'),
        ((390, 3, 457, 14), (390, 2, 464, 15), '[Dr. Gou]', 'left'),
        ((389, 19, 445, 29), (389, 18, 448, 30), '[Kotarou]', 'left'),
        ((389, 36, 434, 46), (389, 35, 440, 47), '[Romeo]', 'left'),
        ((513, 3, 556, 13), (513, 2, 560, 14), 'Staff', 'left'),
        ((512, 18, 557, 29), (512, 17, 560, 30), 'Planning', 'left'),
        ((515, 33, 620, 44), (515, 32, 624, 45), 'Takashi Shimomichi', 'left'),
        ((5, 54, 116, 66), (5, 53, 136, 67), 'Chika Sakamoto', 'left'),
        ((260, 50, 378, 61), (260, 49, 384, 62), 'Eiji Takemoto', 'left'),
        ((389, 52, 468, 62), (389, 51, 472, 63), '[Juliet]', 'left'),
        ((514, 50, 649, 61), (514, 49, 656, 62), '◆Voice Casting◆', 'left'),
        ((5, 78, 127, 89), (5, 77, 136, 90), 'Chiharu Tezuka', 'left'),
        ((5, 103, 135, 114), (5, 102, 136, 115), 'Makiko Ohmoto', 'left'),
        ((258, 67, 386, 78), (258, 66, 384, 79), 'Masahiro Okazaki', 'left'),
        ((387, 67, 491, 78), (387, 66, 496, 79), 'Yuki Nakao', 'left'),
        ((257, 83, 375, 93), (257, 82, 376, 94), 'Hiroomi Sugino', 'left'),
        ((389, 83, 434, 93), (389, 82, 440, 94), '[Megumi]', 'left'),
        ((257, 99, 368, 109), (257, 98, 376, 110), '[Sniper Ace]', 'left'),
        ((388, 100, 466, 110), (388, 99, 472, 111), '[Narration]', 'left'),
        ((517, 69, 644, 81), (517, 68, 648, 82), 'Nelke Planning Co.', 'left'),
        ((517, 92, 619, 103), (517, 91, 648, 104), 'Miho Harada', 'left'),
        ((257, 115, 336, 125), (257, 114, 344, 126), '[Sky Kill]', 'left'),
        ((387, 116, 418, 126), (387, 115, 424, 127), '[Nana]', 'left'),
        ((2, 129, 69, 140), (2, 128, 72, 141), '[Kuro-chan]', 'left'),
        ((257, 132, 379, 142), (257, 131, 384, 143), '[Crusher Nitro]', 'left'),
        ((2, 144, 58, 155), (2, 143, 64, 156), '[Mii-kun]', 'left'),
        ((257, 147, 345, 157), (257, 146, 352, 158), '[Megaton Bomb]', 'left'),
        ((2, 162, 58, 173), (2, 161, 64, 174), '[Matatabi]', 'left'),
        ((257, 162, 369, 173), (257, 161, 376, 174), '[Danger Bolt]', 'left'),
        ((2, 179, 45, 189), (2, 178, 48, 190), 'Cast', 'left'),
        ((257, 179, 334, 190), (257, 178, 336, 191), '[Big Boss]', 'left'),
        ((5, 193, 26, 204), (5, 192, 32, 205), 'Story', 'left'),
        ((258, 195, 368, 205), (258, 194, 376, 206), 'Seiko Noguchi', 'left'),
    ],
    'p65_e0': [
        ((0, 2, 68, 13), (0, 1, 72, 14), 'Co-Production', 'left'),
        ((85, 2, 198, 13), (85, 1, 200, 14), '◆Enemy Design◆', 'left'),
        ((260, 4, 390, 15), (260, 3, 392, 16), 'Kanako Tsukiyama', 'left'),
        ((403, 2, 459, 13), (403, 1, 456, 14), '◆Event', 'right'),
        ((513, 3, 603, 14), (513, 2, 608, 15), '◆Sound◆', 'left'),
        ((4, 18, 84, 28), (4, 17, 88, 29), 'Aspect Co.', 'left'),
        ((105, 19, 230, 30), (105, 18, 232, 31), 'Yoshihiko Nakamura', 'left'),
        ((1, 34, 91, 45), (1, 33, 96, 46), '◆Director◆', 'left'),
        ((104, 32, 220, 42), (104, 31, 224, 43), 'Mamoru Wakabayashi', 'left'),
        ((2, 50, 101, 60), (2, 49, 104, 61), 'Takatoshi Tani', 'left'),
        ((128, 51, 246, 62), (128, 50, 256, 63), 'Makoto Saenma', 'left'),
        ((2, 66, 115, 77), (2, 65, 120, 78), '◆Main Program◆', 'left'),
        ((128, 63, 247, 74), (128, 62, 256, 75), 'Kazuya Yamamoto', 'left'),
        ((4, 82, 48, 93), (4, 81, 56, 94), 'Seiichi', 'left'),
        ((70, 82, 205, 93), (70, 81, 208, 94), '◆Enemy Design Support◆', 'left'),
        ((260, 16, 379, 27), (260, 15, 392, 28), 'Tomoyuki Mouri', 'left'),
        ((260, 28, 378, 39), (260, 27, 392, 40), 'Kouji Ichikawa', 'left'),
        ((260, 40, 371, 51), (260, 39, 392, 52), 'Jun Hiruma', 'left'),
        ((260, 52, 362, 63), (260, 51, 392, 64), 'Nao Kikuchi', 'left'),
        ((260, 64, 370, 75), (260, 63, 392, 76), 'Hisako Ooki', 'left'),
        ((261, 76, 370, 87), (261, 75, 392, 88), 'Ikuko Kanou', 'left'),
        ((403, 18, 481, 29), (403, 17, 488, 30), 'Graphics◆', 'left'),
        ((403, 35, 502, 46), (403, 34, 504, 47), 'Takatoshi Tani', 'left'),
        ((403, 50, 452, 61), (403, 49, 450, 62), 'Kazuya', 'right'),
        ((404, 67, 469, 77), (404, 66, 472, 78), 'Yamamoto', 'left'),
        ((401, 83, 446, 94), (401, 82, 448, 95), 'Support', 'left'),
        ((514, 18, 648, 30), (514, 17, 656, 31), 'Salamander Factory', 'left'),
        ((513, 42, 640, 53), (513, 41, 656, 54), 'Naofumi Tsuruyama', 'left'),
        ((513, 54, 632, 65), (513, 53, 656, 66), 'Takuya Hanaoka', 'left'),
        ((514, 66, 640, 77), (514, 65, 656, 78), 'Takahiro Kamikawa', 'left'),
        ((515, 84, 650, 95), (515, 83, 656, 96), '◆Package Illustration◆', 'left'),
        ((2, 99, 103, 110), (2, 98, 104, 111), '◆Sub Program◆', 'left'),
        ((113, 99, 205, 110), (113, 98, 208, 111), '◆Boss Design◆', 'left'),
        ((1, 114, 128, 125), (1, 113, 128, 126), 'Toshiaki Okamoto', 'left'),
        ((1, 130, 114, 141), (1, 129, 120, 142), '◆Graphics Supervisor◆', 'left'),
        ((259, 98, 400, 109), (259, 97, 400, 110), 'Koujirou Mikusa', 'left'),
        ((259, 110, 400, 121), (259, 109, 400, 122), 'Hisatomo Tanaka', 'left'),
        ((259, 122, 400, 133), (259, 121, 400, 134), 'Kayoko Matsushima', 'left'),
        ((259, 134, 381, 145), (259, 133, 400, 146), 'Yuzuru Hiroki', 'left'),
        ((516, 98, 647, 110), (516, 97, 648, 111), 'Naoki Yokouchi', 'left'),
        ((1, 146, 112, 157), (1, 145, 120, 158), 'Yukio Satou', 'left'),
        ((259, 146, 370, 157), (259, 145, 400, 158), 'Mina Morioka', 'left'),
        ((1, 162, 136, 173), (1, 161, 144, 174), '◆Character Graphics◆', 'left'),
        ((259, 158, 377, 169), (259, 157, 400, 170), 'Masatoshi Yamada', 'left'),
        ((4, 179, 129, 190), (4, 178, 136, 191), 'Yoshihiko Nakamura', 'left'),
        ((262, 180, 387, 191), (262, 179, 400, 192), 'Yoshihiko Nakamura', 'left'),
        ((3, 192, 101, 202), (3, 191, 136, 203), 'Takatoshi Tani', 'left'),
        ((262, 192, 397, 203), (262, 191, 400, 204), 'Kouichirou Araki', 'left'),
        ((3, 204, 129, 214), (3, 203, 136, 215), 'Teruaki Yoshinaga', 'left'),
        ((3, 215, 118, 226), (3, 214, 136, 227), 'Mamoru Wakabayashi', 'left'),
        ((258, 211, 395, 222), (258, 210, 400, 223), '◆Background Art◆', 'left'),
        ((259, 226, 394, 237), (259, 225, 400, 238), '◆System Graphics◆', 'left'),
        ((401, 97, 470, 113), (401, 97, 442, 111), '◆Game', 'right'),
        ((401, 113, 470, 128), (401, 113, 472, 128), 'Planner\u25c6', 'left'),
    ],
    'p66_e0': [
        ((1, 2, 142, 13), (1, 1, 144, 14), '◆Package & Manual◆', 'left'),
        ((258, 3, 379, 14), (258, 2, 384, 15), '◆Special Thanks◆', 'left'),
        ((4, 19, 122, 30), (4, 18, 128, 31), 'Shizuko Yonedou', 'left'),
        ((257, 18, 377, 29), (257, 17, 384, 30), 'Comic BomBom Editors', 'left'),
        ((4, 31, 123, 42), (4, 30, 128, 43), 'Masafumi Kamio', 'left'),
        ((258, 35, 346, 46), (258, 34, 352, 47), '◆Director◆', 'left'),
        ((2, 50, 70, 61), (2, 49, 72, 62), '◆Logo◆', 'left'),
        ((257, 51, 372, 62), (257, 50, 376, 63), 'Masafumi Kamio', 'left'),
        ((2, 66, 120, 77), (2, 65, 128, 78), 'Shizuko Yonedou', 'left'),
        ((257, 67, 323, 78), (257, 66, 328, 79), 'Production', 'left'),
        ((1, 82, 114, 93), (1, 81, 120, 94), '◆Website◆', 'left'),
        ((256, 82, 380, 93), (256, 81, 384, 94), 'Hirotaka Reizei', 'left'),
        ((5, 97, 132, 108), (5, 96, 136, 109), 'Hiroaki Takahashi', 'left'),
        ((1, 115, 114, 126), (1, 114, 120, 127), '◆Publicity◆', 'left'),
        ((2, 131, 112, 142), (2, 130, 128, 143), 'Yuuko Tamada', 'left'),
        ((2, 143, 123, 155), (2, 142, 128, 156), 'Yukiko Handa', 'left'),
        ((0, 162, 113, 173), (0, 161, 120, 174), '◆Publicity Director◆', 'left'),
        ((3, 177, 108, 188), (3, 176, 112, 189), 'Takashi Shimomichi', 'left'),
        ((1, 194, 91, 205), (1, 193, 96, 206), '◆Debugging◆', 'left'),
        ((3, 222, 84, 234), (3, 221, 88, 235), 'Dreams Co.', 'left'),
    ],
    'p67_e0': [
        ((2, 3, 103, 14), (2, 2, 104, 15), '◆Producer◆', 'left'),
        ((3, 17, 108, 28), (3, 16, 112, 29), 'Takashi Shimomichi', 'left'),
        ((0, 35, 45, 46), (0, 34, 48, 47), 'Made by', 'left'),
        ((1, 68, 23, 78), (1, 67, 24, 79), 'Pub.', 'left'),
        ((0, 83, 78, 94), (0, 82, 80, 95), 'Konami Corp.', 'left'),
        ((3, 105, 94, 134), (0, 104, 94, 136), 'See ya!', 'big'),
    ],
}

# 7x10 blocky font in the style of the menu/results lettering (2-px strokes)
PIX = {
 'A': ['  ###  ', ' ## ## ', '##   ##', '##   ##', '#######', '#######', '##   ##', '##   ##', '##   ##', '##   ##'],
 'B': ['###### ', '#######', '##   ##', '##   ##', '###### ', '###### ', '##   ##', '##   ##', '#######', '###### '],
 'C': [' ######', '#######', '##     ', '##     ', '##     ', '##     ', '##     ', '##     ', '#######', ' ######'],
 'D': ['###### ', '#######', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '#######', '###### '],
 'E': ['#######', '#######', '##     ', '##     ', '###### ', '###### ', '##     ', '##     ', '#######', '#######'],
 'F': ['#######', '#######', '##     ', '##     ', '###### ', '###### ', '##     ', '##     ', '##     ', '##     '],
 'G': [' ######', '#######', '##     ', '##     ', '##  ###', '##  ###', '##   ##', '##   ##', '#######', ' ######'],
 'I': ['######', '######', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '######', '######'],
 'L': ['##     ', '##     ', '##     ', '##     ', '##     ', '##     ', '##     ', '##     ', '#######', '#######'],
 'M': ['##   ##', '### ###', '#######', '## # ##', '## # ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##'],
 'N': ['##   ##', '###  ##', '#### ##', '## ####', '##  ###', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##'],
 'O': [' ##### ', '#######', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '#######', ' ##### '],
 'R': ['###### ', '#######', '##   ##', '##   ##', '#######', '###### ', '## ### ', '##  ###', '##   ##', '##   ##'],
 'S': [' ######', '#######', '##     ', '##     ', '###### ', ' ######', '     ##', '     ##', '#######', '###### '],
 'T': ['######', '######', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '  ##  ', '  ##  '],
 'U': ['##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '#######', ' ##### '],
 'V': ['##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', ' ## ## ', ' ## ## ', '  ###  ', '  ###  '],
}

def draw_pix(a, x0, x1, y, text, ink):
    """Erase columns x0..x1 (inclusive) of rows y..y+9 and write text left-aligned with the widest pitch that fits."""
    a[y:y + 10, x0:x1 + 1] = 0
    widths = [len(PIX[c][0]) if c != ' ' else 4 for c in text]
    gap = 2 if sum(widths) + 2 * (len(text) - 1) <= x1 - x0 + 1 else 1
    assert sum(widths) + gap * (len(text) - 1) <= x1 - x0 + 1, text
    x = x0
    for c, w in zip(text, widths):
        if c != ' ':
            for r, row in enumerate(PIX[c]):
                for i, ch in enumerate(row):
                    if ch == '#': a[y + r, x + i] = ink
        x += w + gap

def ink_box(a, x0, y0, x1, y1):
    ys, xs = np.nonzero(a[y0:y1, x0:x1])
    return x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1

def main(src, dst):
    os.makedirs(dst, exist_ok=True)
    AB, ARB, ARIAL = SUP + 'Arial Bold.ttf', SUP + 'Arial Rounded Bold.ttf', SUP + 'Arial Black.ttf'

    # title screen / options menu (pixel font, index 1)
    a = load(src, 'p29_e0')
    for x0, x1, y, t in ((898, 953, 3, 'STEREO'), (954, 1009, 3, 'RUMBLE'), (898, 953, 19, 'MONO'),
                         (954, 981, 19, 'ON'), (986, 1011, 19, 'OFF'), (810, 878, 35, 'LIVES'), (898, 951, 35, 'SOUND')):
        draw_pix(a, x0, x1, y, t, 1)
    save(a, dst, 'p29_e0')

    # pause/save screen: stage names, save box, continue prompt
    a = load(src, 'p34_e0')
    names = ['Nyan Nyan Army Strikes Back', 'Tag Battle Again!', 'Highway Rampage', 'Panic Town',
             'Storm the Hi-Tech Tower!', 'Final War']
    for (y0, y1), t in zip(((6, 21), (30, 45), (54, 69), (78, 92), (102, 117), (126, 140)), names):
        a[y0:y1, 770:940] = 0
        draw_text(a, (771, y0, 938, y1), t, AB, 15, max_size=14, align='left')
    inpaint_dark(a, 606, 131, 704, 145, 5)
    draw_text(a, (612, 131, 716, 145), 'Save your game?', AB, 1, max_size=12)
    inpaint_dark(a, 280, 224, 385, 235, 6)
    draw_text(a, (281, 224, 384, 235), 'Continue?', AB, 1, max_size=13)
    save(a, dst, 'p34_e0')

    # results screen
    a = load(src, 'p35_e0')
    a[33:47, 338:383] = 0; a[49:63, 322:380] = 0; a[66:79, 258:332] = 0  # whole glyph rows of the old words
    draw_pix(a, 338, 383, 35, 'SCORE', 4)
    draw_pix(a, 322, 379, 51, 'BONUS', 4)
    draw_pix(a, 258, 331, 68, 'DAMAGE', 4)
    for box, t in (((1, 121, 55, 143), 'Stray'), ((177, 97, 246, 119), 'Bully Cat'), ((177, 121, 231, 143), 'Wrecker'),
                   ((121, 145, 210, 170), 'Kitty Cat'), ((120, 170, 240, 195), 'Prince of Ruin'), ((120, 195, 206, 216), 'Hyper Cat')):
        x0, y0, x1, y1 = box
        a[y0:y1, x0:x1] = 0
        draw_text(a, box, t, ARB, 1, 14, 2 if x1 - x0 > 60 else 1, 18)
    for box, t in (((70, 104, 164, 134), 'DRAW'), ((22, 151, 100, 183), 'LOSE'), ((22, 199, 100, 231), 'WIN')):
        inpaint_rows(a, *box)
        draw_text(a, box, t, ARIAL, 2, 15, 1, 26)
    save(a, dst, 'p35_e0')

    # 8bpp art: loading sign and the six ACT title cards
    b = load8(src, 'p58_e0')
    draw8(b, (103, 38, 189, 128), 'Please\nwait...', ARIAL, 0, 0, 0, 30, bg=255)
    save8(b, dst, 'p58_e0')
    # staff credits (4bpp, white anti-aliased text on black); widths come from the sprite rects in pack 64's frame table
    for sheet, rows in CREDITS.items():
        a = load(src, sheet)
        for (x0, y0, x1, y1), box, text, align in rows:
            a[y0:y1, x0:x1] = 0
            m = a[max(0, y0 - 1):y1 + 1, max(0, x0 - 3):x1 + 3]; m[m <= 4] = 0  # faint anti-aliasing around the old ink
        for (x0, y0, x1, y1), box, text, align in rows:
            if align == 'big':
                size = draw_text(a, box, text, ARB, 15, 8, 1, 30)
            else:
                size = draw_text(a, box, text, AB, 15, max_size=12, align=align)
            if size < 9: print(f'note: {sheet} {text!r} squeezed to {size}px')
        save(a, dst, sheet)
    act_cards(src, dst, ['Nyan Nyan Army Strikes Back', 'Tag Battle Again!', 'Highway Rampage', 'Panic Town',
                         'Storm the Hi-Tech Tower!', 'Final War'], AB)

if __name__ == '__main__':
    main(*sys.argv[1:3])
