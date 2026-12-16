"""Geometry of the FTC CAD add-ins (gears, pulleys, belts, sprockets, bores),
checked without Fusion."""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src'))

from ftccad import gears as GR, timing as TM, sprockets as SP, bores as BO, drive as DR  # noqa: E402
from ftccad import shapes as S  # noqa: E402
from ftccad import placement as PL  # noqa: E402
from ftccad import standoffs as SO  # noqa: E402


def _inv(a):
    return math.tan(a) - a


def test_involute_is_exact():
    """Above the root fillet the generated flank is the textbook involute."""
    for z, beta, x, bl in ((20, 0, 0, 0), (12, 0, 0, 0.1), (30, 20, 0, 0.05), (9, 0, 0.5, 0)):
        g = GR.Gear(z, 1.0, 20, beta, x, bl)
        st = g.mt * math.pi / 2 + 2 * x * g.m * math.tan(g.alpha_t) - bl / 2
        for r, psi in g.space_half_angles():
            if max(g.rb, g.rf + 0.5 * g.m) < r <= g.ra:
                th = st / (2 * g.rp) + _inv(g.alpha_t) - _inv(math.acos(g.rb / r))
                assert abs((math.pi / z - th) - psi) * r < 1e-6, (z, r)


def _interference(z1, z2, bl, beta=0.0, x1=0.0, x2=0.0):
    g1 = GR.Gear(z1, 1.0, 20, beta, x1, bl)
    g2 = GR.Gear(z2, 1.0, 20, beta, x2, bl)
    a = GR.center_distance(g1, g2)
    p1 = S.loop_points(g1.profile(), 0.002)
    p2 = S.loop_points(g2.profile(), 0.002)
    worst = 0.0
    for i in range(25):
        th = (i / 24.0) * 2 * math.pi / z1
        q1 = [S.rot(p, th) for p in p1]
        q1 = [p for p in q1 if p[0] > a - g2.ra - 0.1]
        q2 = [S.rot(p, GR.mate_phase(g2) - th * z1 / z2) for p in p2]
        q2 = [(p[0] + a, p[1]) for p in q2]
        for p in q1:
            if S.point_in_poly(p, q2):
                worst = max(worst, S.poly_dist(p, q2))
    return worst


def test_gear_pairs_mesh():
    """Two gears turning together never overlap (backlash 0.1 mm), small
    undercut pinions, shifted pairs and helical pairs included."""
    for args in ((20, 40, 0.1), (12, 36, 0.1), (9, 30, 0.1, 0, 0.5, -0.5),
                 (15, 15, 0.1, 20), (8, 25, 0.1, 0, 0.6, 0.0)):
        assert _interference(*args) < 1e-4, args


def test_gear_outlines():
    for z in (6, 10, 17, 40, 90):
        g = GR.Gear(z, 0.8)
        loop = g.profile()
        assert S.loop_gaps(loop) < 1e-9
        pts = S.loop_points(loop, 0.005)
        assert S.signed_area(pts) > 0
        if z <= 17:
            assert not S.self_intersects(pts)
    assert GR.Gear(10, 1).check()           # undercut warning
    assert not GR.Gear(20, 1).check()


def test_pulleys():
    gt2 = TM.BY_KEY['gt2']
    assert abs(2 * TM.outer_radius(gt2, 20) - 12.224) < 0.01   # published GT2 20T OD
    for p in TM.PROFILES:
        for n in range(8, 80, 3):
            loop = TM.pulley_profile(p, n, 0.1)
            assert S.loop_gaps(loop) < 1e-9, (p.key, n)
            pts = S.loop_points(loop, 0.005)
            assert S.signed_area(pts) > 0
            assert min(math.hypot(*q) for q in pts) > TM.outer_radius(p, n) - p.height - 0.11 - 1e-6
        loop = TM.pulley_profile(p, 14)
        assert not S.self_intersects(S.loop_points(loop, 0.005))


