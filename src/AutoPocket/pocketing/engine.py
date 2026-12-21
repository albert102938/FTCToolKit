"""Pocket generator: plate outline + holes + settings -> filleted pocket loops.

Pure Python, no Fusion dependency, so it can be unit-tested and previewed
outside Fusion (see ``dev/tools/render_preview.py``).

Design rules applied to every result:

* every pocket keeps ``border`` of material to the plate edge;
* every hole / keep-out keeps a ring (``boss``) of material around it;
* adjacent pockets are separated by a rib of exactly ``rib`` width;
* holes that would end up floating inside a pocket get connector ribs, so
  all material stays connected to the web;
* every corner is filleted with ``corner_radius`` (the end mill radius);
* pockets the tool cannot enter (narrower than ``min_pocket``) are dropped.
"""

import copy
import math
import random
import time

from . import geom as G
from . import boolean as B
from . import patterns as P
from . import symmetry as SYM
from .prims import loop_to_prims, fillet_loop, prims_polygon, clean_loop, Line, Arc, Circle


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
        self.rib_angle = 35.0     # deg truss: least angle between ribs at a node
        self.symmetry = True      # mirror the pattern on symmetric parts
        # holes whose mirror image is missing on a symmetric outline are added
        # on the other side: '' (no), 'one' (about the line that needs the
        # fewest), 'other' (about the line across it), 'both'
        self.mirror_holes = ''
        self.origin_shift = (0.0, 0.0)  # lattice shift off the mirror lines, in cells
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
        self.notes = []        # information only (e.g. a changed setting)
        self.axes = []         # mirror lines of a symmetric part
        self.holes = []        # holes to cut besides the pockets (mirrored ones)
        self.hole_polys = []   # the same, polygonised for the preview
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


def _anchors(holes, s, gap=None):
    """Split holes into anchors.

    big   : holes with radius >= s.hub_min_r. Ribs should meet at their centre.
    small : remaining holes (bolt holes), grouped when close together; small
            holes sitting next to a big hole are left to that big hole.
    """
    if gap is None:
        gap = 2 * s.boss + s.size * 0.35
    items = [_hole_circle(h) for h in holes]
    big = [(c, r) for c, r in items if r >= s.hub_min_r]
    small = []
    for c, r in items:
        if r >= s.hub_min_r:
            continue
        if any(G.dist(c, bc) < br + r + gap for bc, br in big):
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
            if G.dist(ci, cj) < ri + rj + gap:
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


def _edge_bridge(h, m, outer_pts, s, out, disks, transforms=()):
    """A hole whose material ring nearly reaches the frame is joined to it
    by a rib, straight to the nearest point of the edge: the strip of pocket
    left between them is too narrow to hold the hole well on its own. On a
    symmetric part (``transforms``: its mirror maps) the mirror images of
    the rib are added too: a hole midway between two edges is joined to
    both."""
    c, r = _hole_circle(h)
    if not G.point_in_poly(c, outer_pts):
        return
    q = _nearest_on_poly(c, outer_pts)
    if q is None:
        return
    gap = G.dist(c, q) - r - m - s.border
    if gap < max(s.min_pocket, 2 * s.rib):
        _stadium(c, q, s.rib * 0.5, s.tol, out, disks)
        for T in transforms:
            if G.dist(T(c), c) > 0.03 or G.dist(T(q), q) > 0.03:
                _stadium(T(c), T(q), s.rib * 0.5, s.tol, out, disks)


def snap_to_holes(cells, holes, size, reach, axes=()):
    """Voronoi: a small hole (centre, radius) next to a node where ribs
    meet, but not on it, gets the node moved onto its centre; the move fades
    out over about a cell, so the cells around stay a tiling. ``reach``:
    how far from the hole's edge a node is still taken. On a symmetric part
    (``axes``: its mirror lines) a hole on a line takes a node on that line,
    and the others leave those alone, so the cells stay symmetric."""
    count = {}
    verts = {}
    for _kind, poly in cells:
        for p in poly:
            k = _vkey(p)
            verts[k] = p
            count[k] = count.get(k, 0) + 1
    nodes = [verts[k] for k, n in count.items() if n >= 3]
    pins = [c for c, _r in holes]
    moves = []
    used = set()

    def lines(p, tol):
        return [abs(G.dot(G.sub(p, m), n)) < tol for m, n in axes]
    for c, r in holes:
        lc = lines(c, 0.03)
        best = min((v for v in nodes if not axes or lines(v, 1e-6) == lc),
                   key=lambda v: G.dist(v, c), default=None)
        if best is None or _vkey(best) in used:
            continue
        d = G.dist(best, c)
        if d < 1e-6 or d > r + reach:
            continue
        # the fade stops short of every other hole, so none of them moves
        R = size * 1.2
        for p in pins:
            if G.dist(p, c) > 1e-9:
                R = min(R, (G.dist(best, p) - r) * 0.95)
        if R < d * 1.5:
            continue    # would fold the cells
        used.add(_vkey(best))
        moves.append((best, G.sub(c, best), R))
    if not moves:
        return cells

    def warp(p):
        x, y = p
        for v, d, R in moves:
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
        if len(q) >= 3 and G.signed_area(q) * G.signed_area(poly) <= 0:
            return cells     # a cell turned over: leave them as they were
        out.append((kind, q))
    return out


def _satellites(holes, s, big):
    """Centres of the small holes that _anchors leaves to a big hole next
    to them: a rib of the big hole should run through them."""
    if not big:
        return []
    gap = 2 * s.boss + s.size * 0.35
    out = []
    for h in holes:
        c, r = _hole_circle(h)
        if r < s.hub_min_r and any(G.dist(c, bc) < br + r + gap for bc, br in big):
            out.append(c)
    return out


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
    """Union of two polygons that share one run of edges (None otherwise)."""
    if G.signed_area(a) < 0:
        a = list(reversed(a))
    if G.signed_area(b) < 0:
        b = list(reversed(b))
    ka = [_vkey(p) for p in a]
    kb = [_vkey(p) for p in b]
    na, nb = len(a), len(b)
    bidx = {(kb[j], kb[(j + 1) % nb]): j for j in range(nb)}

    def shared(i):
        return (ka[(i + 1) % na], ka[i % na]) in bidx
    for i in range(na):
        if not shared(i):
            continue
        # the whole run of shared edges: a runs v_s ... v_e along it, b the
        # other way
        st, L = i, 1
        while L < na and shared(st - 1):
            st -= 1
            L += 1
        while L < na and shared(st + L):
            L += 1
        if L >= na:
            return None
        st %= na
        e = (st + L) % na
        aw = [a[(e + k) % na] for k in range(na - L + 1)]     # v_e ... v_s
        js = kb.index(ka[st])
        bw = [b[(js + k) % nb] for k in range(nb - L + 1)]    # v_s ... v_e
        if _vkey(bw[-1]) != ka[e]:
            return None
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


# ---------------------------------------------------------------------------
# free-form curves (splines, e.g. from a DXF) -> lines and arcs
# ---------------------------------------------------------------------------

FIT_TOL = 0.002   # cm: a spline within 20 micron of an arc or line becomes one


def _fit_circle(pts):
    """Least-squares circle (Kasa): (center, radius) or None."""
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    suu = suv = svv = suuu = svvv = suvv = svuu = 0.0
    for x, y in pts:
        u, v = x - mx, y - my
        suu += u * u
        suv += u * v
        svv += v * v
        suuu += u * u * u
        svvv += v * v * v
        suvv += u * v * v
        svuu += v * u * u
    det = suu * svv - suv * suv
    if abs(det) < 1e-18:
        return None
    bu = 0.5 * (suuu + suvv)
    bv = 0.5 * (svvv + svuu)
    uc = (bu * svv - bv * suv) / det
    vc = (suu * bv - suv * bu) / det
    c = (mx + uc, my + vc)
    r = math.sqrt(uc * uc + vc * vc + (suu + svv) / n)
    return c, r


