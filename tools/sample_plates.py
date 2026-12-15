"""Sample plates (in cm) used by the offline preview and tests."""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'AutoPocket'))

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


PLATES = {
    'gearbox': gearbox_plate,
    'rail': chassis_rail,
    'round': round_plate,
}
