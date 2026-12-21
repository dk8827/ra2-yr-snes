"""Planar SNES patterns and little-endian BGR555 colours."""
def planes(tile,bpp=4):
    pix = list(tile.get_flattened_data())
    return bytes(sum(((pix[8*y+x]>>b)&1)<<(7-x) for x in range(8))
        for pair in range(0,bpp,2) for y in range(8) for b in [pair,pair+1])

def word(i):
    return i.to_bytes(2,'little')

def rgb15(rgb):
    return word(sum((v//8)<<(5*i) for i,v in enumerate(rgb)))

def tiles(image):
    for y in range(0,image.height,8):
        for x in range(0,image.width,8):
            yield x,y,image.crop((x,y,x+8,y+8))
