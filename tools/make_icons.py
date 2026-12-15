"""Generate the add-in toolbar icons (needs Pillow).

The command icon follows Fusion's Modify icons: a grey plate in oblique view,
light top and darker right side, with the pockets in blue (what the command
makes). It is laid out on Fusion's 32 px grid so it lines up with them."""

import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'AutoPocket', 'resources')


FRONT = (217, 217, 217, 255)
TOP = (243, 243, 243, 255)
SIDE = (187, 187, 187, 255)
SEAM = (171, 171, 171, 255)
BLUE = (137, 203, 250, 255)
BLUE_DARK = (103, 177, 230, 255)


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


def icon(px, ss=8):
    """Laid out like Fusion's own 32 px icons: a 24 x 24 front face in the
    bottom-left corner and 8 px of depth up and to the right, so it fills the
    square and lines up with them. Coordinates are in pixels of the 32 px
    icon, y up."""
    N = px * ss
    f = px / 32.0
    one = 32.0 / px            # one target pixel, in 32 px units

    def S(p):
        return (p[0] * f * ss, N - p[1] * f * ss)

    img = Image.new('RGBA', (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    F, K = 24, 8
    d.polygon([S(p) for p in ((0, F), (F, F), (F + K, F + K), (K, F + K))], fill=TOP)
    d.polygon([S(p) for p in ((F, 0), (F + K, K), (F + K, F + K), (F, F))], fill=SIDE)
    d.line([S((F, F)), S((F + K, F + K))], fill=SEAM, width=max(1, ss))
    d.rectangle([0, N - F * f * ss, F * f * ss - 1, N - 1], fill=FRONT)

    # four triangular pockets of an X truss
    b, r = (2.0, 2.5) if px > 16 else (2.0, 3.0)
    ix0, iy0, ix1, iy1 = b, b, F - b, F - b
    c = ((ix0 + ix1) / 2, (iy0 + iy1) / 2)
    corners = [(ix0, iy0), (ix1, iy0), (ix1, iy1), (ix0, iy1)]
    pocket = Image.new('L', (N, N), 0)
    pd = ImageDraw.Draw(pocket)
    for i in range(4):
        tri = inset_poly([corners[i], corners[(i + 1) % 4], c], [0.0, r / 2, r / 2])
        pd.polygon([S(p) for p in tri], fill=255)
    # the ribs meet at a centre hole with a ring of material round it
    hole = px > 16
    hr = 3.0
    cc = S(c)
    if hole:
        R = (hr + r) * f * ss
        pd.ellipse([cc[0] - R, cc[1] - R, cc[0] + R, cc[1] + R], fill=0)
    m = max(3, int(0.7 * one * f * ss) | 1)
    pocket = pocket.filter(ImageFilter.MinFilter(m)).filter(ImageFilter.MaxFilter(m))
    # a dark one-pixel outline around each pocket, as Fusion draws around
    # cut-outs: the pocket shrunk by a pixel is coloured, the ring is left
    # open to the toolbar behind
    # (at 16 px the ring would fill the pockets, so there they are plain)
    w = int(one * f * ss)
    inner = pocket.filter(ImageFilter.MinFilter(2 * w + 1)) if px > 16 else pocket
    alpha = img.getchannel('A')
    img.putalpha(ImageChops.subtract(alpha, ImageChops.subtract(pocket, inner)))
    img.paste(Image.new('RGBA', (N, N), BLUE), (0, 0), inner)
    # the left wall of each pocket in the darker blue, the only other shade
    wall = ImageChops.subtract(inner, ImageChops.offset(inner, int(2 * f * ss), 0))
    img.paste(Image.new('RGBA', (N, N), BLUE_DARK), (0, 0), wall)
    if hole:
        # outlined like the pockets, its left wall in the darker blue
        R = hr * f * ss
        hm = Image.new('L', (N, N), 0)
        ImageDraw.Draw(hm).ellipse([cc[0] - R, cc[1] - R, cc[0] + R, cc[1] + R], fill=255)
        hin = hm.filter(ImageFilter.MinFilter(2 * w + 1))
        img.putalpha(ImageChops.subtract(img.getchannel('A'), ImageChops.subtract(hm, hin)))
        img.paste(Image.new('RGBA', (N, N), BLUE), (0, 0), hin)
        hw = ImageChops.subtract(hin, ImageChops.offset(hin, int(1.0 * f * ss), 0))
        img.paste(Image.new('RGBA', (N, N), BLUE_DARK), (0, 0), hw)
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
