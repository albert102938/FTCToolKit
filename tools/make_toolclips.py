"""Tool clip pictures (the picture in a command's hover tooltip) for Auto
Pocket and the FTC add-ins, in the style of Fusion's own: an isometric view
on a transparent background, warm grey stock, the faces the command makes in
blue, thin dark edges. Needs Pillow. Writes resources/toolclip.png in each
add-in; the add-ins set CommandDefinition.toolClipFilename to it.

    python3 tools/make_toolclips.py [AddinName ...]
"""

import math
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'shared'))
sys.path.insert(0, os.path.join(ROOT, 'AutoPocket'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ftccad import drive as DR, gears as GR, shapes as S, sprockets as SP, timing as TM  # noqa: E402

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
        """(depth, quad corners, colour, bottom edge, corner flags) of every
        wall that faces the viewer."""
        out = []
        loops = [(self.outer, self.wall)] + [(h, c or self.wall)
                                             for h, c in zip(self.holes, self.hole_walls)]
        for pts, col in loops:
            n = len(pts)
            for i in range(n):
                p, q = pts[i], pts[(i + 1) % n]
                dx, dy = q[0] - p[0], q[1] - p[1]
                L = math.hypot(dx, dy)
                if L < 1e-12:
                    continue
                nrm = (dy / L, -dx / L)            # outward from the material
                if nrm[0] + nrm[1] <= 0:           # faces away from the viewer
                    continue
                depth = p[0] + p[1] + q[0] + q[1]
                quad = [(p[0], p[1], self.z0), (q[0], q[1], self.z0),
                        (q[0], q[1], self.z1), (p[0], p[1], self.z1)]
                # a sharp corner at p gets a vertical edge line
                r = pts[i - 1]
                ex, ey = p[0] - r[0], p[1] - r[1]
                Le = math.hypot(ex, ey) or 1.0
                turn = abs(math.atan2(ex * dy - ey * dx, ex * dx + ey * dy)) if L else 0
                sharp = turn > math.radians(28) and Le > 1e-9
                out.append((depth, quad, shade(col, nrm), sharp))
        return out


class Picture(object):
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.img = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0))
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
        return ((self.off[0] + x * self.scale) * SS, (self.off[1] - y * self.scale) * SS)

    def group(self, solids):
        """Draw solids that sit side by side: walls far to near, then tops."""
        lw = max(1, int(round(SS * 0.9)))
        walls = []
        for s in solids:
            walls.extend(s.walls())
        walls.sort(key=lambda w: w[0])          # far (small x + y) first
        for _d, quad, col, sharp in walls:
            poly = [self.S(p) for p in quad]
            self.d.polygon(poly, fill=col)
            self.d.line([poly[0], poly[1]], fill=EDGE, width=lw)
            if sharp:
                self.d.line([poly[0], poly[3]], fill=EDGE, width=lw)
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


def gears_clip():
    g1 = GR.Gear(14, 1.0)
    g2 = GR.Gear(24, 1.0)
    a = GR.center_distance(g1, g2)
    t = 6.0
    l1 = pts(g1.profile(), 0.03)
    l2 = moved(pts(S.rotate_loop(g2.profile(), GR.mate_phase(g2)), 0.03), a)
    b1 = circle((0, 0), 2.5)
    b2 = circle((a, 0), 2.5)
    pic = Picture()
    sol = [Solid(l1, [b1], 0, t, BLUE_TOP, BLUE_WALL), Solid(l2, [b2], 0, t, BLUE_TOP, BLUE_WALL)]
    sol = [rot_solid(s, -0.5) for s in sol]
    pic.fit([sol], (20, 10, 280, 160))
    pic.group(sol)
    return pic.done()


def rot_solid(s, ang):
    r = lambda p: S.rot(p, ang)
    out = Solid([r(p) for p in s.outer], [], s.z0, s.z1, s.top, s.wall)
    out.holes = [[r(p) for p in h] for h in s.holes]
    out.hole_walls = s.hole_walls
    return out


def pulley_stack(prof, n, x=0.0, y=0.0, z0=0.0, width=6.0, flange=True, colour='blue'):
    top, wall = (BLUE_TOP, BLUE_WALL) if colour == 'blue' else (GREY_TOP, GREY_WALL)
    teeth = moved(pts(TM.pulley_profile(prof, n, 0.0, 0.0), 0.02), x, y)
    bore = circle((x, y), 2.5)
    rf = TM.outer_radius(prof, n) + 1.2
    out = []
    z = z0
    if flange:
        out.append([Solid(circle((x, y), rf), [bore], z, z + 1.0, top, wall)])
        z += 1.0
    out.append([Solid(teeth, [bore], z, z + width, top, wall)])
    z += width
    if flange:
        out.append([Solid(circle((x, y), rf), [bore], z, z + 1.0, top, wall)])
    return out


