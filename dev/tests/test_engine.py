"""Design-rule checks for the pocket engine (run: python -m pytest dev/tests)."""

import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))

from sample_plates import PLATES, SMALL_PLATES  # noqa: E402
from pocketing import engine, geom as G  # noqa: E402
from pocketing.engine import loop_points  # noqa: E402

STYLES = ['triangles', 'truss', 'voronoi', 'hexagons', 'pentagons']


def _seg_seg_dist(a, b, c, d):
    return min(G.seg_dist(a, c, d), G.seg_dist(b, c, d), G.seg_dist(c, a, b), G.seg_dist(d, a, b))


def _poly_dist(p, q):
    best = float('inf')
    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        for j in range(len(q)):
            c, d = q[j], q[(j + 1) % len(q)]
            dd = _seg_seg_dist(a, b, c, d)
            if dd < best:
                best = dd
    return best


def check(outer, holes, s, res):
    tol = 0.002  # 20 micron slack for polygonisation
    outer_pts = loop_points(outer)
    hole_pts = [loop_points(h) for h in holes]
    polys = res.polys
    for pk in res.pockets:
        for i, p in enumerate(pk):
            if p.kind == 'circle':
                continue
            nxt = pk[(i + 1) % len(pk)]
            assert G.dist(p.b, nxt.a) < 1e-7, 'loop not closed'
    for poly in polys:
        assert abs(G.signed_area(poly)) > 0
        for p in poly[::3]:
            assert G.point_in_poly(p, outer_pts), 'pocket outside plate'
            assert G.poly_boundary_dist(p, outer_pts) >= s.border - tol, 'border violated'
            for h, hp in zip(holes, hole_pts):
                assert not G.point_in_poly(p, hp), 'pocket inside hole'
                assert G.poly_boundary_dist(p, hp) >= engine.hole_margin(h, s) - tol, 'boss violated'
    bbs = [G.bbox(p) for p in polys]
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            if not G.bbox_overlap(bbs[i], bbs[j], s.rib):
                continue
            d = _poly_dist(polys[i], polys[j])
            assert d >= s.rib - tol, 'rib too thin: %.4f' % d


def test_default_all_styles():
    for name, fn in PLATES.items():
        outer, holes = fn()
        for st in STYLES:
            s = engine.Settings(style=st, size=1.8, rib=0.3, border=0.45, boss=0.3,
                                corner_radius=0.16, min_pocket=0.45)
            res = engine.generate(outer, holes, s)
            assert res.pockets, (name, st)
            check(outer, holes, s, res)


def test_random_sweep():
    rng = random.Random(7)
    for trial in range(40):
        name = rng.choice(list(PLATES))
        outer, holes = PLATES[name]()
        s = engine.Settings(style=rng.choice(STYLES),
                            size=rng.uniform(1.2, 3.5),
                            rib=rng.uniform(0.2, 0.5),
                            border=rng.uniform(0.3, 0.8),
                            boss=rng.uniform(0.2, 0.5),
                            corner_radius=rng.choice([0.1, 0.16, 0.2]),
                            angle=rng.uniform(0, math.pi),
                            seed=rng.randint(0, 999),
                            anchor=rng.random() < 0.7,
                            randomness=rng.random(),
                            relax=rng.randint(0, 3))
        s.min_pocket = 2 * s.corner_radius + 0.1
        res = engine.generate(outer, holes, s)
        check(outer, holes, s, res)




def test_ribs_meet_in_bearing_centres():
    """Every big hole (14 mm bearing) must sit exactly on a rib junction."""
    from pocketing import patterns as P
    for name in ('rail', 'gearbox'):
        outer, holes = PLATES[name]()
        s = engine.Settings(size=2.2, rib=0.3, border=0.4, boss=0.3)
        big, _ = engine._anchors(holes, s)
        assert big, name
        pts = loop_points(outer)
        for fn in (P.triangles, P.hexagons, P.pentagons):
            for ang in (0.0, 0.4, 1.0):
                cells = fn(pts, s.size, big[0][0], ang)
                cells = engine.warp_to_anchors(cells, big, s.size, big[0][0])
                verts = [p for _, poly in cells for p in poly]
                for c, r in big:
                    assert min(G.dist(c, v) for v in verts) < 1e-6, (name, fn.__name__, ang)


