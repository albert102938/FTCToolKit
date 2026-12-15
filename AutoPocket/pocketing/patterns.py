"""Pattern generators.

Every generator returns a list of cells ``('poly', [pts])``: convex polygons
whose edges are rib centre lines.

``size`` is the nominal pocket size: every pattern is scaled so one cell
covers roughly ``size * size`` of area, so switching styles keeps a similar
pocket count.
"""

import math
import random

from . import geom as G
from . import delaunay

SQ3 = math.sqrt(3.0)

STYLES = [
    ('triangles', 'Triangles (isogrid)'),
    ('truss', 'Truss (ribs connect holes)'),
    ('voronoi', 'Voronoi (organic)'),
    ('hexagons', 'Hexagons (honeycomb)'),
    ('pentagons', 'Pentagons (Cairo)'),
]


def _local_bbox(pts, origin, angle, pad):
    loc = [G.rotate(p, -angle, origin) for p in pts]
    bb = G.bbox(loc)
    return (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)


def _to_world(poly, origin, angle):
    return [G.rotate((p[0] + origin[0], p[1] + origin[1]), angle, origin) for p in poly]


def _span(lo, hi, step, offset=0.0):
    i0 = int(math.floor((lo - offset) / step)) - 1
    i1 = int(math.ceil((hi - offset) / step)) + 1
    return range(i0, i1 + 1)


def _overlaps(poly, bb):
    pb = G.bbox(poly)
    return G.bbox_overlap(pb, bb)


def triangles(outer_pts, size, origin, angle):
    L = size * math.sqrt(4.0 / SQ3)
    h = L * SQ3 / 2.0
    bb = _local_bbox(outer_pts, origin, angle, L)
    bb = (bb[0] - origin[0], bb[1] - origin[1], bb[2] - origin[0], bb[3] - origin[1])
    cells = []
    for j in _span(bb[1], bb[3], h):
        y0 = j * h
        y1 = y0 + h
        shift = j * L * 0.5
        for i in _span(bb[0] - shift, bb[2] - shift, L):
            x0 = i * L + shift
            up = [(x0, y0), (x0 + L, y0), (x0 + L * 0.5, y1)]
            dn = [(x0 + L, y0), (x0 + L * 1.5, y1), (x0 + L * 0.5, y1)]
            for t in (up, dn):
                if _overlaps(t, bb):
                    cells.append(('poly', _to_world(t, origin, angle)))
    return cells


def hexagons(outer_pts, size, origin, angle):
    a = size * math.sqrt(2.0 / (3.0 * SQ3))
    bb = _local_bbox(outer_pts, origin, angle, 2 * a)
    bb = (bb[0] - origin[0], bb[1] - origin[1], bb[2] - origin[0], bb[3] - origin[1])
    dx = 1.5 * a
    dy = SQ3 * a
    cells = []
    for i in _span(bb[0], bb[2], dx):
        for j in _span(bb[1], bb[3], dy):
            # shift by (a, 0) so a hexagon vertex sits on the origin
            cx = i * dx + a
            cy = j * dy + (dy * 0.5 if i % 2 else 0.0)
            poly = [(cx + a * math.cos(k * math.pi / 3), cy + a * math.sin(k * math.pi / 3))
                    for k in range(6)]
            if _overlaps(poly, bb):
                cells.append(('poly', _to_world(poly, origin, angle)))
    return cells