def test_belt_fits_pulleys():
    """The belt is exactly N pitches long, closes, and its teeth sit in the
    grooves of both pulleys (turned to the phases it reports)."""
    for key, n1, n2, bt in (('gt2', 20, 40, 100), ('htd5', 18, 36, 80), ('gt3', 24, 12, 70)):
        p = TM.BY_KEY[key]
        outer, inner, C, ph1, ph2 = DR.belt_loops(p, n1, n2, bt)
        L = DR.path_length(TM.pitch_radius(p, n1), TM.pitch_radius(p, n2), C)
        assert abs(L - bt * p.pitch) < 1e-6
        assert S.loop_gaps(outer) < 1e-9 and S.loop_gaps(inner) < 1e-9
        pi = S.loop_points(inner, 0.01)
        pul1 = S.loop_points(TM.pulley_profile(p, n1, 0.0, ph1), 0.005)
        pul2 = [(q[0] + C, q[1]) for q in S.loop_points(TM.pulley_profile(p, n2, 0.0, ph2), 0.005)]
        pen = 0.0
        for q in pi:
            for pul in (pul1, pul2):
                if S.point_in_poly(q, pul):
                    pen = max(pen, S.poly_dist(q, pul))
        assert pen < 0.2, (key, pen)
    # the tooth count / centre distance round trip
    p = TM.BY_KEY['gt2']
    C = DR.belt_center(p, 20, 20, 100)
    assert abs(DR.belt_teeth_for(p, 20, 20, C) - 100) < 1e-6


def test_sprockets():
    ch = SP.BY_KEY['25']
    assert abs(2 * SP.pitch_radius(ch, 15) - 30.54) < 0.05     # #25 15T PD 1.202 in
    for c in SP.CHAINS:
        for n in (8, 9, 12, 15, 22, 40, 60):
            loop = SP.sprocket_profile(c, n)
            assert S.loop_gaps(loop) < 1e-9, (c.key, n)
            pts = S.loop_points(loop, 0.005)
            assert S.signed_area(pts) > 0
            # every roller fits its seat
            for k in range(n):
                cen = S.polar(SP.pitch_radius(c, n), 2 * math.pi * k / n)
                assert S.poly_dist(cen, pts) >= c.roller / 2 - 1e-6
        assert not S.self_intersects(S.loop_points(SP.sprocket_profile(c, 12), 0.005))
    L = SP.chain_links(ch, 15, 30, 100.0)
    assert abs(SP.center_for_links(ch, 15, 30, L) - 100.0) < 1e-6


def test_chain_layout():
    """Every link exactly one pitch, the length matches the usual chain
    formula, and no roller runs into a tooth."""
    for key in ('25', '35', '05b'):
        ch = SP.BY_KEY[key]
        for n1, n2, L in ((16, 16, 60), (10, 24, 52), (12, 36, 80), (9, 13, 34), (20, 40, 120)):
            C, a, b, R = SP.chain_layout(ch, n1, n2, L)
            assert len(R) == L
            for i in range(L):
                assert abs(S.dist(R[i], R[(i + 1) % L]) - ch.pitch) < 1e-9
            approx = SP.center_for_links(ch, n1, n2, L)
            assert abs(C - approx) / approx < 1e-3, (key, n1, n2, L, C, approx)
            t1 = S.loop_points(S.rotate_loop(SP.sprocket_profile(ch, n1), a), 0.02)
            t2 = [(x + C, y) for x, y in
                  S.loop_points(S.rotate_loop(SP.sprocket_profile(ch, n2), b), 0.02)]
            for r in R:
                for pts in (t1, t2):
                    assert not S.point_in_poly(r, pts)
                    assert min(S.dist(r, q) for q in pts) > ch.roller / 2.0 - 1e-6
            # link plates of one layer never touch each other
            for first in (0, 1):
                plates = [S.loop_points(SP.link_plate(ch, R[i], R[(i + 1) % L]), 0.02)
                          for i in range(first, L, 2)]
                for i in range(len(plates)):
                    j = (i + 1) % len(plates)
                    assert min(S.poly_dist(q, plates[j]) for q in plates[i]) > 0.1
                    assert not any(S.point_in_poly(q, plates[j]) for q in plates[i])


