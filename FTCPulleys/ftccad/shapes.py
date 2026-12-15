"""Closed loops of lines, arcs and splines (millimetres, y up).

A loop is a list of pieces, each ending where the next starts. Splines are
fitted through their points; arcs are stored by centre, radius, start angle
and signed sweep (positive = counter-clockwise).
"""

import math


class Line(object):
    kind = 'line'

    def __init__(self, a, b):
        self.a, self.b = tuple(a), tuple(b)

    @property
    def start(self):
        return self.a

    @property
    def end(self):
        return self.b

    def points(self, tol=0.01):
        return [self.a, self.b]

    def mapped(self, f):
        return Line(f(self.a), f(self.b))


class Arc(object):
    kind = 'arc'

    def __init__(self, c, r, a0, sweep):
        self.c, self.r, self.a0, self.sweep = tuple(c), float(r), float(a0), float(sweep)

    def at(self, t):
        a = self.a0 + self.sweep * t
        return (self.c[0] + self.r * math.cos(a), self.c[1] + self.r * math.sin(a))

    @property
    def start(self):
        return self.at(0.0)

    @property
    def end(self):
        return self.at(1.0)

    @property
    def mid(self):
        return self.at(0.5)

    def points(self, tol=0.01):
        n = arc_segments(self.r, abs(self.sweep), tol)
        return [self.at(i / float(n)) for i in range(n + 1)]

    def rotated(self, ang, about=(0.0, 0.0)):
        return Arc(rot(self.c, ang, about), self.r, self.a0 + ang, self.sweep)

    def translated(self, d):
        return Arc((self.c[0] + d[0], self.c[1] + d[1]), self.r, self.a0, self.sweep)


class Spline(object):
    kind = 'spline'

    def __init__(self, pts):
        self.pts = [tuple(p) for p in pts]

    @property
    def start(self):
        return self.pts[0]

    @property
    def end(self):
        return self.pts[-1]

    def points(self, tol=0.01):
        return list(self.pts)

    def mapped(self, f):
        return Spline([f(p) for p in self.pts])


class Circle(object):
    """A whole loop on its own."""
    kind = 'circle'

    def __init__(self, c, r):
        self.c, self.r = tuple(c), float(r)

    @property
    def start(self):
        return (self.c[0] + self.r, self.c[1])

    end = start

    def points(self, tol=0.01):
        n = arc_segments(self.r, 2 * math.pi, tol)
        return [(self.c[0] + self.r * math.cos(2 * math.pi * i / n),
                 self.c[1] + self.r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]


def arc_segments(r, sweep, tol):
    if r <= tol:
        return max(2, int(math.ceil(sweep / (math.pi / 8))))
    step = 2 * math.acos(max(-1.0, 1 - tol / r))
    return max(2, int(math.ceil(sweep / max(step, 1e-3))))


# ---------------------------------------------------------------------------
# small vector helpers
# ---------------------------------------------------------------------------

def rot(p, ang, about=(0.0, 0.0)):
    c, s = math.cos(ang), math.sin(ang)
    x, y = p[0] - about[0], p[1] - about[1]
    return (about[0] + c * x - s * y, about[1] + s * x + c * y)


def polar(r, a):
    return (r * math.cos(a), r * math.sin(a))


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def arc_from_to(c, r, p0, p1, ccw=True):
    """The arc of circle (c, r) from point p0 to p1, counter-clockwise or
    clockwise."""
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    sw = a1 - a0
    if ccw:
        while sw <= 0:
            sw += 2 * math.pi
    else:
        while sw >= 0:
            sw -= 2 * math.pi
    return Arc(c, r, a0, sw)


def short_arc(c, r, p0, p1):
    """The shorter arc of circle (c, r) from p0 to p1."""
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    sw = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    return Arc(c, r, a0, sw)


def circle_circle(c0, r0, c1, r1):
    """Intersections of two circles (0, 1 or 2 points)."""
    d = dist(c0, c1)
    if d < 1e-12 or d > r0 + r1 + 1e-12 or d < abs(r0 - r1) - 1e-12:
        return []
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h2 = r0 * r0 - a * a
    h = math.sqrt(max(0.0, h2))
    ux, uy = (c1[0] - c0[0]) / d, (c1[1] - c0[1]) / d
    mx, my = c0[0] + a * ux, c0[1] + a * uy
    if h < 1e-12:
        return [(mx, my)]
    return [(mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)]


# ---------------------------------------------------------------------------
# loops
# ---------------------------------------------------------------------------

def rotate_loop(loop, ang, about=(0.0, 0.0)):
    out = []
    for pc in loop:
        if pc.kind == 'arc':
            out.append(pc.rotated(ang, about))
        elif pc.kind == 'circle':
            out.append(Circle(rot(pc.c, ang, about), pc.r))
        else:
            out.append(pc.mapped(lambda p: rot(p, ang, about)))
    return out


def translate_loop(loop, d):
    out = []
    for pc in loop:
        if pc.kind == 'arc':
            out.append(pc.translated(d))
        elif pc.kind == 'circle':
            out.append(Circle((pc.c[0] + d[0], pc.c[1] + d[1]), pc.r))
        else:
            out.append(pc.mapped(lambda p: (p[0] + d[0], p[1] + d[1])))
    return out


def loop_points(loop, tol=0.01):
    """The loop as a closed polygon (first point not repeated)."""
    pts = []
    for pc in loop:
        q = pc.points(tol)
        if pts and dist(pts[-1], q[0]) < 1e-9:
            q = q[1:]
        pts.extend(q)
    if len(pts) > 1 and dist(pts[0], pts[-1]) < 1e-9:
        pts.pop()
    return pts


def loop_gaps(loop):
    """Largest distance between the end of a piece and the start of the next."""
    if len(loop) == 1 and loop[0].kind == 'circle':
        return 0.0
    return max(dist(loop[i].end, loop[(i + 1) % len(loop)].start) for i in range(len(loop)))


def signed_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return a * 0.5


def point_in_poly(p, pts):
    x, y = p
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y):
            xc = xi + (y - yi) * (xj - xi) / (yj - yi)
            if xc > x:
                inside = not inside
        j = i
    return inside


def seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-24:
        return dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def poly_dist(p, pts):
    n = len(pts)
    return min(seg_dist(p, pts[i], pts[(i + 1) % n]) for i in range(n))


def self_intersects(pts):
    """True if a closed polygon crosses itself (O(n^2), test use)."""
    n = len(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = pts[j], pts[(j + 1) % n]
            d1, d2 = cross(a, b, c), cross(a, b, d)
            d3, d4 = cross(c, d, a), cross(c, d, b)
            if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and \
                    abs(d1) > 1e-12 and abs(d2) > 1e-12 and abs(d3) > 1e-12 and abs(d4) > 1e-12:
                return True
    return False