def pentagons(outer_pts, size, origin, angle):
    """Cairo pentagonal tiling with equal edge lengths."""
    g = size
    h = (4.0 - math.sqrt(7.0)) / 6.0  # gives equal edges
    bb = _local_bbox(outer_pts, origin, angle, 2 * g)
    bb = (bb[0] - origin[0], bb[1] - origin[1], bb[2] - origin[0], bb[3] - origin[1])

    def pieces(i, j):
        """Per side of unit square (i, j): the polygon piece adjacent to it."""
        x, y = float(i), float(j)
        A, B, C, D = (x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)
        if (i + j) % 2 == 0:  # vertical pair
            P, Q = (x + 0.5, y + h), (x + 0.5, y + 1 - h)
            return {'L': [A, P, Q, D], 'R': [B, C, Q, P], 'B': [A, B, P], 'T': [D, Q, C]}
        P, Q = (x + h, y + 0.5), (x + 1 - h, y + 0.5)
        return {'L': [A, P, D], 'R': [B, C, Q], 'B': [A, B, Q, P], 'T': [D, P, Q, C]}

    def convex_union(pts):
        uniq = []
        for p in pts:
            if all(G.dist(p, q) > 1e-9 for q in uniq):
                uniq.append(p)
        cx = sum(p[0] for p in uniq) / len(uniq)
        cy = sum(p[1] for p in uniq) / len(uniq)
        uniq.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
        return uniq

    cells = []
    i0, i1 = int(math.floor(bb[0] / g)) - 1, int(math.ceil(bb[2] / g)) + 1
    j0, j1 = int(math.floor(bb[1] / g)) - 1, int(math.ceil(bb[3] / g)) + 1
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            here = pieces(i, j)
            # vertical grid edge on the left side of square (i, j)
            left = pieces(i - 1, j)
            pv = convex_union(left['R'] + here['L'])
            # horizontal grid edge on the bottom side of square (i, j)
            below = pieces(i, j - 1)
            ph = convex_union(below['T'] + here['B'])
            for p in (pv, ph):
                poly = [(q[0] * g, q[1] * g) for q in p]
                if _overlaps(poly, bb):
                    cells.append(('poly', _to_world(poly, origin, angle)))
    return cells


def _hex_points(bb, spacing, rng, jitter):
    dy = spacing * SQ3 / 2.0
    pts = []
    j = 0
    y = bb[1]
    while y <= bb[3]:
        x = bb[0] + (spacing * 0.5 if j % 2 else 0.0)
        while x <= bb[2]:
            if jitter > 0:
                r = spacing * 0.5 * jitter * math.sqrt(rng.random())
                a = rng.random() * 2 * math.pi
                pts.append((x + r * math.cos(a), y + r * math.sin(a)))
            else:
                pts.append((x, y))
            x += spacing
        y += dy
        j += 1
    return pts


def _ring_radius(anchor_r, size, margin):
    return max(anchor_r + margin + size * 0.45, size * 0.6)


def voronoi(outer_pts, size, angle, anchors, seed, randomness, relax, margin):
    rng = random.Random(seed)
    spacing = size * math.sqrt(2.0 / SQ3)
    bb = G.bbox(outer_pts)
    pad = spacing * 1.5
    box = (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)
    free = _hex_points(box, spacing, rng, randomness)
    cxy = ((bb[0] + bb[2]) * 0.5, (bb[1] + bb[3]) * 0.5)
    if angle:
        free = [G.rotate(p, angle, cxy) for p in free]

    fixed = []
    keep_out = []  # (center, radius) free seeds must stay out of
    placed = []
    for c, r in sorted(anchors, key=lambda a: -a[1]):
        rho = _ring_radius(r, size, margin)
        # stay clear of rings already placed around neighbouring holes so the
        # hole centre is still a Voronoi vertex (ribs meet in the middle)
        for pc, pr in placed:
            rho = min(rho, G.dist(c, pc) - pr * 1.1)
        if rho < r + margin * 0.5 or rho < spacing * 0.25:
            continue
        placed.append((c, rho))
        k = int(round(2 * math.pi * rho / spacing))
        k = max(3, min(8, k))
        a0 = rng.random() * 2 * math.pi
        for m in range(k):
            a = a0 + 2 * math.pi * m / k
            fixed.append((c[0] + rho * math.cos(a), c[1] + rho * math.sin(a)))
        keep_out.append((c, rho * 1.08))
    free = [p for p in free if all(G.dist(p, c) > r + spacing * 0.3 for c, r in keep_out)]

    seeds = fixed + free
    nfix = len(fixed)
    for _ in range(max(0, int(relax))):
        cells = delaunay.voronoi_cells(seeds, box, spacing)
        new = list(seeds[:nfix])
        for k in range(nfix, len(seeds)):
            poly = cells[k]
            p = G.centroid(poly) if poly else seeds[k]
            for c, r in keep_out:
                d = G.dist(p, c)
                if d < r:
                    v = G.norm(G.sub(p, c)) if d > 1e-12 else (1.0, 0.0)
                    p = G.add(c, G.mul(v, r))
            new.append(p)
        seeds = new
    cells = delaunay.voronoi_cells(seeds, box, spacing)
    return [('poly', c) for c in cells if len(c) >= 3]