def pulleys_clip():
    prof = TM.BY_KEY['gt2']
    stacks = pulley_stack(prof, 20, width=6.0)
    pic = Picture()
    pic.fit(stacks, (60, 8, 240, 162))
    for g in stacks:
        pic.group(g)
    return pic.done()


def belts_clip():
    prof = TM.BY_KEY['gt2']
    n1, n2, bt = 16, 30, 76
    outer, inner, C, ph1, ph2 = DR.belt_loops(prof, n1, n2, bt, True)
    t = 6.0
    p1 = pts(TM.pulley_profile(prof, n1, 0.0, ph1), 0.03)
    p2 = moved(pts(TM.pulley_profile(prof, n2, 0.0, ph2), 0.03), C)
    belt = Solid(pts(outer, 0.03), [pts(inner, 0.03)], 0.0, t, BLUE_TOP, BLUE_WALL)
    pul = [Solid(p1, [circle((0, 0), 2.5)], -1.0, t + 0.6),
           Solid(p2, [circle((C, 0), 2.5)], -1.0, t + 0.6)]
    ang = -0.55
    sol = [rot_solid(s, ang) for s in [belt] + pul]
    pic = Picture()
    pic.fit([sol], (12, 10, 288, 160))
    # belt first (it is lower), pulleys standing a little proud of it
    pic.group(sol[:1])
    pic.group(sol[1:])
    return pic.done()


def sprocket_solids(ch, n, x, phase, t, top, wall, pattern=True):
    teeth = moved(pts(S.rotate_loop(SP.sprocket_profile(ch, n, 0.05), phase), 0.02), x)
    holes = [circle((x, 0), 7.0)]
    if pattern:
        holes += [circle((x + 8 * math.cos(a), 8 * math.sin(a)), 2.15)
                  for a in (0, math.pi / 2, math.pi, 1.5 * math.pi)]
    return Solid(teeth, holes, 0.0, t, top, wall)


def sprockets_clip():
    ch = SP.BY_KEY['25']
    t = 2.8
    s = sprocket_solids(ch, 22, 0.0, 0.0, t, BLUE_TOP, BLUE_WALL)
    pic = Picture()
    pic.fit([[s]], (55, 12, 245, 158))
    pic.group([s])
    return pic.done()


def chains_clip():
    ch = SP.BY_KEY['25']
    n1, n2, L = 12, 20, 42
    C, a, b, R = SP.chain_layout(ch, n1, n2, L)
    t = 2.8
    zc = t / 2.0
    s1 = sprocket_solids(ch, n1, 0.0, a, t, GREY_TOP, GREY_WALL, pattern=False)
    s2 = sprocket_solids(ch, n2, C, b, t, GREY_TOP, GREY_WALL)
    s1.holes = [circle((0, 0), 2.5)]
    s1.hole_walls = [None]
    z_roll = zc - ch.inner / 2.0
    pt = ch.plate_t
    rollers = [Solid(circle(c, ch.roller / 2.0, 0.02), [], z_roll, z_roll + ch.inner,
                     GREY_TOP, GREY_WALL) for c in R]
    inner = [Solid(pts(SP.link_plate(ch, R[i], R[(i + 1) % L]), 0.02), [], z_roll + ch.inner,
                   z_roll + ch.inner + pt, BLUE_TOP, BLUE_WALL) for i in range(0, L, 2)]
    outer = [Solid(pts(SP.link_plate(ch, R[i], R[(i + 1) % L]), 0.02), [], z_roll + ch.inner + pt,
                   z_roll + ch.inner + 2 * pt, BLUE_TOP, BLUE_WALL) for i in range(1, L, 2)]
    pins = [Solid(circle(c, ch.pin / 2.0, 0.02), [], z_roll + ch.inner + 2 * pt,
                  z_roll + ch.inner + 2 * pt + 0.3, GREY_TOP, GREY_WALL) for c in R]
    ang = -0.55
    groups = [[s1, s2], rollers, inner, outer, pins]
    groups = [[rot_solid(s, ang) for s in g] for g in groups]
    pic = Picture()
    pic.fit(groups, (10, 12, 290, 158))
    for g in groups:
        pic.group(g)
    return pic.done()


CLIPS = {
    'AutoPocket': autopocket_clip,
    'FTCGears': gears_clip,
    'FTCPulleys': pulleys_clip,
    'FTCBelts': belts_clip,
    'FTCSprockets': sprockets_clip,
    'FTCChains': chains_clip,
}


def main(names=None):
    for name, fn in CLIPS.items():
        if names and name not in names:
            continue
        out = os.path.join(ROOT, name, 'resources', 'toolclip.png')
        fn().save(out)
        print('wrote', os.path.relpath(out, ROOT))


if __name__ == '__main__':
    main(sys.argv[1:])