def test_plastic_chain():
    """goBILDA plastic links: the sizes of goBILDA's drawing, closed outlines,
    and no two links overlap at any height however far the chain bends."""
    ch = SP.BY_KEY['05bp']
    lay = SP.plastic_layers(ch)
    assert abs(lay['pin'][1] * 2 - 9.0) < 1e-9 and abs(ch.plate_h - 6.5) < 1e-9
    assert abs(lay['roller'][1] * 2 - ch.inner) < 1e-9
    assert lay['narrow'][1] < lay['wide'][0]            # narrow end fits in the wide end
    assert lay['joggle'][0] == lay['narrow'][0] and lay['joggle'][1] == lay['wide'][1]
    assert SP.plastic_pin(ch) < ch.pin
    for n1, n2, L in ((9, 15, 40), (14, 28, 61), (6, 40, 75), (20, 20, 37)):
        C, a, b, R = SP.chain_layout(ch, n1, n2, L)
        assert len(R) == L
        for i in range(L):
            assert abs(S.dist(R[i], R[(i + 1) % L]) - ch.pitch) < 1e-9
        parts = [[S.loop_points(lp, 0.02) for lp in SP.plastic_link(ch, R[i], R[(i + 1) % L])]
                 for i in range(L)]
        for i in range(L):
            for lp in SP.plastic_link(ch, R[i], R[(i + 1) % L]):
                assert S.loop_gaps(lp) < 1e-9
            j = (i + 1) % L
            nar, jog, wid = parts[i]
            nar2, jog2, _w2 = parts[j]
            # same layer, next link: narrow ends and joggles apart
            for A, B in ((nar, nar2), (jog, jog2)):
                assert not any(S.point_in_poly(q, B) for q in A)
                assert min(S.poly_dist(q, B) for q in A) > 0.05
            # the wide end round the next roller clears the next link's
            # joggle and wide plate (same heights)
            _n2, _j2, wid2 = parts[j]
            for B in (jog2, wid2):
                assert not any(S.point_in_poly(q, B) for q in wid)
                assert min(S.poly_dist(q, B) for q in wid) > 0.05
            # the hole round the next roller is in this link's wide plate
            # and clear of everything of the next link at that height
            hole = S.loop_points([S.Circle(R[j], ch.pin / 2.0)], 0.02)
            assert all(S.point_in_poly(q, wid) for q in hole)
            assert min(S.poly_dist(q, jog2) for q in hole) > 0.05
            # the joggle clears the next link's narrow plate
            assert min(S.poly_dist(q, nar2) for q in jog) > 0.05


def test_tooth_side_profile():
    for key in ('25', '35', '05b'):
        ch = SP.BY_KEY[key]
        for n in (9, 16, 40):
            r0, Ro, g, Rc = SP.tooth_chamfer(ch, n, ch.width)
            assert 0 < g < ch.width / 2 and r0 < Ro
            # it starts above the bottom of the roller seats
            assert r0 > SP.pitch_radius(ch, n) - SP.seat_radius(ch) - 0.5
            for top in (True, False):
                lp = SP.chamfer_section(ch, n, ch.width, top)
                assert S.loop_gaps(lp) < 1e-9
                pts = S.loop_points(lp, 0.01)
                zs = [p[1] for p in pts]
                if top:
                    assert min(zs) > ch.width - g - 1e-9
                else:
                    assert max(zs) < g + 1e-9


def test_bores():
    for args, area in ((('round', 8), math.pi * 16), (('hex', 5), 25 * math.sqrt(3) / 2)):
        loop = BO.bore_loop(*args)
        assert abs(S.signed_area(S.loop_points(loop, 0.0005)) - area) < 0.01
    for args in (('rhex', 8, 8.8), ('d', 6, 5.5), ('hex', 12.7)):
        loop = BO.bore_loop(*args, clearance=0.1)
        assert S.loop_gaps(loop) < 1e-9
        assert S.signed_area(S.loop_points(loop, 0.001)) > 0
    assert BO.bore_loop('none', 5) is None


