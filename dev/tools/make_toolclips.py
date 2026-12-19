"""Tool clip pictures (the picture in a command's hover tooltip) for Auto
Pocket and the FTC add-ins, in the style of Fusion's own: an isometric view
on a transparent background, warm grey stock, the faces the command makes in
blue, thin dark edges. Needs Pillow. Writes resources/toolclip.png in each
add-in; the add-ins set CommandDefinition.toolClipFilename to it.

    python3 dev/tools/make_toolclips.py [AddinName ...]
"""

import math
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
sys.path.insert(0, os.path.join(ROOT, 'src', 'AutoPocket'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ftccad import bores as BO, drive as DR, gears as GR, shapes as S, sprockets as SP, timing as TM  # noqa: E402
from ftccad import standoffs as SO  # noqa: E402

W, H = 300, 170          # picture size (px)
SS = 4                   # supersampling

GREY_TOP = (222, 216, 205)
GREY_WALL = (200, 194, 183)
BLUE_TOP = (148, 199, 236)
BLUE_WALL = (118, 178, 225)
EDGE = (62, 64, 70)

C30, S30 = math.cos(math.radians(30)), math.sin(math.radians(30))


def proj(x, y, z):
    """Isometric: x to the lower right, y to the lower left, z up (screen y
    up); the viewer looks from +x +y, above."""
    return ((x - y) * C30, -(x + y) * S30 + z)


def shade(base, n):
    """Wall colour by the direction its face looks (n = outward normal in
    plan): faces looking left are lighter, faces looking right darker."""
    k = 0.93 + 0.09 * (n[1] - n[0]) / math.sqrt(2)
    return tuple(max(0, min(255, int(c * k))) for c in base)


def ccw(pts):
    return pts if S.signed_area(pts) > 0 else pts[::-1]


class Solid(object):
    """A flat part: outline and holes (point lists, plan view), from z0 to
    z1. ``hole_walls`` gives a wall colour per hole (None = ``wall``)."""

    def __init__(self, outer, holes=(), z0=0.0, z1=1.0, top=GREY_TOP, wall=GREY_WALL,
                 hole_walls=None):
        self.outer = ccw(list(outer))
        self.holes = [ccw(list(h))[::-1] for h in holes]       # clockwise
        self.z0, self.z1 = z0, z1
        self.top, self.wall = top, wall
        self.hole_walls = hole_walls or [None] * len(self.holes)

    def walls(self):
        """(depth, quad corners, colour, line at start, line at end) of every
        wall that faces the viewer; the lines are the vertical edges at sharp
        corners and where the wall turns out of sight (the silhouette)."""
        out = []
        loops = [(self.outer, self.wall)] + [(h, c or self.wall)
                                             for h, c in zip(self.holes, self.hole_walls)]
        for pts, col in loops:
            n = len(pts)
            segs = []
            for i in range(n):
                p, q = pts[i], pts[(i + 1) % n]
                dx, dy = q[0] - p[0], q[1] - p[1]
                L = math.hypot(dx, dy)
                if L < 1e-12:
                    segs.append(None)
                    continue
                nrm = (dy / L, -dx / L)            # outward from the material
                segs.append((p, q, nrm, nrm[0] + nrm[1] > 0))
            for i, sg in enumerate(segs):
                if sg is None or not sg[3]:
                    continue
                p, q, nrm, _v = sg
                prev, nxt = segs[i - 1], segs[(i + 1) % n]

                def bend(u, v):
                    return abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))
                start = prev is None or not prev[3] or bend(prev[2], nrm) > math.radians(28)
                end = nxt is None or not nxt[3]
                depth = p[0] + p[1] + q[0] + q[1]
                quad = [(p[0], p[1], self.z0), (q[0], q[1], self.z0),
                        (q[0], q[1], self.z1), (p[0], p[1], self.z1)]
                out.append((depth, quad, shade(col, nrm), start, end))
        return out


