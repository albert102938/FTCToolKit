"""Line / arc primitives, loop reconstruction and corner filleting.

A pocket outline leaves the boolean step as a polygon whose edges carry tags.
Here consecutive edges are merged back into true lines and arcs, and every
corner gets a tangent fillet so a router end mill can actually cut it.
"""

import math

from . import geom as G

TWO_PI = 2.0 * math.pi


def _norm_angle_pos(a):
    a = math.fmod(a, TWO_PI)
    if a < 0:
        a += TWO_PI
    return a


class Line(object):
    kind = 'line'

    def __init__(self, a, b):
        self.a = a
        self.b = b

    @property
    def dir(self):
        return G.norm(G.sub(self.b, self.a))

    def length(self):
        return G.dist(self.a, self.b)

    def tan_start(self):
        return self.dir

    def tan_end(self):
        return self.dir

    def param(self, p):
        return G.dot(G.sub(p, self.a), self.dir)

    def offset(self, d):
        n = G.left_normal(self.dir)
        return ('L', G.add(self.a, G.mul(n, d)), self.dir)

    def curve(self):
        return ('L', self.a, self.dir)

    def at(self, s):
        return G.add(self.a, G.mul(self.dir, s))

    def foot(self, p):
        d = self.dir
        return G.add(self.a, G.mul(d, G.dot(G.sub(p, self.a), d)))

    def mid(self):
        return G.lerp(self.a, self.b, 0.5)

    def with_ends(self, a, b):
        return Line(a, b)

    def points(self, tol):
        return [self.a]

    def reversed(self):
        return Line(self.b, self.a)


class Arc(object):
    kind = 'arc'

    def __init__(self, a, b, c, r, sweep):
        self.a = a
        self.b = b
        self.c = c
        self.r = r
        self.sweep = sweep  # signed: > 0 counter-clockwise

    @property
    def a0(self):
        return math.atan2(self.a[1] - self.c[1], self.a[0] - self.c[0])

    def length(self):
        return abs(self.sweep) * self.r

    def _tan_at(self, p):
        v = G.norm(G.sub(p, self.c))
        if self.sweep > 0:
            return (-v[1], v[0])
        return (v[1], -v[0])

    def tan_start(self):
        return self._tan_at(self.a)

    def tan_end(self):
        return self._tan_at(self.b)

    def param(self, p):
        ang = math.atan2(p[1] - self.c[1], p[0] - self.c[0]) - self.a0
        if self.sweep < 0:
            ang = -ang
        ang = _norm_angle_pos(ang)
        if ang > abs(self.sweep) + (TWO_PI - abs(self.sweep)) * 0.5:
            ang -= TWO_PI
        return ang * self.r

    def offset(self, d):
        rr = self.r - d if self.sweep > 0 else self.r + d
        if rr <= 1e-12:
            return None
        return ('C', self.c, rr)

    def curve(self):
        return ('C', self.c, self.r)

    def foot(self, p):
        v = G.norm(G.sub(p, self.c))
        return (self.c[0] + v[0] * self.r, self.c[1] + v[1] * self.r)

    def at(self, s):
        return self.point_at_angle(self.a0 + math.copysign(s / self.r, self.sweep))

    def point_at_angle(self, ang):
        return (self.c[0] + self.r * math.cos(ang), self.c[1] + self.r * math.sin(ang))

    def mid(self):
        return self.point_at_angle(self.a0 + self.sweep * 0.5)

    def with_ends(self, a, b):
        sweep = _sweep_between(self.c, a, b, self.sweep > 0)
        return Arc(a, b, self.c, self.r, sweep)

    def points(self, tol):
        n = G.segments_for(self.r, abs(self.sweep), tol)
        a0 = self.a0
        pts = [self.a]
        for i in range(1, n):
            pts.append(self.point_at_angle(a0 + self.sweep * i / n))
        return pts

    def reversed(self):
        return Arc(self.b, self.a, self.c, self.r, -self.sweep)


class Circle(object):
    kind = 'circle'

    def __init__(self, c, r):
        self.c = c
        self.r = r

    def points(self, tol):
        return G.circle_poly(self.c, self.r, tol)


def _sweep_between(c, a, b, ccw):
    a0 = math.atan2(a[1] - c[1], a[0] - c[0])
    a1 = math.atan2(b[1] - c[1], b[0] - c[0])
    if ccw:
        return _norm_angle_pos(a1 - a0)
    return -_norm_angle_pos(a0 - a1)


# ---------------------------------------------------------------------------
# curve intersections (infinite lines / full circles)
# ---------------------------------------------------------------------------