def _curve_pieces(pts, tol, depth=0):
    """A stroked curve as lines and arcs within ``tol`` of it."""
    a, b = pts[0], pts[-1]
    if len(pts) <= 2:
        return [Piece('line', [a, b])]
    if max(G.seg_dist(p, a, b) for p in pts) <= tol:
        return [Piece('line', [a, b])]
    fit = _fit_circle(pts)
    if fit is not None and fit[1] < 1e3:
        c, r = fit
        if max(abs(G.dist(p, c) - r) for p in pts) <= tol:
            pc = Piece('arc', list(pts), c, r)
            a0, sweep = _arc_info(pc)
            # turning one way only (a real arc, not a wiggle about it)
            turns = [G.cross(G.sub(pts[k], pts[k - 1]), G.sub(pts[k + 1], pts[k]))
                     for k in range(1, len(pts) - 1)]
            if abs(sweep) < 2 * math.pi - 1e-6 and (all(t >= -1e-12 for t in turns)
                                                     or all(t <= 1e-12 for t in turns)):
                arc_pts = G.arc_points(c, r, a0, sweep, tol * 0.25)
                arc_pts[0], arc_pts[-1] = a, b
                return [Piece('arc', arc_pts, c, r)]
    if depth > 24 or len(pts) < 4:
        return [Piece('line', [pts[k], pts[k + 1]]) for k in range(len(pts) - 1)]
    # split at the point farthest from the chord
    k = max(range(1, len(pts) - 1), key=lambda i: G.seg_dist(pts[i], a, b))
    return (_curve_pieces(pts[:k + 1], tol, depth + 1)
            + _curve_pieces(pts[k:], tol, depth + 1))


def _same_arc(p, q, tol):
    return (p.kind == 'arc' and q.kind == 'arc' and G.dist(p.center, q.center) < tol * 5
            and abs(p.radius - q.radius) < tol * 5)


def normalize_loop(pieces, tol=FIT_TOL):
    """Replace free-form curves of a loop by lines and arcs, and join
    neighbouring arcs of one circle and lines in one direction. A loop of
    a single circle becomes one circle piece. Thousands of tiny segments
    (a spline as stroked) would make every keep-out a crowd of shapes and
    the pocketing very slow."""
    if not any(pc.kind == 'curve' for pc in pieces):
        return pieces
    # a whole loop on one circle (a round hole drawn as splines) is a circle
    allp = [p for pc in pieces for p in pc.pts]
    if len(allp) >= 8:
        fit = _fit_circle(allp)
        if fit is not None and fit[1] < 1e3:
            c, r = fit
            if max(abs(G.dist(p, c) - r) for p in allp) <= tol:
                cp = G.circle_poly(c, r, tol * 0.25)
                return [Piece('circle', cp + [cp[0]], c, r)]
    out = []
    for pc in pieces:
        if pc.kind == 'curve' and pc.pts and len(pc.pts) >= 2:
            out.extend(_curve_pieces(G.dedupe(list(pc.pts), 1e-9) or list(pc.pts[:1]) * 2, tol))
        else:
            out.append(pc)
    merged = []
    for pc in out:
        if merged:
            last = merged[-1]
            if _same_arc(last, pc, tol):
                c, r = last.center, last.radius
                pts = last.pts + pc.pts[1:]
                tmp = Piece('arc', pts, c, r)
                a0, sweep = _arc_info(tmp)
                if abs(sweep) < 2 * math.pi - 1e-6:
                    merged[-1] = Piece('arc', pts, c, r)
                    continue
            if last.kind == 'line' and pc.kind == 'line':
                a, m, b = last.pts[0], last.pts[-1], pc.pts[-1]
                if G.seg_dist(m, a, b) <= tol * 0.5:
                    merged[-1] = Piece('line', [a, b])
                    continue
        merged.append(pc)
    if len(merged) > 1 and _same_arc(merged[-1], merged[0], tol):
        first = merged.pop(0)
        last = merged.pop()
        pts = last.pts + first.pts[1:]
        tmp = Piece('arc', pts, last.center, last.radius)
        a0, sweep = _arc_info(tmp)
        if abs(abs(sweep) - 2 * math.pi) < 1e-3 and not merged:
            c, r = last.center, last.radius
            cp = G.circle_poly(c, r, tol * 0.25)
            return [Piece('circle', cp + [cp[0]], c, r)]
        merged = [Piece('arc', pts, last.center, last.radius)] + merged
    return merged


def generate(outer, holes, s, keepouts=(), max_cells=6000):
    """``outer``: list of Pieces; ``holes``/``keepouts``: lists of piece lists.

    On a small or narrow part the chosen pocket size may leave no pockets,
    or big solid areas (the truss, for one, needs nodes off a straight line
    and room between them). Then smaller pocket sizes are tried, and the
    one that removes clearly more material wins; a note says so."""
    t0 = time.time()
    outer = normalize_loop(list(outer))
    holes = [normalize_loop(list(h)) for h in holes]
    keepouts = [normalize_loop(list(k)) for k in keepouts]
    added = None
    hint = []
    if s.symmetry and s.mirror_holes and holes:
        added = _mirror_missing(outer, holes, keepouts, s)
        if added is None:
            hint = ['The outline is not symmetric, so no holes were mirrored.']
        else:
            holes = holes + added[0] + added[1]
            keepouts = keepouts + added[2]
            if added[0]:
                hint = ['%s added: the mirror image%s of the ones that are there.' % (
                    _count(len(added[0]), 'hole'), '' if len(added[0]) == 1 else 's')]
            if added[1]:
                hint.append('%s would run into a hole that is there: not cut, the '
                            'pattern only keeps material round it.'
                            % _count(len(added[1]), 'mirrored hole'))
    twins = _mirror_twins(outer, holes, s) if s.symmetry else []
    holes = holes + twins
    res = _generate(outer, holes, s, keepouts, max_cells)
    obb = G.bbox(loop_points(outer))
    small = min(obb[2] - obb[0], obb[3] - obb[1]) < 4.0 * s.size
    if res.axes and not res.warnings and s.style in LATTICES and small:
        # on a small symmetric part the lattice sits on the mirror line(s);
        # half a cell off may suit the part better (no rib down the middle
        # of a narrow strip): keep whichever removes the most material
        shifts = [(0.5, 0.0)] if len(res.axes) == 1 else [(0.5, 0.0), (0.0, 0.5), (0.5, 0.5)]
        for sh in shifts:
            s2 = copy.copy(s)
            s2.origin_shift = sh
            r2 = _generate(outer, holes, s2, keepouts, max_cells)
            if r2.pockets and not r2.warnings and r2.pocket_area > res.pocket_area * 1.02:
                res = r2
    best = res
    size = s.size
    floor = max(3.0 * s.rib, 2.0 * min_width(s))
    for _try in range(3):
        if res.warnings or best.pocket_area >= LOW_FILL * best.plate_area:
            break
        size *= 0.75
        if size < floor:
            break
        s2 = copy.copy(s)
        s2.size = size
        r2 = _generate(outer, holes, s2, keepouts, max_cells)
        if r2.pockets and not r2.warnings and r2.pocket_area > best.pocket_area * 1.15:
            r2.notes = ['Pocket size reduced to %.1f mm, which suits this part better '
                        'than %.1f mm.' % (size * 10.0, s.size * 10.0)]
            best = r2
    if twins and best.axes:
        best.notes = best.notes + [
            'Symmetric pattern: %d hole%s %s a little off %s mirror position; the '
            'pattern keeps material round both places.' % (
                len(twins), '' if len(twins) == 1 else 's',
                'is' if len(twins) == 1 else 'are', 'its' if len(twins) == 1 else 'their')]
    if s.symmetry and not s.mirror_holes and holes and not best.axes:
        op = loop_points(outer)
        if G.signed_area(op) < 0:
            op.reverse()
        pts = [loop_points(h) for h in holes]
        missing = [len(SYM.without_image(pts, *a)) for a in SYM.outline_axes(op)]
        if missing:
            hint = ['The outline is symmetric, but %s no mirror image. For a symmetric '
                    'pattern, set <b>Mirror the holes</b>.' % (
                        '1 hole has' if min(missing) == 1 else '%d holes have' % min(missing))]
            if min(missing) == 0:
                hint = []
    best.notes = best.notes + hint
    if added is not None and not best.warnings:
        for h in added[0]:
            loop = _pieces_loop(h)
            if loop is not None:
                best.holes.append(loop)
                best.hole_polys.append(loop_points(h))
    best.seconds = time.time() - t0
    return best


