#!/usr/bin/env python3
"""Minimal ISO9660 reader for raw MODE2/2352 PS1 images. Usage: iso.py BIN OUTDIR"""
import sys, os, struct
SEC = 2352
def read_sec(f, lba, n=1):
    out = b''
    for i in range(n):
        f.seek((lba + i) * SEC); raw = f.read(SEC)
        out += raw[24:24 + 2048]
    return out
def walk(f, lba, size, path, entries):
    data = read_sec(f, lba, (size + 2047) // 2048)
    i = 0
    while i < len(data):
        l = data[i]
        if l == 0:
            i = (i // 2048 + 1) * 2048; continue
        rec = data[i:i + l]
        elba, esz = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]
        flags, nl = rec[25], rec[32]
        name = rec[33:33 + nl]
        if name not in (b'\0', b'\1'):
            n = name.decode('ascii').split(';')[0]
            p = path + '/' + n
            if flags & 2: walk(f, elba, esz, p, entries)
            else: entries.append((p, elba, esz))
        i += l
    return entries
def listing(binpath):
    with open(binpath, 'rb') as f:
        pvd = read_sec(f, 16)
        root = pvd[156:156 + 34]
        return walk(f, struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0], '', [])
if __name__ == '__main__':
    binp, out = sys.argv[1], sys.argv[2]
    with open(binp, 'rb') as f:
        for p, lba, sz in listing(binp):
            print(f'{lba:8d} {sz:10d} {p}')
            dst = out + p; os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, 'wb').write(read_sec(f, lba, (sz + 2047) // 2048)[:sz])