def intersect(c1, c2):
    if c1[0] == 'C' and c2[0] == 'L':
        c1, c2 = c2, c1
    if c1[0] == 'L' and c2[0] == 'L':
        p1, d1 = c1[1], c1[2]
        p2, d2 = c2[1], c2[2]
        den = G.cross(d1, d2)
        if abs(den) < 1e-12:
            return []
        t = G.cross(G.sub(p2, p1), d2) / den
        return [G.add(p1, G.mul(d1, t))]
    if c1[0] == 'L' and c2[0] == 'C':
        p, d = c1[1], c1[2]
        c, R = c2[1], c2[2]
        f = G.sub(p, c)
        b = G.dot(f, d)
        cc = G.dot(f, f) - R * R
        disc = b * b - cc
        if disc < -1e-14:
            return []
        disc = math.sqrt(max(0.0, disc))
        return [G.add(p, G.mul(d, -b - disc)), G.add(p, G.mul(d, -b + disc))]
    # circle - circle
    c0, r0 = c1[1], c1[2]
    cB, r1 = c2[1], c2[2]
    d = G.dist(c0, cB)
    if d < 1e-12 or d > r0 + r1 + 1e-9 or d < abs(r0 - r1) - 1e-9:
        return []
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r0 * r0 - a * a))
    u = G.norm(G.sub(cB, c0))
    m = G.add(c0, G.mul(u, a))
    n = G.left_normal(u)
    return [G.add(m, G.mul(n, h)), G.add(m, G.mul(n, -h))]


def _nearest(pts, p):
    best = None
    bd = float('inf')
    for q in pts:
        d = G.dist(q, p)
        if d < bd:
            bd, best = d, q
    return best, bd


# ---------------------------------------------------------------------------
# tagged polygon loop -> primitives
# ---------------------------------------------------------------------------

def _same_tag(t1, t2, tol):
    if t1 is None or t2 is None:
        return t1 is None and t2 is None
    return (abs(t1[1] - t2[1]) <= tol and abs(t1[2] - t2[2]) <= tol and
            abs(t1[3] - t2[3]) <= tol)


def loop_to_prims(loop, tol):
    """``loop`` is ``[(point, tag), ...]`` (CCW). Returns a list of prims."""
    n = len(loop)
    if n < 2:
        return []
    # all one circle?
    t0 = loop[0][1]
    if t0 is not None and all(_same_tag(t, t0, tol) for _, t in loop):
        return [Circle((t0[1], t0[2]), t0[3])]

    # start at a tag change
    start = 0
    for i in range(n):
        if not _same_tag(loop[i][1], loop[i - 1][1], tol):
            start = i
            break
    loop = loop[start:] + loop[:start]

    groups = []
    for p, t in loop:
        if groups and _same_tag(groups[-1][1], t, tol) and t is not None:
            groups[-1][0].append(p)
        else:
            groups.append(([p], t))

    prims = []
    for gi, (pts, t) in enumerate(groups):
        nxt = groups[(gi + 1) % len(groups)][0][0]
        if t is None:
            prims.append(Line(pts[0], nxt))
        else:
            c = (t[1], t[2])
            r = t[3]
            chain = pts + [nxt]
            sweep = 0.0
            for k in range(len(chain) - 1):
                v1 = G.sub(chain[k], c)
                v2 = G.sub(chain[k + 1], c)
                sweep += math.atan2(G.cross(v1, v2), G.dot(v1, v2))
            prims.append(Arc(pts[0], nxt, c, r, sweep))
    return merge_collinear(prims, tol)


def merge_collinear(prims, tol):
    prims = list(prims)
    changed = True
    while changed and len(prims) > 2:
        changed = False
        n = len(prims)
        for i in range(n):
            p = prims[i]
            if p.length() < tol * 0.01:
                # drop a degenerate primitive, glue its neighbours
                j = (i + 1) % n
                prims[j] = prims[j].with_ends(prims[i - 1].b, prims[j].b)
                del prims[i]
                changed = True
                break
            q = prims[i - 1]
            if p.kind == 'line' and q.kind == 'line':
                d1, d2 = q.dir, p.dir
                if abs(G.cross(d1, d2)) < 1e-7 and G.dot(d1, d2) > 0:
                    prims[i - 1] = Line(q.a, p.b)
                    del prims[i]
                    changed = True
                    break
    return prims


# ---------------------------------------------------------------------------
# filleting
# ---------------------------------------------------------------------------