def _mirror_piece(pc, m, n):
    pts = [SYM.mirror_point(p, m, n) for p in reversed(pc.pts)]
    c = SYM.mirror_point(pc.center, m, n) if pc.center is not None else None
    return Piece(pc.kind, pts, c, pc.radius)


def _mirror_twins(outer, holes, s):
    """A part that is symmetric but for some holes a little off their
    mirror place (a hole a few mm off, its partner on the other side not)
    still gets a symmetric pattern: the mirror images of those holes are
    added as holes, so the pattern leaves material round both places. A hole
    counts as a little off when its mirror image's material ring would run
    into the ring of a hole there. Returns the added hole loops."""
    if not holes:
        return []
    outer_pts = loop_points(outer)
    if G.signed_area(outer_pts) < 0:
        outer_pts.reverse()
    pts = [loop_points(h) for h in holes]
    rings = [_hole_circle(h)[1] + hole_margin(h, s) for h in holes]
    found = SYM.near_axis(outer_pts, pts, lambda i: 2.0 * rings[i])
    if found is None:
        return []
    m, n, idx = found
    return [[_mirror_piece(pc, m, n) for pc in reversed(holes[i])] for i in idx]


MIN_WEB = 0.1   # cm: least material between a mirrored hole and another hole


def _apart(a, b, gap):
    """The polygons do not overlap and are at least ``gap`` apart."""
    ba, bb = G.bbox(a), G.bbox(b)
    if not G.bbox_overlap(ba, bb, gap):
        return True
    if G.point_in_poly(a[0], b) or G.point_in_poly(b[0], a):
        return False
    return (min(G.poly_boundary_dist(p, b) for p in a) >= gap
            and min(G.poly_boundary_dist(p, a) for p in b) >= gap)


def _mirror_missing(outer, holes, keepouts, s):
    """The holes to add so that a part with a symmetric outline is symmetric
    as a whole: (holes to cut, holes only to keep material round, keep-outs),
    the last two for mirror images that would run into a hole that is there.
    None when the outline is not symmetric."""
    outer_pts = loop_points(outer)
    if G.signed_area(outer_pts) < 0:
        outer_pts.reverse()
    lines = SYM.outline_axes(outer_pts)
    if not lines:
        return None
    pts = [loop_points(h) for h in holes]
    lines.sort(key=lambda a: len(SYM.without_image(pts, *a)))
    use = lines[:1]
    across = [a for a in lines[1:] if abs(G.dot(a[1], use[0][1])) < 1e-3][:1]
    if s.mirror_holes == 'other':
        use = across or use
    elif s.mirror_holes == 'both':
        use = use + across
    cut, keep, ko = [], [], []
    for m, n in use:
        every = list(holes) + cut + keep
        for i in SYM.without_image([loop_points(h) for h in every], m, n):
            new = [_mirror_piece(pc, m, n) for pc in reversed(every[i])]
            np = loop_points(new)
            real = i < len(holes) + len(cut)
            if real and all(_apart(np, loop_points(h), MIN_WEB) for h in list(holes) + cut):
                cut.append(new)
            else:
                keep.append(new)
        every = list(keepouts) + ko
        for i in SYM.without_image([loop_points(k) for k in every], m, n):
            ko.append([_mirror_piece(pc, m, n) for pc in reversed(every[i])])
    return cut, keep, ko


def _pieces_loop(pieces):
    """A hole's boundary as the lines, arcs and circles a pocket has."""
    if len(pieces) == 1 and pieces[0].kind == 'circle':
        return [Circle(pieces[0].center, pieces[0].radius)]
    out = []
    n = len(pieces)
    for i, pc in enumerate(pieces):
        a, b = pc.pts[0], pieces[(i + 1) % n].pts[0]
        if pc.kind == 'arc':
            out.append(Arc(a, b, pc.center, pc.radius, _arc_info(pc)[1]))
            continue
        run = [a] + list(pc.pts[1:-1]) + [b]
        out.extend(Line(p, q) for p, q in zip(run, run[1:]) if G.dist(p, q) > 1e-9)
    return clean_loop(out)


def _count(k, what):
    return '%d %s%s' % (k, what, '' if k == 1 else 's')


# below this share of the plate pocketed, smaller pocket sizes are tried
LOW_FILL = 0.4
LATTICES = ('triangles', 'hexagons', 'pentagons')


