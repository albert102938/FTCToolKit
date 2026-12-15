"""Pattern generators.

Every generator returns a list of cells. A cell is either
``('poly', [pts])`` - a convex polygon whose edges are rib centre lines - or
``('circle', center, radius)`` for round lightening holes.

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
    ('squares', 'Squares (grid)'),
    ('diamonds', 'Diamonds'),
    ('circles', 'Circles'),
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


def squares(outer_pts, size, origin, angle):
    s = size
    bb = _local_bbox(outer_pts, origin, angle, s)
    bb = (bb[0] - origin[0], bb[1] - origin[1], bb[2] - origin[0], bb[3] - origin[1])
    cells = []
    for i in _span(bb[0], bb[2], s):
        for j in _span(bb[1], bb[3], s):
            poly = [(i * s, j * s), ((i + 1) * s, j * s), ((i + 1) * s, (j + 1) * s), (i * s, (j + 1) * s)]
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


def circles(outer_pts, size, origin, angle):
    d = size * math.sqrt(2.0 / SQ3)
    bb = _local_bbox(outer_pts, origin, angle, d)
    bb = (bb[0] - origin[0], bb[1] - origin[1], bb[2] - origin[0], bb[3] - origin[1])
    dy = d * SQ3 / 2.0
    cells = []
    # shift so the origin sits at the centre of a lattice triangle (the solid web)
    ox, oy = d * 0.5, dy / 3.0
    for j in _span(bb[1], bb[3], dy):
        for i in _span(bb[0], bb[2], d):
            cx = i * d + (d * 0.5 if j % 2 else 0.0) + ox
            cy = j * dy + oy
            if bb[0] - d < cx < bb[2] + d and bb[1] - d < cy < bb[3] + d:
                c = G.rotate((cx + origin[0], cy + origin[1]), angle, origin)
                cells.append(('circle', c, d * 0.5))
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
        if any(G.dist(c, pc) < rho + pr for pc, pr in placed):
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


def truss(outer_pts, holes_pts, size, anchors, seed, relax, margin):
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
    samples = [q for q in samples
               if all(G.dist(q, c) > r + margin + t * 0.25 for c, r in anchors)
               or q in corners]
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

    cells = []
    for i, j, k in tris:
        tri = [pts[i], pts[j], pts[k]]
        c = G.centroid(tri)
        if not G.point_in_poly(c, outer_pts):
            continue
        cells.append(('poly', tri))
    return cells
