"""Self-check: python3 tools/test_kuro.py orig.bin [script.json gfx_orig_dir]"""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from kuro import *
img = open(sys.argv[1], 'rb').read()
for lba in (16, 24, 395, 3172 + 395, 30000):  # EDC/ECC regeneration must reproduce the pressed sectors
    s = img[lba * SEC:(lba + 1) * SEC]
    assert fix_sector(s) == s, lba
n = 0
for i, sec, cnt, items in text_packs(img):  # JP-only rebuild must render identically
    new = rebuild_text(items, [''] * len(split_msgs(dict(items)[0x14])), f'pack {i}')
    assert render(new) == render(items), i
    assert parse_pack(build_pack(new)) == [(t, b + b'\0' * (-len(b) % 4)) for t, b in new]
    n += 1
import json, tempfile
empty = [dict(r, en='') for r in json.load(open(sys.argv[2]))] if len(sys.argv) > 2 else []
if len(sys.argv) > 3:  # untouched graphics + no translation must rebuild the exact original disc
    assert build_image(img, empty, sys.argv[3]) == img
print('ok', n, 'text packs')