def _generate(outer, holes, s, keepouts=(), max_cells=6000):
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
    axes = []
    if s.symmetry:
        axes = SYM.find_axes(outer_pts, [loop_points(h) for h in all_holes])
    res.axes = axes
    for hi, h in enumerate(all_holes):
        m = hole_margin(h, s) if hi < len(holes) else s.boss
        shapes.append(hole_shape(h, m, tol))
        if not (len(h) == 1 and h[0].kind == 'circle'):
            band_shapes(h, m, tol, shapes, disks)
        if hi < len(holes):
            _edge_bridge(h, m, outer_pts, s, shapes, disks, SYM.transforms(axes))
    outer_shape = B.Shape(outer_pts)

    big, small = _anchors(all_holes, s)
    if not s.anchor:
        big, small = [], []

    # --- pattern -----------------------------------------------------------
    rng = random.Random(s.seed)
    center = ((obb[0] + obb[2]) * 0.5, (obb[1] + obb[3]) * 0.5)
    # a part symmetric about one or two lines gets a symmetric pattern; the
    # lattice is centred on the mirror line(s), so it is symmetric already
    # and mirroring cuts as few cells as possible
    ctx_axes = axes
    on_axis = [b for b in big if axes and all(abs(G.dot(G.sub(b[0], m), n)) < 1e-3 for m, n in axes)]
    if on_axis:
        origin = on_axis[0][0]
    elif axes:
        origin = axes[0][0]
        for k, (m, n) in enumerate(axes):
            origin = G.add(origin, G.mul(n, s.origin_shift[k] * s.size))
    elif big:
        origin = big[0][0]
    else:
        # no hole to lock on to: the seed shifts the lattice
        origin = (center[0] + (rng.random() - 0.5) * s.size,
                  center[1] + (rng.random() - 0.5) * s.size)
    st = s.style
    ctx = _Ctx()
    ctx.s, ctx.tol, ctx.scale, ctx.obb = s, tol, scale, obb
    ctx.outer_shape, ctx.shapes = outer_shape, shapes
    ctx.transforms = []
    mw = min_width(s)
    if st == 'truss':
        # the truss always runs through the holes: that is the whole point
        # every hole is a node, unless its material ring runs into another
        tb, ts = _anchors(all_holes, s, 2 * s.boss + s.rib)
    ctx.transforms = SYM.transforms(axes)
    ctx.axes = ctx_axes
    skip = set()
    done = {}
    for _round in range(4):
        if st == 'triangles':
            cells = P.triangles(outer_pts, s.size, origin, s.angle)
        elif st == 'hexagons':
            cells = P.hexagons(outer_pts, s.size, origin, s.angle)
        elif st == 'pentagons':
            cells = P.pentagons(outer_pts, s.size, origin, s.angle)
        elif st == 'voronoi':
            cells = P.voronoi(outer_pts, s.size, s.angle, big + small, s.seed,
                              s.randomness, s.relax, s.boss, _satellites(all_holes, s, big),
                              axes, ctx.transforms)
            cells = P.join_near_nodes(cells, s.rib * 1.2)
            # small holes near a node where ribs meet: the node onto them
            cells = snap_to_holes(cells, [_hole_circle(h) for h in all_holes
                                          if _hole_circle(h)[1] < s.hub_min_r],
                                  s.size, s.boss + s.rib * 1.5, axes)
        elif st == 'truss':
            cells = P.truss(outer_pts, [loop_points(h) for h in holes], s.size,
                            tb + ts, s.seed, s.relax, s.boss, s.rib,
                            (s.border + s.rib * 0.5 + 2 * mw) * 0.5, s.rib_angle,
                            s.symmetry, s.border + s.rib * 0.5 + mw,
                            (s.rib + mw) * 0.5, skip)
        else:
            raise ValueError('unknown style %r' % st)
        if st in ('triangles', 'hexagons', 'pentagons') and big:
            cells = warp_to_anchors(cells, big, s.size, origin)
        cells = [(k, G.dedupe(poly, 1e-7)) for k, poly in cells]
        cells = [c for c in cells if len(c[1]) >= 3 and G.bbox_overlap(G.bbox(c[1]), obb)]
        if axes:
            cells = SYM.symmetrize(cells, axes, scale, s.rib + mw, s.rib * 0.5)
        if st == 'truss':
            # no node inside the plate where two ribs meet at an angle and
            # nothing else holds them
            cells = P.fix_kinks(cells, outer_pts, [loop_points(h) for h in all_holes],
                                math.radians(s.rib_angle), (s.rib + mw) * 0.5, s.rib * 1.5,
                                transforms=ctx.transforms, same=_same_symmetry(ctx.transforms))
        res.cells = len(cells)

        # --- pockets per cell ----------------------------------------------
        entries = []
        tight = []
        for kind, poly in cells:
            key = tuple(_vkey(p) for p in poly)
            if key not in done:
                drop = []
                pk = _cell_pockets(ctx, poly, _is_convex(poly), drop)
                done[key] = (pk, drop)
            pk, drop = done[key]
            e = {'poly': poly, 'drop': list(drop), 'pk': pk}
            e['area'] = sum(a for _, _, a in pk)
            entries.append(e)
            if (isinstance(kind, tuple) and kind[0] == 'gap'
                    and e['area'] < max(mw * mw, 0.6 * _usable(ctx, e))):
                # a pocket between the truss and a notch of the outline that
                # wider ribs leave too little room for: its ribs would run
                # into each other and leave a block of solid. Do the truss
                # again with that space given to the cell next to it.
                tight.append(kind[1])
        if not tight:
            break
        skip.update(tight)

    # --- merge cells that would leave solid blocks ------------------------
    # merging takes ribs away, which can leave a rib bending in the air
    # where only two ribs meet: those are straightened (or held by a third
    # rib), and what that leaves is merged again
    for _round in range(3):
        if s.fill:
            _merge_pass(ctx, entries)
        if not _straighten_pass(ctx, entries, all_holes) or not s.fill:
            break

    # --- every hole held by at least two ribs ------------------------------
    _support_pass(ctx, entries, all_holes)

    pockets = []
    for e in entries:
        if e is None:
            continue
        for why in e['drop']:
            res.dropped += 1
            res.reasons[why] = res.reasons.get(why, 0) + 1
        for fl, fpoly, a in e['pk']:
            fl = clean_loop(fl)
            if fl is None:
                res.dropped += 1
                res.reasons['tiny'] = res.reasons.get('tiny', 0) + 1
                continue
            pockets.append((fl, fpoly, a))
    for fl, fpoly, a in _even_sides(axes, pockets, s, [_hole_circle(h) for h in all_holes]):
        res.pockets.append(fl)
        res.polys.append(fpoly)
        res.pocket_area += a
    res.seconds = time.time() - t0
    return res


SUPPORT_SAMPLES = 120


def support_arcs(c, rho, polys, n=SUPPORT_SAMPLES):
    """Solid arcs on the circle (c, rho): list of (first sample, length).

    A sample is solid when it is in no pocket polygon. ``polys`` are
    (polygon, bbox) pairs. ``rho`` is a radius, or a function of the
    direction (unit vector) for a ring that is not round; ``n`` samples."""
    solid = []
    for k in range(n):
        a = 2.0 * math.pi * k / n
        u = (math.cos(a), math.sin(a))
        r = rho(u) if callable(rho) else rho
        p = (c[0] + r * u[0], c[1] + r * u[1])
        inside = False
        for poly, bb in polys:
            if bb[0] <= p[0] <= bb[2] and bb[1] <= p[1] <= bb[3] and G.point_in_poly(p, poly):
                inside = True
                break
        solid.append(not inside)
    if all(solid):
        return [(0, n)]
    k0 = solid.index(False)
    arcs = []
    run = None
    for j in range(1, n + 1):
        k = (k0 + j) % n
        if solid[k]:
            if run is None:
                run = [k, 0]
            run[1] += 1
        elif run is not None:
            arcs.append(tuple(run))
            run = None
    if run is not None:
        arcs.append(tuple(run))
    return arcs


MAX_SUPPORT_GAP = 160.0  # deg: the ribs holding a hole must not all sit on one side
# big holes and groups of holes (a square hole with its bolt holes) are held
# from every side: no side without a rib wider than this
MAX_SUPPORT_GAP_BIG = 125.0


def largest_gap(arcs, min_len, n=SUPPORT_SAMPLES):
    """Largest stretch of the ring with no rib: (length in samples, angle of
    its middle). None when no rib holds the hole at all."""
    arcs = sorted(a for a in arcs if a[1] >= min_len)
    if not arcs:
        return None
    best = None
    for i, (k, ln) in enumerate(arcs):
        k2 = arcs[(i + 1) % len(arcs)][0]
        end = k + ln
        gap = (k2 - end) % n if len(arcs) > 1 else n - ln
        if best is None or gap > best[0]:
            best = (gap, (end + gap * 0.5) * 2 * math.pi / n)
    return best


def is_supported(arcs, min_len, max_gap=MAX_SUPPORT_GAP, n=SUPPORT_SAMPLES):
    """Ribs (or the frame) hold the hole from all round: at least two ribs
    and no side without one wider than ``max_gap`` degrees, or the hole
    sits embedded in solid."""
    g = largest_gap(arcs, min_len, n)
    if g is None:
        return False
    return g[0] <= n * max_gap / 360.0


def ring_sampling(ring, s):
    """How to sample the ring around a hole or group: (largest radius,
    number of samples, least samples for a stretch of solid to be a rib).
    A rib is about four samples wide; half a rib is the least that counts
    (less is two pockets almost touching, not a rib)."""
    rho = max(ring((math.cos(a), math.sin(a))) for a in (2.0 * math.pi * k / 24 for k in range(24)))
    n = max(SUPPORT_SAMPLES, int(math.ceil(2.0 * math.pi * rho / (s.rib * 0.25))))
    min_len = max(1, int(0.5 * n * s.rib / (2.0 * math.pi * rho)))
    return rho, n, min_len


def support_gap(c, ring, polys, s):
    """Widest side of a hole or group (centre ``c``, ``ring`` from
    hole_groups) with no rib, in degrees; None when nothing holds it.
    ``polys`` are the pocket polygons."""
    _rho, n, min_len = ring_sampling(ring, s)
    g = largest_gap(support_arcs(c, ring, [(p, G.bbox(p)) for p in polys], n), min_len, n)
    return None if g is None else g[0] * 360.0 / n


def hole_margin(h, s):
    """Width of the material ring around a hole: the rib width around big
    holes (bearings), so the ring looks and works like the ribs meeting it;
    *Material around holes* around bolt holes."""
    if _hole_circle(h)[1] >= s.hub_min_r:
        return s.rib
    return s.boss


def hole_ring(h, s):
    pts = loop_points(h)
    c = G.centroid(pts)
    R = max(G.dist(c, p) for p in pts)
    return c, R + hole_margin(h, s) + 0.04


