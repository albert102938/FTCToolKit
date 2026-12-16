"""Sample plates (in cm) used by the offline preview and tests."""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'AutoPocket'))

from pocketing.engine import Piece  # noqa: E402
from pocketing import geom as G  # noqa: E402

TOL = 0.0005


def line(a, b):
    return Piece('line', [a, b])


def arc(c, r, a0, a1):
    pts = G.arc_points(c, r, a0, a1 - a0, TOL)
    return Piece('arc', pts, c, r)


def circle(c, r):
    pts = G.circle_poly(c, r, TOL) + [None]
    pts[-1] = pts[0]
    return [Piece('circle', pts, c, r)]


def rounded_rect(x0, y0, x1, y1, r):
    h = math.pi / 2
    return [
        line((x0 + r, y0), (x1 - r, y0)),
        arc((x1 - r, y0 + r), r, -h, 0),
        line((x1, y0 + r), (x1, y1 - r)),
        arc((x1 - r, y1 - r), r, 0, h),
        line((x1 - r, y1), (x0 + r, y1)),
        arc((x0 + r, y1 - r), r, h, 2 * h),
        line((x0, y1 - r), (x0, y0 + r)),
        arc((x0 + r, y0 + r), r, 2 * h, 3 * h),
    ]


def polygon(pts):
    return [line(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]


def gearbox_plate():
    """Roughly the gearbox side plate from the reference photo (10 x 10 cm)."""
    outer = rounded_rect(0, 0, 10, 10, 0.6)
    holes = [circle((5, 6.3), 1.1), circle((5, 3.7), 1.1)]
    for x in (0.7, 9.3):
        for y in (0.7, 3.5, 6.5, 9.3):
            holes.append(circle((x, y), 0.25))
    for x in (3.5, 6.5):
        holes.append(circle((x, 0.7), 0.25))
        holes.append(circle((x, 9.3), 0.25))
    return outer, holes


def chassis_rail():
    """A long FTC drivetrain side plate with bearing holes and bolt rows."""
    outer = polygon([(0, 0), (38, 0), (38, 9), (31, 9), (27, 13), (5, 13), (0, 9)])
    holes = []
    for x in (5, 19, 33):
        holes.append(circle((x, 4.5), 0.95))
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            holes.append(circle((x + 1.6 * math.cos(a), 4.5 + 1.6 * math.sin(a)), 0.2))
    for x in range(2, 38, 4):
        holes.append(circle((x + 0.5, 0.6), 0.2))
    slot = [line((12, 9.5), (16, 9.5)), arc((16, 10.0), 0.5, -math.pi / 2, math.pi / 2),
            line((16, 10.5), (12, 10.5)), arc((12, 10.0), 0.5, math.pi / 2, 3 * math.pi / 2)]
    holes.append(slot)
    return outer, holes


def round_plate():
    outer = circle((0, 0), 8)
    holes = [circle((0, 0), 1.5)]
    for k in range(6):
        a = k * math.pi / 3
        holes.append(circle((6.5 * math.cos(a), 6.5 * math.sin(a)), 0.25))
    return outer, holes


def side_plate():
    """Large FTC side plate with a notch, a 14 mm bearing and many bolt holes
    (roughly the plate from the user's screenshot, ~35 x 21 cm)."""
    outer = polygon([(0, 2.0), (33, 0), (33, 13.0), (21, 21.0), (9.5, 21.0),
                     (9.5, 15.2), (7.5, 14.2), (6.0, 15.8), (0, 15.0)])
    holes = [circle((2.6, 11.6), 0.7)]
    for x, y in ((0.6, 14.4), (0.6, 2.6), (9.0, 14.6), (10.2, 20.4), (20.5, 20.4),
                 (32.4, 12.3), (32.4, 0.9), (2.6, 3.2), (16.2, 19.0), (11.0, 13.5),
                 (17.5, 10.0), (24.6, 9.8), (26.5, 17.5), (29.8, 3.2), (31.3, 2.6),
                 (31.3, 3.8), (5.8, 4.2), (16.0, 1.8), (24.0, 1.4), (13.4, 6.2),
                 (20.0, 6.8), (8.7, 11.2), (19.2, 17.3), (7.3, 2.1), (12.3, 1.9)):
        holes.append(circle((x, y), 0.2))
    return outer, holes


def ftc_side_plate():
    """Replica of the side plate in the user's second screenshot (35.7 px/cm)."""
    k = 35.7

    def q(px, py):
        return ((px - 55) / k, (738 - py) / k)
    outer = polygon([q(*p) for p in (
        (55, 738), (1225, 738), (1225, 355), (625, 15), (380, 15), (380, 228),
        (355, 238), (372, 308), (242, 357), (205, 293), (55, 345))])
    holes = [circle(q(127, 403), 25 / k)]
    for px, py in ((402, 38), (372, 250), (383, 286), (205, 312), (218, 347), (68, 400),
                   (402, 362), (510, 443), (253, 562), (87, 562), (186, 655), (98, 655),
                   (199, 712), (68, 712), (567, 584), (714, 584), (640, 712), (493, 712),
                   (788, 712), (771, 443), (873, 363), (894, 275), (957, 312), (1119, 317),
                   (1119, 371), (1212, 400), (1027, 562), (1093, 655), (1182, 655),
                   (1081, 712), (1212, 712)):
        holes.append(circle(q(px, py), 0.2))
    return outer, holes


def rounded_polygon(pts, r):
    """CCW polygon with every corner filleted (convex and concave)."""
    n = len(pts)
    out = []
    corners = []
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        d1 = G.norm(G.sub(b, a))
        d2 = G.norm(G.sub(c, b))
        turn = math.atan2(G.cross(d1, d2), G.dot(d1, d2))
        # smaller fillet where the edges are too short for the full radius
        room = 0.45 * min(G.dist(a, b), G.dist(b, c))
        rr = min(r, room / max(1e-9, math.tan(abs(turn) / 2)))
        k = rr * math.tan(abs(turn) / 2)
        p1 = G.sub(b, G.mul(d1, k))
        p2 = G.add(b, G.mul(d2, k))
        side = G.left_normal(d1) if turn > 0 else G.mul(G.left_normal(d1), -1)
        cen = G.add(p1, G.mul(side, rr))
        a0 = math.atan2(p1[1] - cen[1], p1[0] - cen[0])
        corners.append((p1, p2, cen, a0, turn, rr))
    for i in range(n):
        p1, p2, cen, a0, turn, rr = corners[i]
        pts_arc = G.arc_points(cen, rr, a0, turn, TOL)
        out.append(Piece('arc', pts_arc, cen, rr))
        out.append(line(p2, corners[(i + 1) % n][0]))
    return out


def ftc_round_plate():
    """The replica plate with 5 mm rounded corners."""
    outer, holes = ftc_side_plate()
    pts = [pc.pts[0] for pc in outer]
    return rounded_polygon(pts, 0.5), holes


PLATES = {
    'gearbox': gearbox_plate,
    'rail': chassis_rail,
    'round': round_plate,
    'side': side_plate,
    'ftc': ftc_side_plate,
    'ftc_round': ftc_round_plate,
}


# small and odd parts: every style must still give pockets on them
def _rect(w, h, r, holes):
    return rounded_polygon([(0, 0), (w, 0), (w, h), (0, h)], r), [circle(c, rr) for c, rr in holes]


def _corners(w, h, m=0.6, r=0.2):
    return [((x, y), r) for x in (m, w - m) for y in (m, h - m)]


def _disc():
    holes = [circle((3 + 2.2 * math.cos(a), 3 + 2.2 * math.sin(a)), 0.2) for a in (0, 2.09, 4.19)]
    return [circle((3, 3), 3)[0]], holes + [circle((3, 3), 0.5)]


SMALL_PLATES = {
    'plate106x43': lambda: _rect(10.6, 4.3, 0.3, _corners(10.6, 4.3)),
    'strip100x20': lambda: _rect(10, 2, 0.2, [((0.6, 1), 0.2), ((5, 1), 0.2), ((9.4, 1), 0.2)]),
    'square50': lambda: _rect(5, 5, 0.3, _corners(5, 5)),
    'bearing60': lambda: _rect(6, 6, 0.4, _corners(6, 6) + [((3, 3), 0.7)]),
    'l_bracket': lambda: (rounded_polygon([(0, 0), (8, 0), (8, 2.5), (2.5, 2.5), (2.5, 8), (0, 8)], 0.3),
                          [circle(c, 0.2) for c in ((0.6, 0.6), (7.4, 0.6), (7.4, 1.9), (0.6, 7.4),
                                                    (1.9, 7.4))]),
    'triangle': lambda: (rounded_polygon([(0, 0), (9, 0), (4.5, 7)], 0.4),
                         [circle(c, 0.2) for c in ((1.2, 0.6), (7.8, 0.6), (4.5, 5.8))]),
    'disc60': _disc,
    'no_holes': lambda: _rect(8, 4, 0.3, []),
}
