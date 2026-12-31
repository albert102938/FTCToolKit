"""Screws and nuts: the types and lengths on offer, the length a hole needs,
and the shapes to build them (millimetres).

Sizes of the heads: ISO 4762, ISO 7380, DIN 7984, ISO 4017, ISO 10642 /
DIN 7991, ISO 7045 and ISO 7046; goBILDA's measured on its STEP models;
MISUMI TSARA (low flat head) from MISUMI's table. The threads are not
modelled (they would make the design heavy).

A screw is drawn with z pointing out of the plate: its head's seat (or, for
a countersunk one, its flat top) on z = 0 and its thread down to z = -L.
"""

import math

SIZES = [(3, 'M3'), (4, 'M4'), (5, 'M5')]
SIZE_KEYS = [('M%d' % s, 'M%d' % s) for s, _n in SIZES]
PITCH = {3: 0.5, 4: 0.7, 5: 0.8}
CLEARANCE = {3: 3.2, 4: 4.3, 5: 5.3}       # the usual hole a screw goes through
UNDERSIZE = 0.2                            # a hole this much under the screw still counts

_STD = {3: [5, 6, 8, 10, 12, 16, 20, 25, 30],
        4: [6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50],
        5: [8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 60]}
_CSK = {3: _STD[3][1:], 4: _STD[4], 5: _STD[5]}
_GB = [5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 30, 35, 40, 45, 50, 55, 60]

# head: size -> (diameter, height, drive); the drive is the hex key's width,
# or the arm of the cross for a Phillips one
_SOCKET = {3: (5.5, 3.0, 2.5), 4: (7.0, 4.0, 3.0), 5: (8.5, 5.0, 4.0)}
_BUTTON = {3: (5.7, 1.65, 2.0), 4: (7.6, 2.2, 2.5), 5: (9.5, 2.75, 3.0)}
_LOW = {3: (5.5, 2.0, 2.0), 4: (7.0, 2.8, 2.5), 5: (8.5, 3.5, 3.0)}
_HEX = {3: (5.5, 2.0, 0.0), 4: (7.0, 2.8, 0.0), 5: (8.0, 3.5, 0.0)}
_FLAT = {3: (6.0, 1.7, 2.0), 4: (8.0, 2.3, 2.5), 5: (10.0, 2.8, 3.0)}
_FLAT_PH = {3: (5.5, 1.65, 2.9), 4: (8.4, 2.7, 4.4), 5: (9.3, 2.7, 4.6)}
_PAN = {3: (5.6, 2.4, 2.9), 4: (8.0, 3.1, 4.4), 5: (9.5, 3.7, 4.7)}
_TSARA = {3: (5.0, 1.3, 2.6), 4: (6.0, 1.4, 3.6), 5: (8.0, 1.9, 4.2)}


def _f(key, label, name, shape, heads, lengths, code, maker='', cross=False):
    return {'key': key, 'label': label, 'name': name, 'shape': shape, 'heads': heads,
            'lengths': lengths, 'code': code, 'maker': maker, 'cross': cross}


FAMILIES = [
    _f('gb_socket', 'Socket head, goBILDA 2800', 'Socket Head Screw', 'socket', _SOCKET,
       {3: [6, 8, 10, 12], 4: [5, 6, 7, 8, 9, 10, 11, 12] + _GB[5:] + [75]}, '2800', 'gobilda'),
    _f('gb_button', 'Button head, goBILDA 2802', 'Button Head Screw', 'button', _BUTTON,
       {4: _GB}, '2802', 'gobilda'),
    _f('gb_low', 'Low-profile socket head, goBILDA 2804', 'Low Profile Socket Head Screw', 'socket',
       _LOW, {4: _GB}, '2804', 'gobilda'),
    _f('gb_hex', 'Hex head, goBILDA 2813', 'Hex Head Screw', 'hex', _HEX,
       {4: [8, 10, 12, 16]}, '2813', 'gobilda'),
    _f('tsara', 'Countersunk, low head, MISUMI TSARA', 'Low Countersunk Screw', 'flat', _TSARA,
       {3: [5, 6, 8, 10, 12, 15], 4: [6, 8, 10, 12, 15, 20, 25, 30],
        5: [8, 10, 12, 15, 20, 25, 30]}, 'TSARA', 'misumi', cross=True),
    _f('flat', 'Countersunk, hex key (ISO 10642 / DIN 7991)', 'Countersunk Screw', 'flat', _FLAT,
       _CSK, 'ISO 10642'),
    _f('flat_ph', 'Countersunk, Phillips (ISO 7046 / DIN 965)', 'Countersunk Phillips Screw',
       'flat', _FLAT_PH, _STD, 'ISO 7046', cross=True),
    _f('socket', 'Socket head (ISO 4762 / DIN 912)', 'Socket Head Screw', 'socket', _SOCKET,
       _STD, 'ISO 4762'),
    _f('button', 'Button head (ISO 7380)', 'Button Head Screw', 'button', _BUTTON, _STD,
       'ISO 7380'),
    _f('low', 'Low-profile socket head (DIN 7984)', 'Low Profile Socket Head Screw', 'socket',
       _LOW, _STD, 'DIN 7984'),
    _f('hex', 'Hex head (ISO 4017 / DIN 933)', 'Hex Head Screw', 'hex', _HEX, _STD, 'ISO 4017'),
    _f('pan_ph', 'Pan head, Phillips (ISO 7045 / DIN 7985)', 'Pan Head Phillips Screw', 'pan',
       _PAN, _STD, 'ISO 7045', cross=True),
]
BY_KEY = dict((f['key'], f) for f in FAMILIES)
KEYS = [(f['key'], f['label']) for f in FAMILIES]

