"""Pocket generator: plate outline + holes + settings -> filleted pocket loops.

Pure Python, no Fusion dependency, so it can be unit-tested and previewed
outside Fusion (see ``tools/render_preview.py``).

Design rules applied to every result:

* every pocket keeps ``border`` of material to the plate edge;
* every hole / keep-out keeps a ring (``boss``) of material around it;
* adjacent pockets are separated by a rib of exactly ``rib`` width;
* holes that would end up floating inside a pocket get connector ribs, so
  all material stays connected to the web;
* every corner is filleted with ``corner_radius`` (the end mill radius);
* pockets the tool cannot enter (narrower than ``min_pocket``) are dropped.
"""

import math
import random
import time

from . import geom as G
from . import boolean as B
from . import patterns as P
from .prims import loop_to_prims, fillet_loop, prims_polygon


class Piece(object):
    """A piece of a boundary loop: ``kind`` is line / arc / circle / curve."""

    __slots__ = ('kind', 'pts', 'center', 'radius')

    def __init__(self, kind, pts, center=None, radius=None):
        self.kind = kind
        self.pts = pts
        self.center = center
        self.radius = radius


class Settings(object):
    def __init__(self, **kw):
        self.style = 'triangles'
        self.size = 2.0           # cm  nominal pocket size
        self.rib = 0.3            # cm  rib width between pockets
        self.border = 0.5         # cm  solid rim along the plate edge
        self.boss = 0.3           # cm  material ring around holes
        self.corner_radius = 0.16  # cm  end mill radius
        self.min_pocket = 0.5     # cm  drop pockets narrower than this
        self.angle = 0.0          # rad pattern rotation
        self.anchor = True        # align pattern / ribs to holes
        self.seed = 1
        self.randomness = 0.6
        self.relax = 2
        self.hub_min_r = 0.3      # cm  ribs meet at centres of holes this big
        self.fill = True          # merge cells so no solid blocks are left
        self.tol = 0.0005         # cm  arc polygonisation tolerance
        for k, v in kw.items():
            if not hasattr(self, k):
                raise AttributeError(k)
            setattr(self, k, v)

    def key(self):
        return tuple(sorted(self.__dict__.items()))


class Result(object):
    def __init__(self):
        self.pockets = []      # list of list-of-prims (closed loops)
        self.polys = []        # polygonised pockets for preview / area
        self.plate_area = 0.0
        self.pocket_area = 0.0
        self.dropped = 0
        self.cells = 0
        self.seconds = 0.0
        self.warnings = []
        self.reasons = {}

    @property
    def removed_fraction(self):
        if self.plate_area <= 0:
            return 0.0
        return self.pocket_area / self.plate_area


# ---------------------------------------------------------------------------
# boundary helpers
# ---------------------------------------------------------------------------

def loop_points(pieces):
    pts = []
    for pc in pieces:
        seg = pc.pts
        if pts and G.dist(pts[-1], seg[0]) < 1e-9:
            seg = seg[1:]
        pts.extend(seg)
    if len(pts) > 1 and G.dist(pts[0], pts[-1]) < 1e-9:
        pts.pop()
    return pts


def _arc_info(pc):
    c = pc.center
    a0 = math.atan2(pc.pts[0][1] - c[1], pc.pts[0][0] - c[0])
    sweep = 0.0
    for k in range(len(pc.pts) - 1):
        v1 = G.sub(pc.pts[k], c)
        v2 = G.sub(pc.pts[k + 1], c)
        sweep += math.atan2(G.cross(v1, v2), G.dot(v1, v2))
    return a0, sweep


def _disk(c, r, tol):
    pts = G.circle_poly(c, r, tol)
    tag = ('arc', c[0], c[1], r)
    return B.Shape(pts, [tag] * len(pts))


def _stadium(a, b, r, tol, out, disks):
    d = G.sub(b, a)
    L = G.length(d)
    for p in (a, b):
        key = (round(p[0], 7), round(p[1], 7))
        if key not in disks:
            disks.add(key)
            out.append(_disk(p, r, tol))
    if L < 1e-9:
        return
    n = G.mul(G.left_normal(G.norm(d)), r)
    out.append(B.Shape([G.add(a, n), G.sub(a, n), G.sub(b, n), G.add(b, n)]))


