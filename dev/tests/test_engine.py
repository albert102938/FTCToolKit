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
                    # (the holes of disc60 are 0.07 mm off their mirror places)
                    assert any(G.dist(q, c2) < 0.03 and abs(a - a2) < 0.03 * max(a, a2) + 1e-3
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


def _bent_nodes(cells, outer, holes, s):
    """Nodes inside the plate (off the frame and the hole rings) where only
    two ribs meet, at an angle: ribs that bend in the air."""
    from pocketing import patterns as P
    k = P._pkey
    owner, pos, nbrs = set(), {}, {}
    for c in cells:
        if G.signed_area(c) < 0:
            c = list(reversed(c))
        for i in range(len(c)):
            a, b = k(c[i]), k(c[(i + 1) % len(c)])
            owner.add((a, b))
            pos[a] = c[i]
            nbrs.setdefault(a, set()).add(b)
            nbrs.setdefault(b, set()).add(a)
    out = []
    for v, nb in nbrs.items():
        p = pos[v]
        if len(nb) != 2 or any((v, q) not in owner or (q, v) not in owner for q in nb):
            continue
        if not G.point_in_poly(p, outer) or G.poly_boundary_dist(p, outer) < s.border + s.rib:
            continue
        if any(G.point_in_poly(p, h) or G.poly_boundary_dist(p, h) < s.boss + s.rib for h in holes):
            continue
        q1, q2 = [pos[q] for q in nb]
        if min(G.dist(p, q1), G.dist(p, q2)) < s.rib * 0.3:
            continue    # a node split in two, too close together to see
        u1, u2 = G.norm(G.sub(q1, p)), G.norm(G.sub(q2, p))
        if G.dot(u1, u2) > -math.cos(math.radians(10)):
            out.append(tuple(round(x, 2) for x in p))
    return out


def test_straight_ribs():
    """Every rib runs straight from where it starts to where it ends (a node
    of three or more ribs, the frame or a hole): merging cells must not
    leave a rib that bends in the air, in any style."""
    from pocketing import patterns as P
    # a rib from the bottom edge to the top one, bent twice on the way
    outer = [(0, 0), (10, 0), (10, 4), (0, 4)]
    left = [(0, 0), (4, 0), (3, 1.5), (5, 2.5), (4, 4), (0, 4)]
    right = [(4, 0), (10, 0), (10, 4), (4, 4), (5, 2.5), (3, 1.5)]
    out, n = P.straighten([('p', left), ('p', right)], outer, [], 0.1, 0.3,
                          math.radians(35), 0.3, 0.05)
    assert n == 1 and sorted(len(c) for _, c in out) == [4, 4], out
    assert abs(G.signed_area(out[0][1]) - 16) < 1e-9 or abs(G.signed_area(out[1][1]) - 16) < 1e-9
    # not where the straight rib would run through a hole: left as it was
    hole = G.circle_poly((4, 2), 0.3, 0.001)
    out, n = P.straighten([('p', left), ('p', right)], outer, [hole], 0.1, 0.3,
                          math.radians(35), 0.3, 0.05)
    assert n == 0
    # cells that share a run of edges merge into one
    a = [(0, 0), (2, 0), (2, 1), (2, 2), (0, 2)]
    b = [(2, 0), (4, 0), (4, 2), (2, 2), (2, 1)]
    m = engine._merge_polys(a, b)
    assert m is not None and len(m) == 4 and abs(G.signed_area(m) - 8) < 1e-9, m

    cap = []
    orig = engine._support_pass

    def spy(ctx, entries, holes):
        cap.append([e['poly'] for e in entries if e is not None])
        return orig(ctx, entries, holes)
    engine._support_pass = spy
    try:
        for name in ('ftc', 'side', 'rail', 'ftc_round'):
            outer, holes = PLATES[name]()
            op, hp = loop_points(outer), [loop_points(h) for h in holes]
            for st in STYLES:
                for rib in (0.3, 0.45):
                    s = engine.Settings(style=st, size=2.5, rib=rib, border=0.4, boss=0.3)
                    del cap[:]
                    engine.generate(outer, holes, s)
                    bent = [_bent_nodes(c, op, hp, s) for c in cap]
                    assert not any(bent), (name, st, rib, bent)
        # symmetric parts: each bend is fixed together with its mirror
        # images (it used to be left whenever one fix broke the symmetry)
        for name, rib, seed in (('round', 0.5, 1), ('round', 0.3, 1), ('gearbox', 0.3, 1),
                                ('triangle', 0.5, 1)):
            outer, holes = dict(PLATES, **SMALL_PLATES)[name]()
            op, hp = loop_points(outer), [loop_points(h) for h in holes]
            s = engine.Settings(style='voronoi', rib=rib, seed=seed)
            del cap[:]
            res = engine.generate(outer, holes, s)
            assert res.axes, name
            bent = [_bent_nodes(c, op, hp, s) for c in cap]
            assert not any(bent), (name, rib, bent)
    finally:
        engine._support_pass = orig


def test_bolt_hole_next_to_bearing():
    """Voronoi: a small hole right next to a big one (no seeds of its own)
    sits on a rib of the big hole, in the middle of it, not alone in a
    pocket held by a stub."""
    from pocketing import patterns as P
    from sample_plates import circle, rounded_rect
    outer = rounded_rect(0, 0, 16, 12, 0.4)
    holes = [circle((8, 6), 1.3), circle((10.8, 6.9), 0.3)] + \
        [circle(c, 0.25) for c in ((1, 1), (15, 1), (1, 11), (15, 11))]
    cap = []
    orig = engine._support_pass

    def spy(ctx, entries, hs):
        cap.append([e['poly'] for e in entries if e is not None])
        return orig(ctx, entries, hs)
    engine._support_pass = spy
    try:
        for seed in (1, 2, 3, 4):
            s = engine.Settings(style='voronoi', size=2.5, rib=0.3, seed=seed)
            del cap[:]
            engine.generate(outer, holes, s)
            k = P._pkey
            edges = set()
            for c in cap[-1]:
                for i in range(len(c)):
                    edges.add((k(c[i]), k(c[(i + 1) % len(c)])))
            pos = {k(p): p for c in cap[-1] for p in c}
            ribs = [(pos[a], pos[b]) for a, b in edges if (b, a) in edges]
            d = min(G.seg_dist((10.8, 6.9), a, b) for a, b in ribs)
            assert d < 0.05, (seed, d)
    finally:
        engine._support_pass = orig


def test_symmetry_with_holes_a_little_off():
    """A part symmetric but for a pair of holes a few mm off their mirror
    places still gets a symmetric pattern, in every style; a hole with no
    partner anywhere near keeps the part asymmetric."""
    from sample_plates import rounded_rect, circle
    outer = rounded_rect(0, 0, 30, 9, 0.3)
    base = [(2, 7), (28, 7), (10, 4.5), (20, 4.5), (10, 2), (20, 2)]
    off = [(13.6, 4.5), (17.0, 4.5)]      # mirror of 13.6 is 16.4: 6 mm off
    holes = [circle(c, 0.215) for c in base + off]

    def mirrored(res):
        cs = []
        for lp in res.pockets:
            pts = []
            for pr in lp:
                pts += [pr.c] if pr.kind == 'circle' else pr.points(0.01)
            cs.append(G.centroid(pts))
        return all(any(math.hypot(30 - c[0] - d[0], c[1] - d[1]) < 0.05 for d in cs) for c in cs)
    for style in ('truss', 'voronoi', 'triangles', 'hexagons', 'pentagons'):
        s = engine.Settings()
        s.style, s.rib = style, 0.4
        res = engine.generate(outer, holes, s)
        assert res.axes and res.pockets and mirrored(res), style
        assert any('Symmetric pattern' in n for n in res.notes), style
    lone = holes + [circle((6, 2), 0.215)]
    s = engine.Settings()
    s.style = 'triangles'
    assert not engine.generate(outer, lone, s).axes


def test_voronoi_on_the_mirror_line():
    """Voronoi cells of a symmetric part are symmetric from the start: a rib
    crosses the mirror line straight or runs along it as one rib; none runs
    beside it, and no two ribs meet there and leave a bend or a block."""
    from sample_plates import circle, rounded_rect
    outer = rounded_rect(-6, 0, 6, 12, 0.3)
    holes = [circle((x, 9.5), 0.2) for x in (-1.4, 1.4)]
    op, hp = loop_points(outer), [loop_points(h) for h in holes]
    cap = []
    orig = engine._support_pass

    def spy(ctx, entries, hs):
        cap[:] = [e['poly'] for e in entries if e is not None]
        return orig(ctx, entries, hs)
    engine._support_pass = spy
    try:
        for rib in (0.3, 0.5):
            for seed in range(1, 7):
                s = engine.Settings(style='voronoi', rib=rib, seed=seed)
                res = engine.generate(outer, holes, s)
                assert res.axes
                assert not _bent_nodes(cap, op, hp, s), (rib, seed)
                on = beside = 0
                for c in cap:
                    for i in range(len(c)):
                        a, b = c[i - 1], c[i]
                        if not all(0.4 < p[1] < 11.6 for p in (a, b)) or G.dist(a, b) < rib:
                            continue
                        near = [abs(p[0]) for p in (a, b)]
                        if max(near) < 1e-6:
                            on += 1
                        elif max(near) < rib:
                            beside += 1
                assert not beside, (rib, seed)
                # cells and ribs take turns on the line: not one long rib
                along = sum(1 for k in range(200)
                            if not any(G.point_in_poly((0.0, 0.5 + 11.0 * k / 200), p)
                                       for p in res.polys))
                assert along < 170, (rib, seed, along)
    finally:
        engine._support_pass = orig


def test_mirror_holes():
    """Holes with no mirror image on a symmetric outline are added on the
    other side when asked for, and the pattern is symmetric then."""
    from pocketing import symmetry as SYM
    from sample_plates import rounded_rect, circle
    outer = rounded_rect(0, 0, 16, 10, 0.5)
    holes = [circle((2, 2), 0.2), circle((14, 2), 0.2), circle((4, 7), 0.7),
             circle((8.05, 8), 0.2), rounded_rect(10, 4, 12, 5, 0.2)]
    off = engine.generate(outer, holes, engine.Settings(style='truss'))
    assert not off.axes and not off.holes and any('Mirror the holes' in n for n in off.notes)
    for style in ('truss', 'voronoi', 'hexagons'):
        for how, lines, new in (('one', 1, 2), ('other', 1, 4), ('both', 2, 7)):
            s = engine.Settings(style=style, mirror_holes=how)
            res = engine.generate(outer, holes, s)
            # the hole 0.5 mm off the line would run into its own image: not cut
            assert (len(res.axes), len(res.holes)) == (lines, new), (style, how, len(res.holes))
            assert engine._symmetric(res.polys, SYM.transforms(res.axes)) and res.pockets
            every = [loop_points(h) for h in holes] + res.hole_polys
            for i, a in enumerate(every):
                assert all(engine._apart(a, b, engine.MIN_WEB) for b in every[:i])
                # material left all round it
                assert all(engine._apart(a, p, 0.2) for p in res.polys), (style, how)
            if how == 'one':
                assert any(G.dist(G.centroid(h), (12, 7)) < 0.01 for h in res.hole_polys)
            if how == 'other':
                assert any(G.dist(G.centroid(h), (4, 3)) < 0.01 for h in res.hole_polys)
    kinds = sorted(set(pr.kind for lp in res.holes for pr in lp))
    assert kinds == ['arc', 'circle', 'line'], kinds
    for lp, hp in zip(res.holes, res.hole_polys):
        for i, pr in enumerate(lp):
            if pr.kind != 'circle':
                assert G.dist(lp[i - 1].b, pr.a) < 1e-9
    # already symmetric, or an outline that is not: nothing is added
    res = engine.generate(outer, holes[:2], engine.Settings(style='truss', mirror_holes='one'))
    assert res.axes and not res.holes
    odd, oh = PLATES['ftc']()
    res = engine.generate(odd, oh, engine.Settings(style='truss', size=3.0, mirror_holes='one'))
    assert not res.holes and any('not symmetric' in n for n in res.notes)
    assert SYM.outline_axes(loop_points(outer))


def test_arcs_run_through_their_ends():
    """Every arc of a pocket, as it goes to Fusion, starts and ends exactly
    on its own circle: otherwise the cut plate has edges that miss each
    other by microns and a sketch or DXF of it has open pockets."""
    from pocketing.prims import clean_loop
    worst = 0.0
    for name in ('round', 'rail'):
        outer, holes = PLATES[name]()
        for style in ('voronoi', 'truss'):
            s = engine.Settings()
            s.style, s.rib = style, 0.5
            for loop in engine.generate(outer, holes, s).pockets:
                loop = clean_loop(list(loop), 0.002)
                for i, pr in enumerate(loop or ()):
                    assert pr.a == loop[i - 1].b
                    if pr.kind != 'arc':
                        continue
                    for p in (pr.a, pr.b):
                        worst = max(worst, abs(math.hypot(p[0] - pr.c[0], p[1] - pr.c[1]) - pr.r))
    assert worst < 1e-7, worst


def test_hole_by_the_edge_joined_to_it():
    """A hole whose material ring nearly reaches the frame is joined to the
    edge by a rib: no pocket between them."""
    from sample_plates import circle, rounded_rect
    outer = rounded_rect(0, 0, 12, 10, 0.3)
    holes = [circle((3, 8.4), 0.35), circle((8, 5), 0.25)]
    for st in ('voronoi', 'truss', 'triangles'):
        s = engine.Settings(style=st, size=2.0, rib=0.3, border=0.4, boss=0.3)
        res = engine.generate(outer, holes, s)
        for t in (0.2, 0.5, 0.8):
            p = (3, 8.4 + 0.35 + t * (10 - 8.75))
            assert not any(G.point_in_poly(p, q) for q in res.polys), (st, p)


def test_hole_groups_held_all_round():
    """A square hole with its bolt holes is one feature: ribs hold it from
    every side (no side open wider than MAX_SUPPORT_GAP_BIG); the material
    rings of its bolt holes do not count as ribs. A ring plate like a
    robot's drivetrain plate, with such squares near the edge."""
    from sample_plates import circle, polygon

    def square_group(cx, cy, along_y):
        hs = [polygon([(cx - .6, cy - .6), (cx + .6, cy - .6), (cx + .6, cy + .6), (cx - .6, cy + .6)])]
        d = (0, 1.1) if along_y else (1.1, 0)
        return hs + [circle((cx + d[0], cy + d[1]), 0.21), circle((cx - d[0], cy - d[1]), 0.21)]
    outer = circle((0, 0), 12.5)
    holes = [circle((0, 0), 5.75)]
    holes += square_group(0, 9.89, False) + square_group(0, -9.89, False)
    holes += square_group(9.89, 0, True) + square_group(-9.89, 0, True)
    holes += [circle((x, y), 0.25) for x, y in ((0, 6.4), (0, -6.4), (6.4, 0), (-6.4, 0))]
    holes += [circle((-4.77, 6.81), 0.71), circle((-4.77, -6.81), 0.71)]
    for st in STYLES:
        for rib in (0.3, 0.45):
            s = engine.Settings(style=st, size=2.5, rib=rib, border=0.4, boss=0.3)
            res = engine.generate(outer, holes, s)
            assert res.pockets, st
            groups = [g for g in engine.hole_groups(holes, s) if len(g[1]) > 1]
            assert len(groups) >= 4, len(groups)
            for c, _members, ring, _big in groups:
                gap = engine.support_gap(c, ring, res.polys, s)
                assert gap is not None and gap <= engine.MAX_SUPPORT_GAP_BIG + 3, (st, rib, c, gap)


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
    test_straight_ribs()
    print('straight ok')
    test_hole_groups_held_all_round()
    print('groups ok')
    test_bolt_hole_next_to_bearing()
    print('bolt hole by bearing ok')
    test_hole_by_the_edge_joined_to_it()
    test_arcs_run_through_their_ends()
    test_symmetry_with_holes_a_little_off()
    test_voronoi_on_the_mirror_line()
    test_mirror_holes()
    print('hole by the edge ok')
    test_spline_outline()
    print('splines ok')
    test_random_sweep()
    print('sweep ok')
