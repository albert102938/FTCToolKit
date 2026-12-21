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
    ('truss', 'Truss (ribs connect holes)'),
    ('voronoi', 'Voronoi (organic)'),
    ('triangles', 'Triangles (isogrid)'),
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


def _aim_ring(c, k0, a_rand, sats, on=()):
    """Number of seeds and start angle of the seed ring around the hole at
    ``c`` so that its ribs (between neighbouring seeds) run through the
    small holes ``sats`` next to it: (k, a0, the satellites a rib runs
    through). ``on``: directions of the mirror lines through ``c``; the
    ring is then its own mirror image."""
    def starts(k):
        # the ring angles that are symmetric about the line(s): a seed on
        # it, or a rib along it
        if len(on) > 1 and k % 2:
            return []
        return [on[0], on[0] + math.pi / k]
    if not sats:
        if not on:
            return k0, a_rand, []
        k = k0 + 1 if len(on) > 1 and k0 % 2 else k0
        return k, starts(k)[0 if a_rand < math.pi else 1], []
    th = [math.atan2(p[1] - c[1], p[0] - c[0]) for p in sats]

    def off(t, k, a0):
        # angle from t to the nearest rib of a ring of k seeds from a0
        step = 2 * math.pi / k
        x = (t - a0 - step * 0.5) % step
        return min(x, step - x)
    best = None
    for k in range(3, 9):
        for a0 in (starts(k) if on else [t - math.pi / k for t in th]):
            offs = [off(t2, k, a0) for t2 in th]
            score = sum(min(o, math.radians(30)) for o in offs) + 0.08 * abs(k - k0)
            if best is None or score < best[0]:
                best = (score, k, a0, offs)
    _score, k, a0, offs = best
    return k, a0, [p for p, o in zip(sats, offs) if o < math.radians(6)]


class _Folds(object):
    """The mirror line(s) of a symmetric part, for patterns that are made
    symmetric from the start: points on one side of the line(s) stand for
    themselves and their mirror images."""

    def __init__(self, axes, transforms):
        self.axes = list(axes)
        self.transforms = list(transforms)

    def side(self, p):
        """``p`` is on the side the pattern is worked out on."""
        return all(G.dot(G.sub(p, m), n) > -1e-9 for m, n in self.axes)

    def onto(self, p, reach):
        """``p`` moved onto every line it is closer to than ``reach``."""
        for m, n in self.axes:
            d = G.dot(G.sub(p, m), n)
            if abs(d) < reach:
                p = (p[0] - d * n[0], p[1] - d * n[1])
        return p

    def lines_at(self, p, tol=1e-6):
        """Directions (angles) of the lines ``p`` lies on."""
        return [math.atan2(n[0], -n[1]) for m, n in self.axes
                if abs(G.dot(G.sub(p, m), n)) < tol]

    def images(self, p):
        """``p`` and its mirror images, each once."""
        out = [p]
        for T in self.transforms:
            q = T(p)
            if all(G.dist(q, o) > 1e-6 for o in out):
                out.append(q)
        return out


def voronoi(outer_pts, size, angle, anchors, seed, randomness, relax, margin, satellites=(),
            axes=(), transforms=()):
    """Voronoi cells around the ``anchors`` (centre, radius): each anchor
    hole sits where ribs meet. ``satellites``: small holes so close to an
    anchor that they get no seeds of their own; the anchor's ring is turned
    so that one of its ribs runs straight through each one it can.

    On a symmetric part (``axes``: its mirror lines, ``transforms``: its
    mirror maps) the seeds are symmetric, so the cells are too: every rib
    crosses a mirror line straight, or runs along it as one rib. (Cells
    mirrored afterwards meet their mirror images at an angle, or leave two
    ribs side by side.)"""
    rng = random.Random(seed)
    spacing = size * math.sqrt(2.0 / SQ3)
    bb = G.bbox(outer_pts)
    pad = spacing * 1.5
    box = (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)
    if axes:
        # rows across the (first) mirror line, every other one with a seed
        # on it: cells and ribs take turns there
        m, n = axes[0]
        R = max(G.dist(m, (x, y)) for x in (box[0], box[2]) for y in (box[1], box[3]))
        half = spacing * math.ceil(R / spacing)
        rows = spacing * SQ3 * math.ceil(R / (spacing * SQ3))
        turn = math.atan2(n[1], n[0]) + angle
        free = [G.add(m, G.rotate(p, turn)) for p in
                _hex_points((-half, -rows, half, rows), spacing, rng, randomness)]
        free = [p for p in free if box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]]
    else:
        free = _hex_points(box, spacing, rng, randomness)
        cxy = ((bb[0] + bb[2]) * 0.5, (bb[1] + bb[3]) * 0.5)
        if angle:
            free = [G.rotate(p, angle, cxy) for p in free]
    fold = _Folds(axes, transforms)

    fixed = []
    keep_out = []  # (center, radius) free seeds must stay out of
    placed = []
    plan = []
    skipped = []
    satellites = list(satellites)
    todo = sorted(anchors, key=lambda a: -a[1])
    for c, r in todo:
        if axes:
            if not fold.side(fold.onto(c, 0.03)):
                continue    # its mirror image stands for it
            c = fold.onto(c, 0.03)
        rho = _ring_radius(r, size, margin)
        # stay clear of rings already placed around neighbouring holes so the
        # hole centre is still a Voronoi vertex (ribs meet in the middle)
        for pc, pr in placed:
            rho = min(rho, G.dist(c, pc) - pr * 1.1)
        for q in fold.images(c)[1:]:
            rho = min(rho, G.dist(c, q) / 2.1)
        if rho < r + margin * 0.5 or rho < spacing * 0.25:
            c2 = fold.onto(c, spacing * 0.6)
            r2 = r + G.dist(c, c2)
            rho2 = _ring_radius(r2, size, margin)
            for pc, pr in placed:
                rho2 = min(rho2, G.dist(c2, pc) - pr * 1.1)
            for q in fold.images(c2)[1:]:
                rho2 = min(rho2, G.dist(c2, q) / 2.1)
            if c2 != c and rho2 >= r2 + margin * 0.5:
                # a hole and its mirror image too close together for a ring
                # each: one ring round the two, with a rib through both
                satellites.extend(fold.images(c))
                c, r, rho = c2, r2, rho2
            else:
                skipped.extend(fold.images(c))  # too close to a bigger one: a rib of it runs through
                continue
        for q in fold.images(c):
            placed.append((q, rho))
        plan.append((c, r, rho, rng.random() * 2 * math.pi))
    satellites += skipped
    for c, r, rho, a_rand in plan:
        k = int(round(2 * math.pi * rho / spacing))
        k = max(3, min(8, k))
        # the small holes next to this one (and nearer to it than to any
        # other ring)
        sats = [p for p in satellites
                if G.dist(p, c) < rho + spacing
                and G.dist(min(placed, key=lambda a: G.dist(p, a[0]) - a[1])[0], c) < 1e-9]
        k, a0, aimed = _aim_ring(c, k, a_rand, sats, fold.lines_at(c))
        ring = []
        for m in range(k):
            a = a0 + 2 * math.pi * m / k
            ring.append((c[0] + rho * math.cos(a), c[1] + rho * math.sin(a)))

        def add(pts):
            for p in pts:
                for q in fold.images(p):
                    if not axes or all(G.dist(q, f) > 1e-6 for f in fixed):
                        fixed.append(q)
        add(ring)
        for q in fold.images(c):
            keep_out.append((q, rho * 1.08))
        # a pair of seeds on both sides of each aimed small hole carries the
        # rib on through it (unless the ring's own seeds already do)
        w = spacing * 0.5
        for p in aimed:
            u = G.norm(G.sub(p, c))
            nrm = (-u[1], u[0])
            pair = [G.add(p, G.mul(nrm, w)), G.add(p, G.mul(nrm, -w))]
            if all(G.dist(q, f) > spacing * 0.4 for q in pair for f in fixed):
                add(pair)
            for q in fold.images(p):
                keep_out.append((q, w * 1.1))
    # a free seed near a mirror line goes onto it: it and its mirror image
    # would make two thin cells side by side
    near = spacing * 0.3

    def settle(p):
        return fold.onto(p, near) if axes else p
    free = [p for p in map(settle, free) if fold.side(p)]
    free = [p for p in free if all(G.dist(p, c) > r + spacing * 0.3 for c, r in keep_out)]

    def spread(pts):
        return [q for p in pts for q in fold.images(p)]
    nfix = len(fixed)
    for _ in range(max(0, int(relax))):
        seeds = fixed + spread(free)
        cells = delaunay.voronoi_cells(seeds, box, spacing)
        new = []
        k = nfix
        for old in free:
            poly = cells[k]
            k += len(fold.images(old))
            p = G.centroid(poly) if poly else old
            for c, r in keep_out:
                d = G.dist(p, c)
                if d < r:
                    v = G.norm(G.sub(p, c)) if d > 1e-12 else (1.0, 0.0)
                    p = G.add(c, G.mul(v, r))
            new.append(settle(p) if fold.side(p) else fold.onto(p, spacing))
        free = new
    cells = delaunay.voronoi_cells(fixed + spread(free), box, spacing)
    return [('poly', c) for c in cells if len(c) >= 3]


