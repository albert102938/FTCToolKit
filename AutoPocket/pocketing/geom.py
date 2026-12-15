"""Small 2D geometry toolkit (pure Python, no dependencies).

Points are plain ``(x, y)`` tuples. All lengths are in the caller's units
(Fusion uses centimetres internally).
"""

import math

EPS = 1e-9


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def mul(a, s):
    return (a[0] * s, a[1] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def length(a):
    return math.hypot(a[0], a[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def norm(a):
    l = math.hypot(a[0], a[1])
    if l < 1e-300:
        return (0.0, 0.0)
    return (a[0] / l, a[1] / l)


def left_normal(a):
    return (-a[1], a[0])


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def rotate(p, ang, origin=(0.0, 0.0)):
    c, s = math.cos(ang), math.sin(ang)
    x, y = p[0] - origin[0], p[1] - origin[1]
    return (origin[0] + c * x - s * y, origin[1] + s * x + c * y)


def signed_area(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a * 0.5


def centroid(poly):
    a = 0.0
    cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        a += f
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    if abs(a) < 1e-300:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    return (cx / (3 * a), cy / (3 * a))


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def bbox_overlap(a, b, pad=0.0):
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or
                a[3] + pad < b[1] or b[3] + pad < a[1])


def point_in_poly(p, poly):
    """Even-odd point in polygon test."""
    x, y = p
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            xint = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xint:
                inside = not inside
        j = i
    return inside


def seg_dist(p, a, b):
    ab = sub(b, a)
    l2 = dot(ab, ab)
    if l2 < 1e-300:
        return dist(p, a)
    t = dot(sub(p, a), ab) / l2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return dist(p, (a[0] + ab[0] * t, a[1] + ab[1] * t))


def poly_boundary_dist(p, poly):
    n = len(poly)
    best = float('inf')
    for i in range(n):
        d = seg_dist(p, poly[i], poly[(i + 1) % n])
        if d < best:
            best = d
    return best


def arc_points(c, r, a0, sweep, tol):
    """Points on an arc from angle a0 sweeping ``sweep`` radians (inclusive)."""
    n = segments_for(r, abs(sweep), tol)
    return [(c[0] + r * math.cos(a0 + sweep * i / n),
             c[1] + r * math.sin(a0 + sweep * i / n)) for i in range(n + 1)]


def segments_for(r, sweep, tol):
    if r <= tol:
        return max(1, int(math.ceil(sweep / (math.pi / 4))))
    step = 2.0 * math.acos(max(-1.0, 1.0 - tol / r))
    step = min(step, math.pi / 8)
    return max(2, int(math.ceil(sweep / step)))


def circle_poly(c, r, tol, ccw=True):
    n = max(12, segments_for(r, 2 * math.pi, tol))
    pts = [(c[0] + r * math.cos(2 * math.pi * i / n),
            c[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    if not ccw:
        pts.reverse()
    return pts


def clip_halfplane(poly, p, n):
    """Keep the part of a (convex or not) polygon where dot(x - p, n) >= 0.

    Sutherland-Hodgman against a single half-plane: exact for convex input.
    """
    out = []
    m = len(poly)
    if m == 0:
        return out
    prev = poly[-1]
    dprev = dot(sub(prev, p), n)
    for cur in poly:
        dcur = dot(sub(cur, p), n)
        if dcur >= 0:
            if dprev < 0:
                t = dprev / (dprev - dcur)
                out.append(lerp(prev, cur, t))
            out.append(cur)
        elif dprev >= 0:
            t = dprev / (dprev - dcur)
            out.append(lerp(prev, cur, t))
        prev, dprev = cur, dcur
    return out


def inset_convex(poly, d):
    """Inset a convex polygon (any orientation) by distance d."""
    if signed_area(poly) < 0:
        poly = list(reversed(poly))
    out = list(poly)
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        e = norm(sub(b, a))
        nrm = left_normal(e)
        out = clip_halfplane(out, add(a, mul(nrm, d)), nrm)
        if len(out) < 3:
            return []
    return dedupe(out, 1e-9)


def dedupe(poly, tol):
    out = []
    for p in poly:
        if not out or dist(out[-1], p) > tol:
            out.append(p)
    while len(out) > 1 and dist(out[0], out[-1]) <= tol:
        out.pop()
    return out


def inscribed_radius(poly, holes=(), samples=14):
    """Approximate radius of the largest circle inside a polygon."""
    bb = bbox(poly)
    w = bb[2] - bb[0]
    h = bb[3] - bb[1]
    best = 0.0
    best_p = None
    rings = [poly] + list(holes)

    def score(p):
        if not point_in_poly(p, poly):
            return -1.0
        for hpoly in holes:
            if point_in_poly(p, hpoly):
                return -1.0
        return min(poly_boundary_dist(p, r) for r in rings)

    cands = [centroid(poly)]
    for i in range(samples):
        for j in range(samples):
            cands.append((bb[0] + w * (i + 0.5) / samples,
                          bb[1] + h * (j + 0.5) / samples))
    for p in cands:
        s = score(p)
        if s > best:
            best, best_p = s, p
    if best_p is None:
        return 0.0
    step = max(w, h) / samples
    while step > max(w, h) * 1e-3:
        improved = False
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step),
                       (step, step), (-step, -step), (step, -step), (-step, step)):
            q = (best_p[0] + dx, best_p[1] + dy)
            s = score(q)
            if s > best:
                best, best_p, improved = s, q, True
        if not improved:
            step *= 0.5
    return best