def hole_groups(holes, s):
    """Holes held as one feature: a hole with the smaller holes whose
    material rings run into its own (a square or bearing hole with its bolt
    holes). Biggest first; a hole belongs to one group only.

    Each group: (centre, members, ring) where ``ring(u)`` is the distance
    from the centre, in the direction u, to just outside the material
    rings of the group, and ``big`` tells if it is held from every side."""
    info = []
    for h in holes:
        pts = loop_points(h)
        c, R = _hole_circle(h)
        info.append((h, pts, c, R, hole_margin(h, s), G.bbox(pts)))
    order = sorted(range(len(holes)), key=lambda i: -info[i][3])
    taken = set()
    groups = []
    for i in order:
        if i in taken:
            continue
        taken.add(i)
        h, pts, c, R, m, bb = info[i]
        members = [i]
        for j in order:
            if j in taken or info[j][3] > R:
                continue
            h2, pts2, c2, R2, m2, bb2 = info[j]
            gap = m + m2 + s.rib * 0.5
            if not G.bbox_overlap(bb, bb2, gap):
                continue
            d = min(min(G.poly_boundary_dist(p, pts) for p in pts2),
                    min(G.poly_boundary_dist(p, pts2) for p in pts))
            if d < gap:
                members.append(j)
                taken.add(j)
        # disks whose union covers the material rings of the group
        disks = []
        for j in members:
            hj, pj, cj, Rj, mj, _bb = info[j]
            if len(hj) == 1 and hj[0].kind == 'circle':
                disks.append((cj, Rj + mj))
                continue
            n = len(pj)
            for a in range(n):
                p0, p1 = pj[a], pj[(a + 1) % n]
                steps = max(1, int(math.ceil(G.dist(p0, p1) / (mj * 0.5))))
                for t in range(steps):
                    disks.append((G.lerp(p0, p1, t / float(steps)), mj))

        def ring(u, c=c, disks=disks, R=R, m=m):
            best = None
            for q, r in disks:
                w = G.sub(q, c)
                t = G.dot(w, u)
                perp2 = G.dot(w, w) - t * t
                if perp2 < r * r:
                    e = t + math.sqrt(r * r - perp2)
                    if e > 0 and (best is None or e > best):
                        best = e
            return (best if best is not None else R + m) + 0.04
        circ = len(h) == 1 and h[0].kind == 'circle'
        big = len(members) > 1 or not circ or R >= 2.0 * s.hub_min_r
        groups.append((c, [holes[j] for j in members], ring, big))
    return groups


def _ray_exit(c, u, poly, t0):
    """First distance > t0 where the ray c + t*u crosses the polygon edge."""
    best = None
    n = len(poly)
    for i in range(n):
        a, b = poly[i - 1], poly[i]
        e = G.sub(b, a)
        den = G.cross(u, e)
        if abs(den) < 1e-15:
            continue
        w = G.sub(a, c)
        t = G.cross(w, e) / den
        v = G.cross(w, u) / den
        if t > t0 and -1e-12 <= v <= 1 + 1e-12 and (best is None or t < best):
            best = t
    return best


def _support_pass(ctx, entries, holes):
    """Add ribs to holes that hang on a single rib (or float), or that the
    ribs hold from one side only.

    Around each hole (and each group of holes whose material rings run into
    each other, such as a square hole with its bolt holes) a ring just
    outside the material is sampled; every stretch that is not pocket is a
    rib (or the edge frame) holding it. With fewer than two, or a side with
    no rib wider than MAX_SUPPORT_GAP (MAX_SUPPORT_GAP_BIG for big holes and
    groups), a rib is run from its centre into the pocket on the open side,
    to the next rib or the frame."""
    s = ctx.s
    features = hole_groups(holes, s)
    # then every hole of a group on its own, as before groups: each still
    # held by two ribs (or embedded in the material of the group)
    features += [hole_groups([h], s)[0] for g in list(features) if len(g[1]) > 1 for h in g[1]]
    for c, _members, ring, big in features:
        rho, n, min_len = ring_sampling(ring, s)
        max_gap = MAX_SUPPORT_GAP_BIG if big else MAX_SUPPORT_GAP
        ring_bb = (c[0] - rho, c[1] - rho, c[0] + rho, c[1] + rho)
        for _attempt in range(3):
            owners = []
            for ei, e in enumerate(entries):
                if e is None:
                    continue
                for _, fpoly, _ in e['pk']:
                    bb = G.bbox(fpoly)
                    if G.bbox_overlap(bb, ring_bb, s.rib):
                        owners.append((ei, fpoly, bb))
            arcs = support_arcs(c, ring, [(p, bb) for _, p, bb in owners], n)
            if is_supported(arcs, min_len, max_gap, n):
                break
            g = largest_gap(arcs, min_len, n)
            if g is not None:
                # into the middle of the side that has no rib; on a mirror
                # line, along it (its mirror image would otherwise run
                # beside it, the two making one wedge-shaped rib)
                dirs = [_on_axis(ctx, c, g[1])]
            else:
                q = _nearest_on_poly(c, ctx.outer_shape.pts)
                a0 = math.atan2(q[1] - c[1], q[0] - c[0]) if q else 0.0
                dirs = [a0, a0 + math.pi]
            changed = False
            allp = [(ei, fp, G.bbox(fp)) for ei, e in enumerate(entries) if e is not None
                    for _, fp, _ in e['pk']]

            def to_solid(u, t):
                """Distance along u from the hole to the first solid point:
                the rib must end on material (a rib, the frame), never in
                the middle of a pocket."""
                for _k in range(40):
                    q = G.add(c, G.mul(u, t + 0.02))
                    hit = None
                    for _ei, fp, bb in allp:
                        if (bb[0] <= q[0] <= bb[2] and bb[1] <= q[1] <= bb[3]
                                and G.point_in_poly(q, fp)):
                            hit = fp
                            break
                    if hit is None:
                        return t
                    t2 = _ray_exit(c, u, hit, t + 0.01)
                    if t2 is None:
                        return None
                    t = t2
                return None

            for phi0 in dirs:
                # the shortest rib to solid within +-60 degrees of the
                # wanted direction: the hole still sits on a rib, and the
                # pockets lose as little as possible
                best = None
                for step in range(-4, 5):
                    phi = phi0 + math.radians(15) * step
                    u = (math.cos(phi), math.sin(phi))
                    r0 = ring(u)
                    probe = G.add(c, G.mul(u, r0 + 0.02))
                    if not any(G.point_in_poly(probe, fp) for _, fp, _ in owners):
                        continue
                    t = to_solid(u, r0)
                    if t is None:
                        continue
                    score = t * (1.0 + 0.15 * abs(step))  # prefer straight through
                    if best is None or score < best[0]:
                        best = (score, u, t)
                if best is None:
                    continue
                _, u, t = best
                end = G.add(c, G.mul(u, t - s.rib * 0.2))
                strips = [_strip(c, end, s.rib)]
                # on a symmetric part the mirrored holes get mirrored ribs
                for T in ctx.transforms:
                    strips.append(_strip(T(c), T(end), s.rib))
                hit = {}
                for strip in strips:
                    for ei, fp, bb in allp:
                        if G.bbox_overlap(bb, strip.bb) and strip not in hit.get(ei, ()):
                            hit.setdefault(ei, []).append(strip)
                for ei in sorted(hit):
                    e = entries[ei]
                    e['more'] = e.get('more', []) + hit[ei]
                    drop = []
                    pk = _cell_pockets(ctx, e['poly'], _is_convex(e['poly']), drop, e['more'])
                    e['pk'], e['drop'] = pk, drop
                    e['area'] = sum(a for _, _, a in pk)
                allp = [(ei, fp, G.bbox(fp)) for ei, e in enumerate(entries) if e is not None
                        for _, fp, _ in e['pk']]
                changed = True
            if not changed:
                break