def truss(outer_pts, holes_pts, size, anchors, seed, relax, margin, rib=0.3, min_h=0.0):
    rng = random.Random(seed)
    t = size * math.sqrt(4.0 / SQ3)
    fixed = []
    for c, r in anchors:
        fixed.append(c)

    # boundary samples: corners plus evenly spaced points
    n = len(outer_pts)
    bpts = []
    for i in range(n):
        a = outer_pts[i - 1]
        b = outer_pts[i]
        c = outer_pts[(i + 1) % n]
        d1 = G.norm(G.sub(b, a))
        d2 = G.norm(G.sub(c, b))
        if abs(math.atan2(G.cross(d1, d2), G.dot(d1, d2))) > math.radians(25):
            bpts.append((i, b, True))
    corners = [p for _, p, _ in bpts]
    # walk the boundary and drop a point every ~t
    perim = []
    acc = 0.0
    last = None
    for i in range(n + 1):
        p = outer_pts[i % n]
        if last is not None:
            acc += G.dist(last, p)
        perim.append((acc, p))
        last = p
    total = acc
    samples = list(corners)
    if total > 0:
        k = max(3, int(round(total / t)))
        step = total / k
        idx = 0
        for m in range(k):
            s = m * step
            while idx < len(perim) - 2 and perim[idx + 1][0] < s:
                idx += 1
            s0, p0 = perim[idx]
            s1, p1 = perim[idx + 1]
            q = G.lerp(p0, p1, 0 if s1 - s0 < 1e-12 else (s - s0) / (s1 - s0))
            if all(G.dist(q, c) > t * 0.45 for c in samples):
                samples.append(q)
    # no outline node next to a hole: a hole near the edge is the node there
    # (a node right beside it would only make sliver triangles)
    def keep(q, corner):
        for c, r in anchors:
            d = G.dist(q, c)
            if d <= r + margin + t * 0.25 and not corner:
                return False
            if d < t * 0.6 and G.poly_boundary_dist(c, outer_pts) < t * 0.35:
                return False
        return True
    samples = [q for q in samples if keep(q, q in corners)]
    fixed.extend(samples)

    bb = G.bbox(outer_pts)
    free = _hex_points((bb[0], bb[1], bb[2], bb[3]), t, rng, 0.25)

    def ok(p):
        if not G.point_in_poly(p, outer_pts):
            return False
        if G.poly_boundary_dist(p, outer_pts) < t * 0.5:
            return False
        for c, r in anchors:
            if G.dist(p, c) < r + margin + t * 0.55:
                return False
        return True

    free = [p for p in free if ok(p)]
    pts = fixed + free
    nfix = len(fixed)
    tris = delaunay.triangulate(pts)
    for _ in range(max(0, int(relax))):
        nb = [set() for _ in pts]
        for i, j, k in tris:
            nb[i].update((j, k))
            nb[j].update((i, k))
            nb[k].update((i, j))
        new = list(pts[:nfix])
        for idx in range(nfix, len(pts)):
            if not nb[idx]:
                new.append(pts[idx])
                continue
            ax = sum(pts[q][0] for q in nb[idx]) / len(nb[idx])
            ay = sum(pts[q][1] for q in nb[idx]) / len(nb[idx])
            p = (pts[idx][0] * 0.4 + ax * 0.6, pts[idx][1] * 0.4 + ay * 0.6)
            new.append(p if ok(p) else pts[idx])
        pts = new
        tris = delaunay.triangulate(pts)

    kept = []
    for i, j, k in tris:
        tri = [pts[i], pts[j], pts[k]]
        c = G.centroid(tri)
        if not G.point_in_poly(c, outer_pts):
            continue
        if G.signed_area(tri) < 0:
            tri.reverse()
        kept.append(tri)
    kept = _drop_edge_slivers(kept, max(t * 0.12, min_h))
    kept = _merge_shallow(kept, outer_pts, math.radians(28))
    return [('poly', c) for c in extend_to_outline(kept, outer_pts, t, rib * 0.75)]


