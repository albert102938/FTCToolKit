"""Shaft bores, centred on the origin (millimetres).

``size`` is the diameter (round, D) or the width across flats (hex,
rounded hex); ``size2`` is the width across the flat of a D bore or the
corner diameter of a rounded hex. ``clearance`` is added on every side.
"""

import math

from . import shapes as S

TYPES = [
    ('none', 'None'),
    ('round', 'Round'),
    ('hex', 'Hex'),
    ('rhex', 'Rounded hex'),
    ('d', 'D shaft'),
]
# (type, size, size2) quick presets for common FTC shafts
PRESETS = [
    ('custom', 'Custom', None),
    ('hex5', '5 mm hex', ('hex', 5.0, 0.0)),
    ('round8', '8 mm round', ('round', 8.0, 0.0)),
    ('d6', '6 mm D', ('d', 6.0, 5.5)),
    ('hex12', '1/2 in hex', ('hex', 12.7, 0.0)),
    ('bearing', '14 mm (8 mm bearing)', ('round', 14.0, 0.0)),
    ('gobilda', 'goBILDA hub mount (14 mm)', ('round', 14.0, 0.0)),
]

# bolt patterns around the bore: (key, label, holes, bolt circle, hole dia, start angle deg)
PATTERNS = [
    ('none', 'None', 0, 0.0, 0.0, 0.0),
    ('gb16', 'goBILDA 16 mm (4 x M4)', 4, 16.0, 4.3, 0.0),
]


def pattern_loops(key):
    """The bolt holes of a pattern, each a circle loop."""
    for k, _t, n, bc, hd, a0 in PATTERNS:
        if k == key and n:
            return [[S.Circle(S.polar(bc / 2.0, math.radians(a0) + 2 * math.pi * i / n), hd / 2.0)]
                    for i in range(n)]
    return []


def pattern_radius(key):
    """Outer radius of a pattern's holes (0 for none)."""
    for k, _t, n, bc, hd, _a in PATTERNS:
        if k == key and n:
            return bc / 2.0 + hd / 2.0
    return 0.0


def bore_loop(kind, size, size2=0.0, clearance=0.0):
    """The bore outline, or None."""
    c = clearance
    if kind == 'none' or size <= 0:
        return None
    if kind == 'round':
        return [S.Circle((0.0, 0.0), size / 2.0 + c)]
    if kind == 'hex':
        return _hex(size / 2.0 + c)
    if kind == 'rhex':
        af = size / 2.0 + c
        rc = size2 / 2.0 + c
        if rc <= af or rc >= af / math.cos(math.pi / 6):
            return _hex(af) if rc >= af / math.cos(math.pi / 6) else [S.Circle((0.0, 0.0), rc)]
        loop = []
        for k in range(6):
            a = k * math.pi / 3
            # flat k: normal at angle a + 30 deg (flats between corners)
            # corner k at angle a: circle arc between flats k-1 and k
            h = math.sqrt(rc * rc - af * af)       # half chord of the circle on a flat
            na = a + math.pi / 6
            nb = a - math.pi / 6
            p_end = (af * math.cos(nb) - h * math.sin(nb), af * math.sin(nb) + h * math.cos(nb))
            p_start = (af * math.cos(na) + h * math.sin(na), af * math.sin(na) - h * math.cos(na))
            loop.append(S.short_arc((0.0, 0.0), rc, p_end, p_start))
            nxt_nb = na
            p_next = (af * math.cos(nxt_nb) - h * math.sin(nxt_nb), af * math.sin(nxt_nb) + h * math.cos(nxt_nb))
            loop.append(S.Line(p_start, p_next))
        return loop
    if kind == 'd':
        r = size / 2.0 + c
        f = size2 - size / 2.0 + c          # distance of the flat from the centre
        if f >= r or f <= -r:
            return [S.Circle((0.0, 0.0), r)]
        h = math.sqrt(r * r - f * f)
        a = S.arc_from_to((0.0, 0.0), r, (-h, f), (h, f), ccw=True)
        return [S.Line((h, f), (-h, f)), a]
    raise ValueError('unknown bore type %r' % kind)


def _hex(af):
    R = af / math.cos(math.pi / 6)
    pts = [S.polar(R, k * math.pi / 3) for k in range(6)]
    return [S.Line(pts[k], pts[(k + 1) % 6]) for k in range(6)]


def outer_size(kind, size, size2=0.0, clearance=0.0):
    """Radius of the circle around the bore."""
    loop = bore_loop(kind, size, size2, clearance)
    if not loop:
        return 0.0
    return max(math.hypot(*p) for p in S.loop_points(loop, 0.01))