def _bridge(prims, j, r, k=1):
    """Replace prims[j .. j+k-1] by one fillet arc tangent to their neighbours.

    The sliver between that arc and prims[j] is left as material: this is the
    shape an end mill of radius r actually produces when it cannot reach into
    the corner region.
    """
    n = len(prims)
    if n < k + 2:
        return None
    j %= n
    P, N = prims[(j - 1) % n], prims[(j + k) % n]
    o1 = P.offset(r)
    o2 = N.offset(r)
    if o1 is None or o2 is None:
        return None
    cands = intersect(o1, o2)
    if not cands:
        return None
    best = None
    for O in cands:
        T1 = P.foot(O)
        T2 = N.foot(O)
        s1 = P.param(T1)
        s2 = N.param(T2)
        if not (1e-9 < s1 < P.length() - 1e-9 and 1e-9 < s2 < N.length() - 1e-9):
            continue
        sw = _sweep_between(O, T1, T2, True)
        if sw > math.pi * 1.05:
            continue
        if best is None or sw < best[3]:
            best = (O, T1, T2, sw)
    if best is None:
        return None
    O, T1, T2, sw = best
    P2 = P.with_ends(P.a, T1)
    N2 = N.with_ends(T2, N.b)
    arc = Arc(T1, T2, O, r, sw)
    # rebuild starting at P so index arithmetic stays simple
    rest = [prims[(j + k + 1 + m) % n] for m in range(n - k - 2)]
    return [P2, arc, N2] + rest


def fillet_loop(prims, r, tol):
    """Fillet every corner of a closed CCW loop with radius r.

    Returns a new list of prims or None if the loop cannot be filleted.
    """
    if len(prims) == 1 and prims[0].kind == 'circle':
        return prims
    if r <= 0:
        return prims
    # absorb tiny primitives (slivers where several keep-outs meet)
    tiny = max(tol, r * 0.05)
    prims = list(prims)
    k = 0
    while k < len(prims) and len(prims) > 2:
        if prims[k].length() < tiny:
            n = len(prims)
            j = (k + 1) % n
            prims[j] = prims[j].with_ends(prims[k - 1].b, prims[j].b)
            del prims[k]
            k = 0
            continue
        k += 1
    prims = merge_collinear(prims, tol)
    min_turn = math.radians(3.0)
    for _attempt in range(len(prims) + 4):
        n = len(prims)
        if n < 2:
            return None
        lens = [p.length() for p in prims]
        start_trim = [0.0] * n
        end_trim = list(lens)
        fil = [None] * n
        bad = None
        for i in range(n):
            P1, P2 = prims[i - 1], prims[i]
            t1, t2 = P1.tan_end(), P2.tan_start()
            ang = math.atan2(G.cross(t1, t2), G.dot(t1, t2))
            if abs(ang) < min_turn:
                continue
            if abs(ang) > math.radians(170.0):
                # near-cusp: decide the turn direction from the curves
                # themselves rather than from the (ambiguous) tangents
                e = min(lens[i - 1], lens[i]) * 0.25
                q1 = G.sub(P1.at(lens[i - 1] - e), P2.a)
                q2 = G.sub(P2.at(e), P2.a)
                c = G.cross(q1, q2)
                if abs(c) > 1e-18:
                    ang = math.copysign(abs(ang), -c)
            side = 1.0 if ang > 0 else -1.0
            o1 = P1.offset(side * r)
            o2 = P2.offset(side * r)
            if o1 is None or o2 is None:
                bad = ('corner', i)
                break
            cands = intersect(o1, o2)
            if not cands:
                bad = ('corner', i)
                break
            corner = P2.a
            eps = 1e-9
            found = None
            for O in sorted(cands, key=lambda q: G.dist(q, corner)):
                T1 = P1.foot(O)
                T2 = P2.foot(O)
                s1 = P1.param(T1)
                s2 = P2.param(T2)
                if -eps <= s1 <= lens[i - 1] + eps and -eps <= s2 <= lens[i] + eps:
                    found = (O, T1, T2, s1, s2)
                    break
            if found is None:
                bad = ('corner', i)
                break
            O, T1, T2, s1, s2 = found
            end_trim[i - 1] = s1
            start_trim[i] = s2
            fil[i] = (T1, T2, O, side)
        if bad is None:
            for i in range(n):
                if start_trim[i] > end_trim[i] + 1e-9:
                    bad = ('prim', i)
                    break
        if bad is None:
            break
        kind, i = bad
        if kind == 'prim':
            tries = [(i, 1), (i - 1, 2), (i, 2), (i - 1, 3)]
        else:
            short, other = (i, i - 1) if lens[i] < lens[i - 1] else (i - 1, i)
            tries = [(short, 1), (other, 1), (i - 1, 2), (i, 2), (i - 2, 2),
                     (i - 2, 3), (i - 1, 3)]
        nxt = None
        for j, k in tries:
            nxt = _bridge(prims, j, r, k)
            if nxt is not None:
                break
        if nxt is None:
            return None
        prims = nxt
    else:
        return None

    # assemble trimmed primitives and fillet arcs
    n = len(prims)
    starts = []
    ends = []
    for i in range(n):
        P = prims[i]
        s = fil[i][1] if fil[i] is not None else P.a
        e = fil[(i + 1) % n][0] if fil[(i + 1) % n] is not None else P.b
        starts.append(s)
        ends.append(e)
    # make shared points identical objects
    for i in range(n):
        if fil[(i + 1) % n] is None:
            ends[i] = starts[(i + 1) % n]
    out = []
    for i in range(n):
        f = fil[i]
        if f is not None:
            T1, T2, O, side = f
            sw = _sweep_between(O, T1, T2, side > 0)
            if abs(sw) > 1e-9:
                out.append(Arc(ends[i - 1], starts[i], O, r, sw))
        P = prims[i]
        if G.dist(starts[i], ends[i]) > 1e-9:
            out.append(P.with_ends(starts[i], ends[i]))
        elif out:
            # zero-length leftover: glue neighbours together
            pass
    # glue: ensure each prim starts exactly where the previous ends
    for i in range(len(out)):
        prev = out[i - 1]
        cur = out[i]
        if cur.a is not prev.b:
            if G.dist(cur.a, prev.b) < 1e-7:
                out[i] = cur.with_ends(prev.b, cur.b) if cur.kind == 'line' else \
                    Arc(prev.b, cur.b, cur.c, cur.r, cur.sweep)
            else:
                return None
    if len(out) < 2:
        return None
    return out


