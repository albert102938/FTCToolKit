"""goBILDA M4 standoffs: the two families, the lengths goBILDA sells, and the
shapes to build one (millimetres).

* 1501 Series: round, 6 mm across, M4 x 0.7 threads 8 mm deep at each end.
* 1516 Series: 8 mm REX (a 7 mm hex with its corners rounded to an 8 mm
  circle), M4 x 0.7 threads 9 mm deep at each end.

The threads are not modelled (they would make the design heavy): the tapped
holes are drawn at the M4 tap drill size, with the drill's 118 deg point.
Short standoffs are tapped right through.

The lengths come from goBILDA's product pages (part numbers 1501-0006-XXXX
and 1516-4008-XXXX, XXXX = the length x 10). goBILDA adds lengths now and
then: add a new one to ``lengths`` below.
"""

import math

from . import bores as BO
from . import shapes as S

TAP_DRILL = 3.3            # M4 x 0.7
DRILL_POINT = 118.0        # deg

FAMILIES = [
    {'key': 'round6', 'label': 'Round 6 mm (1501 Series)', 'series': '1501', 'sku': '1501-0006',
     'name': 'M4 x 0.7mm Standoff (6mm OD)', 'od': 6.0, 'flats': None, 'depth': 8.0,
     'chamfer': 0.3,
     'lengths': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 19, 20, 22, 24, 26, 27, 28, 30,
                 32, 36, 38, 40, 43, 48, 50, 54, 56, 58, 60]},
    {'key': 'rex8', 'label': '8 mm REX (1516 Series)', 'series': '1516', 'sku': '1516-4008',
     'name': '8mm REX Standoff (M4 x 0.7mm Threads)', 'od': 8.0, 'flats': 7.0, 'depth': 9.0,
     'chamfer': 0.45,
     'lengths': [6, 8, 10, 12, 14, 16, 18, 19, 20, 22, 24, 26, 27, 28, 32, 36, 40, 43, 48, 50,
                 56, 64, 72, 80, 88, 96, 120, 144, 168, 240, 264, 288]},
]
BY_KEY = dict((f['key'], f) for f in FAMILIES)
KEYS = [(f['key'], f['label']) for f in FAMILIES]


def family(key):
    return BY_KEY[key]


def is_sold(key, length):
    return any(abs(length - L) < 1e-6 for L in BY_KEY[key]['lengths'])


def nearest(key, length):
    """The lengths goBILDA sells next to ``length``: one below and one above
    (either may be missing at the ends of the range)."""
    ls = BY_KEY[key]['lengths']
    below = [L for L in ls if L < length - 1e-6]
    above = [L for L in ls if L > length + 1e-6]
    return [x for x in ((below[-1] if below else None), (above[0] if above else None))
            if x is not None]


def sku(key, length):
    """goBILDA's part number, e.g. 1501-0006-0160 for a 16 mm round one."""
    return '%s-%04d' % (BY_KEY[key]['sku'], int(round(length * 10)))


def lengths_text(key):
    return ', '.join('%g' % L for L in BY_KEY[key]['lengths'])


def problem(key, length):
    """'' when goBILDA sells this standoff, else what to type instead."""
    if is_sold(key, length):
        return ''
    near = nearest(key, length)
    return ('goBILDA does not make a %g mm %s standoff. Nearest: %s mm. All lengths: %s mm.'
            % (length, 'round 6 mm' if key == 'round6' else '8 mm REX',
               ' or '.join('%g' % L for L in near), lengths_text(key)))


def outline(key):
    """The standoff seen from its end: its outside, centred on (0, 0)."""
    f = BY_KEY[key]
    if f['flats'] is None:
        return [S.Circle((0.0, 0.0), f['od'] / 2.0)]
    return BO.bore_loop('rhex', f['flats'], f['od'])


def through(key, length):
    """Tapped right through (the two holes would meet)."""
    f = BY_KEY[key]
    return length <= 2 * f['depth'] + 2.0


def _poly(pts):
    return [S.Line(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]


def cuts(key, length):
    """What to turn about the standoff's axis and cut away, as (radius, z)
    loops: the tapped holes and the chamfers on the outside at both ends."""
    f = BY_KEY[key]
    L = float(length)
    e = 0.5                                     # past the ends, for clean cuts
    hr = TAP_DRILL / 2.0
    tip = hr / math.tan(math.radians(DRILL_POINT / 2.0))
    loops = []
    if through(key, L):
        loops.append(_poly([(0.0, -e), (hr, -e), (hr, L + e), (0.0, L + e)]))
    else:
        d = f['depth']
        loops.append(_poly([(0.0, -e), (hr, -e), (hr, d), (0.0, d + tip)]))
        loops.append(_poly([(0.0, L + e), (0.0, L - d - tip), (hr, L - d), (hr, L + e)]))
    # a 45 deg cone at each end: it takes ``chamfer`` off the outside (off a
    # REX standoff's rounded corners, just meeting its flats)
    r0 = f['od'] / 2.0 - f['chamfer']
    rm = f['od'] / 2.0 + 1.0
    h = rm - r0
    loops.append(_poly([(r0 - e, -e), (rm, -e), (rm, h)]))
    loops.append(_poly([(r0 - e, L + e), (rm, L - h), (rm, L + e)]))
    return loops


def solid_plan(key, length):
    """The standoff as a few simple solids, for Fusion to build straight away
    (no sketches, no timeline cuts: fast, and it cannot touch anything else
    in the design). A list of steps, millimetres, the standoff on z = 0 ..
    length about the z axis; the first step is the starting solid:

    * ``('start' | 'intersect' | 'subtract', 'cone', z0, r0, z1, r1)``: a
      cylinder or cone from radius r0 at z0 to r1 at z1;
    * ``('intersect', 'slab', angle, width, z0, z1)``: a slab ``width``
      thick, square to the direction ``angle`` (radians), z0 .. z1.
    """
    f = BY_KEY[key]
    L = float(length)
    R = f['od'] / 2.0
    e = 0.5
    plan = [('start', 'cone', 0.0, R, L, R)]
    if f['flats'] is not None:
        # three slabs make the hex; its flats face 30 deg + k x 60 deg, as
        # in ``outline``
        for k in range(3):
            plan.append(('intersect', 'slab', math.pi / 6 + k * math.pi / 3, f['flats'],
                         -e, L + e))
    # the end chamfers: two 45 deg cones, each just wider than the standoff
    # past its first ``chamfer``
    r0 = R - f['chamfer']
    plan.append(('intersect', 'cone', 0.0, r0, L, r0 + L))
    plan.append(('intersect', 'cone', 0.0, r0 + L, L, r0))
    hr = TAP_DRILL / 2.0
    tip = hr / math.tan(math.radians(DRILL_POINT / 2.0))
    if through(key, L):
        plan.append(('subtract', 'cone', -e, hr, L + e, hr))
    else:
        d = f['depth']
        plan += [('subtract', 'cone', -e, hr, d, hr), ('subtract', 'cone', d, hr, d + tip, 0.0),
                 ('subtract', 'cone', L + e, hr, L - d, hr),
                 ('subtract', 'cone', L - d, hr, L - d - tip, 0.0)]
    return plan
