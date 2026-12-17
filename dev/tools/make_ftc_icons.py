"""Toolbar icons for the FTC gear / pulley / belt / sprocket add-ins (needs
Pillow), in the style of Fusion's own icons and of Auto Pocket's: drawn on
the 32 px grid, a flat front face with 8 px of depth up and to the right,
light top, darker side, and the part the command makes in blue."""

import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ftccad import gears as GR, shapes as S, sprockets as SP, timing as TM  # noqa: E402

BLUE = (137, 203, 250, 255)
BLUE_SIDE = (103, 177, 230, 255)
GREY = (217, 217, 217, 255)
GREY_SIDE = (187, 187, 187, 255)
DARK = (59, 68, 83, 255)


class Canvas(object):
    """Draw in 32 px units (y up), supersampled."""

    def __init__(self, px, ss=8):
        self.px, self.ss = px, ss
        self.N = px * ss
        self.f = px / 32.0
        self.img = Image.new('RGBA', (self.N, self.N), (0, 0, 0, 0))

    def S(self, p):
        return (p[0] * self.f * self.ss, self.N - p[1] * self.f * self.ss)

    def mask(self, polys, holes=()):
        m = Image.new('L', (self.N, self.N), 0)
        d = ImageDraw.Draw(m)
        for p in polys:
            d.polygon([self.S(q) for q in p], fill=255)
        for h in holes:
            d.polygon([self.S(q) for q in h], fill=0)
        return m

    def paint(self, mask, color):
        self.img.paste(Image.new('RGBA', (self.N, self.N), color), (0, 0), mask)

    def clear(self, mask):
        self.img.putalpha(ImageChops.subtract(self.img.getchannel('A'), mask))

    def shift(self, mask, dx, dy):
        return ImageChops.offset(mask, int(round(dx * self.f * self.ss)),
                                 -int(round(dy * self.f * self.ss)))

    def done(self):
        return self.img.resize((self.px, self.px), Image.BOX)