def _mirror_loop(loop, m, n):
    def T(p):
        return SYM.mirror_point(p, m, n)
    out = []
    for pr in reversed(loop):
        if pr.kind == 'circle':
            out.append(Circle(T(pr.c), pr.r))
        elif pr.kind == 'arc':
            # mirrored and run the other way round: the same sweep
            out.append(Arc(T(pr.b), T(pr.a), T(pr.c), pr.r, pr.sweep))
        else:
            out.append(Line(T(pr.b), T(pr.a)))
    return out


def _half_loop(loop, m, n):
    """The part of a loop of lines and arcs on the side dot(p - m, n) > 0,
    where it crosses the line exactly twice; else None."""
    def d(p):
        return G.dot(G.sub(p, m), n)
    parts = []
    for pr in loop:
        cuts = []
        if pr.kind == 'line':
            da, db = d(pr.a), d(pr.b)
            if da * db < 0:
                cuts = [G.lerp(pr.a, pr.b, da / (da - db))]
        elif pr.kind == 'arc':
            h = -d(pr.c)
            if abs(h) < pr.r:
                w = math.sqrt(pr.r * pr.r - h * h)
                foot = G.add(pr.c, G.mul(n, h))
                L = pr.length()
                for sg in (-1.0, 1.0):
                    q = G.add(foot, G.mul((-n[1], n[0]), sg * w))
                    t = pr.param(q)
                    if 1e-9 < t < L - 1e-9:
                        cuts.append(q)
                cuts.sort(key=pr.param)
        else:
            return None
        pts = [pr.a] + cuts + [pr.b]
        for a, b in zip(pts, pts[1:]):
            if G.dist(a, b) > 1e-9:
                parts.append(Line(a, b) if pr.kind == 'line' else pr.with_ends(a, b))

    def mid(pr):
        return G.lerp(pr.a, pr.b, 0.5) if pr.kind == 'line' else pr.mid()
    side = [d(mid(pr)) > 0 for pr in parts]
    k = len(parts)
    starts = [i for i in range(k) if side[i] and not side[i - 1]]
    if len(starts) != 1:
        return None
    out = []
    i = starts[0]
    while side[i % k] and len(out) < k:
        out.append(parts[i % k])
        i += 1
    if abs(d(out[0].a)) > 1e-6 or abs(d(out[-1].b)) > 1e-6:
        return None
    return out


def _even_across(pk, m, n, s):
    """A pocket on a mirror line made symmetric, if it is not: the fillets
    of its corners are cut one after the other, and with little room the
    first ones win. The bigger half and its mirror image."""
    loop, poly, _a = pk
    c = G.centroid(poly)
    if abs(G.dot(G.sub(c, m), n)) < 5e-3:
        return pk
    halves = []
    for nn in (n, (-n[0], -n[1])):
        half = _half_loop(loop, m, nn)
        if half is None:
            return pk
        whole = half + _mirror_loop(half, m, nn)
        for i in range(len(whole)):     # meet exactly on the line
            a, b = whole[i - 1], whole[i]
            if G.dist(a.b, b.a) > 1e-6:
                return pk
        fl = fillet_loop(whole, s.corner_radius, s.tol) or whole
        fpoly = prims_polygon(fl, s.tol)
        halves.append((fl, fpoly, abs(G.signed_area(fpoly))))
    return max(halves, key=lambda h: h[2])


def _even_sides(axes, pockets, s, holes=()):
    """The pockets (loop, polygon, area) of a symmetric part, exactly
    symmetric: the ones on the side of each mirror line where more was
    pocketed, and their mirror images. (A pocket just big enough to cut on
    one side can come out a hair too small on the other.) Where a hole
    (centre, radius) and its partner are not quite mirror images, the
    pockets are left as they are, each keeping its distance to its own
    hole; only those with no partner at all are left out."""
    for m, n in axes:
        if any(min(G.dist(SYM.mirror_point(c, m, n), c2) + abs(r - r2) for c2, r2 in holes) > 1e-3
               for c, r in holes):
            bbs = [(pk[1], G.bbox(pk[1])) for pk in pockets]

            def partner(poly):
                c = G.centroid(poly)
                q = SYM.mirror_point(c, m, n)
                return not G.point_in_poly(c, poly) or any(
                    bb[0] <= q[0] <= bb[2] and bb[1] <= q[1] <= bb[3] and G.point_in_poly(q, p)
                    for p, bb in bbs)
            pockets = [pk for pk in pockets if partner(pk[1])]
            continue
        plus, minus, across = [], [], []
        for pk in pockets:
            d = [G.dot(G.sub(p, m), n) for p in pk[1]]
            (plus if min(d) > 0 else minus if max(d) < 0 else across).append(pk)
        side = plus if sum(p[2] for p in plus) >= sum(p[2] for p in minus) - 1e-6 else minus
        other = [(_mirror_loop(lp, m, n), [SYM.mirror_point(p, m, n) for p in reversed(poly)], a)
                 for lp, poly, a in side]
        even = [_even_across(pk, m, n, s) for pk in across]
        if all(_apart(o[1], c[1], s.rib * 0.9) for o in other for c in even):
            pockets = side + other + even
    return pockets


def _symmetric(polys, transforms):
    """Every polygon has a mirror twin (same centroid and area) under each
    of the part's mirror maps."""
    if not transforms:
        return True
    info = [(G.centroid(p), abs(G.signed_area(p))) for p in polys]
    grid = {}
    for c, a in info:
        grid.setdefault((int(math.floor(c[0] * 100)), int(math.floor(c[1] * 100))), []).append((c, a))
    for T in transforms:
        for c, a in info:
            q = T(c)
            gx, gy = int(math.floor(q[0] * 100)), int(math.floor(q[1] * 100))
            if not any(G.dist(c2, q) < 1e-3 and abs(a2 - a) <= 1e-3 * max(a, a2) + 1e-9
                       for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                       for c2, a2 in grid.get((gx + dx, gy + dy), ())):
                return False
    return True


def _poly_key(poly):
    return frozenset(_vkey(p) for p in poly), len(poly)


def _same_symmetry(transforms):
    """same(old, new): the cells a change took away, and the ones it made,
    each have their mirror twins (so a part symmetric before stays so, and
    one that is not quite symmetric can still be changed)."""
    def same(old, new):
        ko = set(_poly_key(c) for _kd, c in old)
        kn = set(_poly_key(c) for _kd, c in new)
        gone = [c for _kd, c in old if _poly_key(c) not in kn]
        made = [c for _kd, c in new if _poly_key(c) not in ko]
        return _symmetric(gone, transforms) and _symmetric(made, transforms)
    return same


