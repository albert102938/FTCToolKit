"""Robust-enough 2D boolean for one pocket candidate.

result = candidate  AND  inside(outer)  AND NOT  union(keep-out shapes)

Instead of a classic polygon clipper we build the planar arrangement of all
nearby segments, keep every edge that separates "inside" from "outside" (the
predicate is evaluated just left and right of each edge midpoint), and chain
those edges into loops. This handles overlapping/touching keep-outs, collinear
edges and islands without the special cases a Weiler-Atherton style clipper
needs. Every edge carries a *tag* (``None`` for straight geometry or
``('arc', cx, cy, r)``) so true arcs can be recovered afterwards.
"""

import math

from . import geom as G


class Shape(object):
    """A simple polygon whose edges carry tags."""

    __slots__ = ('pts', 'tags', 'bb', '_rows')

    def __init__(self, pts, tags=None):
        if G.signed_area(pts) < 0:
            pts = list(reversed(pts))
            if tags is not None:
                # edge i (pts[i] -> pts[i+1]) maps to reversed edge n-2-i
                n = len(tags)
                tags = [tags[(n - 2 - i) % n] for i in range(n)]
        self.pts = pts
        self.tags = tags if tags is not None else [None] * len(pts)
        self.bb = G.bbox(pts)
        self._rows = None

    def _build_rows(self):
        # edges bucketed by horizontal band: a ray cast only needs the edges
        # that span the point's y, which all sit in the point's band
        pts = self.pts
        n = len(pts)
        y0, y1 = self.bb[1], self.bb[3]
        nr = max(1, min(512, int(n ** 0.5 * 2)))
        h = (y1 - y0) / nr or 1.0
        rows = [[] for _ in range(nr)]
        for i in range(n):
            a = pts[i - 1]
            b = pts[i]
            lo, hi = (a[1], b[1]) if a[1] < b[1] else (b[1], a[1])
            r0 = max(0, min(nr - 1, int((lo - y0) / h)))
            r1 = max(0, min(nr - 1, int((hi - y0) / h)))
            for r in range(r0, r1 + 1):
                rows[r].append((b[0], b[1], a[0], a[1]))
        self._rows = (y0, h, nr, rows)

    def contains(self, p):
        bb = self.bb
        if p[0] < bb[0] or p[0] > bb[2] or p[1] < bb[1] or p[1] > bb[3]:
            return False
        if len(self.pts) < 48:
            return G.point_in_poly(p, self.pts)
        if self._rows is None:
            self._build_rows()
        y0, h, nr, rows = self._rows
        x, y = p
        inside = False
        for xi, yi, xj, yj in rows[max(0, min(nr - 1, int((y - y0) / h)))]:
            if (yi > y) != (yj > y):
                if x < xi + (y - yi) * (xj - xi) / (yj - yi):
                    inside = not inside
        return inside


