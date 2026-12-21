"""Mirror symmetry of a whole part, and symmetric cell layouts.

A part is symmetric about a line when its outline and its holes map onto
themselves. Then the pattern is worked out on one side of the line only
and mirrored, so the pockets come out symmetric too. Up to two
perpendicular lines are used (a rectangle with holes in its corners has
both); the second one is applied to the result of the first.
"""

import math

from . import geom as G
from . import boolean as B

TOL = 0.02          # cm: 0.2 mm, holes and outline must match this closely
SAMPLES = 240       # outline points tested per candidate line


def _resample(loop, n):
    per = [G.dist(loop[i - 1], loop[i]) for i in range(len(loop))]
    total = sum(per)
    if total <= 0:
        return list(loop)
    step = total / n
    out = []
    acc = 0.0
    nxt = 0.0
    for i in range(len(loop)):
        a, b = loop[i - 1], loop[i]
        L = per[i]
        while L > 0 and nxt <= acc + L:
            out.append(G.lerp(a, b, (nxt - acc) / L))
            nxt += step
        acc += L
    return out


def _unit(d):
    L = G.length(d)
    if L < 1e-12:
        return None
    n = (d[0] / L, d[1] / L)
    if n[0] < -1e-9 or (abs(n[0]) <= 1e-9 and n[1] < 0):
        n = (-n[0], -n[1])
    return n


def _mirror(p, m, n):
    d = G.dot(G.sub(p, m), n)
    return (p[0] - 2 * d * n[0], p[1] - 2 * d * n[1])


def _candidates(outer, hole_info, pairs=True):
    """Directions to try as a mirror line's normal: plate x and y, the long
    outline edges and their normals, and the directions between two holes
    of the same size."""
    dirs = [(1.0, 0.0), (0.0, 1.0)]
    n = len(outer)
    per = sum(G.dist(outer[i - 1], outer[i]) for i in range(n))
    for i in range(n):
        d = G.sub(outer[i], outer[i - 1])
        if G.length(d) > per * 0.04:
            dirs.append(d)
            dirs.append((-d[1], d[0]))
    for i in range(len(hole_info) if pairs else 0):
        for j in range(i + 1, len(hole_info)):
            (ci, ai), (cj, aj) = hole_info[i][:2], hole_info[j][:2]
            if abs(ai - aj) <= 0.05 * max(ai, aj):
                dirs.append(G.sub(cj, ci))
    cands = []
    for d in dirs:
        u = _unit(d)
        if u is None:
            continue
        ang = math.atan2(u[1], u[0])
        if all(abs(ang - a) > 1e-3 for a, _ in cands):
            cands.append((ang, u))
    return [u for _, u in cands]


def _outline_ok(outer, samples, c, u):
    return all(G.poly_boundary_dist(_mirror(p, c, u), outer) <= TOL for p in samples)


def _same_size(a1, a2):
    return abs(a1 - a2) <= 0.05 * max(a1, a2)


def _plain_first(u):
    """Lines along x or y first, and the exact one before one between two
    holes that is a tenth of a degree off."""
    a = max(abs(u[0]), abs(u[1]))
    return a < 0.9999, a < 1.0 - 1e-10, -abs(u[0])


def find_axes(outer, holes):
    """Mirror lines of the part as (point, unit normal) pairs: at most two,
    perpendicular to each other; x/y aligned lines first."""
    c = G.centroid(outer)
    hole_info = [(G.centroid(h), abs(G.signed_area(h))) for h in holes]
    samples = _resample(outer, SAMPLES)
    found = []
    for u in _candidates(outer, hole_info):
        ok = True
        for (hc, ha) in hole_info:
            q = _mirror(hc, c, u)
            if not any(G.dist(q, hc2) < TOL and _same_size(ha, ha2)
                       for hc2, ha2 in hole_info):
                ok = False
                break
        if ok and _outline_ok(outer, samples, c, u):
            found.append(u)
    if not found:
        return []
    found.sort(key=_plain_first)
    axes = [(c, found[0])]
    for u in found[1:]:
        if abs(G.dot(u, found[0])) < 1e-3:
            axes.append((c, u))
            break
    return axes


def outline_axes(outer):
    """Mirror lines of the outline alone, as (point, unit normal) pairs;
    x/y aligned lines first."""
    c = G.centroid(outer)
    samples = _resample(outer, SAMPLES)
    found = [u for u in _candidates(outer, [], pairs=False) if _outline_ok(outer, samples, c, u)]
    found.sort(key=_plain_first)
    return [(c, u) for u in found]


def without_image(shapes, m, n):
    """Indices of the ``shapes`` (polygons) whose mirror image about the
    line is not one of them."""
    info = [(G.centroid(h), abs(G.signed_area(h))) for h in shapes]
    return [i for i, (c, a) in enumerate(info)
            if not any(G.dist(_mirror(c, m, n), c2) < TOL and _same_size(a, a2)
                       for c2, a2 in info)]


