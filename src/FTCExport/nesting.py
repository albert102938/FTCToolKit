"""Nesting: the plates of a DXF export laid out on sheets, ready to cut.

Plain Python, no Fusion: a plate here is what FTCExportDXF.read_plate gives
(outlines with bulges and circles, in mm, and the thickness).

How it lays them out: each plate is turned so that the smallest rectangle
round it lines up with the sheet (the convex hull of its outline, arcs
included, gives that rectangle at any angle); then the rectangles are packed
on as few sheets as possible (MaxRects, best short side fit), each one turned
0 or 90 degrees, with the spacing between plates and a margin round the sheet.
Plates of different thicknesses go on different sheets. Plates are not put
inside each other's pockets. It takes a few milliseconds, so the dialog can
show the number of sheets as you type.
"""

import math

ARC_STEP = math.radians(10)     # arcs followed to within ~0.4% of their radius for the hull


def _bulge_points(p, q, b):
    """Points along the arc from p to q with bulge b (q itself left out)."""
    if not b:
        return [p]
    cx, cy = q[0] - p[0], q[1] - p[1]
    chord = math.hypot(cx, cy)
    if chord < 1e-12:
        return [p]
    sweep = 4 * math.atan(b)
    r = chord / (2 * math.sin(abs(sweep) / 2))
    # centre: from the chord middle, to the left of p->q for b > 0 when the
    # arc is less than half a circle
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    d = r * math.cos(abs(sweep) / 2)
    nx, ny = -cy / chord, cx / chord               # left of p->q
    sgn = 1.0 if b > 0 else -1.0
    if abs(sweep) > math.pi:
        d = -d
    c = (mx + sgn * nx * d, my + sgn * ny * d)
    a0 = math.atan2(p[1] - c[1], p[0] - c[0])
    n = max(2, int(abs(sweep) / ARC_STEP) + 1)
    return [(c[0] + r * math.cos(a0 + sweep * i / n), c[1] + r * math.sin(a0 + sweep * i / n))
            for i in range(n)]


def _signed_area(verts):
    """Area of a closed outline with bulges (+ counter-clockwise)."""
    n = len(verts)
    a = 0.0
    for i in range(n):
        p, q = verts[i], verts[(i + 1) % n]
        a += (p[0] * q[1] - q[0] * p[1]) / 2.0
        b = p[2] or 0.0
        if b:
            chord = math.hypot(q[0] - p[0], q[1] - p[1])
            th = 4 * math.atan(abs(b))
            r = chord / (2 * math.sin(th / 2))
            seg = r * r / 2 * (th - math.sin(th))
            a += seg if b > 0 else -seg
    return a


def outer(plate):
    """('outline', verts) or ('circle', ((x, y), r)): the plate's outside."""
    best, best_a = None, -1.0
    for verts, closed in plate['outlines']:
        if closed and len(verts) >= 2:
            a = abs(_signed_area(verts))
            if a > best_a:
                best, best_a = ('outline', verts), a
    for c in plate['circles']:
        a = math.pi * c[1] ** 2
        if a > best_a:
            best, best_a = ('circle', c), a
    return best


def area(plate):
    """The plate's area in mm2: its outside less its holes."""
    o = outer(plate)
    if o is None:
        return 0.0
    total = 0.0
    for verts, closed in plate['outlines']:
        if closed and len(verts) >= 2:
            a = abs(_signed_area(verts))
            total += a if (o[0] == 'outline' and verts is o[1]) else -a
    for c in plate['circles']:
        a = math.pi * c[1] ** 2
        total += a if (o[0] == 'circle' and c is o[1]) else -a
    return max(total, 0.0)


def outline_points(plate):
    """Points round the plate's outside (arcs followed)."""
    o = outer(plate)
    if o is None:
        return []
    if o[0] == 'circle':
        (cx, cy), r = o[1]
        n = 36
        return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
                for i in range(n)]
    verts = o[1]
    pts = []
    for i, v in enumerate(verts):
        q = verts[(i + 1) % len(verts)]
        pts += _bulge_points((v[0], v[1]), (q[0], q[1]), v[2] or 0.0)
    return pts