class Picture(object):
    def __init__(self, w=W, h=H, ss=SS, lw=0.9):
        self.w, self.h = w, h
        self.ss, self.lw = ss, lw
        self.img = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.scale, self.off = 1.0, (0.0, 0.0)

    def fit(self, groups, box):
        """Scale so every solid of ``groups`` fits box (x0, y0, x1, y1) px."""
        pts = []
        for g in groups:
            for s in g:
                for p in s.outer:
                    pts.append(proj(p[0], p[1], s.z0))
                    pts.append(proj(p[0], p[1], s.z1))
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        k = min((box[2] - box[0]) / (max(xs) - min(xs)), (box[3] - box[1]) / (max(ys) - min(ys)))
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        bx, by = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        self.scale = k
        self.off = (bx - cx * k, by + cy * k)

    def S(self, p3):
        x, y = proj(*p3)
        return ((self.off[0] + x * self.scale) * self.ss, (self.off[1] - y * self.scale) * self.ss)

    def group(self, solids):
        """Draw solids that sit side by side: walls far to near, then tops."""
        lw = max(1, int(round(self.ss * self.lw)))
        walls = []
        for s in solids:
            walls.extend(s.walls())
        walls.sort(key=lambda w: w[0])          # far (small x + y) first
        for _d, quad, col, start, end in walls:
            poly = [self.S(p) for p in quad]
            self.d.polygon(poly, fill=col)
            self.d.line([poly[0], poly[1]], fill=EDGE, width=lw)
            if start:
                self.d.line([poly[0], poly[3]], fill=EDGE, width=lw)
            if end:
                self.d.line([poly[1], poly[2]], fill=EDGE, width=lw)
        for s in solids:
            mask = Image.new('L', self.img.size, 0)
            md = ImageDraw.Draw(mask)
            md.polygon([self.S((p[0], p[1], s.z1)) for p in s.outer], fill=255)
            for h in s.holes:
                md.polygon([self.S((p[0], p[1], s.z1)) for p in h], fill=0)
            self.img.paste(Image.new('RGBA', self.img.size, s.top + (255,)), (0, 0), mask)
            for loop in [s.outer] + s.holes:
                poly = [self.S((p[0], p[1], s.z1)) for p in loop]
                self.d.line(poly + [poly[0]], fill=EDGE, width=lw, joint='curve')

    def done(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


def pts(loop, tol=0.05):
    return S.loop_points(loop, tol)


def circle(c, r, tol=0.05):
    return pts([S.Circle(c, r)], tol)


def dense(points, step):
    """The closed polyline with no piece longer than ``step``."""
    out = []
    n = len(points)
    for i in range(n):
        p, q = points[i], points[(i + 1) % n]
        k = max(1, int(math.ceil(math.hypot(q[0] - p[0], q[1] - p[1]) / step)))
        out.extend((p[0] + (q[0] - p[0]) * j / k, p[1] + (q[1] - p[1]) * j / k) for j in range(k))
    return out


def moved(points, dx, dy=0.0):
    return [(p[0] + dx, p[1] + dy) for p in points]


# -------------------------------------------------------------- the pictures
def two_up(before, after):
    """Before on the left, after on the right, as in Fusion's own clips."""
    pic = Picture()
    pic.fit([before], (4, 8, 148, 162))
    s_left, o_left = pic.scale, pic.off
    pic.fit([after], (152, 8, 296, 162))
    k = min(s_left, pic.scale)
    for g, box in ((before, (4, 8, 148, 162)), (after, (152, 8, 296, 162))):
        pic.fit([g], box)
        pic.scale = k
        # re-centre at the common scale
        allp = [proj(p[0], p[1], z) for s in g for p in s.outer for z in (s.z0, s.z1)]
        xs, ys = [p[0] for p in allp], [p[1] for p in allp]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        pic.off = ((box[0] + box[2]) / 2 - cx * k, (box[1] + box[3]) / 2 + cy * k)
        pic.group(g)
    del o_left
    return pic.done()


def autopocket_clip():
    from pocketing import engine
    import sample_plates as SPL
    outer = SPL.rounded_rect(0, 0, 7.0, 5.0, 0.5)
    holes = [SPL.circle((2.2, 2.5), 0.7)]
    for x in (0.5, 6.5):
        for y in (0.5, 4.5):
            holes.append(SPL.circle((x, y), 0.2))
    holes.append(SPL.circle((5.2, 2.5), 0.2))
    s = engine.Settings(style='triangles', size=1.7, rib=0.26, border=0.38, boss=0.25,
                        corner_radius=0.1, min_pocket=0.35)
    res = engine.generate(outer, holes, s)
    o = engine.loop_points(outer)
    hs = [engine.loop_points(h) for h in holes]
    pk = [list(p) for p in res.polys]
    t = 0.55
    before = [rot_solid(Solid(o, hs, 0, t), -0.35)]
    after = [rot_solid(Solid(o, hs + pk, 0, t, hole_walls=[None] * len(hs) + [BLUE_WALL] * len(pk)),
                       -0.35)]
    # pocket floors seen through: none (through pockets); blue walls show the cut
    return two_up(before, after)


def autopocket_scene(icon=True):
    """A slim plate after Auto Pocket: four truss pockets round a centre
    hole, cut by the real pocketing engine."""
    from pocketing import engine
    import sample_plates as SPL
    a = 4.0
    outer = SPL.rounded_rect(0, 0, a, a, 0.5)
    holes = [SPL.circle((a / 2, a / 2), 0.5)]
    s = engine.Settings(style='truss', size=2.5, rib=0.36, border=0.4, boss=0.36,
                        corner_radius=0.12, min_pocket=0.3)
    res = engine.generate(outer, holes, s)
    hs = [engine.loop_points(h) for h in holes] + [list(p) for p in res.polys]
    return [[Solid(engine.loop_points(outer), hs, 0, 0.38, BLUE_TOP, BLUE_WALL)]]


def spacer_scene(icon=True):
    """Spacer Generator: a spacer on a REX shaft, standing on a plate; in the
    tooltip a second plate on top shows the gap it fills."""
    t, ro, ri = 3.0, 7.0, 4.1
    L = 14.0 if icon else 30.0
    w = 30.0 if icon else 36.0
    plate = Solid(_rounded_rect(-w / 2, -w / 2, w / 2, w / 2, 3.0), [shaft('rex8')], 0.0, t,
                  GREY_TOP, GREY_WALL)
    tube = Solid(circle((0.0, 0.0), ro, 0.02), [circle((0.0, 0.0), ri, 0.02)], t, t + L,
                 BLUE_TOP, BLUE_WALL)
    solids = [plate, tube]
    z = t + L
    if not icon:
        solids.append(Solid(_rounded_rect(-w / 2, -9.0, w / 2, 9.0, 3.0), [shaft('rex8')],
                            z, z + t, GREY_TOP, GREY_WALL))
        z += t
    # only the shaft above the spacer (or the top plate) shows
    solids.append(Solid(shaft('rex8'), [], z, z + (6.0 if icon else 8.0), GREY_TOP, GREY_WALL))
    return [[rot_solid(x, 0.3)] for x in solids]


def standoff_scene(icon=True):
    """Standoff Generator: goBILDA REX standoffs standing on a plate's holes
    (one in the icon, four in the tooltip), the M4 tapped hole on top."""
    t = 3.0
    if icon:
        w, spots, L = 26.0, [(0.0, 0.0)], 18.0
    else:
        w, spots, L = 40.0, [(-12.0, -12.0), (12.0, -12.0), (-12.0, 12.0), (12.0, 12.0)], 24.0
    holes = [circle(c, 2.1, 0.02) for c in spots]
    if not icon:
        holes.append(circle((0.0, 0.0), 7.0, 0.02))
    plate = Solid(_rounded_rect(-w / 2, -w / 2, w / 2, w / 2, 3.0), holes, 0.0, t,
                  GREY_TOP, GREY_WALL)
    out = pts(SO.outline('rex8'), 0.02)
    posts = [Solid(moved(out, *c), [] if icon else [circle(c, SO.TAP_DRILL / 2, 0.02)], t, t + L,
                   BLUE_TOP, BLUE_WALL) for c in spots]
    # far ones first, so the near ones are drawn over them
    posts.sort(key=lambda s_: -(s_.outer[0][0] + s_.outer[0][1]))
    return [[rot_solid(plate, 0.3)]] + [[rot_solid(x, 0.3)] for x in posts]


def _rounded_rect(x0, y0, x1, y1, r, n=8):
    """Corner points of a rectangle with rounded corners."""
    pts_ = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -math.pi / 2), (x1 - r, y1 - r, 0.0),
                       (x0 + r, y1 - r, math.pi / 2), (x0 + r, y0 + r, math.pi)):
        for i in range(n + 1):
            a = a0 + (math.pi / 2) * i / n
            pts_.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts_


