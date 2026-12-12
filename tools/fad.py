"""DATA.FAD pack parser. A pack = sector-aligned 12-byte entry table {offset, dest_or_type, size} ending with zeros."""
import struct
def packs(d):
    out, sec = [], 0
    while sec * 2048 < len(d):
        o = sec * 2048
        off0 = struct.unpack_from('<I', d, o)[0]
        if off0 % 12 == 0 and 12 <= off0 < 0x1000:
            ents = [struct.unpack_from('<III', d, o + 12 * i) for i in range(off0 // 12)]
            if ents[-1] == (0, 0, 0) and all(e[0] >= off0 for e in ents[:-1]):
                end = max(e[0] + e[2] for e in ents[:-1])
                out.append((sec, ents[:-1], end))
                sec += (end + 2047) // 2048
                continue
        sec += 1
    return out
