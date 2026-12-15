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
        self.hubs = True          # merge tight hole groups into one solid hub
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


def _convex_hull(items):
    """items: (point, payload). Monotone chain, returns CCW list of items."""
    items = sorted(items, key=lambda it: (it[0][0], it[0][1]))
    if len(items) < 3:
        return items

    def half(seq):
        out = []
        for it in seq:
            while len(out) >= 2 and G.cross(G.sub(out[-1][0], out[-2][0]),
                                            G.sub(it[0], out[-2][0])) <= 1e-15:
                out.pop()
            out.append(it)
        return out

    lower = half(items)
    upper = half(list(reversed(items)))
    return lower[:-1] + upper[:-1]


def hub_shapes(holes, boss, gap, tol):
    """Solid hubs: convex hull of the boss rings of holes that sit so close
    together that no useful pocket fits between them (bolt patterns around a
    bearing, motor faces, two neighbouring bearings...)."""
    items = [_hole_circle(h) for h in holes]
    n = len(items)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            (ci, ri), (cj, rj) = items[i], items[j]
            if G.dist(ci, cj) < ri + rj + 2 * boss + gap:
                parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    shapes = []
    for idx in groups.values():
        if len(idx) < 2:
            continue
        pts = []
        for k in idx:
            c, r = items[k]
            R = r + boss
            ring = G.circle_poly(c, R, tol)
            m = len(ring)
            for q, p in enumerate(ring):
                pts.append((p, (k, q, m, c, R)))
        hull = _convex_hull(pts)
        if len(hull) < 3:
            continue
        hp = [p for p, _ in hull]
        tags = []
        for q in range(len(hull)):
            a = hull[q][1]
            b = hull[(q + 1) % len(hull)][1]
            if a[0] == b[0] and (a[1] + 1) % a[2] == b[1]:
                tags.append(('arc', a[3][0], a[3][1], a[4]))
            else:
                tags.append(None)
        shapes.append(B.Shape(hp, tags))
    return shapes


def _cluster_anchors(holes, size, boss):
    """Group nearby holes (e.g. a bolt circle) into one anchor (center, radius)."""
    items = []
    for h in holes:
        pts = loop_points(h)
        if len(pts) < 3:
            continue
        c = G.centroid(pts)
        r = max(G.dist(c, p) for p in pts)
        items.append([c, r])
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            ci, ri = items[i]
            cj, rj = items[j]
            if G.dist(ci, cj) < ri + rj + 2 * boss + size * 0.35:
                parent[find(i)] = find(j)
    groups = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)
    anchors = []
    for idx in groups.values():
        if len(idx) == 1:
            anchors.append((items[idx[0]][0], items[idx[0]][1]))
            continue
        cx = sum(items[i][0][0] for i in idx) / len(idx)
        cy = sum(items[i][0][1] for i in idx) / len(idx)
        r = max(G.dist((cx, cy), items[i][0]) + items[i][1] for i in idx)
        anchors.append(((cx, cy), r))
    return anchors