def test_shafts():
    """goBILDA REX: 7 mm across the flats, corners rounded to 8 mm."""
    lp = BO.shaft_loop('rex8')
    flats = [S.seg_dist((0.0, 0.0), pc.a, pc.b) for pc in lp if pc.kind == 'line']
    assert len(flats) == 6 and all(abs(f - 3.5) < 1e-9 for f in flats)
    corners = [pc.r for pc in lp if pc.kind == 'arc']
    assert len(corners) == 6 and all(abs(r - 4.0) < 1e-9 for r in corners)
    assert abs(BO.shaft_radius('round', 14.0) - 7.0) < 1e-6
    assert abs(BO.shaft_radius('hex5') - 2.5 / math.cos(math.pi / 6)) < 1e-6
    pts = S.loop_points(BO.shaft_loop('d6'), 0.001)
    ys = [p[1] for p in pts]
    assert abs(max(ys) - min(ys) - 5.5) < 2e-3
    for key, _t in BO.SHAFT_KEYS:
        assert S.loop_gaps(BO.shaft_loop(key, 14.0, 0.1)) < 1e-9
    # goBILDA 16 mm square pattern: holes at the corners of a 16 mm square
    cs = [lp[0].c for lp in BO.pattern_loops('gb16')]
    assert sorted(cs) == sorted([(8.0, 8.0), (-8.0, 8.0), (-8.0, -8.0), (8.0, -8.0)])



def test_frame_on_two_shafts():
    # shafts along z, 6 cm apart diagonally, picked at different heights
    fr = PL.frame(((0.0, 0.0, 1.0), (0.0, 0.0, 2.0)), ((3.0, 4.0, -7.0), (0.0, 0.0, -1.0)), 10.0)
    assert abs(fr['dist'] - 50.0) < 1e-9          # 5 cm across, whatever the heights
    assert fr['ez'] == (0.0, 0.0, 1.0)
    assert all(abs(a - b) < 1e-12 for a, b in zip(fr['ex'], (0.6, 0.8, 0.0)))
    assert all(abs(a - b) < 1e-12 for a, b in zip(fr['ey'], (-0.8, 0.6, 0.0)))
    assert fr['origin'] == (0.0, 0.0, 2.0)          # 10 mm up from the picked point
    # shaft 2 is at x = dist in the frame, at any height
    p = PL.to_world(fr, fr['dist'], 0.0, -90.0)
    assert all(abs(a - b) < 1e-9 for a, b in zip(p, (3.0, 4.0, -7.0)))
    ax, ay, az = PL.turned_axes(fr, math.pi / 2)
    assert all(abs(a - b) < 1e-12 for a, b in zip(ax, fr['ey']))
    # crossed, same-axis and nearly parallel shafts
    assert 'parallel' in PL.frame(((0, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, 1, 0)))
    assert 'different' in PL.frame(((0, 0, 0), (0, 0, 1)), ((0, 0, 5), (0, 0, 1)))
    tilt = math.radians(0.2)
    assert isinstance(PL.frame(((0, 0, 0), (0, 0, 1)), ((5, 0, 0), (math.sin(tilt), 0, math.cos(tilt)))),
                      dict)



def test_between_two_faces():
    up, down = (0.0, 0.0, 1.0), (0.0, 0.0, -1.0)
    # faces at z = 1 and z = 3 cm, a shaft along -z: runs from face 1 to face 2
    fr = PL.between(((5, 5, 1.0), up), ((0, 0, 3.0), down), ((2.0, 3.0, 9.0), down))
    assert abs(fr['length'] - 20.0) < 1e-9
    assert fr['origin'] == (2.0, 3.0, 1.0) and fr['ez'] == up
    assert abs(sum(a * b for a, b in zip(fr['ex'], fr['ez']))) < 1e-12
    # no direction (a point): square to the faces
    fr = PL.between(((0, 0, 3.0), down), ((0, 0, 1.0), up), ((7.0, 0.0, 0.0), None))
    assert fr['origin'] == (7.0, 0.0, 3.0) and fr['ez'] == down and abs(fr['length'] - 20) < 1e-9
    assert 'parallel' in PL.between(((0, 0, 0), up), ((0, 0, 1), (0, 1, 1)), ((0, 0, 0), None))
    assert 'square' in PL.between(((0, 0, 0), up), ((0, 0, 1), up), ((0, 0, 0), (0, 1, 1)))
    assert 'same plane' in PL.between(((0, 0, 1), up), ((4, 0, 1), down), ((0, 0, 0), None))