def _edge_width(size, ss):
    """The outline of the flat icons: in Fusion (toolbar icons and tooltip
    pictures, up to 140 px) as drawn for it; in the docs' big pictures as
    thin as the 3D parts' edges there (1 px), not grown with the picture."""
    if size < 200:
        return max(1, int(round(0.95 * size * ss / 32.0)))
    return ss


def import_symbol(w, h, size=None, at=None):
    """Part Import: a generic import sign, a down arrow going into a tray,
    flat, in the blue and dark edge of the other icons. size is the side of
    the 32-unit square it is drawn in (default: fits w x h), at its top-left
    corner (default: centred)."""
    from PIL import Image, ImageDraw
    ss = 8
    size = size or min(w, h)
    ox, oy = at if at is not None else ((w - size) / 2.0, (h - size) / 2.0)
    k = size * ss / 32.0
    img = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda pts_: [((ox * ss) + x * k, (oy * ss) + y * k) for x, y in pts_]  # noqa: E731
    lw = _edge_width(size, ss)
    edge = EDGE + (255,)
    # the tray: a floor with two raised sides, open in the middle for the arrow
    tray = [(2.5, 17.0), (9.5, 17.0), (9.5, 22.5), (22.5, 22.5), (22.5, 17.0), (29.5, 17.0),
            (29.5, 26.0), (28.0, 29.0), (4.0, 29.0), (2.5, 26.0)]
    d.polygon(P(tray), fill=BLUE_WALL + (255,))
    d.polygon(P([(2.5, 17.0), (9.5, 17.0), (9.5, 22.5), (22.5, 22.5), (22.5, 17.0),
                 (29.5, 17.0), (29.5, 19.0), (24.5, 19.0), (24.5, 24.5), (7.5, 24.5),
                 (7.5, 19.0), (2.5, 19.0)]), fill=BLUE_TOP + (255,))     # the lit top edges
    d.line(P(tray + [tray[0]]), fill=edge, width=lw, joint='curve')
    # the arrow, coming down into it
    arrow = [(13.0, 1.5), (19.0, 1.5), (19.0, 10.5), (25.0, 10.5), (16.0, 20.5), (7.0, 10.5),
             (13.0, 10.5)]
    d.polygon(P(arrow), fill=BLUE_TOP + (255,))
    d.polygon(P([(19.0, 1.5), (19.0, 10.5), (25.0, 10.5), (16.0, 20.5), (16.0, 1.5)]),
              fill=BLUE_WALL + (255,))                                    # the shaded half
    d.line(P(arrow + [arrow[0]]), fill=edge, width=lw, joint='curve')
    return img.resize((w, h), Image.LANCZOS)