def hull(points):
    """Convex hull, counter-clockwise (monotone chain)."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _rotated_box(pts, ang):
    c, s = math.cos(ang), math.sin(ang)
    xs = [c * x - s * y for x, y in pts]
    ys = [s * x + c * y for x, y in pts]
    return min(xs), min(ys), max(xs), max(ys)


def best_turn(plate):
    """(angle, width, height, hull): the turn (radians) that makes the
    rectangle round the plate smallest, and that rectangle's size. Plates
    already square to the axes stay as they are."""
    h = hull(outline_points(plate))
    if not h:
        return 0.0, 0.0, 0.0, h
    x0, y0, x1, y1 = _rotated_box(h, 0.0)
    best = (0.0, x1 - x0, y1 - y0)
    best_area = (x1 - x0) * (y1 - y0)
    for i in range(len(h)):
        p, q = h[i], h[(i + 1) % len(h)]
        ang = -math.atan2(q[1] - p[1], q[0] - p[0])      # this edge along X
        x0, y0, x1, y1 = _rotated_box(h, ang)
        a = (x1 - x0) * (y1 - y0)
        if a < best_area * (1 - 1e-6):
            best, best_area = (ang, x1 - x0, y1 - y0), a
    return best[0], best[1], best[2], h


# -- packing rectangles ---------------------------------------------------------
class _Sheet(object):
    """MaxRects: the free space of one sheet as overlapping rectangles."""

    def __init__(self, w, h):
        self.free = [(0.0, 0.0, w, h)]
        self.placed = []

    def find(self, w, h, turn):
        """Best spot (short side fit) for a w x h rectangle: (score, x, y, turned)."""
        best = None
        sizes = [(w, h, False)] + ([(h, w, True)] if turn and abs(w - h) > 1e-9 else [])
        for fx, fy, fw, fh in self.free:
            for rw, rh, t in sizes:
                if rw <= fw + 1e-9 and rh <= fh + 1e-9:
                    score = (min(fw - rw, fh - rh), max(fw - rw, fh - rh))
                    if best is None or score < best[0]:
                        best = (score, fx, fy, t)
        return best

    def place(self, x, y, w, h):
        out = []
        for fx, fy, fw, fh in self.free:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
                out.append((fx, fy, fw, fh))
                continue
            if x > fx:
                out.append((fx, fy, x - fx, fh))
            if x + w < fx + fw:
                out.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy:
                out.append((fx, fy, fw, y - fy))
            if y + h < fy + fh:
                out.append((fx, y + h, fw, fy + fh - y - h))
        # drop the ones inside another
        keep = []
        for i, a in enumerate(out):
            if a[2] <= 1e-9 or a[3] <= 1e-9:
                continue
            inside = False
            for j, b in enumerate(out):
                if i != j and b[0] <= a[0] + 1e-9 and b[1] <= a[1] + 1e-9 and \
                        a[0] + a[2] <= b[0] + b[2] + 1e-9 and a[1] + a[3] <= b[1] + b[3] + 1e-9 \
                        and (a != b or j < i):
                    inside = True
                    break
            if not inside:
                keep.append(a)
        self.free = keep


def pack(items, w, h, turn=True):
    """Rectangles (key, width, height) on as few w x h sheets as possible.
    Returns (sheets, too_big): sheets as lists of (key, x, y, turned)."""
    sheets, rows, too_big = [], [], []
    for key, iw, ih in items:
        if not ((iw <= w + 1e-9 and ih <= h + 1e-9) or (turn and ih <= w + 1e-9 and iw <= h + 1e-9)):
            too_big.append(key)
            continue
        best = None
        for k, sh in enumerate(sheets):
            f = sh.find(iw, ih, turn)
            if f is not None and (best is None or f[0] < best[0]):
                best = (f[0], k, f[1], f[2], f[3])
        if best is None:
            sheets.append(_Sheet(w, h))
            rows.append([])
            f = sheets[-1].find(iw, ih, turn)
            best = (f[0], len(sheets) - 1, f[1], f[2], f[3])
        _s, k, x, y, t = best
        pw, ph = (ih, iw) if t else (iw, ih)
        sheets[k].place(x, y, pw, ph)
        rows[k].append((key, x, y, t))
    return rows, too_big


# -- the nesting ------------------------------------------------------------------
def nest(parts, sheet_w, sheet_h, gap=5.0, margin=5.0):
    """Lay out ``parts`` ([(plate, how many)]) on sheet_w x sheet_h sheets
    (mm), ``gap`` between plates, ``margin`` from the sheet's edges.

    Returns {'sheets': [{'t': thickness, 'parts': [(plate, angle, dx, dy)]}],
    'too_big': [plate], 'used': share of the sheets' area that is plate}.
    A part is placed by turning its points by ``angle`` (radians, about the
    origin) and then moving them by (dx, dy): see place_plate."""
    by_t = {}
    for plate, count in parts:
        t = round(plate['t'], 2) if plate.get('t') else None
        by_t.setdefault(t, []).append((plate, count))
    inner_w = sheet_w - 2 * margin + gap
    inner_h = sheet_h - 2 * margin + gap
    sheets, too_big, plate_area = [], [], 0.0
    for t in sorted(by_t, key=lambda v: (v is None, -(v or 0))):
        items, shapes = [], {}
        for k, (plate, count) in enumerate(by_t[t]):
            ang, w, h, hl = best_turn(plate)
            if not hl:
                too_big.append(plate)
                continue
            x0, y0, _x1, _y1 = _rotated_box(hl, ang)
            shapes[k] = (plate, ang, x0, y0, w, h)
            for n in range(count):
                items.append(((k, n), w + gap, h + gap))
        # biggest first; two orders tried, the one with fewer sheets kept
        best = None
        for order in (lambda it: -it[1] * it[2], lambda it: -max(it[1], it[2])):
            rows, big = pack(sorted(items, key=order), inner_w, inner_h)
            if best is None or len(rows) < len(best[0]):
                best = (rows, big)
        rows, big = best
        for key in set(k for k, _n in big):
            too_big.append(shapes[key][0])
        for row in rows:
            placed = []
            for (k, _n), x, y, turned in row:
                plate, ang, x0, y0, w, h = shapes[k]
                if turned:
                    # a further quarter turn: (x, y) -> (-y, x); the box's corner moves with it
                    a = ang + math.pi / 2
                    bx0, by0, _bx1, _by1 = _rotated_box(hull(outline_points(plate)), a)
                else:
                    a, bx0, by0 = ang, x0, y0
                placed.append((plate, a, margin + x - bx0, margin + y - by0))
                plate_area += area(plate)
            sheets.append({'t': t, 'parts': placed})
    used = plate_area / (len(sheets) * sheet_w * sheet_h) if sheets else 0.0
    return {'sheets': sheets, 'too_big': too_big, 'used': used}


def place_plate(plate, angle, dx, dy):
    """The plate's outlines and circles turned by ``angle`` and moved by
    (dx, dy): (outlines, circles), as dxf_text takes them. A turn keeps every
    arc's bulge."""
    c, s = math.cos(angle), math.sin(angle)

    def tr(x, y):
        return (c * x - s * y + dx, s * x + c * y + dy)
    outlines = [([tr(v[0], v[1]) + (v[2],) for v in verts], closed)
                for verts, closed in plate['outlines']]
    circles = [(tr(*cc), r) for cc, r in plate['circles']]
    return outlines, circles


def sheet_shapes(sheet):
    """All of a sheet's outlines and circles, for one DXF."""
    outlines, circles = [], []
    for plate, angle, dx, dy in sheet['parts']:
        o, cs = place_plate(plate, angle, dx, dy)
        outlines += o
        circles += cs
    return outlines, circles
