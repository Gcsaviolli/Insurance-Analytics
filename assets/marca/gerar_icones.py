import sys
from PIL import Image, ImageDraw, ImageOps
src, out = sys.argv[1], sys.argv[2]
_o = Image.open(src).convert("RGBA"); _b = Image.new("RGBA", _o.size, "white"); _b.alpha_composite(_o); im = _b.convert("L")
# alpha: dark ink = opaque
a = im.point(lambda v: 0 if v > 235 else (255 if v < 120 else int((235 - v) * 255 / 115)))
bbox = a.getbbox(); a = a.crop(bbox)
w, h = a.size; s = max(w, h)
sq = Image.new("L", (s, s), 0); sq.paste(a, ((s - w)//2, (s - h)//2)); a = sq
def glyph(color, size, pad):
    inner = int(size*(1-2*pad))
    m = a.resize((inner, inner), Image.LANCZOS)
    g = Image.new("RGBA", (size, size), (0,0,0,0))
    layer = Image.new("RGBA", (inner, inner), color); layer.putalpha(m)
    g.paste(layer, ((size-inner)//2,)*2, layer); return g
def tile(size, bg="#1E1038", fg="#DDD6FE", pad=0.12, radius=0.22):
    big = size*4
    t = Image.new("RGBA", (big, big), (0,0,0,0))
    ImageDraw.Draw(t).rounded_rectangle([0,0,big-1,big-1], radius=int(big*radius), fill=bg)
    g = glyph(fg, big, pad); t.alpha_composite(g)
    return t.resize((size, size), Image.LANCZOS)
for n in (16, 32, 48, 192, 512):
    tile(n, pad=0.06 if n<=48 else 0.12).save(f"{out}/icon-{n}.png")
tile(180, radius=0).save(f"{out}/apple-touch-icon.png")
ico = tile(256, pad=0.06); ico.save(f"{out}/favicon.ico", sizes=[(16,16),(32,32),(48,48)])
# header logos (transparent)
glyph("#C4B5FD", 128, 0.02).save(f"{out}/logo-gcs-dark.png")
glyph("#3F2456", 128, 0.02).save(f"{out}/logo-gcs-light.png")