def _bold_font(px):
    from PIL import ImageFont
    for path in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
                 '/Library/Fonts/Arial Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf'):
        try:
            return ImageFont.truetype(path, px)
        except (IOError, OSError):
            pass
    return ImageFont.load_default()


def export_symbol(w, h, text, size=None, at=None):
    """DXF Export and 3D Print Export: the import sign turned round, an
    arrow going up out of the tray, with what it writes (``text``, e.g.
    "DXF") under it. Same blue and edge as ``import_symbol``."""
    from PIL import Image, ImageDraw
    ss = 8
    size = size or min(w, h)
    ox, oy = at if at is not None else ((w - size) / 2.0, (h - size) / 2.0)
    k = size * ss / 32.0
    img = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda pts_: [((ox * ss) + x * k, (oy * ss) + y * k) for x, y in pts_]  # noqa: E731
    lw = _edge_width(size, ss)
    edge = EDGE + (255,)
    # the tray, as in the import sign but higher, to leave room for the text
    tray = [(2.5, 10.0), (9.5, 10.0), (9.5, 15.0), (22.5, 15.0), (22.5, 10.0), (29.5, 10.0),
            (29.5, 18.0), (28.0, 20.5), (4.0, 20.5), (2.5, 18.0)]
    d.polygon(P(tray), fill=BLUE_WALL + (255,))
    d.polygon(P([(2.5, 10.0), (9.5, 10.0), (9.5, 15.0), (22.5, 15.0), (22.5, 10.0),
                 (29.5, 10.0), (29.5, 11.8), (24.5, 11.8), (24.5, 16.8), (7.5, 16.8),
                 (7.5, 11.8), (2.5, 11.8)]), fill=BLUE_TOP + (255,))     # the lit top edges
    d.line(P(tray + [tray[0]]), fill=edge, width=lw, joint='curve')
    # the arrow, going up out of it
    arrow = [(16.0, 0.8), (24.5, 8.6), (19.0, 8.6), (19.0, 14.0), (13.0, 14.0), (13.0, 8.6),
             (7.5, 8.6)]
    d.polygon(P(arrow), fill=BLUE_TOP + (255,))
    d.polygon(P([(16.0, 0.8), (24.5, 8.6), (19.0, 8.6), (19.0, 14.0), (16.0, 14.0)]),
              fill=BLUE_WALL + (255,))                                    # the shaded half
    d.line(P(arrow + [arrow[0]]), fill=edge, width=lw, joint='curve')
    # the text, the same size for every tool (sized so "DXF" fills the width)
    px = int(16 * k)
    while px > 4:
        f = _bold_font(px)
        l, t, r, b = d.textbbox((0, 0), 'DXF', font=f)
        if r - l <= 25.0 * k and b - t <= 8.6 * k:
            break
        px -= 2
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    cx, cy = P([(16.0, 26.6)])[0]
    d.text((cx - (l + r) / 2.0, cy - (t + b) / 2.0), text, font=f, fill=edge)
    return img.resize((w, h), Image.LANCZOS)