def test_over_or_past_a_shaft():
    up, down = (0.0, 0.0, 1.0), (0.0, 0.0, -1.0)
    shaft = ((0.0, 0.0, 0.0), up, -2.0, 5.0)          # the shaft runs z = -2 .. 5 cm
    over = PL.between(((0, 0, 1.0), up), ((0, 0, 3.0), down), ((0, 0, 0), up))
    past = PL.between(((0, 0, 5.0), up), ((0, 0, 6.0), down), ((0, 0, 0), up))
    below = PL.between(((0, 0, -4.0), up), ((0, 0, -2.0), down), ((0, 0, 0), up))
    assert PL.over_shaft(over, shaft)
    assert not PL.over_shaft(past, shaft)           # starts at the shaft's end
    assert not PL.over_shaft(below, shaft)
    # the shaft's direction the other way round changes nothing
    assert PL.over_shaft(over, ((0, 0, 3.0), down, -2.0, 5.0)) is True



def test_shaft_cross_section():
    """profile_from: round, D, sharp hex and REX shafts along z at (2, 1) cm."""
    p, u = (2.0, 1.0, 0.5), (0.0, 0.0, 1.0)
    ends = [((2.0, 1.0, 0.0), (0, 0, -1)), ((2.0, 1.0, 5.0), (0, 0, 1))]
    # round 8 mm, with a smaller groove and its ends: 8 mm
    rnd = PL.profile_from(p, u, [((2.0, 1.0, 0.0), (0, 0, 1), 0.4),
                                 ((2.0, 1.0, 3.0), (0, 0, -1), 0.35)], ends)
    assert rnd == {'kind': 'round', 'dia': 8.0}, rnd
    # 6 mm D shaft: one flat, still round
    d6 = PL.profile_from(p, u, [((2.0, 1.0, 0.0), (0, 0, 1), 0.3)],
                         ends + [((2.0, 1.25, 0.0), (0, 1, 0))])
    assert d6 == {'kind': 'round', 'dia': 6.0}, d6

    def flats(af_cm, turn):
        out = []
        for k in range(6):
            a = turn + k * math.pi / 3
            n = (math.cos(a), math.sin(a), 0.0)
            out.append(((2.0 + af_cm * n[0], 1.0 + af_cm * n[1], 2.0), n))
        return out
    # sharp 5 mm hex, turned 10 deg
    hx = PL.profile_from(p, u, [], ends + flats(0.25, math.radians(10)))
    assert hx['kind'] == 'hex' and abs(hx['flat'] - 5.0) < 1e-6, hx
    assert abs(hx['dia'] - 5.0 / math.cos(math.pi / 6)) < 1e-3
    n = hx['normal']
    assert abs(math.degrees(math.atan2(n[1], n[0])) % 60 - 10) < 1e-6
    # 8 mm REX: 7 mm across the flats, corners rounded on an 8 mm circle
    corners = [((2.0, 1.0, 0.0), (0, 0, 1), 0.4)] * 6
    rex = PL.profile_from(p, u, corners, ends + flats(0.35, 0.0))
    assert rex['kind'] == 'hex' and abs(rex['flat'] - 7.0) < 1e-6 and abs(rex['dia'] - 8.0) < 1e-6
    # rounds on the corners themselves (small, off the middle): reach 8 mm
    rex2 = PL.profile_from(p, u, [((2.0 + 0.3 * math.cos(a), 1.0 + 0.3 * math.sin(a), 0.0),
                                   (0, 0, 1), 0.1)
                                  for a in [k * math.pi / 3 + math.pi / 6 for k in range(6)]],
                           flats(0.35, 0.0))
    assert abs(rex2['dia'] - 8.0) < 1e-6 and abs(rex2['flat'] - 7.0) < 1e-6
    # nothing along the shaft: nothing to tell
    assert PL.profile_from(p, u, [], ends) is None