def fit(loop_pts, box, holes=()):
    """Scale loops (mm) into box (x0, y0, size) in 32 px units."""
    xs = [p[0] for p in loop_pts]
    ys = [p[1] for p in loop_pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    s = box[2] / max(max(xs) - min(xs), max(ys) - min(ys))

    def t(p):
        return (box[0] + box[2] / 2 + (p[0] - cx) * s, box[1] + box[2] / 2 + (p[1] - cy) * s)
    return [t(p) for p in loop_pts], [[t(p) for p in h] for h in holes]


def extruded(cv, outer, holes, depth, front, side, outline=None):
    """A flat part: its outline swept up-right by ``depth`` (side colour),
    the front face on top, holes showing their inner wall and the background
    through them. Like Fusion's icons, a one-pixel dark line separates the
    front face from the side and outlines the holes."""
    if outline is None:
        outline = cv.px > 16          # at 16 px the lines would swamp the shape
    body = cv.mask([outer])
    steps = max(1, int(depth * cv.f * cv.ss))
    sweep = Image.new('L', (cv.N, cv.N), 0)
    for i in range(steps, 0, -1):
        t = depth * i / steps
        sweep = ImageChops.lighter(sweep, cv.shift(body, t, t))
    cv.paint(sweep, side)
    face = cv.mask([outer], holes)
    cv.paint(face, front)
    px1 = max(1, int(round(32.0 / cv.px * cv.f * cv.ss)))     # one target pixel
    if outline:
        ring = ImageChops.subtract(body, body.filter(ImageFilter.MinFilter(2 * px1 + 1)))
        side_only = ImageChops.subtract(sweep, body).filter(ImageFilter.MaxFilter(2 * px1 + 1))
        cv.paint(ImageChops.multiply(ring, side_only), DARK)
    for h in holes:
        hm = cv.mask([h])
        r = (max(q[0] for q in h) - min(q[0] for q in h)) / 2
        dd = min(depth, r * 0.9)
        through = ImageChops.multiply(hm, cv.shift(hm, dd, dd))
        cv.paint(hm, side)
        cv.clear(through)
        if outline:
            big = hm.filter(ImageFilter.MaxFilter(2 * px1 + 1))
            cv.paint(ImageChops.subtract(big, hm), DARK)


def gear_icon(px):
    cv = Canvas(px)
    g = GR.Gear(9 if px > 16 else 7, 1.0, shift=0.3)
    pts = S.loop_points(g.profile(), 0.05)
    hole = S.loop_points([S.Circle((0, 0), 2.0)], 0.05)
    o, hs = fit(pts, (0, 0, 26), [hole] if px > 16 else [])
    extruded(cv, o, hs, 6.0, BLUE, BLUE_SIDE)
    return cv.done()


def pulley_icon(px):
    cv = Canvas(px)
    prof = TM.BY_KEY['htd5']
    n = 12 if px > 16 else 10
    teeth = S.loop_points(TM.pulley_profile(prof, n), 0.05)
    R = TM.outer_radius(prof, n)
    Rf = R + 2.6
    s = 23.0 / (2 * R)
    c = (11.5, 11.5)

    def t(p, d=0.0):
        return (c[0] + p[0] * s + d, c[1] + p[1] * s + d)
    # grey flange behind, the blue toothed wheel in front of it
    flange = [t(p, 5.0) for p in S.loop_points([S.Circle((0, 0), Rf)], 0.05)]
    extruded(cv, flange, [], 2.5, GREY, GREY_SIDE)
    o = [t(p) for p in teeth]
    hole = [t(p) for p in S.loop_points([S.Circle((0, 0), R * 0.33)], 0.05)]
    extruded(cv, o, [hole] if px > 16 else [], 5.0, BLUE, BLUE_SIDE)
    return cv.done()


def belt_icon(px):
    cv = Canvas(px)
    # two grey pulleys, a blue band round them
    r1, r2 = 6.0, 4.2
    c1, c2 = (8.0, 9.5), (22.5, 21.5)
    import ftccad.drive as DR
    C = S.dist(c1, c2)
    ang = math.atan2(c2[1] - c1[1], c2[0] - c1[0])

    def band(d):
        loop = DR.Path(r1, r2, C, d).loop()
        return [S.rot(p, ang) for p in S.loop_points(loop, 0.05)]
    th = 1.8 if px > 16 else 2.4
    outer = [(p[0] + c1[0], p[1] + c1[1]) for p in band(th)]
    inner = [(p[0] + c1[0], p[1] + c1[1]) for p in band(0.0)]
    for c, r in ((c1, r1 - 0.6), (c2, r2 - 0.6)):
        disc = S.loop_points([S.Circle(c, r)], 0.05)
        extruded(cv, disc, [], 2.5, GREY, GREY_SIDE)
    m = cv.mask([outer], [inner])
    side = ImageChops.subtract(cv.shift(m, 2.5, 2.5), m)
    cv.paint(side, BLUE_SIDE)
    cv.paint(m, BLUE)
    return cv.done()


def sprocket_icon(px):
    cv = Canvas(px)
    ch = SP.BY_KEY['25']
    pts = S.loop_points(SP.sprocket_profile(ch, 11), 0.05)
    hole = S.loop_points([S.Circle((0, 0), 2.6)], 0.05)
    o, hs = fit(pts, (0, 0, 25), [hole] if px > 16 else [])
    extruded(cv, o, hs, 5.0, BLUE, BLUE_SIDE)
    # a few chain rollers sitting in the top seats
    rp = SP.pitch_radius(ch, 11)
    s = 25 / (2 * SP.outer_radius(ch, 11)) * 0.985
    rr = ch.roller / 2 * s * (1.15 if px > 16 else 1.4)
    d = ImageDraw.Draw(cv.img)
    for k in ((2, 3, 4) if px > 16 else ()):
        a = 2 * math.pi * k / 11
        c = (12.5 + rp * math.cos(a) * s, 12.5 + rp * math.sin(a) * s)
        q = cv.S(c)
        R = rr * cv.f * cv.ss
        d.ellipse([q[0] - R, q[1] - R, q[0] + R, q[1] + R], fill=GREY, outline=DARK,
                  width=max(1, int(cv.ss * 0.9)))
    return cv.done()


def chain_icon(px):
    """Three links of roller chain on the diagonal: the outer plates in front
    (blue), the inner plate behind them, each plate outlined so its waist
    reads, and the pins showing."""
    cv = Canvas(px)
    ch = SP.BY_KEY['25']
    n = 3 if px > 32 else 2
    a, b = ((5.5, 5.5), (25.0, 25.0)) if n == 3 else ((7.5, 7.5), (23.5, 23.5))
    L = S.dist(a, b)
    s = L / n / ch.pitch                     # mm -> icon units
    pts = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
    small = px <= 16
    h = ch.pitch * s * (0.95 if small else 0.9)
    px1 = max(1, int(round(32.0 / cv.px * cv.f * cv.ss)))

    def plate(i, color, dz):
        lp = SP.link_plate(ch, pts[i], pts[i + 1], h, waist=0.34 if small else 0.27)
        poly = [(q[0] + dz, q[1] + dz) for q in S.loop_points(lp, 0.05)]
        m = cv.mask([poly])
        side = ImageChops.subtract(cv.shift(m, 1.5, 1.5), m)
        cv.paint(side, BLUE_SIDE)
        cv.paint(m, color)
        if not small:
            ring = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(2 * px1 + 1)))
            cv.paint(ring, DARK)
    for i in range(1, n, 2):
        plate(i, BLUE_SIDE, 1.2)             # inner plates, set back
    for i in range(0, n, 2):
        plate(i, BLUE, 0.0)
    if not small:
        d = ImageDraw.Draw(cv.img)
        for c in pts:
            q = cv.S(c)
            R = 0.3 * h * cv.f * cv.ss
            d.ellipse([q[0] - R, q[1] - R, q[0] + R, q[1] + R], fill=GREY, outline=DARK,
                      width=px1)
    return cv.done()