def join_near_nodes(cells, reach):
    """Nodes closer together than ``reach`` become one, in their middle:
    where two nodes are less than about a rib apart, the ribs meeting there
    run into each other and leave a block of material."""
    pos = {}
    parent = {}

    def find(v):
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v
    edges = {}
    for _kd, c in cells:
        for i, p in enumerate(c):
            v = _pkey(p)
            pos[v] = p
            parent.setdefault(v, v)
        for i in range(len(c)):
            a, b = _pkey(c[i - 1]), _pkey(c[i])
            if a != b:
                edges[(min(a, b), max(a, b))] = G.dist(c[i - 1], c[i])
    short = [e for e, L in edges.items() if L < reach]
    if not short:
        return cells
    for a, b in short:
        parent[find(a)] = find(b)
    groups = {}
    for v in pos:
        groups.setdefault(find(v), []).append(v)
    to = {}
    for g in groups.values():
        if len(g) == 1:
            continue
        g.sort()
        mid = (sum(pos[v][0] for v in g) / len(g), sum(pos[v][1] for v in g) / len(g))
        if max(G.dist(pos[v], mid) for v in g) > reach:
            continue    # a long string of them: not one node
        for v in g:
            to[v] = mid
    out = []
    for kd, c in cells:
        c2 = G.dedupe([to.get(_pkey(p), p) for p in c], 1e-9)
        if len(c2) >= 3 and abs(G.signed_area(c2)) > 1e-9:
            if not _simple(c2) or G.signed_area(c2) * G.signed_area(c) < 0:
                return cells
            out.append((kd, c2))
    return out


def truss(outer_pts, holes_pts, size, anchors, seed, relax, margin, rib=0.3, min_h=0.0,
          min_angle=35.0, symmetry=True, near=0.0, min_r=0.0, skip_gaps=()):
    rng = random.Random(seed)
    t = size * math.sqrt(4.0 / SQ3)
    sym = find_mirror(anchors, t) if symmetry else None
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
    if sym:
        samples = sym.points(samples, lambda q: G.poly_boundary_dist(q, outer_pts) < 1e-4,
                             set(map(_pkey, corners)), t)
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
    if sym:
        # mirrored holes get mirrored ribs: the free points are mirrored too,
        # and where the triangulation could go either way (four points on a
        # circle) the diagonal is flipped to match the other side
        pts = pts[:nfix] + sym.points(pts[nfix:], ok, set(), t)
        tris = sym.flip(pts, delaunay.triangulate(pts))

    kept = []
    for i, j, k in tris:
        tri = [pts[i], pts[j], pts[k]]
        c = G.centroid(tri)
        if not G.point_in_poly(c, outer_pts):
            continue
        if G.signed_area(tri) < 0:
            tri.reverse()
        kept.append(tri)
    kept = _drop_edge_slivers(kept, max(t * 0.12, min_h), outer_pts, near)
    kept = _merge_shallow(kept, outer_pts, math.radians(28))
    if min_angle > 0:
        kept = _merge_narrow(kept, outer_pts, math.radians(min_angle), near * 1.2, min_r)
    if sym:
        kept = sym.prune(kept)
    gaps, keep_ribs = [], set()
    if near > 0:
        gaps, keep_ribs = _gap_cells(kept, outer_pts, near * 0.5, near + min_r, near, rib * 0.75,
                                     skip_gaps)
    kept = extend_to_outline(kept, outer_pts, t, rib * 0.75, keep_ribs)
    # gap cells carry their key: the engine passes it back in ``skip_gaps``
    # when the gap turned out too tight for a pocket
    return [('poly', c) for c in kept] + [(('gap', key), c) for key, c in gaps]