def test_standoff_shapes():
    """goBILDA standoffs: part numbers, lengths sold, outlines and cuts."""
    assert SO.sku('round6', 16) == '1501-0006-0160' and SO.sku('rex8', 43) == '1516-4008-0430'
    assert SO.is_sold('round6', 3) and not SO.is_sold('round6', 13)
    assert SO.nearest('rex8', 17) == [16, 18] and SO.nearest('rex8', 2) == [6]
    assert SO.nearest('round6', 99) == [60]
    assert SO.problem('rex8', 48) == '' and 'Nearest: 48 or 50' in SO.problem('rex8', 49)
    for key in ('round6', 'rex8'):
        ls = SO.family(key)['lengths']
        assert ls == sorted(set(ls))
    # outsides: 6 mm round; REX 7 mm across the flats, 8 mm across the corners
    assert SO.outline('round6')[0].r == 3.0
    rex = SO.outline('rex8')
    rs = [math.hypot(*p) for p in S.loop_points(rex, 0.005)]
    flats = [S.seg_dist((0.0, 0.0), pc.a, pc.b) for pc in rex if pc.kind == 'line']
    assert abs(max(rs) - 4.0) < 1e-6 and len(flats) == 6
    assert all(abs(f - 3.5) < 1e-9 for f in flats), flats
    # the cuts are closed loops; a long one has two blind holes ending in a
    # drill point, 8 / 9 mm deep plus the point
    for key, L in (('round6', 6), ('round6', 40), ('rex8', 16), ('rex8', 288)):
        for lp in SO.cuts(key, L):
            assert S.loop_gaps(lp) < 1e-9
    deep = SO.cuts('rex8', 40)
    zs = [z for pc in deep[0] for z in (pc.a[1], pc.b[1])]
    assert abs(max(zs) - (9.0 + 1.65 / math.tan(math.radians(59)))) < 1e-9
    assert len(deep) == 4 and len(SO.cuts('rex8', 16)) == 3
    # the chamfer cone passes 0.45 mm in from the REX corners at its end
    cone = deep[2]
    a, b = cone[2].a, cone[2].b               # its slanted side
    t = (0.0 - a[1]) / (b[1] - a[1])
    assert abs(a[0] + t * (b[0] - a[0]) - 3.55) < 1e-9



def test_standoff_solid_plan():
    """The in-memory recipe: a REX standoff is a cylinder cut to a hex by
    three slabs, chamfered by two cones, with two blind drilled holes."""
    plan = SO.solid_plan('rex8', 40)
    assert plan[0] == ('start', 'cone', 0.0, 4.0, 40.0, 4.0)
    slabs = [p for p in plan if p[1] == 'slab']
    assert len(slabs) == 3 and all(p[3] == 7.0 for p in slabs)
    holes = [p for p in plan if p[0] == 'subtract']
    assert len(holes) == 4 and holes[1][5] == 0.0         # a drill point
    assert abs(holes[1][4] - (9.0 + 1.65 / math.tan(math.radians(59)))) < 1e-9
    # the chamfer cones start 0.45 mm in from the REX corners, clear of its
    # 3.5 mm flats
    cones = [p for p in plan if p[0] == 'intersect' and p[1] == 'cone']
    assert cones[0][3] == 3.55 and cones[1][5] == 3.55
    rnd = SO.solid_plan('round6', 10)                      # short: through
    assert not [p for p in rnd if p[1] == 'slab']
    assert [p[0] for p in rnd].count('subtract') == 1


if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print(name, 'ok')