INTO = [('thread', 'A threaded part (standoff, tapped hole)'),
        ('lock', 'A lock nut (add it)'),
        ('nut', 'A plain nut (add it)')]
# (across the flats, height)
NUTS = {'lock': {3: (5.5, 4.0), 4: (7.0, 5.0), 5: (8.0, 5.0)},
        'nut': {3: (5.5, 2.4), 4: (7.0, 3.2), 5: (8.0, 4.7)}}
NUT_CODE = {'lock': ('Lock Nut', 'DIN 985', '2812'), 'nut': ('Hex Nut', 'ISO 4032', '2811')}
GOBILDA_NUTS = {'lock': (7.0, 4.85), 'nut': (7.0, 2.75)}


def size_of(key):
    """'M4' -> 4."""
    return int(key[1:])


def is_flat(key):
    return BY_KEY[key]['shape'] == 'flat'


def lengths(key, size):
    return BY_KEY[key]['lengths'].get(size, [])


def head(key, size):
    """(diameter, height, drive) of the head."""
    return BY_KEY[key]['heads'][size]


def problem(key, size, length=None):
    """'' when this screw exists, else what to choose instead."""
    f = BY_KEY[key]
    ls = lengths(key, size)
    if not ls:
        return ('%s: only in %s. Choose that size, or a standard (ISO) screw.'
                % (f['label'], ', '.join('M%d' % s for s in sorted(f['lengths']))))
    if length is not None and not any(abs(length - x) < 1e-6 for x in ls):
        return ('There is no %g mm long one. Lengths of M%d %s: %s mm.'
                % (length, size, f['name'].lower(), ', '.join('%g' % x for x in ls)))
    return ''


# -- names and part numbers -----------------------------------------------------
def info(key, size, length):
    """(maker, part number, name) of a screw, for its component and the Buy
    List; a standard screw has its standard and size for a part number."""
    f = BY_KEY[key]
    what = '%s M%dx%g' % (f['name'], size, length)
    if f['maker'] == 'gobilda':
        return 'gobilda', '%s-%04d-%04d' % (f['code'], size, length), what
    if f['maker'] == 'misumi':
        return 'misumi', '%s%d-%g' % (f['code'], size, length), what
    return 'other', '%s-M%dx%g' % (f['code'].replace(' ', ''), size, length), what


def nut_info(kind, size, maker=''):
    name, code, series = NUT_CODE[kind]
    if maker == 'gobilda' and size == 4:
        return 'gobilda', '%s-0004-0007' % series, '%s M4' % name
    return 'other', '%s-M%d' % (code.replace(' ', ''), size), '%s M%d' % (name, size)


def nut_size(kind, size, maker=''):
    """(across the flats, height) of a nut."""
    return GOBILDA_NUTS[kind] if maker == 'gobilda' and size == 4 else NUTS[kind][size]


# -- which holes, which length ----------------------------------------------------
def widest_hole(key, size):
    """The biggest hole a head still covers all round."""
    return head(key, size)[0] - 0.6


def hole_range(key, size, tol):
    """(smallest, biggest) hole a screw is put in, for a tolerance about its
    usual clearance hole; never one the screw cannot go through, nor one its
    head would fall into."""
    c = CLEARANCE[size]
    return max(size - UNDERSIZE, c - tol), min(c + tol, widest_hole(key, size))


def needed(size, grip, into, maker=''):
    """The shortest length that holds: through ``grip`` mm of material, then
    1.25 x its diameter into a thread, or through the nut and one pitch out."""
    if into == 'thread':
        return grip + 1.25 * size
    return grip + nut_size(into, size, maker)[1] + PITCH[size]


def pick_length(key, size, grip, into):
    """The shortest one made that is long enough, or None."""
    need = needed(size, grip, into, BY_KEY[key]['maker'])
    for x in lengths(key, size):
        if x >= need - 1e-6:
            return x
    return None