def _gap_cells(cells, outer, min_inr, min_reach, near, ext, skip=()):
    """Pockets of their own between the triangulation and the outline.

    The truss only covers the hull of its nodes; extend_to_outline grows the
    cells next to the outline over the strip left uncovered. Where that
    space is roomy enough for a pocket of its own, e.g. in a notch with
    holes around it, it becomes a cell, and the hull edges next to it stay
    ribs from hole to hole, as a designer would draw it.

    The hull boundary is split at its nodes closer than ``near`` to the
    outline; a stretch between two of them whose nodes in between all lie
    ``min_reach`` or more from the outline closes, with the outline between
    its ends, a gap. It is kept when its inradius (2 area / perimeter) is at
    least ``min_inr``; its outline side is pushed ``ext`` outwards like the
    grown cells. Gaps keyed in ``skip`` (by their end nodes) are left to
    extend_to_outline. Returns the new cells as (key, polygon) and the hull
    edges next to them (as point keys), which extend_to_outline must leave
    as ribs.
    """
    outer = G.dedupe(list(outer), 1e-4)
    n = len(outer)
    ribs = set()
    if not cells or n < 3:
        return [], ribs
    bb = G.bbox(outer)
    scale = max(bb[2] - bb[0], bb[3] - bb[1])
    count = {}
    for c in cells:
        for i in range(len(c)):
            ka, kb = _pkey(c[i]), _pkey(c[(i + 1) % len(c)])
            k2 = (ka, kb) if ka < kb else (kb, ka)
            count[k2] = count.get(k2, 0) + 1
    nxt = {}
    pos = {}
    for c in cells:
        for i in range(len(c)):
            a, b = c[i], c[(i + 1) % len(c)]
            ka, kb = _pkey(a), _pkey(b)
            if count[(ka, kb) if ka < kb else (kb, ka)] == 1:
                # outside of a CCW cell is on the right: walking a -> b
                # goes along the outline the same way round
                nxt.setdefault(ka, []).append(kb)
                pos[ka], pos[kb] = a, b
    cum, nrm, vn = _outline_data(outer)
    total = cum[-1]
    pc = {}

    def proj(k):
        if k not in pc:
            pc[k] = _project(pos[k], outer, cum)
        return pc[k]

    def anchored(k):
        return len(nxt.get(k, ())) != 1 or proj(k)[0] < near

    out = []
    seen = set()
    for start in list(nxt):
        if not anchored(start) or len(nxt[start]) != 1:
            continue
        chain = [start]
        k = nxt[start][0]
        while k in nxt and not anchored(k) and k not in chain and len(chain) < 200:
            chain.append(k)
            k = nxt[k][0]
        chain.append(k)
        if len(chain) < 3 or k == start or (chain[0], k) in seen:
            continue
        seen.add((chain[0], k))
        if (chain[0], k) in skip:
            continue
        # every node in between stands well clear of the frame: a stretch
        # that runs close along it would leave only a strip between them
        if min(proj(q)[0] for q in chain[1:-1]) < min_reach:
            continue
        pa, pb = proj(chain[0]), proj(k)
        if pa is None or pb is None:
            continue
        length = sum(G.dist(pos[chain[i]], pos[chain[i + 1]]) for i in range(len(chain) - 1))
        span = (pb[1] - pa[1]) % total
        if span > 2.5 * length + pa[0] + pb[0] + 4 * ext:
            continue   # the projections do not follow this stretch
        # the gap, plain (to measure) and with its outline side grown
        plain = [pa[2]]
        grown = [G.add(pa[2], G.mul(nrm[pa[3]], ext))]
        ia, ib = pa[3], pb[3]
        if not (ia == ib and pb[1] >= pa[1]):
            j = (ia + 1) % n
            for _g in range(n + 1):
                plain.append(outer[j])
                grown.append(G.add(outer[j], G.mul(vn[j], ext)))
                if j == ib:
                    break
                j = (j + 1) % n
        plain.append(pb[2])
        grown.append(G.add(pb[2], G.mul(nrm[pb[3]], ext)))
        back = [pos[q] for q in reversed(chain)]
        poly = _untangle(plain + back, scale)
        if poly is None:
            continue
        per = sum(G.dist(poly[i], poly[i - 1]) for i in range(len(poly)))
        if 2 * G.signed_area(poly) / per < min_inr:
            continue
        poly = _untangle(grown + back, scale)
        if poly is not None:
            out.append(((chain[0], k), poly))
            for i in range(len(chain) - 1):
                ribs.add((chain[i], chain[i + 1]))
    return out, ribs


def _untangle(poly, scale=None, depth=0):
    """The polygon as a simple CCW loop. Where a hull edge cuts across a
    rounded outline corner the loop crosses itself: it is cut in two at the
    crossing, and the larger CCW part kept."""
    poly = G.dedupe(poly, 1e-7)
    n = len(poly)
    if n < 3:
        return None
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = poly[j], poly[(j + 1) % n]
            if not _segs_cross(a, b, c, d):
                continue
            if depth > 6:
                return None
            r = G.sub(b, a)
            q = G.sub(d, c)
            den = G.cross(r, q)
            if abs(den) < 1e-15:
                return None
            x = G.add(a, G.mul(r, G.cross(G.sub(c, a), q) / den))
            best = None
            for part in (poly[:i + 1] + [x] + poly[j + 1:], [x] + poly[i + 1:j + 1]):
                part = _untangle(part, scale, depth + 1)
                if part is not None:
                    ar = G.signed_area(part)
                    if best is None or ar > best[0]:
                        best = (ar, part)
            return best[1] if best else None
    return poly if G.signed_area(poly) > 0 else None

def _pkey(p):
    return (round(p[0], 6), round(p[1], 6))


