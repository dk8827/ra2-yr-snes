"""Bounded Westwood map readers for the installed Urban theater."""
from base64 import b64decode
from struct import unpack_from


def expand(data, limit, iso):
    """Decode one independently compressed LZO1X or Format80 block."""
    pos = 0
    out = bytearray()

    def get():
        nonlocal pos
        if pos >= len(data):
            raise ValueError("Truncated map command")
        pos += 1
        return data[pos-1]

    def word():
        return get() + (get() << 8)

    def length(value, mask):
        if value:
            return value
        n = mask
        while not (v := get()):
            n += 255
        return n + v

    def literal(n):
        nonlocal pos
        if pos+n > len(data) or len(out)+n > limit:
            raise ValueError("Invalid literal")
        out.extend(data[pos:pos+n])
        pos += n

    def copy(start, n):
        if not 0 <= start < len(out) or len(out)+n > limit:
            raise ValueError("Invalid map reference")
        for i in range(start, start+n):
            out.append(out[i])

    if iso:
        follow = 0
        if data and data[0] > 17:
            follow = get()-17
            literal(follow)
        while True:
            op = get()
            if op < 16 and not follow:
                follow = length(op, 15)+3
                literal(follow)
                continue
            if op >= 64:
                size = (op >> 5)+1
                distance = 1+((op >> 2) & 7)+(get() << 3)
            elif op >= 32:
                size = length(op & 31, 31)+2
                distance = 1+(word() >> 2)
            elif op >= 16:
                size = length(op & 7, 7)+2
                distance = ((op & 8) << 11)+(word() >> 2)
                if not distance:
                    break
                distance += 16384
            else:
                size = 3 if follow >= 4 else 2
                distance = (2049 if size == 3 else 1)+(op >> 2)+(get() << 2)
            follow = data[pos-2] & 3
            copy(len(out)-distance, size)
            literal(follow)
    else:
        while (op := get()) != 128:
            if op < 128:
                copy(len(out)-((op & 15) << 8)-get(), (op >> 4)+3)
            elif op < 192:
                literal(op & 63)
            elif op == 254:
                size = word()
                if len(out)+size > limit:
                    raise ValueError("Map run too long")
                out.extend(bytes([get()])*size)
            else:
                size = word() if op == 255 else (op & 63)+3
                copy(word(), size)
    if len(out) != limit or pos != len(data):
        raise ValueError("Map block size mismatch")
    return out


def unpack(lines, iso=False):
    raw = b64decode("".join(lines[str(i+1)] for i in range(len(lines))), validate=True)
    result = bytearray()
    pos = 0
    while pos < len(raw):
        if len(raw)-pos < 4:
            raise ValueError("Truncated map block")
        size, n = unpack_from("<HH", raw, pos)
        pos += 4
        if not 0 < n <= 8192 or pos+size > len(raw) or len(result)+n > 512*512*(11 if iso else 1):
            raise ValueError("Invalid map block size")
        result.extend(expand(raw[pos:pos+size], n, iso))
        pos += size
    return result