class _PointPool(object):
    def __init__(self, snap):
        self.snap = snap
        self.inv = 1.0 / snap
        self.grid = {}
        self.pts = []

    def get(self, p):
        kx = int(math.floor(p[0] * self.inv))
        ky = int(math.floor(p[1] * self.inv))
        s2 = (self.snap * 1.5) ** 2
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for idx in self.grid.get((kx + dx, ky + dy), ()):
                    q = self.pts[idx]
                    if (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 <= s2:
                        return idx
        idx = len(self.pts)
        self.pts.append(p)
        self.grid.setdefault((kx, ky), []).append(idx)
        return idx


def _seg_bb(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def _shape_edges_inside_bb(shape, bb, pad, prio, out):
    pts = shape.pts
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        sbb = _seg_bb(a, b)
        if G.bbox_overlap(sbb, bb, pad):
            out.append((a, b, shape.tags[i], prio, sbb))


def clip(cand, outer, keepouts, scale):
    """Return a list of ``(outer_loop, [hole_loops])``.

    Each loop is a list of ``(point, tag)``; edge k goes from loop[k] to
    loop[k+1] and carries loop[k]'s tag. Outer loops are CCW, holes CW.
    """
    bb = cand.bb
    pad = scale * 1e-6
    snap = scale * 1e-9
    delta = scale * 1e-7

    ko = [s for s in keepouts if G.bbox_overlap(s.bb, bb, pad)]

    segs = []
    _shape_edges_inside_bb(cand, bb, pad, 0, segs)
    n_cand = len(segs)
    if outer is not None:
        _shape_edges_inside_bb(outer, bb, pad, 2, segs)
    for s in ko:
        _shape_edges_inside_bb(s, bb, pad, 1, segs)

    def inside(p):
        if not cand.contains(p):
            return False
        if outer is not None and not outer.contains(p):
            return False
        for s in ko:
            if s.contains(p):
                return False
        return True

    # Fast path: nothing nearby cuts the candidate.
    if len(segs) == n_cand:
        probe = G.centroid(cand.pts)
        if outer is not None and not outer.contains(probe):
            return []
        for s in ko:
            if s.contains(probe):
                return []
        return [([(p, t) for p, t in zip(cand.pts, cand.tags)], [])]

    # --- split segments at all mutual intersections -----------------------
    nseg = len(segs)
    params = [[0.0, 1.0] for _ in range(nseg)]
    eps = snap * 4

    def pair(i, j):
        a, b = segs[i][0], segs[i][1]
        c, d = segs[j][0], segs[j][1]
        r = (b[0] - a[0], b[1] - a[1])
        rr = r[0] * r[0] + r[1] * r[1]
        if rr < 1e-300:
            return
        s = (d[0] - c[0], d[1] - c[1])
        ss = s[0] * s[0] + s[1] * s[1]
        if ss < 1e-300:
            return
        den = G.cross(r, s)
        qp = (c[0] - a[0], c[1] - a[1])
        if abs(den) <= 1e-12 * math.sqrt(rr * ss):
            # parallel: if collinear, split at overlapping endpoints
            if abs(G.cross(qp, r)) / math.sqrt(rr) > eps:
                return
            for pnt in (c, d):
                t = G.dot(G.sub(pnt, a), r) / rr
                if 0.0 < t < 1.0:
                    params[i].append(t)
            for pnt in (a, b):
                u = G.dot(G.sub(pnt, c), s) / ss
                if 0.0 < u < 1.0:
                    params[j].append(u)
            return
        t = G.cross(qp, s) / den
        u = G.cross(qp, r) / den
        tol_t = eps / math.sqrt(rr)
        tol_u = eps / math.sqrt(ss)
        if -tol_t <= t <= 1 + tol_t and -tol_u <= u <= 1 + tol_u:
            params[i].append(min(1.0, max(0.0, t)))
            params[j].append(min(1.0, max(0.0, u)))

    # sweep over x so only segments whose boxes overlap are tested
    order = sorted(range(nseg), key=lambda k: segs[k][4][0])
    active = []
    for i in order:
        bbi = segs[i][4]
        x0 = bbi[0] - eps
        keep = []
        for j in active:
            bbj = segs[j][4]
            if bbj[2] < x0:
                continue
            keep.append(j)
            if bbj[1] <= bbi[3] + eps and bbi[1] <= bbj[3] + eps:
                pair(i, j)
        keep.append(i)
        active = keep

    pool = _PointPool(snap)
    edges = {}
    for i in range(nseg):
        a, b, tag, prio, _ = segs[i]
        ts = sorted(set(params[i]))
        prev = pool.get(a)
        for t in ts[1:]:
            p = b if t >= 1.0 else G.lerp(a, b, t)
            cur = pool.get(p)
            if cur != prev:
                key = (prev, cur) if prev < cur else (cur, prev)
                old = edges.get(key)
                if old is None or prio < old[1]:
                    edges[key] = (tag, prio)
            prev = cur

    pts = pool.pts
    # --- classify -----------------------------------------------------------
    bnd = []  # (u, v, tag) with region on the left
    for (u, v), (tag, _) in edges.items():
        pu, pv = pts[u], pts[v]
        d = G.sub(pv, pu)
        L = G.length(d)
        if L <= snap:
            continue
        nrm = (-d[1] / L, d[0] / L)
        m = ((pu[0] + pv[0]) * 0.5, (pu[1] + pv[1]) * 0.5)
        lin = inside((m[0] + nrm[0] * delta, m[1] + nrm[1] * delta))
        rin = inside((m[0] - nrm[0] * delta, m[1] - nrm[1] * delta))
        if lin == rin:
            continue
        if lin:
            bnd.append((u, v, tag))
        else:
            bnd.append((v, u, tag))

    if not bnd:
        return []

    # --- chain into loops ---------------------------------------------------
    out_edges = {}
    for k, (u, v, tag) in enumerate(bnd):
        out_edges.setdefault(u, []).append(k)
    used = [False] * len(bnd)
    loops = []
    for k0 in range(len(bnd)):
        if used[k0]:
            continue
        loop = []
        k = k0
        guard = 0
        while True:
            used[k] = True
            u, v, tag = bnd[k]
            loop.append((pts[u], tag))
            if v == bnd[k0][0]:
                break
            cands = [e for e in out_edges.get(v, ()) if not used[e]]
            if not cands:
                loop = None
                break
            if len(cands) == 1:
                k = cands[0]
            else:
                din = G.norm(G.sub(pts[v], pts[u]))
                best = None
                best_ang = -10.0
                for e in cands:
                    dout = G.norm(G.sub(pts[bnd[e][1]], pts[v]))
                    ang = math.atan2(G.cross(din, dout), G.dot(din, dout))
                    if ang > best_ang:
                        best_ang, best = ang, e
                k = best
            guard += 1
            if guard > 100000:
                loop = None
                break
        if loop and len(loop) >= 3:
            loops.append(loop)

    outers = []
    holes = []
    for lp in loops:
        a = G.signed_area([p for p, _ in lp])
        if a > 0:
            outers.append((lp, a))
        elif a < 0:
            holes.append(lp)
    result = []
    for lp, a in outers:
        result.append((lp, []))
    for h in holes:
        hp = h[0][0]
        best = None
        best_a = None
        for idx, (lp, a) in enumerate(outers):
            if G.point_in_poly(G.centroid([p for p, _ in h]), [p for p, _ in lp]) or \
                    G.point_in_poly(hp, [p for p, _ in lp]):
                if best is None or a < best_a:
                    best, best_a = idx, a
        if best is not None:
            result[best][1].append(h)
    return result