class Mirror(object):
    """A mirror line that maps several holes onto holes of the same size."""

    def __init__(self, m, n, matched):
        self.m, self.n = m, n
        self.a = (-n[1], n[0])
        ss = [G.dot(G.sub(c, m), self.a) for c in matched]
        dd = [abs(G.dot(G.sub(c, m), n)) for c in matched]
        self.lo, self.hi, self.w = min(ss), max(ss), max(dd)
        self.count = len(matched)

    def side(self, p):
        return G.dot(G.sub(p, self.m), self.n)

    def mirror(self, p):
        d = self.side(p)
        return (p[0] - 2 * d * self.n[0], p[1] - 2 * d * self.n[1])

    def inside(self, p, pad):
        s = G.dot(G.sub(p, self.m), self.a)
        return self.lo - pad <= s <= self.hi + pad and abs(self.side(p)) <= self.w + pad

    def points(self, pts, valid, pinned, t):
        """Make ``pts`` symmetric near the mirrored holes: points on the far
        side are replaced by mirror images of those on the near side,
        points close to the line are moved onto it. ``pinned`` points (plate
        corners) always stay."""
        eps = t * 0.15
        pad = t * 0.6
        out = []
        for q in pts:
            if _pkey(q) in pinned or not self.inside(q, pad):
                out.append(q)
                continue
            d = self.side(q)
            if d > eps:
                continue
            if d >= -eps:
                q2 = (q[0] - d * self.n[0], q[1] - d * self.n[1])
                out.append(q2 if valid(q2) else q)
                continue
            out.append(q)
        add = []
        for q in out:
            if _pkey(q) in pinned or not self.inside(q, pad) or self.side(q) >= -eps:
                continue
            q2 = self.mirror(q)
            if valid(q2) and all(G.dist(q2, x) > t * 0.3 for x in out + add):
                add.append(q2)
        return out + add

    def prune(self, cells):
        """Remove ribs whose mirror image is not a rib (where no symmetric
        triangulation exists, e.g. four points on a circle, or where an
        earlier step removed only one of two mirrored ribs)."""
        cells = [list(c) for c in cells]
        for _ in range(len(cells) + 5):
            pos = {}
            owner = {}
            for ci, c in enumerate(cells):
                for i in range(len(c)):
                    pos[_pkey(c[i])] = c[i]
                    owner[(_pkey(c[i]), _pkey(c[(i + 1) % len(c)]))] = (ci, i)
            cell = 0.2
            grid = {}
            for kk, p in pos.items():
                grid.setdefault((int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))), []).append(kk)

            def find(q):
                gx, gy = int(math.floor(q[0] / cell)), int(math.floor(q[1] / cell))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for kk in grid.get((gx + dx, gy + dy), ()):
                            if G.dist(pos[kk], q) < 0.05:
                                return kk
                return None
            mir = {}
            for kk, p in pos.items():
                if self.inside(p, 0.0):
                    j = find(self.mirror(p))
                    if j is not None:
                        mir[kk] = j
            und = {frozenset(e) for e in owner}
            done = False
            for (v, q) in sorted(owner):
                if (q, v) not in owner or v not in mir or q not in mir:
                    continue
                if frozenset((mir[v], mir[q])) in und:
                    continue
                new = _merge_along(cells, owner, v, q)
                if new is not None:
                    cells = new
                    done = True
                    break
            if not done:
                break
        return cells

    def flip(self, pts, tris):
        """Flip triangulation diagonals so mirrored points get mirrored edges."""
        cell = 0.2
        grid = {}
        for i, p in enumerate(pts):
            grid.setdefault((int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))), []).append(i)

        def find(q, tol):
            gx, gy = int(math.floor(q[0] / cell)), int(math.floor(q[1] / cell))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for i in grid.get((gx + dx, gy + dy), ()):
                        if G.dist(pts[i], q) < tol:
                            return i
            return None
        mir = {}
        for i, p in enumerate(pts):
            if self.inside(p, 0.0) or abs(self.side(p)) < 1e-9:
                j = find(self.mirror(p), 0.05)
                if j is not None:
                    mir[i] = j
        tris = [tuple(t) for t in tris]
        for _ in range(4 * len(tris)):
            edges = {}
            for ti, (a, b, c) in enumerate(tris):
                for e in ((a, b), (b, c), (c, a)):
                    edges.setdefault(frozenset(e), []).append(ti)
            done = False
            for e in list(edges):
                i, j = tuple(e)
                if i not in mir or j not in mir:
                    continue
                a, b = mir[i], mir[j]
                if a == b or frozenset((a, b)) in edges:
                    continue
                for ti in [t for t in range(len(tris)) if a in tris[t]]:
                    p, q = [v for v in tris[ti] if v != a]
                    other = [t for t in edges.get(frozenset((p, q)), ()) if t != ti]
                    if not other or b not in tris[other[0]]:
                        continue
                    if p in mir and q in mir and frozenset((mir[p], mir[q])) in edges:
                        continue  # that diagonal is the mirror of another one
                    if not _segs_cross(pts[a], pts[b], pts[p], pts[q]):
                        continue
                    t1, t2 = (a, b, p), (a, b, q)
                    t1 = t1 if G.signed_area([pts[v] for v in t1]) > 0 else (a, p, b)
                    t2 = t2 if G.signed_area([pts[v] for v in t2]) > 0 else (a, q, b)
                    tris[ti], tris[other[0]] = t1, t2
                    done = True
                    break
                if done:
                    break
            if not done:
                break
        return tris


def _merge_along(cells, owner, v, q):
    """Join the two cells on either side of the edge v-q (vertex keys), or
    None if the result would not be a simple polygon."""
    if (v, q) not in owner or (q, v) not in owner:
        return None
    ci, i = owner[(v, q)]
    cj, j = owner[(q, v)]
    if ci == cj:
        return None
    c, d = cells[ci], cells[cj]
    m, md = len(c), len(d)
    pc = [c[(i + 1 + t) % m] for t in range(m)]     # q ... v
    pd = [d[(j + 1 + t) % md] for t in range(md)]   # v ... q
    merged = pc + pd[1:-1]
    if len({_pkey(p) for p in merged}) != len(merged) or not _simple(merged):
        return None
    return [x for t, x in enumerate(cells) if t not in (ci, cj)] + [merged]