# -- countersinks (90 deg, for every countersunk head here) ------------------------
def rim(key, size):
    """The short straight edge above a countersunk head's cone."""
    dk, k, _s = head(key, size)
    return k - (dk - size) / 2.0


def sink_dia(key, size, below=0.0):
    """The countersink's diameter on the plate's face for the head to end
    ``below`` mm under it (0 = flush)."""
    return head(key, size)[0] + 2 * (rim(key, size) + below)


def sink_depth(key, size, hole, below=0.0):
    """How deep the countersink goes in a hole of that diameter (as wide as
    deep: it is a 45 deg chamfer)."""
    return (sink_dia(key, size, below) - hole) / 2.0


# -- shapes ----------------------------------------------------------------------
def _hexagon(af, z0, z1, over=0.0):
    """A hexagonal bar, as steps."""
    out = [('start', 'cone', z0, af / math.sqrt(3) + over, z1, af / math.sqrt(3) + over)]
    for i in range(3):
        out.append(('intersect', 'slab', i * math.pi / 3, af, z0 - 1.0, z1 + 1.0))
    return out


def _dome(r, z0, k, rim_h, flat):
    """A domed head: a short straight rim, then a sphere up to a flat top of
    radius ``flat``."""
    zc = (flat ** 2 + k ** 2 - r ** 2 - rim_h ** 2) / (2.0 * (k - rim_h))
    rad = math.sqrt(flat ** 2 + (k - zc) ** 2)
    return [('start', 'cone', z0, r, z0 + k, r), ('intersect', 'sphere', z0 + zc, rad)]


def _shank(size, z0, z1):
    """The threaded part, from its chamfered tip at z0 up to z1."""
    r = size / 2.0
    c = 0.15 * size / 2.0
    return [('start', 'cone', z0, r, z1, r), ('intersect', 'cone', z0, r - c, z1, r - c + z1 - z0)]


def solid_plan(key, size, length):
    """The screw as simple solids, for ``build.solid_body``. Steps as in
    ``standoffs.solid_plan``, and:

    * ``(op, 'sphere', z, r)``: a sphere centred on the axis;
    * ``(op, 'bar', angle, length, width, z0, z1)``: a bar across the axis;
    * ``(op, 'part', steps)``: another solid made of steps, joined
      (``union``), kept or cut.
    """
    f = BY_KEY[key]
    dk, k, s = head(key, size)
    r, rk, L = size / 2.0, dk / 2.0, float(length)
    shape = f['shape']
    if shape == 'flat':
        e = rim(key, size)
        top = 0.0
        plan = _shank(size, -L, -e)
        plan.append(('union', 'part', [('start', 'cone', -k, r, -e, rk),
                                       ('union', 'cone', -e, rk, 0.0, rk)]))
        deep = 0.62 * k
    else:
        top = k
        plan = _shank(size, -L, 0.15 * k)
        if shape == 'hex':
            body = _hexagon(dk, 0.0, k)
            # its corners rounded off at the top by a 30 deg cone
            a = 0.475 * dk
            body.append(('intersect', 'cone', 0.0, a + k * math.sqrt(3), k, a))
        elif shape == 'socket':
            c = 0.05 * dk
            body = [('start', 'cone', 0.0, rk, k, rk),
                    ('intersect', 'cone', 0.0, rk - c + k, k, rk - c)]
        else:
            body = _dome(rk, 0.0, k, (0.15 if shape == 'button' else 0.35) * k, 0.526 * rk)
        plan.append(('union', 'part', body))
        deep = 0.5 * k if shape != 'button' else 0.6 * k
    if f['cross']:
        w = 0.26 * s
        for i in range(2):
            plan.append(('subtract', 'bar', i * math.pi / 2, s, w, top - deep, top + 0.5))
    elif s:
        plan.append(('subtract', 'part', _hexagon(s, top - deep, top + 0.5)))
    return plan


def nut_plan(kind, size, maker=''):
    """A nut under the plate: its flat side on z = 0, the rest below."""
    af, h = nut_size(kind, size, maker)
    corner = af / math.sqrt(3)
    hh = h if kind == 'nut' else 0.68 * h          # the hexagon's height
    plan = _hexagon(af, -hh, 0.0)
    a = 0.475 * af
    plan.append(('intersect', 'cone', -hh, a, 0.0, a + hh * math.sqrt(3)))
    if kind == 'nut':
        plan.append(('intersect', 'cone', -hh, a + hh * math.sqrt(3), 0.0, a))
    else:
        rc = 0.44 * af                              # the collar with the nylon ring
        plan.append(('union', 'part', [('start', 'cone', -h, rc, -hh * 0.5, rc),
                                       ('intersect', 'cone', -h, rc - 0.4, 0.0,
                                        rc - 0.4 + h)]))
    plan.append(('subtract', 'cone', -h - 0.5, size / 2.0, 0.5, size / 2.0))
    assert corner > a
    return plan