def _straighten_pass(ctx, entries, holes):
    """Ribs run straight from node to node (see patterns.straighten); the
    cells that change get their pockets again. Returns True if any did."""
    s = ctx.s
    mw = min_width(s)
    live = [e for e in entries if e is not None]
    hp = [loop_points(h) for h in holes]
    op = ctx.outer_shape.pts
    edge = s.border + s.rib * 0.5
    min_ang = math.radians(s.rib_angle)
    min_r = (s.rib + mw) * 0.5
    same = _same_symmetry(ctx.transforms)
    cells = [('c', e['poly']) for e in live]
    # straightening and the third ribs (or ribs taken away) of what could
    # not be straightened can leave new bends next to them: again until
    # none is left
    for _round in range(6):
        before = cells
        cells, _n = P.straighten(cells, op, hp, edge, s.boss + s.rib * 0.5, min_ang, min_r,
                                 s.rib * 0.1, ctx.transforms)
        if not same(before, cells):
            cells = before
        # what could not be straightened gets a third rib, or the two go:
        # each kink together with its mirror images, kept where they stay
        # symmetric
        cells = P.fix_kinks(cells, op, hp, min_ang, min_r, s.rib * 1.5, edge,
                            ctx.transforms, same)
        if set(_poly_key(c) for _kd, c in cells) == set(_poly_key(c) for _kd, c in before):
            break

    # a rib that still bends (no room for a straight one or a third rib with
    # good angles): narrower angles and thinner pockets are better than that
    for ang, share in ((25.0, 0.7), (15.0, 0.4), (8.0, 0.15)):
        if not P.bent_ribs(cells, op, hp, edge, s.boss + s.rib * 0.5):
            break
        for _round in range(3):
            before = cells
            a2 = min(min_ang, math.radians(ang))
            cells, _n = P.straighten(cells, op, hp, edge, s.boss + s.rib * 0.5, a2, min_r * share,
                                     s.rib * 0.1, ctx.transforms)
            if not same(before, cells):
                cells = before
            cells = P.fix_kinks(cells, op, hp, a2, min_r * share, s.rib * 0.75, edge,
                                ctx.transforms, same)
            if set(_poly_key(c) for _kd, c in cells) == set(_poly_key(c) for _kd, c in before):
                break

    old = {_poly_key(e['poly']): e for e in live}
    out = []
    changed = False
    for _kd, poly in cells:
        e = old.get(_poly_key(poly))
        if e is None:
            changed = True
            drop = []
            pk = _cell_pockets(ctx, poly, _is_convex(poly), drop)
            e = {'poly': poly, 'drop': drop, 'pk': pk, 'area': sum(a for _, _, a in pk)}
        out.append(e)
    if changed or len(out) != len(live):
        entries[:] = out
        return True
    return False


def _on_axis(ctx, c, phi, within=12.0):
    """``phi`` turned onto the mirror line through ``c`` when it is that
    close to it (degrees)."""
    for m, n in getattr(ctx, 'axes', ()):
        if abs(G.dot(G.sub(c, m), n)) > 1e-3:
            continue
        a = math.atan2(n[0], -n[1])
        for cand in (a, a + math.pi):
            d = (phi - cand + math.pi) % (2 * math.pi) - math.pi
            if abs(d) < math.radians(within):
                return cand
    return phi


def _touches_plate(ctx, poly):
    inner = ctx.outer_shape
    if any(inner.contains(p) for p in poly):
        return True
    return inner.contains(G.centroid(poly))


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
    """Merge cells that would leave a solid block (little or nothing to
    pocket) with the neighbour that gains the most. On a symmetric part
    every merge is done with its mirror images too, or not at all."""
    s = ctx.s
    min_gain = s.rib * min_width(s) * 0.5
    if not hasattr(ctx, 'merge_cache'):
        ctx.merge_cache = {}
    cache = ctx.merge_cache
    for _pass in range(4):
        nb = _shared_edges(entries)
        maps = _mirror_maps(ctx, entries)
        weak = []
        for i, e in enumerate(entries):
            if e is None:
                continue
            ua = _usable(ctx, e)
            if ua <= s.rib * min_width(s) * 0.5:
                # a cell with (almost) nothing to pocket, e.g. a thin strip
                # inside the edge frame: merging it away removes the rib
                # between it and its neighbour, whose pocket then reaches
                # the frame
                if e['area'] == 0 and _touches_plate(ctx, e['poly']):
                    weak.append((0.0, i))
                continue
            ratio = e['area'] / ua
            if ratio < 0.5:
                weak.append((ratio, i))
        weak.sort()
        used = set()
        merged_any = False

        def merged(i, j):
            # the same pairs come up again in later passes: keep the results
            ck = frozenset((_poly_key(entries[i]['poly']), _poly_key(entries[j]['poly'])))
            if ck in cache:
                ent = cache[ck]
                return None if ent is None else dict(ent, drop=list(ent['drop']))
            poly = _merge_polys(entries[i]['poly'], entries[j]['poly'])
            ent = None
            if poly is not None:
                drop = []
                pk = _cell_pockets(ctx, poly, _is_convex(poly), drop)
                area = sum(a for _, _, a in pk)
                ent = {'poly': poly, 'pk': pk, 'area': area, 'drop': drop}
            cache[ck] = ent
            return None if ent is None else dict(ent, drop=list(ent['drop']))

        def merged_group(members):
            poly = entries[members[0]]['poly']
            rest = list(members[1:])
            while rest:
                for m in rest:
                    p2 = _merge_polys(poly, entries[m]['poly'])
                    if p2 is not None:
                        poly = p2
                        rest.remove(m)
                        break
                else:
                    return None
            drop = []
            pk = _cell_pockets(ctx, poly, _is_convex(poly), drop)
            return {'poly': poly, 'pk': pk, 'area': sum(a for _, _, a in pk), 'drop': drop}

        for _ratio, i in weak:
            if i in used or entries[i] is None:
                continue
            cand = sorted(((L, j) for j, L in nb.get(i, {}).items()
                           if j not in used and entries[j] is not None), reverse=True)
            options = []
            for L, j in cand[:4]:
                if L < s.rib * 1.5:
                    continue
                ent = merged(i, j)
                if ent is None:
                    continue
                gain = ent['area'] - entries[i]['area'] - entries[j]['area']
                if gain > min_gain:
                    options.append((gain, j, ent))
            options.sort(key=lambda o: -o[0])
            for _gain, j, ent in options:
                # the merge and its mirror images: pairs that do not overlap
                pairs = {frozenset((i, j))}
                ok = True
                for mp in maps:
                    i2, j2 = mp.get(i), mp.get(j)
                    if i2 is None or j2 is None:
                        ok = False
                        break
                    pairs.add(frozenset((i2, j2)))
                if not ok:
                    continue
                flat = [k for pr in pairs for k in pr]
                if any(k in used or entries[k] is None for k in flat):
                    continue
                todo = []
                if len(flat) != len(set(flat)):
                    # a cell on a mirror line: it is merged with its
                    # neighbours on both sides at once (the ribs between
                    # them go; a hole left on one rib gets it back from
                    # the support pass, on the mirror line)
                    groups = []
                    for pr in pairs:
                        hit = [g for g in groups if g & pr]
                        g = set(pr).union(*hit) if hit else set(pr)
                        groups = [x for x in groups if x not in hit] + [g]
                    for g in groups:
                        e2 = merged_group(sorted(g))
                        if e2 is None:
                            ok = False
                            break
                        todo.append((sorted(g), e2))
                else:
                    for pr in pairs:
                        a, b = sorted(pr)
                        if pr == frozenset((i, j)):
                            todo.append(([i, j], ent))
                            continue
                        e2 = merged(a, b)
                        if e2 is None:
                            ok = False
                            break
                        todo.append(([a, b], e2))
                if not ok:
                    continue
                for members, e2 in todo:
                    for a in members:
                        entries[a] = None
                    entries[members[-1]] = e2
                    used.update(members)
                merged_any = True
                break
        if not merged_any:
            break


def _mirror_maps(ctx, entries):
    """For each mirror image of a symmetric part: entry index -> index of
    the entry it maps onto (cells matched by centroid and area)."""
    if not ctx.transforms:
        return []
    keyed = {}
    info = []
    for i, e in enumerate(entries):
        if e is None:
            continue
        c = G.centroid(e['poly'])
        a = abs(G.signed_area(e['poly']))
        info.append((i, c, a))
        keyed.setdefault((int(math.floor(c[0] / 0.1)), int(math.floor(c[1] / 0.1))), []).append(i)
    by = {i: (c, a) for i, c, a in info}
    maps = []
    for T in ctx.transforms:
        mp = {}
        for i, c, a in info:
            q = T(c)
            gx, gy = int(math.floor(q[0] / 0.1)), int(math.floor(q[1] / 0.1))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for k in keyed.get((gx + dx, gy + dy), ()):
                        c2, a2 = by[k]
                        if G.dist(c2, q) < 0.01 and abs(a2 - a) <= 0.01 * max(a, a2) + 1e-6:
                            mp[i] = k
        maps.append(mp)
    return maps