def find_mirror(anchors, t):
    """The mirror line that maps the most holes onto holes of the same size
    (at least two pairs), or None."""
    items = [(c, r) for c, r in anchors]
    if len(items) < 4:
        return None
    tol = 0.05  # 0.5 mm: holes placed by eye still count as mirrored
    cell = 0.2
    grid = {}
    for k, (c, r) in enumerate(items):
        grid.setdefault((int(math.floor(c[0] / cell)), int(math.floor(c[1] / cell))), []).append(k)

    def match(q, r):
        gx, gy = int(math.floor(q[0] / cell)), int(math.floor(q[1] / cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for k in grid.get((gx + dx, gy + dy), ()):
                    c2, r2 = items[k]
                    if abs(r2 - r) < 0.02 and G.dist(c2, q) < tol:
                        return k
        return None
    cands = {}
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (ci, ri), (cj, rj) = items[i], items[j]
            if abs(ri - rj) > 0.02:
                continue
            d = G.sub(cj, ci)
            L = G.length(d)
            if L < 0.1:
                continue
            n = G.mul(d, 1.0 / L)
            if n[0] < -1e-9 or (abs(n[0]) <= 1e-9 and n[1] < 0):
                n = G.mul(n, -1.0)
            m = G.lerp(ci, cj, 0.5)
            key = (round(math.atan2(n[1], n[0]) / 0.01), round(G.dot(m, n) / 0.02))
            cands.setdefault(key, (m, n))
    best = None
    for m, n in cands.values():
        matched = []
        pairs = 0
        for k, (c, r) in enumerate(items):
            d = G.dot(G.sub(c, m), n)
            q = (c[0] - 2 * d * n[0], c[1] - 2 * d * n[1])
            j = match(q, r)
            if j is not None:
                matched.append(c)
                if j != k:
                    pairs += 1
        if pairs < 4:
            continue
        aligned = 1 if max(abs(n[0]), abs(n[1])) > 0.9999 else 0
        score = (len(matched), aligned)
        if best is None or score > best[0]:
            best = (score, m, n, matched)
    if best is None:
        return None
    return Mirror(best[1], best[2], best[3])


def _merge_narrow(cells, outer, min_ang, near=0.0, min_r=0.0):
    """Remove truss ribs that would leave thin wedges of pocket.

    Three cases, each joining the two cells on either side of a rib:

    * two ribs leave a node at less than ``min_ang``: the corner fillets of
      the thin pocket between them fill the wedge with solid;
    * a triangle between two ribs is too thin for any pocket (inradius below
      ``min_r``): one of the two ribs at its sharpest corner goes;
    * a rib runs along the edge frame, closer than ``near`` over a stretch
      of at least two ``near``, or goes from a hole next to the edge back to
      a nearby point of that same edge: between rib and frame there would
      be only a sliver of pocket, or a band of solid.

    A node keeps at least two ribs, a node next to the edge at least one
    (the frame holds it too); outline points may lose all. The rib whose far
    end has the most ribs goes first, then the longer one."""
    outer = G.dedupe(list(outer), 1e-4)
    no = len(outer)

    def k(p):
        return (round(p[0], 6), round(p[1], 6))

    dcache = {}

    def dist_out(p):
        kp = k(p)
        if kp not in dcache:
            dcache[kp] = min(G.seg_dist(p, outer[i], outer[(i + 1) % no]) for i in range(no))
        return dcache[kp]

    def need(p):
        """Ribs a node must keep."""
        d = dist_out(p)
        if d < 1e-5:
            return 0
        if near > 0 and d < near:
            return 1
        return 2

    def along_frame(pv, pq):
        """The rib runs next to the edge frame, too close for a pocket
        between them, over a long stretch (or goes from a hole by the edge
        back to that same edge)."""
        if near <= 0:
            return False
        L = G.dist(pv, pq)
        if L < 1e-9:
            return False
        dv, dq = dist_out(pv), dist_out(pq)
        if 1e-5 < dv < near and dq < 1e-5 and L < 2.0 * near:
            return True   # back to the edge right next to the hole
        u = G.mul(G.sub(pq, pv), 1.0 / L)
        step = near * 0.25
        run = best = 0.0
        t = 0.0
        while t <= L:
            if dist_out(G.add(pv, G.mul(u, t))) < near:
                run += step
                best = max(best, run)
            else:
                run = 0.0
            t += step
        # a rib heading straight for the frame is only close to it over
        # about ``near``; one running along it much longer
        return best >= 2.0 * near

    cells = [list(c) for c in cells]
    for _it in range(4 * len(cells) + 10):
        owner = {}
        for ci, c in enumerate(cells):
            for i in range(len(c)):
                owner[(k(c[i]), k(c[(i + 1) % len(c)]))] = (ci, i)
        pos = {}
        ribs = {}
        for (a, b) in owner:
            if (b, a) in owner:   # shared by two cells: a rib
                ribs.setdefault(a, set()).add(b)
        for ci, c in enumerate(cells):
            for p in c:
                pos[k(p)] = p
        cands = []
        for v, nbs in ribs.items():
            pv = pos[v]
            for q in nbs:
                if along_frame(pv, pos[q]):
                    cands.append((-100, -G.dist(pv, pos[q]), v, q))
            if len(nbs) < 2:
                continue
            dirs = sorted(nbs, key=lambda q: math.atan2(pos[q][1] - pv[1], pos[q][0] - pv[0]))
            m = len(dirs)
            for i in range(m):
                q1, q2 = dirs[i], dirs[(i + 1) % m]
                a1 = math.atan2(pos[q1][1] - pv[1], pos[q1][0] - pv[0])
                a2 = math.atan2(pos[q2][1] - pv[1], pos[q2][0] - pv[0])
                gap = (a2 - a1) % (2 * math.pi)
                if m == 2 and gap > math.pi:
                    continue
                if gap >= min_ang:
                    continue
                for q in (q1, q2):
                    cands.append((-len(ribs.get(q, ())), -G.dist(pv, pos[q]), v, q))
        if min_r > 0:
            for c in cells:
                if len(c) != 3:
                    continue
                per = sum(G.dist(c[i], c[(i + 1) % 3]) for i in range(3))
                if per <= 0 or 2.0 * abs(G.signed_area(c)) / per >= min_r:
                    continue
                # the sharpest corner: one of its two ribs goes
                angs = []
                for i in range(3):
                    a, b, cc = c[i - 1], c[i], c[(i + 1) % 3]
                    u1 = G.norm(G.sub(a, b))
                    u2 = G.norm(G.sub(cc, b))
                    angs.append((math.acos(max(-1.0, min(1.0, G.dot(u1, u2)))), i))
                _, i = min(angs)
                v = k(c[i])
                for q in (k(c[i - 1]), k(c[(i + 1) % 3])):
                    if q in ribs.get(v, ()):
                        cands.append((-50, -G.dist(c[i], pos[q]), v, q))
        cands.sort()
        done = False
        for _d, _l, v, q in cands:
            if any(len(ribs.get(e, ())) - 1 < need(pos[e]) for e in (v, q)):
                continue
            new = _merge_along(cells, owner, v, q)
            if new is None:
                continue
            cells = new
            done = True
            break
        if not done:
            break
    return cells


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


def _drop_edge_slivers(tris, min_h, outer=None, near=0.0):
    """Remove flat triangles on the rim of a triangulation.

    Points along a straight edge give triangles too flat to pocket; they
    would stay solid and keep the triangles behind them off the edge frame.
    Once removed, those triangles are grown out to the outline instead."""
    def key(a, b):
        ka = (round(a[0], 7), round(a[1], 7))
        kb = (round(b[0], 7), round(b[1], 7))
        return (ka, kb) if ka < kb else (kb, ka)
    dcache = {}

    def dist_out(p):
        kp = (round(p[0], 7), round(p[1], 7))
        if kp not in dcache:
            dcache[kp] = G.poly_boundary_dist(p, outer)
        return dcache[kp]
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
            # a rim triangle lying wholly within the edge frame (plus a rib
            # and a pocket) has nothing to pocket: it would stay solid. Its
            # corners alone do not tell: on a small plate every node is
            # near the edge, yet a triangle across the plate is roomy
            if not flat and near > 0 and outer is not None:
                if any(count[key(tr[i], tr[(i + 1) % 3])] == 1 for i in range(3)):
                    probes = list(tr) + [G.centroid(tr)] + [
                        G.lerp(tr[i], tr[(i + 1) % 3], 0.5) for i in range(3)]
                    if max(dist_out(p) for p in probes) < near:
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


def extend_to_outline(cells, outer, reach, ext, keep=()):
    """Grow the cells on the edge of a triangulation out past the outline.

    A triangulation only covers the hull of its points: next to holes close
    to the edge, and along rounded corners, a strip between the outer
    triangle edges and the plate outline is left uncovered and would stay
    solid. Every free edge (used by one cell only) that lies near the outline
    is replaced by the outline path between its end points, pushed ``ext``
    outwards, so the pockets end exactly on the edge frame. Edges in
    ``keep`` (pairs of point keys, see _gap_cells) are ribs and stay."""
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
            if keep and (_pkey(a), _pkey(b)) in keep:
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


# ---------------------------------------------------------------------------
# no loose kinks in a truss
# ---------------------------------------------------------------------------

def _ray_hit(p, u, poly, skip):
    """First crossing of the ray p + t u (t > 0) with the edges of ``poly``,
    as (t, edge index); edges in ``skip`` (indices) are ignored."""
    best = None
    n = len(poly)
    for i in range(n):
        if i in skip:
            continue
        a, b = poly[i], poly[(i + 1) % n]
        e = G.sub(b, a)
        den = G.cross(u, e)
        if abs(den) < 1e-12:
            continue
        w = G.sub(a, p)
        t = G.cross(w, e) / den
        s = G.cross(w, u) / den
        if t > 1e-6 and -1e-9 <= s <= 1 + 1e-9 and (best is None or t < best[0]):
            best = (t, i)
    return best


def _inr(poly):
    per = sum(G.dist(poly[i - 1], poly[i]) for i in range(len(poly)))
    return 2.0 * abs(G.signed_area(poly)) / per if per > 0 else 0.0


def _seg_clearance(a, b, poly):
    """Distance from the segment ab to the polygon (0 when they cross)."""
    n = len(poly)
    best = float('inf')
    for i in range(n):
        c, d = poly[i], poly[(i + 1) % n]
        if _segs_cross(a, b, c, d):
            return 0.0
        best = min(best, G.seg_dist(c, a, b))
    if G.point_in_poly(a, poly) or G.point_in_poly(b, poly):
        return 0.0
    return min(best, G.poly_boundary_dist(a, poly), G.poly_boundary_dist(b, poly))


def _angle(u, v):
    return math.acos(max(-1.0, min(1.0, G.dot(u, v))))


def straighten(cells, outer, holes, edge, ring, min_ang, min_r, flat, transforms=()):
    """Every rib runs straight from where it starts to where it ends: a node
    where three or more ribs meet, the edge frame or a hole. A chain of
    nodes in between where only two ribs meet at an angle is a rib that
    bends in the air; it becomes one straight rib between its two ends
    wherever the cells on both sides stay sound: simple, no thinner than
    ``min_r`` (inradius), no angle between ribs below ``min_ang``, clear of
    the holes by ``ring`` and inside the plate.

    ``edge``: nodes this close to the outline (or outside it) are on the
    frame; ``ring``: nodes this close to a hole are on its ring; ``flat``:
    chains closer than this to the straight line are left as they are.
    On a symmetric part (``transforms``: its mirror maps) a chain is
    straightened together with its mirror images, or none of them is.
    ``cells`` are (kind, polygon). Returns (cells, chains straightened)."""
    cells = [(kd, list(c) if G.signed_area(c) > 0 else list(reversed(c))) for kd, c in cells]
    k = _pkey
    hole_bb = [(h, G.bbox(h)) for h in holes]
    outer_bb = G.bbox(outer)
    fixed = {}

    def on_end(key, p):
        if key not in fixed:
            r = not G.point_in_poly(p, outer) or G.poly_boundary_dist(p, outer) < edge
            if not r:
                for h, bb in hole_bb:
                    if (bb[0] - ring <= p[0] <= bb[2] + ring and bb[1] - ring <= p[1] <= bb[3] + ring
                            and (G.point_in_poly(p, h) or G.poly_boundary_dist(p, h) < ring)):
                        r = True
                        break
            fixed[key] = r
        return fixed[key]

    def inside(p):
        return (outer_bb[0] <= p[0] <= outer_bb[2] and outer_bb[1] <= p[1] <= outer_bb[3]
                and G.point_in_poly(p, outer))

    def least_angle(at, u, others):
        return min([_angle(u, G.norm(G.sub(q, at))) for q in others] or [math.pi])

    bad = set()
    count = 0
    for _it in range(2 * len(cells) + 10):
        owner = {}
        pos = {}
        nbrs = {}
        for ci, (_kd, c) in enumerate(cells):
            n = len(c)
            for i in range(n):
                a, b = k(c[i]), k(c[(i + 1) % n])
                owner[(a, b)] = ci
                pos[a] = c[i]
                nbrs.setdefault(a, set()).add(b)
                nbrs.setdefault(b, set()).add(a)
        grid = {}
        for key, p in pos.items():
            grid.setdefault((int(math.floor(p[0] * 1e3)), int(math.floor(p[1] * 1e3))), []).append(key)

        def find(p):
            gx, gy = int(math.floor(p[0] * 1e3)), int(math.floor(p[1] * 1e3))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for key in grid.get((gx + dx, gy + dy), ()):
                        if G.dist(pos[key], p) < 1e-4:
                            return key
            return None

        def is_end(v):
            nb = nbrs[v]
            if len(nb) != 2:
                return True
            if any((v, q) not in owner or (q, v) not in owner for q in nb):
                return True
            return on_end(v, pos[v])

        def walk(prev, cur):
            path = []
            for _n in range(len(nbrs)):
                if is_end(cur):
                    return path, cur
                path.append(cur)
                nxt = [q for q in nbrs[cur] if q != prev]
                if len(nxt) != 1:
                    return None, None
                prev, cur = cur, nxt[0]
            return None, None

        def chain_at(v):
            q1, q2 = sorted(nbrs[v])
            pa, a = walk(v, q1)
            pb, b = walk(v, q2)
            if pa is None or pb is None or a == b:
                return None
            return a, list(reversed(pa)) + [v] + pb, b      # a's side to b's

        def try_group(group):
            """New polygons for the cells beside the chains, or None."""
            drop = set(m for _a, ch, _b in group for m in ch)
            touched = set()
            for a, ch, _b in group:
                li, ri = owner.get((a, ch[0])), owner.get((ch[0], a))
                if li is None or ri is None or li == ri:
                    return None
                touched.update((li, ri))
            news = []
            for ci in sorted(touched):
                c = cells[ci][1]
                c2 = [p for p in c if k(p) not in drop]
                if (len(c2) < 3 or not _simple(c2) or G.signed_area(c2) <= 0
                        or _inr(c2) < min(min_r, 0.9 * _inr(c))):
                    return None
                news.append((ci, c2))
            for a, ch, b in group:
                A, Bp = pos[a], pos[b]
                u = G.norm(G.sub(Bp, A))
                # no new sharp angle at either end
                for at, first, uu, end in ((A, ch[0], u, a), (Bp, ch[-1], G.mul(u, -1.0), b)):
                    others = [pos[q] for q in nbrs[end] if q not in drop]
                    others += [pos[e2] for a2, _c2, b2 in group for e2, e1 in ((b2, a2), (a2, b2))
                               if e1 == end and (a2, b2) != (a, b)]
                    old = least_angle(at, G.norm(G.sub(pos[first], at)),
                                      [pos[q] for q in nbrs[end] if q != first])
                    if least_angle(at, uu, others) < min(min_ang, old) - 1e-9:
                        return None
                # inside the plate, clear of every hole it does not start at
                # (a rib that runs out over the edge may end outside it)
                run = [G.lerp(A, Bp, t / 10.0) for t in range(11)]
                while run and not inside(run[0]):
                    run.pop(0)
                while run and not inside(run[-1]):
                    run.pop()
                for q in run:
                    if not inside(q) and G.poly_boundary_dist(q, outer) >= edge:
                        return None
                sb = G.bbox([A, Bp])
                for h, bb in hole_bb:
                    if not G.bbox_overlap(bb, sb, ring):
                        continue
                    if any(G.poly_boundary_dist(e, h) < ring or G.point_in_poly(e, h)
                           for e in (A, Bp)):
                        continue
                    if _seg_clearance(A, Bp, h) < ring:
                        return None
            return news

        done = False
        for v in sorted(nbrs):
            if v in bad or is_end(v):
                continue
            ch0 = chain_at(v)
            if ch0 is None:
                bad.add(v)
                continue
            a, chain, b = ch0
            if max(G.seg_dist(pos[m], pos[a], pos[b]) for m in chain) < flat:
                bad.update(chain)
                continue
            group = [ch0]
            ok = True
            for T in transforms:
                w = find(T(pos[v]))
                if w is None or w in bad or is_end(w):
                    ok = False
                    break
                g2 = chain_at(w)
                if g2 is None:
                    ok = False
                    break
                if not any(set(g2[1]) == set(gc[1]) for gc in group):
                    group.append(g2)
            news = try_group(group) if ok else None
            if news is None:
                for gc in group:
                    bad.update(gc[1])
                continue
            for ci, c2 in news:
                cells[ci] = (cells[ci][0], c2)
            count += len(group)
            done = True
            break
        if not done:
            break
    return cells, count


def bent_ribs(cells, outer, holes, edge, ring):
    """Nodes in the plate, off the frame (``edge``) and the hole rings
    (``ring``), where only two ribs meet and at an angle of more than 10
    degrees: ribs that bend on their way."""
    owner = set()
    pos = {}
    nbrs = {}
    for _kd, c in cells:
        if G.signed_area(c) < 0:
            c = list(reversed(c))
        for i in range(len(c)):
            a, b = _pkey(c[i - 1]), _pkey(c[i])
            owner.add((a, b))
            pos[b] = c[i]
            nbrs.setdefault(a, set()).add(b)
            nbrs.setdefault(b, set()).add(a)
    out = []
    for v, nb in nbrs.items():
        if len(nb) != 2 or any((v, q) not in owner or (q, v) not in owner for q in nb):
            continue
        p = pos[v]
        u1, u2 = [G.norm(G.sub(pos[q], p)) for q in nb]
        if G.dot(u1, u2) < -math.cos(math.radians(10)):
            continue
        if not G.point_in_poly(p, outer) or G.poly_boundary_dist(p, outer) < edge:
            continue
        if any(G.point_in_poly(p, h) or G.poly_boundary_dist(p, h) < ring for h in holes):
            continue
        out.append(p)
    return out


def fix_kinks(cells, outer, holes, min_ang, min_r, snap, edge=1e-3, transforms=(), same=None,
              small=0.0):
    """A truss node inside the plate where only two ribs meet at an angle
    hangs in the air: pushed, it folds. Each such kink gets a third rib,
    into the cell on its open side along the bisector, to the opposite
    side of that cell (a node there within ``snap`` is used); where that
    rib would leave a pocket too thin (inradius below ``min_r``) or an angle
    below ``min_ang``, the two ribs are removed instead. Holes, outline
    nodes (within ``edge`` of the outline) and straight runs are left alone.
    A small hole (no wider than ``small``) where two ribs meet at an angle
    bends them all the same: it gets the third rib too (its ribs are never
    taken away, the hole would lose its hold).
    On a symmetric part (``transforms``: its mirror maps) a kink is fixed
    together with its mirror images; ``same(old, new)`` says whether the
    cells are still symmetric, and where they are not, none of the group is
    fixed. ``cells`` are (kind, polygon)."""
    cells = [(kd, list(c) if G.signed_area(c) > 0 else list(reversed(c))) for kd, c in cells]
    k = _pkey

    def out_dist(p):
        if not G.point_in_poly(p, outer):
            return -1.0
        return G.poly_boundary_dist(p, outer)

    hole_bb = [(h, G.bbox(h)) for h in holes]

    def in_hole(p):
        """'big' at a hole (or the node of a group of close holes, between
        them), 'small' at a small hole only, else None."""
        found = None
        for h, bb in hole_bb:
            if not (bb[0] - snap <= p[0] <= bb[2] + snap and bb[1] - snap <= p[1] <= bb[3] + snap):
                continue
            if G.point_in_poly(p, h) or G.poly_boundary_dist(p, h) < snap:
                if max(bb[2] - bb[0], bb[3] - bb[1]) > small or not G.point_in_poly(p, h):
                    return 'big'
                found = 'small'
        return found

    def maps():
        owner = {}
        pos = {}
        for ci, (_kd, c) in enumerate(cells):
            for i in range(len(c)):
                owner[(k(c[i]), k(c[(i + 1) % len(c)]))] = (ci, i)
                pos[k(c[i])] = c[i]
        ribs = {}
        for (a, b) in owner:
            if (b, a) in owner:
                ribs.setdefault(a, set()).add(b)
        return owner, pos, ribs

    def kink_at(v, pos, ribs):
        nb = ribs.get(v, ())
        if len(nb) != 2:
            return None
        p = pos[v]
        if out_dist(p) < edge:
            return None
        hole = in_hole(p)
        if hole == 'big':
            return None
        q1, q2 = sorted(nb)
        u1 = G.norm(G.sub(pos[q1], p))
        u2 = G.norm(G.sub(pos[q2], p))
        if G.dot(u1, u2) < -math.cos(math.radians(15)):
            return None   # (nearly) straight: a rib passing through
        return (v, q1, q2, u1, u2, hole == 'small')

    def find(pos, p):
        best = min(pos, key=lambda key: G.dist(pos[key], p), default=None)
        return best if best is not None and G.dist(pos[best], p) < 1e-4 else None

    def fix_at(kink, owner, pos):
        """A third rib at the kink, or its two ribs taken away: True if the
        cells changed."""
        v, _q1, _q2, u1, u2, at_hole = kink
        p = pos[v]
        # the cell on the open side: its corner at v is reflex
        refl = None
        others = []
        for ci, (_kd, c) in enumerate(cells):
            for i in range(len(c)):
                if k(c[i]) == v:
                    a, b = c[i - 1], c[(i + 1) % len(c)]
                    if G.cross(G.sub(p, a), G.sub(b, p)) < 0:
                        refl = (ci, i)
                    else:
                        others.append((ci, i))
        bis = G.norm(G.mul(G.add(u1, u2), -1.0))
        new = None
        if refl is not None and G.length(G.add(u1, u2)) > 1e-9:
            ci, i = refl
            c = cells[ci][1]
            n = len(c)
            hit = _ray_hit(p, bis, c, {i, (i - 1) % n})
            if hit is not None:
                t, ei = hit
                hp = G.add(p, G.mul(bis, t))
                a, b = c[ei], c[(ei + 1) % n]
                # a node of the cell next to the hit point serves as well
                near = [(G.dist(hp, q), j) for j, q in ((ei, a), ((ei + 1) % n, b))
                        if G.dist(hp, q) < snap]
                near.sort()
                if len(near) == 2 and abs(near[0][0] - near[1][0]) < 1e-6:
                    near = []      # mirror twins: keep the bisector point
                if near:
                    j = near[0][1]
                    target, insert = c[j], None
                else:
                    target, insert = hp, (ei, k(a), k(b))
                ok = True
                for uu in (u1, u2):
                    ang = math.acos(max(-1.0, min(1.0, G.dot(uu, G.norm(G.sub(target, p))))))
                    if ang < min_ang:
                        ok = False
                if ok:
                    if insert is not None:
                        ei, ka, kb = insert
                        c2 = c[:ei + 1] + [target] + c[ei + 1:]
                        jt = ei + 1
                    else:
                        c2 = list(c)
                        jt = j
                    iv = [m for m in range(len(c2)) if k(c2[m]) == v][0]
                    if iv < jt:
                        A = c2[iv:jt + 1]
                        Bp = c2[jt:] + c2[:iv + 1]
                    else:
                        A = c2[jt:iv + 1]
                        Bp = c2[iv:] + c2[:jt + 1]
                    if (len(A) >= 3 and len(Bp) >= 3 and _simple(A) and _simple(Bp)
                            and G.signed_area(A) > 0 and G.signed_area(Bp) > 0
                            and min(_inr(A), _inr(Bp)) >= min_r):
                        new = [(ci, A, Bp, insert, target)]
        if new:
            ci, A, Bp, insert, target = new[0]
            kd = cells[ci][0]
            cells[ci] = (kd, A)
            cells.append((kd, Bp))
            if insert is not None:
                _ei, ka, kb = insert
                o = owner.get((kb, ka))
                if o is not None and o[0] != ci:
                    oj, oi = o
                    kd2, oc = cells[oj]
                    cells[oj] = (kd2, oc[:oi + 1] + [target] + oc[oi + 1:])
            return True
        # no clean third rib: take the two ribs away, joining the cells
        # on both sides of them
        if at_hole or refl is None or len(others) != 1:
            return False
        ri, rv = refl
        li, lv = others[0]
        L, R = cells[li][1], cells[ri][1]
        if li == ri:
            return False
        # L runs ... a, v, b ...; R runs ... b, v, a ...
        nl, nr = len(L), len(R)
        a, b = L[lv - 1], L[(lv + 1) % nl]
        if k(R[(rv + 1) % nr]) != k(a) or k(R[rv - 1]) != k(b):
            return False
        lw = [L[(lv + 1 + m) % nl] for m in range(nl - 1)]     # b ... a
        rw = [R[(rv + 1 + m) % nr] for m in range(nr - 1)]     # a ... b
        poly = lw + rw[1:-1]
        poly = G.dedupe(poly, 1e-9)
        if len(poly) >= 3 and _simple(poly) and G.signed_area(poly) > 0:
            kd = cells[ri][0]
            cells[ri] = (kd, poly)
            cells.pop(li)
            return True
        return False

    done = set()
    for _it in range(4 * len(cells) + 10):
        owner, pos, ribs = maps()
        kink = None
        for v in sorted(ribs):
            if v not in done:
                kink = kink_at(v, pos, ribs)
                if kink is not None:
                    break
        if kink is None:
            break
        p0 = pos[kink[0]]
        group = [p0]
        for T in transforms:
            q = T(p0)
            if all(G.dist(q, g) > 1e-4 for g in group):
                group.append(q)
        before = list(cells)
        for gi, gp in enumerate(group):
            if gi:
                owner, pos, ribs = maps()
                w = find(pos, gp)
                kk = kink_at(w, pos, ribs) if w is not None else None
                if kk is None:
                    continue
            else:
                kk = kink
            done.add(kk[0])
            fix_at(kk, owner, pos)
        if len(group) > 1 and same is not None and not same(before, cells):
            cells[:] = before
            owner, pos, ribs = maps()
            for gp in group:
                w = find(pos, gp)
                if w is not None:
                    done.add(w)
    return cells
