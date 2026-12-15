"""Generate the add-in toolbar icons (needs Pillow).

The command icon follows Fusion's Modify icons: a grey plate in oblique view,
light top and darker right side, with the pockets in blue (what the command
makes). It is laid out on the 16 px grid so the small size stays crisp."""

import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'AutoPocket', 'resources')


FRONT = (217, 217, 217, 255)
TOP = (243, 243, 243, 255)
SIDE = (187, 187, 187, 255)
B_FLOOR = (137, 203, 250, 255)
B_UP = (178, 223, 255, 255)
B_SIDE = (103, 177, 230, 255)


def inset_poly(poly, ds):
    """Convex CCW polygon (y up), edge i moved inward by ds[i]."""
    n = len(poly)
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        nx, ny = -dy / L, dx / L
        lines.append(((a[0] + nx * ds[i], a[1] + ny * ds[i]), (dx, dy)))
    out = []
    for i in range(n):
        (p, u), (q, v) = lines[i - 1], lines[i]
        den = u[0] * v[1] - u[1] * v[0]
        t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den
        out.append((p[0] + u[0] * t, p[1] + u[1] * t))
    return out


def icon(px, ss=16, hole=None):
    N = px * ss
    u = 1.0 / 16           # one pixel of the 16 px icon, in unit coords
    hole = px > 16 if hole is None else hole
    x0, y0 = 0.0, 1 * u
    W, H = 14 * u, 13 * u  # front face
    k = 2 * u              # thickness offset (up-right)
    b, r = 1.4 * u, 1.3 * u
    pd = 1.0 * u
    rad = 0.6 * u
    if px <= 16:
        b, r, pd = 1.5 * u, 1.8 * u, 1.0 * u

    def S(p):
        return (p[0] * N, N - p[1] * N)

    img = Image.new('RGBA', (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fx0, fy0, fx1, fy1 = x0, y0, x0 + W, y0 + H
    d.polygon([S(p) for p in ((fx0, fy1), (fx1, fy1), (fx1 + k, fy1 + k), (fx0 + k, fy1 + k))], fill=TOP)
    d.polygon([S(p) for p in ((fx1, fy0), (fx1 + k, fy0 + k), (fx1 + k, fy1 + k), (fx1, fy1))], fill=SIDE)
    a_, c_ = S((fx0, fy1)), S((fx1, fy0))
    d.rectangle([a_[0], a_[1], c_[0] - 1, c_[1] - 1], fill=FRONT)

    ix0, iy0, ix1, iy1 = fx0 + b, fy0 + b, fx1 - b, fy1 - b
    c = ((ix0 + ix1) / 2, (iy0 + iy1) / 2)
    corners = [(ix0, iy0), (ix1, iy0), (ix1, iy1), (ix0, iy1)]
    pocket = Image.new('L', (N, N), 0)
    pdw = ImageDraw.Draw(pocket)
    for i in range(4):
        tri = inset_poly([corners[i], corners[(i + 1) % 4], c], [0.0, r / 2, r / 2])
        pdw.polygon([S(p) for p in tri], fill=255)
    hr = 1.3 * u
    if hole:
        cc = S(c)
        R = (hr + r) * N
        pdw.ellipse([cc[0] - R, cc[1] - R, cc[0] + R, cc[1] + R], fill=0)
    m = max(3, int(rad * N) | 1)
    pocket = pocket.filter(ImageFilter.MinFilter(m)).filter(ImageFilter.MaxFilter(m))
    sh = int(round(pd * N))
    floor = ImageChops.multiply(pocket, ImageChops.offset(pocket, sh, -sh))
    side = ImageChops.subtract(pocket, ImageChops.offset(pocket, sh, 0))   # left walls
    img.paste(Image.new('RGBA', (N, N), B_UP), (0, 0), pocket)
    img.paste(Image.new('RGBA', (N, N), B_SIDE), (0, 0), side)
    img.paste(Image.new('RGBA', (N, N), B_FLOOR), (0, 0), floor)
    if hole:
        cc = S(c)
        R = hr * N
        hm = Image.new('L', (N, N), 0)
        ImageDraw.Draw(hm).ellipse([cc[0] - R, cc[1] - R, cc[0] + R, cc[1] + R], fill=255)
        img.paste(Image.new('RGBA', (N, N), B_UP), (0, 0), hm)
        hs = ImageChops.subtract(hm, ImageChops.offset(hm, sh, 0))
        img.paste(Image.new('RGBA', (N, N), B_SIDE), (0, 0), hs)
        img.paste(Image.new('RGBA', (N, N), B_FLOOR), (0, 0),
                  ImageChops.multiply(hm, ImageChops.offset(hm, sh, -sh)))
    return img.resize((px, px), Image.BOX)


def main():
    os.makedirs(OUT, exist_ok=True)
    for size in (16, 32, 64):
        icon(size).save(os.path.join(OUT, '%dx%d.png' % (size, size)))
        icon(size * 2).save(os.path.join(OUT, '%dx%d@2x.png' % (size, size)))
    print('icons written to', os.path.abspath(OUT))


def dice(px):
    """Five-pip die for the Randomize button."""
    big = px * 8
    img = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = big * 0.08
    d.rounded_rectangle([m, m, big - m, big - m], radius=big * 0.2, fill=(240, 242, 245, 255),
                        outline=(60, 66, 76, 255), width=max(2, big // 12))
    r = big * 0.11
    for cx, cy in ((0.3, 0.3), (0.7, 0.7), (0.5, 0.5), (0.7, 0.3), (0.3, 0.7)):
        d.ellipse([cx * big - r, cy * big - r, cx * big + r, cy * big + r], fill=(60, 66, 76, 255))
    return img.resize((px, px), Image.LANCZOS)


def make_dice():
    folder = os.path.join(OUT, 'randomize')
    os.makedirs(folder, exist_ok=True)
    for size in (16, 32, 64):
        dice(size).save(os.path.join(folder, '%dx%d.png' % (size, size)))
        dice(size * 2).save(os.path.join(folder, '%dx%d@2x.png' % (size, size)))


if __name__ == '__main__':
    main()
    make_dice()