def _merge_shallow(cells, outer, min_ang):
    """Remove ribs that meet the outline at a shallow angle.

    A rib leaving a point of the outline almost along the edge merges with
    the edge frame over a long wedge that no end mill can reach: the frame
    looks much wider there. The two cells on either side of such a rib are
    joined into one."""
    outer = G.dedupe(list(outer), 1e-4)
    n = len(outer)

    def k(p):
        return (round(p[0], 6), round(p[1], 6))
    on = {}
    for i in range(n):
        a, b, c = outer[i - 1], outer[i], outer[(i + 1) % n]
        on[k(b)] = (G.norm(G.sub(a, b)), G.norm(G.sub(c, b)))

    def tangents(p):
        if k(p) in on:
            return on[k(p)]
        for i in range(n):
            a, b = outer[i], outer[(i + 1) % n]
            if G.seg_dist(p, a, b) < 1e-5:
                d = G.norm(G.sub(b, a))
                return (G.mul(d, -1.0), d)
        return None

    def shallow(a, b):
        for p, q in ((a, b), (b, a)):
            tg = tangents(p)
            if tg is None:
                continue
            u = G.norm(G.sub(q, p))
            for t in tg:
                if math.acos(max(-1.0, min(1.0, G.dot(u, t)))) < min_ang:
                    return True
        return False

    cells = [list(c) for c in cells]
    for _ in range(len(cells)):
        owner = {}
        for ci, c in enumerate(cells):
            for i in range(len(c)):
                e = (k(c[i]), k(c[(i + 1) % len(c)]))
                owner[e] = (ci, i)
        done = False
        for ci, c in enumerate(cells):
            m = len(c)
            for i in range(m):
                a, b = c[i], c[(i + 1) % m]
                other = owner.get((k(b), k(a)))
                if other is None or other[0] == ci or not shallow(a, b):
                    continue
                cj, j = other
                d = cells[cj]
                # c: ... a b ...   d: ... b a ...  ->  b ..(c).. a ..(d).. b
                pc = [c[(i + 1 + q) % m] for q in range(m)]      # b ... a
                md = len(d)
                pd = [d[(j + 1 + q) % md] for q in range(md)]    # a ... b
                merged = pc + pd[1:-1]
                if len({k(p) for p in merged}) != len(merged) or not _simple(merged):
                    continue
                cells = [x for q, x in enumerate(cells) if q not in (ci, cj)] + [merged]
                done = True
                break
            if done:
                break
        if not done:
            break
    return cells


def _drop_edge_slivers(tris, min_h):
    """Remove flat triangles on the rim of a triangulation.

    Points along a straight edge give triangles too flat to pocket; they
    would stay solid and keep the triangles behind them off the edge frame.
    Once removed, those triangles are grown out to the outline instead."""
    def key(a, b):
        ka = (round(a[0], 7), round(a[1], 7))
        kb = (round(b[0], 7), round(b[1], 7))
        return (ka, kb) if ka < kb else (kb, ka)
    for _ in range(6):
        count = {}
        for tr in tris:
            for i in range(3):
                k = key(tr[i], tr[(i + 1) % 3])
                count[k] = count.get(k, 0) + 1
        out = []
        for tr in tris:
            # flat over its free edge: the third corner is close to that
            # edge, so the pocket it gives is a sliver (a fat triangle on
            # the rim stays, or the area behind it would be left solid)
            a2 = 2.0 * abs(G.signed_area(tr))
            flat = False
            for i in range(3):
                a, b = tr[i], tr[(i + 1) % 3]
                L = G.dist(a, b)
                if count[key(a, b)] == 1 and L > 0 and a2 / L < min_h:
                    flat = True
            if not flat:
                out.append(tr)
        if len(out) == len(tris):
            break
        tris = out
    return tris


# ---------------------------------------------------------------------------
# make edge cells reach the plate outline
# ---------------------------------------------------------------------------

def _outline_data(outer):
    n = len(outer)
    cum = [0.0]
    nrm = []
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        cum.append(cum[-1] + G.dist(a, b))
        d = G.norm(G.sub(b, a))
        nrm.append((d[1], -d[0]))  # outward for a CCW outline
    vn = []
    for i in range(n):
        n1, n2 = nrm[i - 1], nrm[i]
        m = G.norm(G.add(n1, n2))
        c = G.dot(m, n2)
        vn.append(G.mul(m, 1.0 / max(c, 0.5)))  # miter, limited
    return cum, nrm, vn