def _symbol_clip(sym):
    from PIL import Image
    img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    im = sym(W, H, 140)
    img.paste(im, (0, 0), im)
    return img


def buylist_symbol(w, h, size=None, at=None):
    """Buy List: a clipboard with a checked list, flat, in the other icons'
    blue and dark edge (see ``import_symbol``)."""
    from PIL import Image, ImageDraw
    ss = 8
    size = size or min(w, h)
    ox, oy = at if at is not None else ((w - size) / 2.0, (h - size) / 2.0)
    k = size * ss / 32.0
    img = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda x, y: ((ox * ss) + x * k, (oy * ss) + y * k)  # noqa: E731
    lw = _edge_width(size, ss)
    edge = EDGE + (255,)
    # the board, and its paper
    d.rounded_rectangle([P(4.5, 3.5), P(27.5, 30.5)], radius=2.2 * k, fill=BLUE_WALL + (255,),
                        outline=edge, width=lw)
    d.rectangle([P(7.5, 6.5), P(24.5, 27.5)], fill=(255, 255, 255, 255), outline=edge, width=lw)
    # the clip
    d.rounded_rectangle([P(11.0, 1.5), P(21.0, 6.5)], radius=1.2 * k, fill=BLUE_TOP + (255,),
                        outline=edge, width=lw)
    # three lines, each ticked
    for y in (11.5, 17.0, 22.5):
        d.line([P(10.0, y), P(11.6, y + 1.6), P(14.2, y - 1.6)], fill=BLUE_WALL + (255,),
               width=int(round(1.5 * k)), joint='curve')
        if size < 200:                    # in Fusion
            d.line([P(16.0, y), P(22.0, y)], fill=edge, width=int(round(1.4 * k)))
        else:                             # the docs: grey, not to stand out
            d.line([P(16.0, y), P(22.0, y)], fill=(120, 128, 140, 255), width=int(round(1.2 * k)))
    return img.resize((w, h), Image.LANCZOS)


def buylist_clip():
    from PIL import Image
    img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    sym = buylist_symbol(W, H, size=140)
    img.paste(sym, (0, 0), sym)
    return img


def rot_solid(s, ang):
    r = lambda p: S.rot(p, ang)
    out = Solid([r(p) for p in s.outer], [], s.z0, s.z1, s.top, s.wall)
    out.holes = [[r(p) for p in h] for h in s.holes]
    out.hole_walls = s.hole_walls
    return out


def shaft(key='rex8', at=(0.0, 0.0), dia=14.0):
    return moved(pts(BO.shaft_loop(key, dia), 0.02), at[0], at[1])