def _annular_sector(c, R, m, a0, sweep, tol, out):
    """Band of half width m around an arc; split so each piece is simple."""
    nparts = max(1, int(math.ceil(abs(sweep) / (math.pi * 0.9))))
    for k in range(nparts):
        s0 = a0 + sweep * k / nparts
        sw = sweep / nparts
        ro = R + m
        ri = R - m
        outer = G.arc_points(c, ro, s0, sw, tol)
        tags = [('arc', c[0], c[1], ro)] * (len(outer) - 1) + [None]
        if ri > tol * 2:
            inner = G.arc_points(c, ri, s0 + sw, -sw, tol)
            tags += [('arc', c[0], c[1], ri)] * (len(inner) - 1) + [None]
            pts = outer + inner
        else:
            pts = outer + [c]
            tags += [None]
        out.append(B.Shape(pts, tags))


def band_shapes(pieces, m, tol, out, disks):
    """Keep-out shapes covering everything within distance m of a loop."""
    if m <= 0:
        return
    for pc in pieces:
        if pc.kind == 'circle':
            _annular_sector(pc.center, pc.radius, m, 0.0, 2 * math.pi, tol, out)
        elif pc.kind == 'arc' and pc.center is not None:
            a0, sweep = _arc_info(pc)
            _annular_sector(pc.center, pc.radius, m, a0, sweep, tol, out)
            for p in (pc.pts[0], pc.pts[-1]):
                key = (round(p[0], 7), round(p[1], 7))
                if key not in disks:
                    disks.add(key)
                    out.append(_disk(p, m, tol))
        else:
            for k in range(len(pc.pts) - 1):
                _stadium(pc.pts[k], pc.pts[k + 1], m, tol, out, disks)


def hole_shape(pieces, m, tol):
    """The hole itself (tagged so arcs survive)."""
    if len(pieces) == 1 and pieces[0].kind == 'circle':
        pc = pieces[0]
        return _disk(pc.center, pc.radius + max(m, 0.0), tol)
    pts = []
    tags = []
    for pc in pieces:
        seg = pc.pts
        tag = ('arc', pc.center[0], pc.center[1], pc.radius) \
            if pc.kind in ('arc', 'circle') and pc.center is not None else None
        if pts and G.dist(pts[-1], seg[0]) < 1e-9:
            seg = seg[1:]
            tags[-1] = tag
        for p in seg:
            pts.append(p)
            tags.append(tag)
    if len(pts) > 1 and G.dist(pts[0], pts[-1]) < 1e-9:
        pts.pop()
        tags.pop()
    return B.Shape(pts, tags)


def _hole_circle(pieces):
    """Enclosing circle (center, radius) of a hole loop."""
    if len(pieces) == 1 and pieces[0].kind == 'circle':
        return pieces[0].center, pieces[0].radius
    pts = loop_points(pieces)
    c = G.centroid(pts)
    return c, max(G.dist(c, p) for p in pts)