def _project(p, outer, cum):
    best = None
    n = len(outer)
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        ab = G.sub(b, a)
        l2 = G.dot(ab, ab)
        if l2 < 1e-24:
            continue
        u = max(0.0, min(1.0, G.dot(G.sub(p, a), ab) / l2))
        q = G.add(a, G.mul(ab, u))
        d = G.dist(p, q)
        if best is None or d < best[0]:
            best = (d, cum[i] + u * math.sqrt(l2), q, i)
    return best


def _segs_cross(a, b, c, d):
    d1 = G.cross(G.sub(b, a), G.sub(c, a))
    d2 = G.cross(G.sub(b, a), G.sub(d, a))
    d3 = G.cross(G.sub(d, c), G.sub(a, c))
    d4 = G.cross(G.sub(d, c), G.sub(b, c))
    return d1 * d2 < 0 and d3 * d4 < 0


def _simple(poly):
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _segs_cross(a, b, poly[j], poly[(j + 1) % n]):
                return False
    return True


def extend_to_outline(cells, outer, reach, ext):
    """Grow the cells on the edge of a triangulation out past the outline.

    A triangulation only covers the hull of its points: next to holes close
    to the edge, and along rounded corners, a strip between the outer
    triangle edges and the plate outline is left uncovered and would stay
    solid. Every free edge (used by one cell only) that lies near the outline
    is replaced by the outline path between its end points, pushed ``ext``
    outwards, so the pockets end exactly on the edge frame."""
    # near-duplicate outline points (where an arc meets a line) would give
    # zero-length edges with meaningless normals
    outer = G.dedupe(list(outer), 1e-4)
    count = {}

    def key(a, b):
        return (round(a[0], 7), round(a[1], 7)), (round(b[0], 7), round(b[1], 7))
    for c in cells:
        for i in range(len(c)):
            k = key(c[i], c[(i + 1) % len(c)])
            k = min(k, k[::-1])
            count[k] = count.get(k, 0) + 1
    cum, nrm, vn = _outline_data(outer)
    total = cum[-1]
    n = len(outer)
    proj_cache = {}

    def proj(p):
        k = (round(p[0], 7), round(p[1], 7))
        if k not in proj_cache:
            proj_cache[k] = _project(p, outer, cum)
        return proj_cache[k]

    out = []
    for c in cells:
        m = len(c)
        paths = []
        for i in range(m):
            a, b = c[i], c[(i + 1) % m]
            paths.append(None)
            k = key(a, b)
            if count.get(min(k, k[::-1]), 0) != 1:
                continue
            pa, pb = proj(a), proj(b)
            if pa is None or pb is None or pa[0] > reach or pb[0] > reach:
                continue
            span = (pb[1] - pa[1]) % total
            if span > 2.5 * G.dist(a, b) + pa[0] + pb[0] + 4 * ext:
                continue  # projections do not follow this edge
            path = [G.add(pa[2], G.mul(nrm[pa[3]], ext))]
            ia, ib = pa[3], pb[3]
            if not (ia == ib and pb[1] >= pa[1]):
                j = (ia + 1) % n
                guard = 0
                while guard <= n:
                    path.append(G.add(outer[j], G.mul(vn[j], ext)))
                    if j == ib:
                        break
                    j = (j + 1) % n
                    guard += 1
            path.append(G.add(pb[2], G.mul(nrm[pb[3]], ext)))
            paths[i] = path
        poly = []
        for i in range(m):
            # a corner between two grown edges is dropped: both paths meet
            # outside the outline, and keeping it would leave a zero-width
            # spike in the cell
            if not (paths[i - 1] and paths[i]):
                poly.append(c[i])
            if paths[i]:
                poly.extend(paths[i])
        poly = G.dedupe(poly, 1e-7)
        if any(paths) and len(poly) >= 3 and G.signed_area(poly) > 0 and _simple(poly):
            out.append(poly)
        else:
            out.append(c)
    return out