def mount_holes(at=(0.0, 0.0)):
    return [moved(pts(lp, 0.02), at[0], at[1]) for lp in BO.pattern_loops('gb16')]


# Each scene returns the groups of solids to draw, in order (a group is drawn
# walls far to near, then tops). ``icon`` asks for a plainer version that
# still reads at 16-32 px: fewer, bigger teeth and no small holes.
def gear_scene(icon=False):
    if icon:
        g1, g2, t, ang = GR.Gear(8, 1.0), GR.Gear(12, 1.0), 2.6, -0.45
    else:
        g1, g2, t, ang = GR.Gear(18, 1.0), GR.Gear(30, 1.0), 6.0, -0.5
    a = GR.center_distance(g1, g2)
    l1 = pts(g1.profile(), 0.02)
    l2 = moved(pts(S.rotate_loop(g2.profile(), GR.mate_phase(g2)), 0.02), a)
    if icon:
        h1, h2 = [circle((0, 0), 1.3)], [circle((a, 0), 2.0)]
    else:
        h1, h2 = [shaft('rex8')], [shaft('rex8', (a, 0))]
    sol = [Solid(l1, h1, 0, t, BLUE_TOP, BLUE_WALL), Solid(l2, h2, 0, t, BLUE_TOP, BLUE_WALL)]
    return [[rot_solid(x, ang) for x in sol]]


def pulley_scene(icon=False):
    """A flanged timing pulley standing on its axis: flange, teeth, flange."""
    if icon:
        prof, n, width, fl, rim = TM.BY_KEY['htd5'], 12, 9.0, 1.6, 2.6
    else:
        prof, n, width, fl, rim = TM.BY_KEY['gt2'], 20, 6.0, 1.0, 1.2
    teeth = pts(TM.pulley_profile(prof, n, 0.0, 0.0), 0.02)
    bore = circle((0, 0), 3.2) if icon else shaft('rex8')
    rf = TM.outer_radius(prof, n) + rim
    out = [[Solid(circle((0, 0), rf), [bore], 0, fl, BLUE_TOP, BLUE_WALL)],
           [Solid(teeth, [bore], fl, fl + width, BLUE_TOP, BLUE_WALL)],
           [Solid(circle((0, 0), rf), [bore], fl + width, 2 * fl + width, BLUE_TOP, BLUE_WALL)]]
    return out


def belt_scene(icon=False):
    if icon:
        prof, n1, n2, bt, t, ang = TM.BY_KEY['htd5'], 10, 14, 34, 11.0, -0.55
    else:
        prof, n1, n2, bt, t, ang = TM.BY_KEY['gt2'], 16, 30, 76, 6.0, -0.55
    outer, inner, C, ph1, ph2 = DR.belt_loops(prof, n1, n2, bt, True)
    p1 = pts(TM.pulley_profile(prof, n1, 0.0, ph1), 0.03)
    p2 = moved(pts(TM.pulley_profile(prof, n2, 0.0, ph2), 0.03), C)
    # short wall pieces, so the far-to-near order is right along the
    # straight spans (the teeth behind the near span stay hidden)
    belt = Solid(dense(pts(outer, 0.03), 0.5), [dense(pts(inner, 0.03), 0.5)], 0.0, t,
                 BLUE_TOP, BLUE_WALL)
    # the 16T GT2 pulley is too small for an 8 mm REX bore: 5 mm hex
    b1 = circle((0, 0), 2.5) if icon else shaft('hex5')
    b2 = circle((C, 0), 3.5) if icon else shaft('rex8', (C, 0))
    pul = [Solid(p1, [b1], -1.0, t + 0.8), Solid(p2, [b2], -1.0, t + 0.8)]
    # one group: walls far to near, so the belt hides the pulleys behind it
    # and the pulleys hide the far side of the belt; tops last
    return [[rot_solid(x, ang) for x in [belt] + pul]]


def sprocket_solid(ch, n, x, phase, t, top, wall, holes):
    teeth = moved(pts(S.rotate_loop(SP.sprocket_profile(ch, n, 0.05), phase), 0.02), x)
    return Solid(teeth, holes, 0.0, t, top, wall)