# ---------------------------------------------------------------------------
# main entry
# ---------------------------------------------------------------------------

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
    if s.hubs:
        shapes.extend(hub_shapes(all_holes, s.boss, max(s.min_pocket, s.size * 0.25), tol))
    outer_shape = B.Shape(outer_pts)

    anchors = _cluster_anchors(all_holes, s.size, s.boss) if s.anchor else []

    # --- pattern -----------------------------------------------------------
    origin = ((obb[0] + obb[2]) * 0.5, (obb[1] + obb[3]) * 0.5)
    if s.anchor and anchors:
        origin = max(anchors, key=lambda a: a[1])[0]
    st = s.style
    if st == 'triangles':
        cells = P.triangles(outer_pts, s.size, origin, s.angle)
    elif st == 'hexagons':
        cells = P.hexagons(outer_pts, s.size, origin, s.angle)
    elif st == 'squares':
        cells = P.squares(outer_pts, s.size, origin, s.angle)
    elif st == 'diamonds':
        cells = P.squares(outer_pts, s.size, origin, s.angle + math.pi / 4)
    elif st == 'pentagons':
        cells = P.pentagons(outer_pts, s.size, origin, s.angle)
    elif st == 'circles':
        cells = P.circles(outer_pts, s.size, origin, s.angle)
    elif st == 'voronoi':
        cells = P.voronoi(outer_pts, s.size, s.angle, anchors, s.seed,
                          s.randomness, s.relax, s.boss)
    elif st == 'truss':
        tanchors = anchors if anchors else _cluster_anchors(all_holes, s.size, s.boss)
        cells = P.truss(outer_pts, [loop_points(h) for h in holes], s.size,
                        tanchors, s.seed, s.relax, s.boss)
    else:
        raise ValueError('unknown style %r' % st)
    res.cells = len(cells)

    # --- pockets -----------------------------------------------------------
    half = s.rib * 0.5
    for cell in cells:
        if cell[0] == 'circle':
            _, c, r = cell
            rr = r - half
            if rr <= 0:
                continue
            # round holes are shrunk to fit instead of being clipped into
            # crescents: cleaner and stronger next to holes and edges
            rr = _circle_clearance(c, rr, outer_shape, s.border, shapes)
            if rr < max(s.min_pocket * 0.5, (r - half) * 0.35):
                if rr > 0:
                    res.dropped += 1
                continue
            rr -= tol * 2
            pts = G.circle_poly(c, rr, tol)
            cand = B.Shape(pts, [('arc', c[0], c[1], rr)] * len(pts))
            cell_poly = None
        else:
            cell_poly = cell[1]
            ins = G.inset_convex(cell_poly, half)
            if len(ins) < 3:
                continue
            cand = B.Shape(ins)
        if not G.bbox_overlap(cand.bb, obb):
            continue
        pieces = _clip_with_connectors(cand, outer_shape, shapes, scale, cell_poly,
                                       s.rib, tol)
        for loop in pieces:
            poly = [p for p, _ in loop]
            if abs(G.signed_area(poly)) < (s.min_pocket ** 2) * 0.25:
                res.dropped += 1
                res.reasons['area'] = res.reasons.get('area', 0) + 1
                continue
            if 2.0 * G.inscribed_radius(poly) < s.min_pocket:
                res.dropped += 1
                res.reasons['width'] = res.reasons.get('width', 0) + 1
                continue
            prims = loop_to_prims(loop, tol * 2)
            if not prims:
                res.dropped += 1
                res.reasons['prims'] = res.reasons.get('prims', 0) + 1
                continue
            fl = fillet_loop(prims, s.corner_radius, tol)
            if fl is None:
                res.dropped += 1
                res.reasons['fillet'] = res.reasons.get('fillet', 0) + 1
                continue
            fpoly = prims_polygon(fl, tol)
            if not _inside(fpoly, poly, tol * 10 + scale * 1e-7):
                res.dropped += 1
                res.reasons['inside'] = res.reasons.get('inside', 0) + 1
                continue
            res.pockets.append(fl)
            res.polys.append(fpoly)
            res.pocket_area += abs(G.signed_area(fpoly))
    res.seconds = time.time() - t0
    return res


def _circle_clearance(c, rr, outer_shape, border, shapes):
    if not outer_shape.contains(c):
        return 0.0
    best = min(rr, G.poly_boundary_dist(c, outer_shape.pts) - border)
    for sh in shapes:
        bb = sh.bb
        if c[0] < bb[0] - best or c[0] > bb[2] + best or c[1] < bb[1] - best or c[1] > bb[3] + best:
            continue
        if sh.contains(c):
            return 0.0
        d = G.poly_boundary_dist(c, sh.pts)
        if d < best:
            best = d
    return best


def _inside(test_pts, poly, tol):
    for p in test_pts:
        if not G.point_in_poly(p, poly) and G.poly_boundary_dist(p, poly) > tol:
            return False
    return True


def _clip_with_connectors(cand, outer_shape, shapes, scale, cell_poly, rib, tol):
    """Clip a candidate; if a hole would float inside it, add connector ribs."""
    extra = []
    for _ in range(3):
        parts = B.clip(cand, outer_shape, shapes + extra, scale)
        islands = [h for _, hs in parts for h in hs]
        if not islands:
            return [lp for lp, _ in parts]
        for isl in islands:
            ipts = [p for p, _ in isl]
            c = G.centroid(ipts)
            extra.extend(_connectors(c, cell_poly, cand, rib))
    # still islands: give up on this cell (keep it solid)
    return []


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