def near_axis(outer, holes, reach):
    """A mirror line of the outline that the holes miss only a little.

    Each hole's mirror image must land on a hole of the same size, or close
    to one: within ``reach(i)`` of hole i's centre, so close that the
    material rings of the two would run into each other. Returns
    ``(point, normal, twins)``, where ``twins`` are the indices of the holes
    whose mirror image is not on a hole (the part becomes symmetric when
    those images are added), or None when there is no such line."""
    c = G.centroid(outer)
    hole_info = [(G.centroid(h), abs(G.signed_area(h))) for h in holes]
    samples = _resample(outer, SAMPLES)
    best = None
    # only the plate's own directions: lines between holes that are off
    # are no mirror lines (and there are very many of them)
    for u in _candidates(outer, hole_info, pairs=False):
        twins = []
        ok = True
        for i, (hc, ha) in enumerate(hole_info):
            q = _mirror(hc, c, u)
            d = min([G.dist(q, hc2) for hc2, ha2 in hole_info if _same_size(ha, ha2)] or [1e9])
            if d < TOL:
                continue
            if d > reach(i):
                ok = False
                break
            twins.append(i)
        if not ok or not twins:
            continue
        if not _outline_ok(outer, samples, c, u):
            continue
        key = (len(twins), max(abs(u[0]), abs(u[1])) < 0.9999)
        if best is None or key < best[0]:
            best = (key, (c, u, twins))
    return best[1] if best else None


def mirror_point(p, m, n):
    return _mirror(p, m, n)


def _halves(poly, m, n, scale):
    """Parts of ``poly`` on the side dot(x - m, n) >= 0."""
    sides = [G.dot(G.sub(p, m), n) for p in poly]
    if min(sides) >= -1e-12:
        return [poly], False
    if max(sides) <= 1e-12:
        return [], False
    convex = all(G.cross(G.sub(poly[i], poly[i - 1]), G.sub(poly[(i + 1) % len(poly)], poly[i])) >= -1e-12
                 for i in range(len(poly)))
    if convex:
        part = G.dedupe(G.clip_halfplane(poly, m, n), 1e-9)
        return ([part] if len(part) >= 3 and G.signed_area(part) > 1e-12 else []), True
    # a big rectangle for the half-plane
    a = (-n[1], n[0])
    big = scale * 4.0
    rect = [G.sub(m, G.mul(a, big)), G.add(m, G.mul(a, big)),
            G.add(G.add(m, G.mul(a, big)), G.mul(n, big)),
            G.add(G.sub(m, G.mul(a, big)), G.mul(n, big))]
    if G.signed_area(rect) < 0:
        rect.reverse()
    out = []
    try:
        for lp, hs in B.clip(B.Shape(poly), B.Shape(rect), [], scale):
            if hs:
                return [poly], False   # cannot split it cleanly: leave it
            pts = G.dedupe([q for q, _t in lp], scale * 1e-9)
            if len(pts) >= 3 and G.signed_area(pts) > 1e-12:
                out.append(pts)
    except Exception:
        return [poly], False
    return out, True


def _join(part, m, n, min_len=0.0):
    """``part`` (cut by the line) and its mirror image as one cell, where it
    has exactly one edge on the line; else None."""
    k = len(part)
    on = [abs(G.dot(G.sub(p, m), n)) < 1e-7 for p in part]
    edges = [i for i in range(k) if on[i] and on[(i + 1) % k]]
    if len(edges) != 1:
        return None
    i = edges[0]
    if G.dist(part[i], part[(i + 1) % k]) < min_len:
        # the two halves would only meet in a neck too narrow for a pocket
        # to pass: their pockets could come closer than a rib there
        return None
    # walk from the far end of the line edge round to its near end
    walk = [part[(i + 1 + j) % k] for j in range(k)]
    back = [_mirror(q, m, n) for q in reversed(walk)]
    poly = walk + back[1:-1]
    poly = G.dedupe(poly, 1e-9)
    # corners on the line where the outline crosses it straight lose
    # their meaning: drop collinear ones
    out = []
    for j in range(len(poly)):
        a, b, c2 = poly[j - 1], poly[j], poly[(j + 1) % len(poly)]
        if abs(G.cross(G.sub(b, a), G.sub(c2, b))) < 1e-12 and G.dot(G.sub(b, a), G.sub(c2, b)) > 0:
            continue
        out.append(b)
    return out if len(out) >= 3 and G.signed_area(out) > 0 else None


def symmetrize(cells, axes, scale, min_len=0.0, snap=0.0):
    """Cells (kind, polygon) made symmetric about each of ``axes`` in turn:
    the part on one side is kept and mirrored. A cell the line cuts
    through becomes one cell with its mirror image, so no rib runs along
    the line, where the two halves meet over at least ``min_len``. Nodes
    closer than ``snap`` to a line are moved onto it first."""
    for m, n in axes:
        if snap > 0:
            # nodes a hair off the line (a truss node relaxed near it) go
            # onto it, or one node would become two close twins
            def on(p):
                d = G.dot(G.sub(p, m), n)
                return (p[0] - d * n[0], p[1] - d * n[1]) if 0 < abs(d) < snap else p
            cells = [(kind, G.dedupe([on(p) for p in poly], 1e-9)) for kind, poly in cells]
            cells = [(kind, poly) for kind, poly in cells
                     if len(poly) >= 3 and abs(G.signed_area(poly)) > 1e-12]
        out = []
        for kind, poly in cells:
            if G.signed_area(poly) < 0:
                poly = list(reversed(poly))
            parts, cut = _halves(poly, m, n, scale)
            for part in parts:
                joined = _join(part, m, n, min_len) if cut else None
                if joined is not None:
                    out.append((kind, joined))
                    continue
                out.append((kind, part))
                mir = [_mirror(q, m, n) for q in reversed(part)]
                out.append((kind, mir))
        cells = out
    return cells


def transforms(axes):
    """The mirror images of a part with these mirror lines, as point maps
    (one line: its mirror; two: both mirrors and the half turn)."""
    out = []
    for m, n in axes:
        out.append(lambda p, m=m, n=n: _mirror(p, m, n))
    if len(axes) == 2:
        (m1, n1), (m2, n2) = axes
        out.append(lambda p: _mirror(_mirror(p, m1, n1), m2, n2))
    return out