def prims_polygon(prims, tol):
    pts = []
    for p in prims:
        pts.extend(p.points(tol))
    return pts


def clean_loop(prims, tiny=0.002, flat=math.radians(1.5)):
    """Remove pieces too small to draw, keeping the loop exactly closed.

    Almost-flat or very short arcs become lines; a piece shorter than
    ``tiny`` is removed and a neighbour stretched over its place (a line if
    there is one), so every piece still starts exactly where the one before
    it ends. Returns None if too little is left."""
    if len(prims) == 1 and prims[0].kind == 'circle':
        return prims
    out = []
    for pr in prims:
        if pr.kind == 'arc' and (abs(pr.sweep) < flat or pr.length() < tiny * 1.5):
            pr = Line(pr.a, pr.b)
        out.append(pr)
    k = 0
    while k < len(out) and len(out) > 3:
        if out[k].length() >= tiny:
            k += 1
            continue
        n = len(out)
        i, j = (k - 1) % n, (k + 1) % n
        if out[i].kind == 'line':
            out[i] = Line(out[i].a, out[k].b)
        elif out[j].kind == 'line':
            out[j] = Line(out[k].a, out[j].b)
        else:
            out[j] = out[j].with_ends(out[k].a, out[j].b)
        del out[k]
        k = 0
    if len(out) < 2 or (len(out) < 3 and all(p.kind == 'line' for p in out)):
        return None
    # the loop must close on exactly the same point
    for i in range(len(out)):
        nx = out[(i + 1) % len(out)]
        if out[i].b != nx.a:
            out[(i + 1) % len(out)] = nx.with_ends(out[i].b, nx.b)
    # and every arc must really run through its own ends: Fusion takes an
    # arc whose ends are a few microns off its circle, but the edges it then
    # makes do not meet, and a sketch of them has open pockets
    out = [true_arc(pr, flat) for pr in out]
    return out


def true_arc(pr, flat=math.radians(1.5), tol=1e-7):
    """The arc moved onto the circle through its two ends: the centre that
    is nearest the old one on their bisector (a line if almost flat)."""
    if pr.kind != 'arc':
        return pr
    a, b, c = pr.a, pr.b, pr.c
    if (abs(math.hypot(a[0] - c[0], a[1] - c[1]) - pr.r) <= tol and
            abs(math.hypot(b[0] - c[0], b[1] - c[1]) - pr.r) <= tol):
        return pr
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy)
    if ln < 1e-9:
        return pr
    m = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
    n = (-dy / ln, dx / ln)
    t = (c[0] - m[0]) * n[0] + (c[1] - m[1]) * n[1]
    c2 = (m[0] + t * n[0], m[1] + t * n[1])
    r2 = math.hypot(a[0] - c2[0], a[1] - c2[1])
    sweep = _sweep_between(c2, a, b, pr.sweep > 0)
    if abs(sweep) < flat:
        return Line(a, b)
    return Arc(a, b, c2, r2, sweep)