def _anchors(holes, s):
    """Split holes into anchors.

    big   : holes with radius >= s.hub_min_r. Ribs should meet at their centre.
    small : remaining holes (bolt holes), grouped when close together; small
            holes sitting next to a big hole are left to that big hole.
    """
    items = [_hole_circle(h) for h in holes]
    big = [(c, r) for c, r in items if r >= s.hub_min_r]
    small = []
    for c, r in items:
        if r >= s.hub_min_r:
            continue
        if any(G.dist(c, bc) < br + r + 2 * s.boss + s.size * 0.35 for bc, br in big):
            continue
        small.append([c, r])
    parent = list(range(len(small)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(small)):
        for j in range(i + 1, len(small)):
            (ci, ri), (cj, rj) = small[i], small[j]
            if G.dist(ci, cj) < ri + rj + 2 * s.boss + s.size * 0.35:
                parent[find(i)] = find(j)
    groups = {}
    for i in range(len(small)):
        groups.setdefault(find(i), []).append(i)
    clusters = []
    for idx in groups.values():
        cx = sum(small[i][0][0] for i in idx) / len(idx)
        cy = sum(small[i][0][1] for i in idx) / len(idx)
        r = max(G.dist((cx, cy), small[i][0]) + small[i][1] for i in idx)
        clusters.append(((cx, cy), r))
    big.sort(key=lambda a: -a[1])
    return big, clusters


def _vkey(p):
    return (round(p[0], 6), round(p[1], 6))


def warp_to_anchors(cells, big, size, origin):
    """Move the nearest lattice node onto the centre of every big hole.

    The move fades out smoothly over about one cell, so the tiling stays a
    tiling (neighbouring cells share the moved vertices) and cells stay close
    to their original shape.
    """
    verts = {}
    for c in cells:
        for p in c[1]:
            verts[_vkey(p)] = p
    vlist = list(verts.values())
    moves = []
    used = set()
    for c, r in big:
        best = None
        bd = float('inf')
        for v in vlist:
            k = _vkey(v)
            if k in used:
                continue
            d = G.dist(v, c)
            if d < bd:
                bd, best = d, v
        if best is None or bd > size * 0.9:
            continue
        used.add(_vkey(best))
        moves.append((best, G.sub(c, best)))
    # every chosen node (moved or already in place) pins its neighbourhood:
    # a move fades out before it reaches another chosen node, so each big
    # hole keeps exactly one junction in its centre
    radii = []
    keep = []
    for i, (v, d) in enumerate(moves):
        L = G.length(d)
        if L < 1e-12:
            continue
        R = size * 1.6
        for j, (w, _) in enumerate(moves):
            if i != j:
                R = min(R, G.dist(v, w) * 0.95)
        if R < L * 1.3:
            continue  # would fold the grid; leave this hole on a plain ring
        keep.append((v, d))
        radii.append(R)
    moves = keep
    if not moves:
        return cells

    def warp(p):
        x, y = p
        for (v, d), R in zip(moves, radii):
            t = G.dist(p, v) / R
            if t < 1.0:
                f = (1 - t * t) ** 2
                x += d[0] * f
                y += d[1] * f
        return (x, y)

    cache = {}
    out = []
    for kind, poly in cells:
        q = []
        for p in poly:
            k = _vkey(p)
            if k not in cache:
                cache[k] = warp(p)
            q.append(cache[k])
        out.append((kind, q))
    return out


def _is_convex(poly):
    n = len(poly)
    sign = 0
    for i in range(n):
        c = G.cross(G.sub(poly[(i + 1) % n], poly[i]), G.sub(poly[(i + 2) % n], poly[(i + 1) % n]))
        if abs(c) < 1e-14:
            continue
        sg = 1 if c > 0 else -1
        if sign == 0:
            sign = sg
        elif sg != sign:
            return False
    return True


def _merge_polys(a, b):
    """Union of two polygons that share exactly one edge (None otherwise)."""
    if G.signed_area(a) < 0:
        a = list(reversed(a))
    if G.signed_area(b) < 0:
        b = list(reversed(b))
    ka = [_vkey(p) for p in a]
    kb = [_vkey(p) for p in b]
    na, nb = len(a), len(b)
    bidx = {(kb[j], kb[(j + 1) % nb]): j for j in range(nb)}
    for i in range(na):
        u, v = ka[i], ka[(i + 1) % na]
        j = bidx.get((v, u))
        if j is None:
            continue
        aw = [a[(i + 1 + k) % na] for k in range(na)]        # v ... u
        bw = [b[(j + 1 + k) % nb] for k in range(nb)]        # u ... v
        merged = aw + bw[1:-1]
        keys = [_vkey(p) for p in merged]
        if len(set(keys)) != len(keys):
            return None
        # drop collinear vertices
        out = []
        m = len(merged)
        for k in range(m):
            p0, p1, p2 = merged[k - 1], merged[k], merged[(k + 1) % m]
            if abs(G.cross(G.sub(p1, p0), G.sub(p2, p1))) > 1e-12:
                out.append(p1)
        if len(out) < 3 or not _is_simple(out):
            return None
        # the union of two touching cells has exactly their combined area
        if abs(G.signed_area(out) - G.signed_area(a) - G.signed_area(b)) > \
                1e-7 * (abs(G.signed_area(a)) + abs(G.signed_area(b))) + 1e-12:
            return None
        return out
    return None


def _is_simple(poly):
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = poly[j], poly[(j + 1) % n]
            d1 = G.cross(G.sub(b, a), G.sub(c, a))
            d2 = G.cross(G.sub(b, a), G.sub(d, a))
            d3 = G.cross(G.sub(d, c), G.sub(a, c))
            d4 = G.cross(G.sub(d, c), G.sub(b, c))
            if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and \
                    abs(d1) > 1e-14 and abs(d2) > 1e-14 and abs(d3) > 1e-14 and abs(d4) > 1e-14:
                return False
    return True


def _shared_edges(entries):
    edges = {}
    for idx, e in enumerate(entries):
        if e is None:
            continue
        poly = e['poly']
        n = len(poly)
        for i in range(n):
            a, b = _vkey(poly[i]), _vkey(poly[(i + 1) % n])
            key = (a, b) if a < b else (b, a)
            edges.setdefault(key, []).append((idx, G.dist(poly[i], poly[(i + 1) % n])))
    nb = {}
    for lst in edges.values():
        if len(lst) == 2:
            (i, L), (j, _) = lst
            nb.setdefault(i, {})
            nb.setdefault(j, {})
            nb[i][j] = nb[i].get(j, 0.0) + L
            nb[j][i] = nb[j].get(i, 0.0) + L
    return nb


# ---------------------------------------------------------------------------
# main entry
# ---------------------------------------------------------------------------

class _Ctx(object):
    pass


def generate(outer, holes, s, keepouts=(), max_cells=6000):
    """``outer``: list of Pieces; ``holes``/``keepouts``: lists of piece lists."""
    t0 = time.time()
    res = Result()
    tol = s.tol
    outer_pts = loop_points(outer)
    if G.signed_area(outer_pts) < 0:
        outer_pts.reverse()
    obb = G.bbox(outer_pts)
    scale = max(obb[2] - obb[0], obb[3] - obb[1])
    plate_area = abs(G.signed_area(outer_pts))
    for h in holes:
        plate_area -= abs(G.signed_area(loop_points(h)))
    res.plate_area = plate_area

    if s.rib <= 0 or s.size <= s.rib:
        res.warnings.append('Pocket size must be larger than the rib width.')
        return res
    est = (obb[2] - obb[0] + 2 * s.size) * (obb[3] - obb[1] + 2 * s.size) / (s.size ** 2)
    if est > max_cells:
        res.warnings.append('Pocket size is too small for this plate (%d cells).' % est)
        return res

    # --- keep-out shapes ---------------------------------------------------
    shapes = []
    disks = set()
    band_shapes(outer, s.border, tol, shapes, disks)
    all_holes = list(holes) + list(keepouts)
    for h in all_holes:
        shapes.append(hole_shape(h, s.boss, tol))
        if not (len(h) == 1 and h[0].kind == 'circle'):
            band_shapes(h, s.boss, tol, shapes, disks)
    outer_shape = B.Shape(outer_pts)

    big, small = _anchors(all_holes, s)
    if not s.anchor:
        big, small = [], []

    # --- pattern -----------------------------------------------------------
    rng = random.Random(s.seed)
    center = ((obb[0] + obb[2]) * 0.5, (obb[1] + obb[3]) * 0.5)
    if big:
        origin = big[0][0]
    else:
        # no hole to lock on to: the seed shifts the lattice
        origin = (center[0] + (rng.random() - 0.5) * s.size,
                  center[1] + (rng.random() - 0.5) * s.size)
    st = s.style
    if st == 'triangles':
        cells = P.triangles(outer_pts, s.size, origin, s.angle)
    elif st == 'hexagons':
        cells = P.hexagons(outer_pts, s.size, origin, s.angle)
    elif st == 'pentagons':
        cells = P.pentagons(outer_pts, s.size, origin, s.angle)
    elif st == 'voronoi':
        cells = P.voronoi(outer_pts, s.size, s.angle, big + small, s.seed,
                          s.randomness, s.relax, s.boss)
    elif st == 'truss':
        # the truss always runs through the holes: that is the whole point
        tb, ts = _anchors(all_holes, s)
        cells = P.truss(outer_pts, [loop_points(h) for h in holes], s.size,
                        tb + ts, s.seed, s.relax, s.boss, s.rib)
    else:
        raise ValueError('unknown style %r' % st)
    if st in ('triangles', 'hexagons', 'pentagons') and big:
        cells = warp_to_anchors(cells, big, s.size, origin)
    cells = [(k, G.dedupe(poly, 1e-7)) for k, poly in cells]
    cells = [c for c in cells if len(c[1]) >= 3 and G.bbox_overlap(G.bbox(c[1]), obb)]
    res.cells = len(cells)

    ctx = _Ctx()
    ctx.s, ctx.tol, ctx.scale, ctx.obb = s, tol, scale, obb
    ctx.outer_shape, ctx.shapes = outer_shape, shapes

    # --- pockets per cell --------------------------------------------------
    entries = []
    for _, poly in cells:
        e = {'poly': poly, 'drop': []}
        e['pk'] = _cell_pockets(ctx, poly, _is_convex(poly), e['drop'])
        e['area'] = sum(a for _, _, a in e['pk'])
        entries.append(e)

    # --- merge cells that would leave solid blocks ------------------------
    if s.fill:
        _merge_pass(ctx, entries)

    for e in entries:
        if e is None:
            continue
        for why in e['drop']:
            res.dropped += 1
            res.reasons[why] = res.reasons.get(why, 0) + 1
        for fl, fpoly, a in e['pk']:
            res.pockets.append(fl)
            res.polys.append(fpoly)
            res.pocket_area += a
    res.seconds = time.time() - t0
    return res


def _usable(ctx, e):
    """Area of the cell that may be pocketed at all (inside border, off holes)."""
    if 'usable' not in e:
        parts = B.clip(B.Shape(e['poly']), ctx.outer_shape, ctx.shapes, ctx.scale)
        a = 0.0
        for lp, hs in parts:
            a += abs(G.signed_area([p for p, _ in lp]))
            for h in hs:
                a -= abs(G.signed_area([p for p, _ in h]))
        e['usable'] = a
    return e['usable']


def _merge_pass(ctx, entries):
    s = ctx.s
    min_gain = s.rib * min_width(s) * 0.5
    for _pass in range(4):
        nb = _shared_edges(entries)
        weak = []
        for i, e in enumerate(entries):
            if e is None:
                continue
            ua = _usable(ctx, e)
            if ua <= s.rib * min_width(s) * 0.5:
                continue
            ratio = e['area'] / ua
            if ratio < 0.5:
                weak.append((ratio, i))
        weak.sort()
        used = set()
        merged_any = False
        for _ratio, i in weak:
            if i in used or entries[i] is None:
                continue
            cand = sorted(((L, j) for j, L in nb.get(i, {}).items()
                           if j not in used and entries[j] is not None), reverse=True)
            for L, j in cand[:4]:
                if L < s.rib * 1.5:
                    continue
                poly = _merge_polys(entries[i]['poly'], entries[j]['poly'])
                if poly is None:
                    continue
                drop = []
                pk = _cell_pockets(ctx, poly, _is_convex(poly), drop)
                area = sum(a for _, _, a in pk)
                if area - entries[i]['area'] - entries[j]['area'] > min_gain:
                    entries[j] = {'poly': poly, 'pk': pk, 'area': area, 'drop': drop}
                    entries[i] = None
                    used.update((i, j))
                    merged_any = True
                    break
        if not merged_any:
            break


def _cell_pockets(ctx, poly, convex, dropped=None):
    """Pockets for one cell: list of (prims, polygon, area).

    Reasons for skipped pieces are appended to ``dropped`` when given."""
    s, tol = ctx.s, ctx.tol
    if dropped is None:
        dropped = []
    half = s.rib * 0.5
    extra = []
    if convex:
        ins = G.inset_convex(poly, half)
        if len(ins) < 3:
            return []
        cand = B.Shape(ins)
    else:
        if G.signed_area(poly) < 0:
            poly = list(reversed(poly))
        cand = B.Shape(poly)
        dk = set()
        n = len(poly)
        for i in range(n):
            _stadium(poly[i], poly[(i + 1) % n], half, tol, extra, dk)
    if not G.bbox_overlap(cand.bb, ctx.obb):
        return []
    pieces = _clip_with_connectors(cand, ctx.outer_shape, ctx.shapes + extra, ctx.scale,
                                   poly, s.rib, tol, s.border + min_width(s))
    out = []
    mw = min_width(s)
    for loop in pieces:
        lpoly = [p for p, _ in loop]
        why = None
        if abs(G.signed_area(lpoly)) < (mw ** 2) * 0.25:
            why = 'area'
        elif not _wide_enough(lpoly, mw):
            why = 'width'
        if why is None:
            prims = loop_to_prims(loop, tol * 2)
            fl = fillet_loop(prims, s.corner_radius, tol) if prims else None
            if fl is None:
                why = 'fillet'
            else:
                fpoly = prims_polygon(fl, tol)
                if not _inside(fpoly, lpoly, tol * 10 + ctx.scale * 1e-7):
                    why = 'inside'
        if why is not None:
            dropped.append(why)
            continue
        out.append((fl, fpoly, abs(G.signed_area(fpoly))))
    return out


def min_width(s):
    """Narrowest pocket that is cut.

    Normally ``min_pocket``. With ``fill`` on, a narrower pocket is still cut
    when leaving it solid would leave material wider than a rib, down to
    the tool diameter (twice the corner radius)."""
    if not s.fill:
        return s.min_pocket
    return min(s.min_pocket, max(s.rib, 2.2 * s.corner_radius))


def _wide_enough(poly, width):
    # 2 * area / perimeter is a lower bound of the inscribed diameter of a
    # convex shape and a good guide otherwise: skip the costly search when
    # the answer is obvious
    area = abs(G.signed_area(poly))
    per = sum(G.dist(poly[i - 1], poly[i]) for i in range(len(poly)))
    if per > 0 and 2.0 * area / per >= width:
        return True
    return 2.0 * G.inscribed_radius(poly) >= width


def _inside(test_pts, poly, tol):
    for p in test_pts:
        if not G.point_in_poly(p, poly) and G.poly_boundary_dist(p, poly) > tol:
            return False
    return True


def _clip_with_connectors(cand, outer_shape, shapes, scale, cell_poly, rib, tol,
                          frame_reach=0.0):
    """Clip a candidate; if a hole would float inside it, add connector ribs.

    A hole that sits close to the edge frame is tied to the frame by one short
    rib (the gap could not be pocketed anyway); others get ribs to the
    corners of their cell."""
    extra = []
    for attempt in range(3):
        parts = B.clip(cand, outer_shape, shapes + extra, scale)
        islands = [h for _, hs in parts for h in hs]
        if not islands:
            return [lp for lp, _ in parts]
        for isl in islands:
            ipts = [p for p, _ in isl]
            c = G.centroid(ipts)
            if attempt == 0 and outer_shape is not None and frame_reach > 0:
                rad = max(G.dist(c, p) for p in ipts)
                q = _nearest_on_poly(c, outer_shape.pts)
                if q is not None and G.dist(c, q) - rad < frame_reach:
                    extra.append(_strip(c, q, rib))
                    continue
            extra.extend(_connectors(c, cell_poly, cand, rib))
    # still islands: give up on this cell (keep it solid)
    return []


def _nearest_on_poly(p, poly):
    best = None
    n = len(poly)
    for i in range(n):
        a, b = poly[i - 1], poly[i]
        ab = G.sub(b, a)
        l2 = G.dot(ab, ab)
        if l2 < 1e-24:
            continue
        u = max(0.0, min(1.0, G.dot(G.sub(p, a), ab) / l2))
        q = G.add(a, G.mul(ab, u))
        d = G.dist(p, q)
        if best is None or d < best[0]:
            best = (d, q)
    return best[1] if best else None


def _strip(c, p, rib):
    """Rib of width ``rib`` from ``c`` to a little past ``p``."""
    d = G.sub(p, c)
    L = G.length(d)
    u = G.mul(d, 1.0 / L) if L > 1e-12 else (1.0, 0.0)
    e = G.add(p, G.mul(u, rib))
    n = G.mul(G.left_normal(u), rib * 0.5)
    return B.Shape([G.add(c, n), G.sub(c, n), G.sub(e, n), G.add(e, n)])


def _connectors(c, cell_poly, cand, rib):
    """Rib strips from an island centre to (up to 3 well spread) cell corners."""
    targets = list(cell_poly) if cell_poly else list(cand.pts)
    targets.sort(key=lambda p: G.dist(p, c))
    chosen = []
    for p in targets:
        ang = math.atan2(p[1] - c[1], p[0] - c[0])
        ok = True
        for q in chosen:
            a2 = math.atan2(q[1] - c[1], q[0] - c[0])
            dd = abs((ang - a2 + math.pi) % (2 * math.pi) - math.pi)
            if dd < math.radians(95):
                ok = False
                break
        if ok:
            chosen.append(p)
        if len(chosen) >= 3:
            break
    if not cell_poly:
        # circles: connect straight out in two opposite directions
        chosen = chosen[:1]
    out = []
    h = rib * 0.5
    for p in chosen:
        d = G.sub(p, c)
        L = G.length(d)
        if L < 1e-9:
            continue
        u = G.mul(d, 1.0 / L)
        e = G.add(p, G.mul(u, rib))  # run slightly past the corner
        n = G.mul(G.left_normal(u), h)
        out.append(B.Shape([G.add(c, n), G.sub(c, n), G.sub(e, n), G.add(e, n)]))
        if not cell_poly:
            e2 = G.sub(c, G.mul(u, L + rib))
            out.append(B.Shape([G.add(c, n), G.add(e2, n), G.sub(e2, n), G.sub(c, n)]))
    return out


# ---------------------------------------------------------------------------
# turning loose edges (as projected into a sketch) into loops
# ---------------------------------------------------------------------------

def chain_pieces(pieces, tol=1e-4):
    """Group unordered boundary pieces into closed, ordered loops."""
    loops = []
    open_ = []
    for pc in pieces:
        if len(pc.pts) < 2:
            continue
        if pc.kind == 'circle' or (len(pc.pts) > 2 and G.dist(pc.pts[0], pc.pts[-1]) < tol):
            loops.append([pc])
        else:
            open_.append(pc)
    while open_:
        loop = [open_.pop(0)]
        start = loop[0].pts[0]
        closed = False
        while True:
            end = loop[-1].pts[-1]
            if G.dist(end, start) < tol:
                closed = True
                break
            best = None
            best_d = tol
            for k, pc in enumerate(open_):
                d0 = G.dist(pc.pts[0], end)
                d1 = G.dist(pc.pts[-1], end)
                if d0 < best_d:
                    best, best_d, rev = k, d0, False
                if d1 < best_d:
                    best, best_d, rev = k, d1, True
            if best is None:
                break
            pc = open_.pop(best)
            if rev:
                pc = Piece(pc.kind, list(reversed(pc.pts)), pc.center, pc.radius)
            # snap so loops close exactly
            pc.pts[0] = end
            loop.append(pc)
        if closed:
            loop[-1].pts[-1] = start
            loops.append(loop)
    return loops


def split_outer(loops):
    """Largest loop is the plate outline; loops inside it are holes."""
    if not loops:
        return None, []
    areas = [abs(G.signed_area(loop_points(lp))) for lp in loops]
    k = max(range(len(loops)), key=lambda i: areas[i])
    outer = loops[k]
    opts = loop_points(outer)
    holes = []
    for i, lp in enumerate(loops):
        if i == k:
            continue
        pts = loop_points(lp)
        if pts and G.point_in_poly(G.centroid(pts), opts):
            holes.append(lp)
    return outer, holes