def _cell_pockets(ctx, poly, convex, dropped=None, more=()):
    """Pockets for one cell: list of (prims, polygon, area).

    Reasons for skipped pieces are appended to ``dropped`` when given;
    ``more`` are extra keep-out shapes (support ribs) for this cell."""
    s, tol = ctx.s, ctx.tol
    if dropped is None:
        dropped = []
    half = s.rib * 0.5
    extra = []
    flat = _drop_flat(poly, tol * 2)
    if len(flat) != len(poly):
        # a node (nearly) on the straight line between its neighbours, such
        # as a rib meeting a straight one from the other side: a corner a
        # few microns deep makes the rib bands overlap in ways the clipping
        # cannot resolve, which left the whole cell solid
        poly = flat
        convex = _is_convex(poly)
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
    pieces = _clip_with_connectors(cand, ctx.outer_shape, ctx.shapes + extra + list(more),
                                   ctx.scale,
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
                # notches too small for the corner fillets: cut what the
                # end mill can reach instead of leaving the cell solid
                alt = _tool_reach(ctx, lpoly)
                if alt:
                    out.extend(alt)
                    continue
        if why is not None:
            dropped.append(why)
            continue
        out.append((fl, fpoly, abs(G.signed_area(fpoly))))
    return out


def _drop_flat(poly, eps):
    """``poly`` without the corners less than ``eps`` off the straight line
    between their neighbours."""
    out = list(poly)
    changed = True
    while changed and len(out) > 3:
        changed = False
        n = len(out)
        for i in range(n):
            if G.seg_dist(out[i], out[i - 1], out[(i + 1) % n]) < eps:
                out.pop(i)
                changed = True
                break
    return out


def _reverse_loop(loop):
    """A CW hole loop of clip() as a CCW loop (tags follow their edges)."""
    rv = loop[::-1]
    n = len(rv)
    return [(rv[j][0], rv[(j + 1) % n][1]) for j in range(n)]


def _band(poly, r, tol, reflex):
    """Rectangles of half width r along every edge of a CCW polygon, plus
    disks at its reflex corners (``reflex``: the band eats into the polygon)
    or at its convex corners (otherwise: the band grows it). Elsewhere the
    rectangles already cover everything within r."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        d = G.sub(b, a)
        L = G.length(d)
        if L > 1e-9:
            nn = G.mul(G.left_normal(G.mul(d, 1.0 / L)), r)
            out.append(B.Shape([G.add(a, nn), G.sub(a, nn), G.sub(b, nn), G.add(b, nn)]))
        turn = G.cross(G.sub(a, poly[i - 1]), d)
        if (turn < 0) == reflex:
            out.append(_disk(a, r, tol))
    return out


def _simplify(poly, eps):
    """Douglas-Peucker on a closed polygon."""
    n = len(poly)
    if n < 5:
        return list(poly)
    # split at the point farthest from the first
    far = max(range(n), key=lambda i: G.dist(poly[0], poly[i]))
    keep = [False] * n
    keep[0] = keep[far] = True

    def rec(i, j):
        stack = [(i, j)]
        while stack:
            i, j = stack.pop()
            a, b = poly[i % n], poly[j % n]
            best, bi = -1.0, None
            for k in range(i + 1, j):
                dd = G.seg_dist(poly[k % n], a, b)
                if dd > best:
                    best, bi = dd, k
            if bi is not None and best > eps:
                keep[bi % n] = True
                stack.append((i, bi))
                stack.append((bi, j))
    rec(0, far)
    rec(far, n)
    out = [poly[i] for i in range(n) if keep[i]]
    return out if len(out) >= 3 else list(poly)


def _tool_reach(ctx, lpoly):
    """The part of ``lpoly`` an end mill of radius corner_radius can cut
    (morphological opening): shrink by the radius, grow back by it. Its
    convex corners are arcs of the tool radius. Returns pockets like
    _cell_pockets, or [] if nothing usable is left."""
    s, tol = ctx.s, ctx.tol
    r = s.corner_radius
    if r <= 0:
        return []
    if G.signed_area(lpoly) < 0:
        lpoly = list(reversed(lpoly))
    dtol = max(tol, r * 0.02)
    lpoly = _simplify(lpoly, dtol)
    shape = B.Shape(lpoly)
    ks = _band(lpoly, r * 1.01, dtol, reflex=True)
    out = []
    mw = min_width(s)
    for lp, hs in B.clip(shape, None, ks, ctx.scale):
        epoly = [p for p, _ in lp]
        if hs or len(epoly) < 3 or abs(G.signed_area(epoly)) < (tol * 10) ** 2:
            continue
        epoly = _simplify(epoly, dtol)
        if G.signed_area(epoly) < 0:
            epoly.reverse()
        grow = [B.Shape(epoly)] + _band(epoly, r, dtol, reflex=False)
        bb = G.bbox(epoly)
        pad = 2 * r + 1.0
        box = B.Shape([(bb[0] - pad, bb[1] - pad), (bb[2] + pad, bb[1] - pad),
                       (bb[2] + pad, bb[3] + pad), (bb[0] - pad, bb[3] + pad)])
        for _lp2, hs2 in B.clip(box, None, grow, ctx.scale):
            for hl in hs2:
                loop = _reverse_loop(hl)
                prims = loop_to_prims(loop, tol * 2)
                if not prims:
                    continue
                fpoly = prims_polygon(prims, tol)
                area = abs(G.signed_area(fpoly))
                if area < (mw ** 2) * 0.25 or not _wide_enough(fpoly, mw):
                    continue
                if not _inside(fpoly, lpoly, tol * 10 + ctx.scale * 1e-7):
                    continue
                out.append((prims, fpoly, area))
    # two parts joined by a neck the tool cannot pass can overlap there, or
    # leave a sliver between them: only the bigger one is cut
    out.sort(key=lambda o: -o[2])
    keep = []
    for o in out:
        if all(_apart(o[1], k[1], s.rib * 0.5) for k in keep):
            keep.append(o)
    return keep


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
        length = sum(G.dist(pc.pts[i], pc.pts[i + 1]) for i in range(len(pc.pts) - 1))
        if pc.kind != 'circle' and length < 2 * tol:
            # a sliver edge (CAD files can have them where arcs meet): its
            # neighbours meet across it, within the tolerance
            continue
        if pc.kind == 'circle' or (len(pc.pts) > 2 and G.dist(pc.pts[0], pc.pts[-1]) < tol
                                   and length > 10 * tol):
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


# ---------------------------------------------------------------------------
# debug cases: the exact plate and settings of a run, to replay it outside
# Fusion (dev/tools/replay.py)
# ---------------------------------------------------------------------------

def _piece_dict(pc):
    return {'kind': pc.kind, 'pts': [list(p) for p in (pc.pts or [])],
            'center': list(pc.center) if pc.center is not None else None,
            'radius': pc.radius}


def _piece_obj(d):
    return Piece(d['kind'], [tuple(p) for p in d['pts']],
                 tuple(d['center']) if d.get('center') is not None else None, d.get('radius'))


def dump_case(path, outer, holes, keepouts, s, res=None):
    import json
    data = {
        'outer': [_piece_dict(pc) for pc in outer],
        'holes': [[_piece_dict(pc) for pc in h] for h in holes],
        'keepouts': [[_piece_dict(pc) for pc in h] for h in keepouts],
        'settings': dict(s.__dict__),
    }
    if res is not None:
        data['result'] = {'pockets': len(res.pockets), 'dropped': res.dropped,
                          'reasons': res.reasons, 'seconds': res.seconds}
    with open(path, 'w') as f:
        json.dump(data, f)


def load_case(path):
    import json
    with open(path) as f:
        data = json.load(f)
    outer = [_piece_obj(d) for d in data['outer']]
    holes = [[_piece_obj(d) for d in h] for h in data['holes']]
    keepouts = [[_piece_obj(d) for d in h] for h in data.get('keepouts', [])]
    s = Settings()
    for k, v in data['settings'].items():
        if hasattr(s, k):
            setattr(s, k, v)
    return outer, holes, keepouts, s
