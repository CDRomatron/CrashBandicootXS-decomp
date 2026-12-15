#!/usr/bin/env python3
"""Makes and applies BPS patches (the format of Floating IPS, beat and Rom
Patcher JS), to distribute this build as a patch for the retail ROM.

    python3 tools/make_bps.py create ORIGINAL.gba MODIFIED.gba OUT.bps
    python3 tools/make_bps.py apply ORIGINAL.gba PATCH.bps OUT.gba

`create` checks its own patch by applying it. BPS records the CRC32 of
the original, the result and the patch, so `apply` (and every other BPS
patcher) refuses the wrong ROM. The encoder copies runs from anywhere in
the original (SourceCopy), so code that moved costs little.
"""
import sys
import zlib

MIN_MATCH = 16  # shortest copy worth a command
KEY = 16        # bytes hashed per index entry
STEP = 4        # the original is indexed every STEP bytes


def varint(n):
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return out
        out.append(x)
        n -= 1


def read_varint(data, i):
    n, shift = 0, 1
    while True:
        x = data[i]
        i += 1
        n += (x & 0x7F) * shift
        if x & 0x80:
            return n, i
        shift <<= 7
        n += shift


def match_len(a, ai, b, bi, limit):
    """The length of the common run of a[ai:] and b[bi:], at most `limit`."""
    n = 0
    step = 4096
    while n < limit:
        s = min(step, limit - n)
        if a[ai + n:ai + n + s] == b[bi + n:bi + n + s]:
            n += s
            continue
        if s <= 16:
            while n < limit and a[ai + n] == b[bi + n]:
                n += 1
            return n
        step = max(16, s // 8)
    return n


def create(source, target):
    index = {}
    for p in range(0, len(source) - KEY + 1, STEP):
        index.setdefault(source[p:p + KEY], p)

    out = bytearray(b"BPS1")
    out += varint(len(source)) + varint(len(target)) + varint(0)
    src_rel = 0     # the decoder's source-copy cursor
    literal = bytearray()
    t = 0
    n = len(target)

    def flush():
        if literal:
            out.extend(varint(((len(literal) - 1) << 2) | 1))
            out.extend(literal)
            literal.clear()

    last_delta = 0
    while t < n:
        best_len, best_src = 0, -1
        # 1. the same place in the original (SourceRead)
        if t < len(source):
            l = match_len(source, t, target, t, min(len(source), n) - t)
            if l >= MIN_MATCH:
                best_len, best_src = l, t
        # 2. the last copy's shift, then the index
        cands = []
        p = t + last_delta
        if 0 <= p < len(source):
            cands.append(p)
        for k in range(STEP):
            q = index.get(bytes(target[t + k:t + k + KEY]))
            if q is not None and q - k >= 0:
                cands.append(q - k)
        for p in cands:
            if p == best_src:
                continue
            l = match_len(source, p, target, t, min(len(source) - p, n - t))
            if l > best_len:
                best_len, best_src = l, p
        if best_len < MIN_MATCH:
            literal.append(target[t])
            t += 1
            continue
        flush()
        if best_src == t:
            out.extend(varint(((best_len - 1) << 2) | 0))  # SourceRead
        else:
            out.extend(varint(((best_len - 1) << 2) | 2))  # SourceCopy
            d = best_src - src_rel
            out.extend(varint((abs(d) << 1) | (1 if d < 0 else 0)))
            src_rel = best_src + best_len
            last_delta = best_src - t
        t += best_len
    flush()
    out += zlib.crc32(source).to_bytes(4, "little")
    out += zlib.crc32(target).to_bytes(4, "little")
    out += zlib.crc32(out).to_bytes(4, "little")
    return bytes(out)


def apply(source, patch):
    if patch[:4] != b"BPS1":
        raise ValueError("not a BPS patch")
    if zlib.crc32(patch[:-4]) != int.from_bytes(patch[-4:], "little"):
        raise ValueError("the patch is damaged (patch CRC32)")
    if zlib.crc32(source) != int.from_bytes(patch[-12:-8], "little"):
        raise ValueError("this is not the ROM the patch is for (source CRC32 %08X, the patch wants %08X)"
                         % (zlib.crc32(source), int.from_bytes(patch[-12:-8], "little")))
    i = 4
    ssize, i = read_varint(patch, i)
    tsize, i = read_varint(patch, i)
    msize, i = read_varint(patch, i)
    i += msize
    if ssize != len(source):
        raise ValueError("source size %d, the patch wants %d" % (len(source), ssize))
    out = bytearray()
    src_rel = tgt_rel = 0
    end = len(patch) - 12
    while i < end:
        d, i = read_varint(patch, i)
        cmd, length = d & 3, (d >> 2) + 1
        if cmd == 0:
            out += source[len(out):len(out) + length]
        elif cmd == 1:
            out += patch[i:i + length]
            i += length
        else:
            o, i = read_varint(patch, i)
            o = -(o >> 1) if o & 1 else o >> 1
            if cmd == 2:
                src_rel += o
                out += source[src_rel:src_rel + length]
                src_rel += length
            else:
                tgt_rel += o
                for _ in range(length):  # may overlap what it writes
                    out.append(out[tgt_rel])
                    tgt_rel += 1
    if len(out) != tsize or zlib.crc32(out) != int.from_bytes(patch[-8:-4], "little"):
        raise ValueError("the result doesn't match (target CRC32)")
    return bytes(out)


def main():
    if len(sys.argv) != 5 or sys.argv[1] not in ("create", "apply"):
        sys.exit(__doc__)
    cmd, a, b, out = sys.argv[1:]
    first = open(a, "rb").read()
    second = open(b, "rb").read()
    if cmd == "create":
        patch = create(first, second)
        if apply(first, patch) != second:
            sys.exit("internal error: the patch doesn't reproduce the modified ROM")
        open(out, "wb").write(patch)
        print("%s: %d bytes (source CRC32 %08X, target CRC32 %08X)"
              % (out, len(patch), zlib.crc32(first), zlib.crc32(second)))
    else:
        result = apply(first, second)
        open(out, "wb").write(result)
        print("%s: %d bytes, CRC32 %08X" % (out, len(result), zlib.crc32(result)))


if __name__ == "__main__":
    main()