def sprocket_scene(icon=False):
    ch = SP.BY_KEY['05b']
    if icon:
        n, t = 10, 3.2
        holes = [shaft('rex8')]
    else:
        n, t = 18, 2.6
        holes = [shaft('round', dia=14.0)] + mount_holes()
    return [[sprocket_solid(ch, n, 0.0, 0.0, t, BLUE_TOP, BLUE_WALL, holes)]]


def chain_scene(icon=False):
    ch = SP.BY_KEY['05b']
    n1, n2, L = (7, 7, 16) if icon else (12, 20, 42)
    C, a, b, R = SP.chain_layout(ch, n1, n2, L)
    t = 2.6
    zc = t / 2.0
    s1 = sprocket_solid(ch, n1, 0.0, a, t, GREY_TOP, GREY_WALL, [shaft('rex8')])
    s2 = sprocket_solid(ch, n2, C, b, t, GREY_TOP, GREY_WALL,
                        [shaft('rex8', (C, 0))] if icon else
                        [shaft('round', (C, 0))] + mount_holes((C, 0)))
    z_roll = zc - ch.inner / 2.0
    pt = ch.plate_t * (1.6 if icon else 1.0)
    top_z = z_roll + ch.inner
    def plates(first, z0):
        return [Solid(pts(SP.link_plate(ch, R[i], R[(i + 1) % L]), 0.02), [], z0, z0 + pt,
                      BLUE_TOP, BLUE_WALL) for i in range(first, L, 2)]
    # bottom outer and inner plates, then the sprockets and rollers between
    # the plates, then the top inner and outer plates
    groups = [plates(1, z_roll - 2 * pt), plates(0, z_roll - pt),
              [s1, s2] + [Solid(circle(c, ch.roller / 2.0, 0.02), [], z_roll, top_z,
                                GREY_TOP, GREY_WALL) for c in R],
              plates(0, top_z), plates(1, top_z + pt)]
    if not icon:
        groups.append([Solid(circle(c, ch.pin / 2.0, 0.02), [], top_z + 2 * pt, top_z + 2 * pt + 0.3,
                             GREY_TOP, GREY_WALL) for c in R])
    ang = -0.55
    return [[rot_solid(x, ang) for x in g] for g in groups]


def render(groups, w, h, box, ss=SS, lw=0.9):
    pic = Picture(w, h, ss, lw)
    pic.fit(groups, box)
    for g in groups:
        pic.group(g)
    return pic.done()


def clip(scene):
    return lambda: render(scene(False), W, H, (12, 8, 288, 162))


gears_clip = clip(gear_scene)
pulleys_clip = lambda: render(pulley_scene(False), W, H, (60, 8, 240, 162))  # noqa: E731
belts_clip = clip(belt_scene)
sprockets_clip = lambda: render(sprocket_scene(False), W, H, (55, 10, 245, 160))  # noqa: E731
chains_clip = clip(chain_scene)
spacers_clip = lambda: render(spacer_scene(False), W, H, (60, 8, 240, 162))  # noqa: E731
standoffs_clip = lambda: render(standoff_scene(False), W, H, (50, 6, 250, 164))  # noqa: E731


def import_clip():
    from PIL import Image
    img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    sym = import_symbol(W, H, size=140)
    img.paste(sym, (0, 0), sym)
    return img


CLIPS = {
    'AutoPocket': autopocket_clip,
    'FTCGears': gears_clip,
    'FTCPulleys': pulleys_clip,
    'FTCBelts': belts_clip,
    'FTCSprockets': sprockets_clip,
    'FTCChains': chains_clip,
    'FTCSpacers': spacers_clip,
    'FTCStandoffs': standoffs_clip,
    'FTCExportDXF': lambda: _symbol_clip(lambda w, h, size: export_symbol(w, h, 'DXF', size)),
    'FTCExport3D': lambda: _symbol_clip(lambda w, h, size: export_symbol(w, h, '3D', size)),
    'FTCPartImport': import_clip,
    'FTCBuyList': buylist_clip,
}


def main(names=None):
    for name, fn in CLIPS.items():
        if names and name not in names:
            continue
        out = os.path.join(ROOT, 'src', name, 'resources', 'toolclip.png')
        fn().save(out)
        print('wrote', os.path.relpath(out, ROOT))


if __name__ == '__main__':
    main(sys.argv[1:])