# The icons are the same 3D scenes as the tooltip pictures (make_toolclips),
# drawn plainer: the part as it comes out of the command, in Fusion's blue,
# seen from the same isometric angle as Fusion's own icons.
import make_toolclips as TC  # noqa: E402


def _turned(groups, ang):
    return [[TC.rot_solid(x, ang) for x in g] for g in groups]


def _square_turn(groups):
    """The turn about the vertical axis that lets the scene fill a square
    icon best (a long drive then runs corner to corner)."""
    best = None
    for k in range(0, 180, 3):
        ang = math.radians(k)
        pts = [TC.proj(p[0], p[1], z) for g in _turned(groups, ang) for x in g
               for p in x.outer for z in (x.z0, x.z1)]
        w = max(p[0] for p in pts) - min(p[0] for p in pts)
        h = max(p[1] for p in pts) - min(p[1] for p in pts)
        size = max(w, h)
        if best is None or size < best[0] - 1e-9:
            best = (size, ang)
    return best[1]


def iso_icon(scene, pad=0.5, turn=None):
    groups = scene(True)
    groups = _turned(groups, _square_turn(groups) if turn is None else turn)

    def make(px):
        ss = 16 if px <= 32 else 8
        lw = 0.75 if px <= 16 else (0.85 if px <= 32 else 0.9)
        return TC.render(groups, px, px, (pad, pad, px - pad, px - pad), ss=ss, lw=lw)
    return make


def import_icon():
    base = iso_icon(TC.import_scene, turn=0.0)

    def make(px):
        # the channel in the lower right, the arrow above it on the left
        img = base(px).resize((int(px * 0.78), int(px * 0.78)), Image.LANCZOS)
        out = Image.new('RGBA', (px, px), (0, 0, 0, 0))
        out.paste(img, (px - img.width, px - img.height), img)
        k = px / 32.0
        big = out.resize((px * 4, px * 4), Image.LANCZOS)
        TC.import_arrow(big, (1 * k * 4, 0, 14 * k * 4, 17 * k * 4), lw=int(max(3, 2.0 * k * 4)))
        return big.resize((px, px), Image.LANCZOS)
    return make


ICONS = {'FTCGears': iso_icon(TC.gear_scene), 'FTCPulleys': iso_icon(TC.pulley_scene),
         'FTCBelts': iso_icon(TC.belt_scene), 'FTCSprockets': iso_icon(TC.sprocket_scene),
         'FTCChains': iso_icon(TC.chain_scene),
         'AutoPocket': iso_icon(TC.autopocket_scene, turn=0.0),
         'FTCSpacers': iso_icon(TC.spacer_scene, turn=0.0),
         'FTCStandoffs': iso_icon(TC.standoff_scene, turn=0.0),
         'FTCExportDXF': iso_icon(TC.export_scene, turn=-0.5),
         'FTCPartImport': import_icon()}


def main(names=None):
    for name, fn in ICONS.items():
        if names and name not in names:
            continue
        out = os.path.join(ROOT, 'src', name, 'resources')
        os.makedirs(out, exist_ok=True)
        for size in (16, 32, 64):
            fn(size).save(os.path.join(out, '%dx%d.png' % (size, size)))
            fn(size * 2).save(os.path.join(out, '%dx%d@2x.png' % (size, size)))
    print('icons written')


if __name__ == '__main__':
    main(sys.argv[1:])