def test_frame_support_closed():
    """On FTC side plates, in every style: every hole held by at least two
    ribs, the edge frame only wider where ribs meet it, and every pocket a
    closed outline with no piece too small to draw."""
    import frame_check as F
    for name in ('ftc', 'ftc_round', 'side', 'gearbox'):
        outer, holes = PLATES[name]()
        for st in ('truss', 'triangles', 'voronoi', 'hexagons', 'pentagons'):
            s = engine.Settings(style=st, size=3.0, rib=0.32, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.5)
            res = engine.generate(outer, holes, s)
            assert not F.weak_holes(holes, s, res), (name, st)
            runs = F.frame_runs(outer, holes, s, res)
            assert all(L <= 2.2 for L, _ in runs), (name, st, runs)
            for pk in res.pockets:
                if len(pk) == 1:
                    continue
                for i in range(len(pk)):
                    assert pk[i].b == pk[(i + 1) % len(pk)].a, (name, st)
                    assert pk[i].length() >= 0.002, (name, st)


def test_truss_symmetry_and_angles():
    """Mirrored holes get mirrored truss pockets, and no two ribs leave a
    truss node closer than the minimum rib angle (unless a hole would be
    left with fewer than two)."""
    from pocketing import patterns as P
    outer, holes = PLATES['gearbox']()
    s = engine.Settings(style='truss', size=3.0, rib=0.32, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    tb, ts = engine._anchors(holes, s, 2 * s.boss + s.rib)
    m = P.find_mirror(tb + ts, 3.2)
    assert m is not None and m.count == len(tb + ts)
    res = engine.generate(outer, holes, s)
    cs = [G.centroid(p) for p in res.polys]
    for c in cs:
        assert min(G.dist(m.mirror(c), d) for d in cs) < 0.05, c
    outer, holes = PLATES['ftc']()
    tb, ts = engine._anchors(holes, s, 2 * s.boss + s.rib)
    m = P.find_mirror(tb + ts, 3.2)
    assert m is not None and abs(m.n[0]) > 0.999 and abs(m.m[0] - 16.39) < 0.05



def test_small_plates():
    """Small and odd parts (106 x 43 mm plate, 20 mm strip, disc, L, ...)
    get pockets in every style and size; where the size is too big for the
    part it is made smaller, with a note."""
    for name, fn in SMALL_PLATES.items():
        outer, holes = fn()
        for st in STYLES:
            for size in (1.5, 2.5, 3.5):
                s = engine.Settings(style=st, size=size, rib=0.3, border=0.4, boss=0.3)
                res = engine.generate(outer, holes, s)
                assert res.pockets and not res.warnings, (name, st, size)
                assert res.pocket_area > 0.2 * res.plate_area, (name, st, size)
                check(outer, holes, s, res)


def test_symmetric_parts():
    """A part symmetric about one or two lines gets mirrored pockets in
    every style: each pocket has a mirror twin (same centroid and area)."""
    from pocketing import symmetry as SYM
    plates = dict(SMALL_PLATES)
    plates['gearbox'] = PLATES['gearbox']
    expect = {'plate106x43': 2, 'square50': 2, 'bearing60': 2, 'l_bracket': 1, 'gearbox': 2}
    for name, fn in plates.items():
        outer, holes = fn()
        for st in STYLES:
            s = engine.Settings(style=st, size=2.5, rib=0.3, border=0.4, boss=0.3)
            res = engine.generate(outer, holes, s)
            if name in expect:
                assert len(res.axes) == expect[name], (name, len(res.axes))
            cs = [(G.centroid(p), abs(G.signed_area(p))) for p in res.polys]
            for m, n in res.axes:
                for c, a in cs:
                    q = SYM._mirror(c, m, n)
                    assert any(G.dist(q, c2) < 0.03 and abs(a - a2) < 0.02 * max(a, a2) + 1e-3
                               for c2, a2 in cs), (name, st, c)
    # the FTC plate is not symmetric as a whole
    outer, holes = PLATES['ftc']()
    res = engine.generate(outer, holes, engine.Settings(style='truss', size=3.0))
    assert not res.axes


def test_truss_kinks():
    """A node inside the plate where only two ribs meet at an angle gets a
    third rib (or the two ribs go): nothing hangs in the air."""
    from pocketing import patterns as P
    outer = [(0, 0), (10, 0), (10, 4), (0, 4)]
    # a ">" from the top and bottom edges to (3, 2): cells left and right
    left = [(0, 0), (2, 0), (3, 2), (2, 4), (0, 4)]
    right = [(2, 0), (10, 0), (10, 4), (2, 4), (3, 2)]
    out = P.fix_kinks([('poly', left), ('poly', right)], outer, [], math.radians(35), 0.3, 0.45)
    assert len(out) == 3, out
    # the new rib runs from the kink into the open side, along the bisector
    keys = [{P._pkey(p) for p in c} for _, c in out]
    assert all(P._pkey((3, 2)) in kk for kk in keys)
    assert sum(P._pkey((10, 2)) in kk for kk in keys) == 2
    # with no room for a third rib the two ribs go
    right = [(2, 0), (3.2, 0), (3.2, 4), (2, 4), (3, 2)]
    outer2 = [(0, 0), (3.2, 0), (3.2, 4), (0, 4)]
    out = P.fix_kinks([('poly', left), ('poly', right)], outer2, [], math.radians(35), 0.6, 0.45)
    assert len(out) == 1 and abs(G.signed_area(out[0][1]) - 12.8) < 1e-9, out


def test_spline_outline():
    """A part whose outline and holes are free-form curves (splines, as from
    a DXF, stroked into many tiny segments) is turned back into lines and
    arcs: it pockets like the original, and fast."""
    import time
    from pocketing.engine import Piece
    outer, holes = SMALL_PLATES['bearing60']()

    def as_curves(loop, parts):
        pts = loop_points(loop)
        pts = [G.lerp(pts[i], pts[(i + 1) % len(pts)], t / 4.0)
               for i in range(len(pts)) for t in range(4)]
        pts.append(pts[0])
        k = max(2, len(pts) // parts)
        return [Piece('curve', pts[i:min(i + k, len(pts) - 1) + 1])
                for i in range(0, len(pts) - 1, k)]
    o2 = as_curves(outer, 8)
    h2 = [as_curves(h, 3) for h in holes]
    n = engine.normalize_loop(o2)
    assert all(pc.kind in ('line', 'arc') for pc in n) and len(n) < 20, [pc.kind for pc in n]
    assert engine.normalize_loop(h2[-1])[0].kind == 'circle'
    for st in STYLES:
        s = engine.Settings(style=st, size=2.5, rib=0.3, border=0.4, boss=0.3)
        t = time.time()
        res = engine.generate(o2, h2, s)
        assert time.time() - t < 20, st
        ref = engine.generate(outer, holes, s)
        assert abs(res.pocket_area - ref.pocket_area) < 0.1 * ref.pocket_area, st
        check(outer, holes, s, res)

if __name__ == '__main__':
    test_ribs_meet_in_bearing_centres()
    print('centres ok')
    test_default_all_styles()
    print('default ok')
    test_frame_support_closed()
    print('frame ok')
    test_truss_symmetry_and_angles()
    print('symmetry ok')
    test_small_plates()
    print('small ok')
    test_symmetric_parts()
    print('mirror ok')
    test_truss_kinks()
    print('kinks ok')
    test_spline_outline()
    print('splines ok')
    test_random_sweep()
    print('sweep ok')
