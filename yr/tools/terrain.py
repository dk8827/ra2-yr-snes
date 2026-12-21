"""Build the 4 MiB cartridge's BG1 cache. All coordinates here are 16px blocks."""
from collections import Counter
from pathlib import Path
from struct import pack

WIDTH, HEIGHT = 64, 32
# 176 x 224 plus a partially visible tile at each scrolling edge.
COLS, ROWS, LIMIT = 12, 15, 188
# Three LoROM pages before streamed speech. First page holds the DMA directory.
FIRST_PAGE = 0xf5
PAGE = 32768
TILE = 128


def playable_pixel(rows, px, py):
    """Use engine/orders.h locateWorld rounding, including diamond ties."""
    x = (2*py + px - 496 + 16) // 32
    y = (2*py - px + 496 + 16) // 32
    return 0 <= y < len(rows) and rows[y][0] <= x <= rows[y][1]


def outside_mask(rows):
    """Opaque mask for pixels that cannot receive a map order."""
    return bytes(0 if playable_pixel(rows, x, y) else 255
                 for y in range(HEIGHT*16) for x in range(WIDTH*16))


def assign(patterns):
    """Pin frequent patterns and color remaining positions by visibility.

    Every pair of potentially co-visible cells must have distinct slots unless
    pinned to identical art. Placement is independent of exploration state.
    This lets paint() reveal any sector with an immutable tilemap.
    """
    if len(patterns) != WIDTH * HEIGHT:
        raise ValueError("Incomplete terrain")
    common = Counter(patterns).most_common(LIMIT)
    for keep in (112, 96, 80, 64, 48, 32, 24, 20, 16, 12, 8, 4, 0):
        pinned = {bits: n for n, (bits, _) in enumerate(common[:keep], 1)}
        slots = []
        for i, bits in enumerate(patterns):
            if bits in pinned:
                slots.append(pinned[bits])
                continue
            x, y = i % WIDTH, i // WIDTH
            used = {slots[j * WIDTH + k]
                    for j in range(max(0, y - ROWS + 1), y + 1)
                    for k in range(max(0, x - COLS + 1), x if j == y else min(x + COLS, WIDTH))}
            slot = len(pinned) + 1
            while slot in used:
                slot += 1
            if slot > LIMIT:
                break
            slots.append(slot)
        else:
            return slots, pinned
    raise ValueError("Terrain cache allocation failed")


def character(slot):
    return slot // 8 * 32 + slot % 8 * 2


def stream(cells, encode, out: Path):
    patterns = [bits for bits, _ in cells.values()]
    slots, pinned = assign(patterns)
    # The directory contains three parallel word arrays in world row order.
    # Position zero in the destination array means permanently resident.
    directory = bytearray(3 * 4096)
    tiles = {}
    for i, (bits, slot) in enumerate(zip(patterns, slots)):
        if bits in pinned:
            continue
        n = tiles.setdefault(bits, len(tiles))
        # Use two complete pages, then the space after the directory and code.
        page, offset = divmod(n * TILE, PAGE)
        if page == 2:
            page, offset = -1, offset + 16384
        if page > 1 or offset >= PAGE:
            raise ValueError("Terrain stream exceeds three LoROM banks")
        for base, value in enumerate((character(slot) * 16, 0x8000 + offset, FIRST_PAGE + 1 + page)):
            pos = base * 4096 + 2 * i
            directory[pos:pos+2] = pack("<H", value)
    data = b''.join(encode(bits) for bits in tiles)
    assert len(data) == TILE * len(tiles)
    (out/'terrain.dir').write_bytes(directory)
    (out/'terrain.bin').write_bytes(data.ljust(PAGE * 2 + 16384, b'\0'))
    print(f"BG1 cache: {len(pinned)} pinned, {len(tiles)} streamed, {max(slots)} VRAM slots")
    return slots, pinned
