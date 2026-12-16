"""Checks of a pocketing result that the user can see (dev tool, no numpy).

* edge frame: walking just inside the edge frame (the outline offset by the
  frame width), every stretch that is not pocket must be explained by a rib
  meeting the frame or by the material ring of a hole. A longer stretch
  means the frame is wider there than it should be.
* hole support: every hole is held by at least two ribs (or sits embedded
  in solid, like a hole in a plate corner).

    python3 frame_check.py [plate] [style]
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'AutoPocket'))

from pocketing import engine  # noqa: E402
from pocketing import geom as G  # noqa: E402


def _in_pockets(p, polys):
    for poly, bb in polys:
        if bb[0] <= p[0] <= bb[2] and bb[1] <= p[1] <= bb[3] and G.point_in_poly(p, poly):
            return True
    return False


def frame_runs(outer, holes, s, res, step=0.04, delta=0.04):
    """Stretches along the inner edge of the frame that are solid for no
    reason. Returns [(length, midpoint)] longer than a rib meeting the frame
    at 30 degrees (plus its corner fillets)."""
    op = engine.loop_points(outer)
    if G.signed_area(op) < 0:
        op.reverse()
    polys = [(p, G.bbox(p)) for p in res.polys]
    hole_pts = [engine.loop_points(h) for h in holes]
    off = s.border + delta
    near_hole = max(s.boss, s.rib) + s.rib * 0.5 + s.corner_radius + delta
    samples = []
    n = len(op)
    for i in range(n):
        a, b = op[i], op[(i + 1) % n]
        L = G.dist(a, b)
        if L < 1e-9:
            continue
        d = G.mul(G.sub(b, a), 1.0 / L)
        nrm = G.left_normal(d)  # inward for a CCW outline
        k = max(1, int(L / step))
        for j in range(k):
            p = G.add(G.lerp(a, b, (j + 0.5) / k), G.mul(nrm, off))
            # skip points that are not on the true offset (concave corners)
            if abs(G.poly_boundary_dist(p, op) - off) > step * 0.5:
                samples.append(None)
                continue
            if _in_pockets(p, polys):
                samples.append(False)
                continue
            if any(G.poly_boundary_dist(p, hp) < near_hole for hp in hole_pts):
                samples.append(None)
                continue
            samples.append((p,))
    limit = s.rib / math.sin(math.radians(30)) + 2 * s.corner_radius + 2 * step
    runs = []
    cur = []
    # walk twice round so a run across the start point is seen whole
    for smp in samples + samples:
        if smp not in (None, False):
            cur.append(smp[0])
        else:
            if cur and len(cur) * step > limit:
                runs.append((round(len(cur) * step, 2), tuple(round(v, 2) for v in cur[len(cur) // 2])))
            cur = []
    out = []
    for r in runs:
        if r not in out:
            out.append(r)
    return out


def weak_holes(holes, s, res):
    """Holes held by fewer than two ribs: [(centre, number of supports)]."""
    polys = [(p, G.bbox(p)) for p in res.polys]
    out = []
    for h in holes:
        c, rho = engine.hole_ring(h, s)
        arcs = engine.support_arcs(c, rho, polys)
        min_len = max(1, int(engine.SUPPORT_SAMPLES * (s.rib * 0.3 / rho) / (2 * math.pi)))
        if not engine.is_supported(arcs, min_len):
            out.append((tuple(round(v, 2) for v in c), len([a for a in arcs if a[1] >= min_len])))
    return out


def main():
    from sample_plates import PLATES
    plates = [sys.argv[1]] if len(sys.argv) > 1 else ['ftc', 'ftc_round', 'side', 'gearbox']
    styles = [sys.argv[2]] if len(sys.argv) > 2 else ['truss', 'triangles', 'voronoi',
                                                       'hexagons', 'pentagons']
    for pl in plates:
        outer, holes = PLATES[pl]()
        for st in styles:
            s = engine.Settings(style=st, size=3.0, rib=0.32, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.5)
            res = engine.generate(outer, holes, s)
            fr = frame_runs(outer, holes, s, res)
            wh = weak_holes(holes, s, res)
            print('%-10s %-10s pockets %3d  %.2fs  frame runs %d %s  weak holes %d %s' % (
                pl, st, len(res.pockets), res.seconds, len(fr), fr[:4], len(wh), wh[:4]))


if __name__ == '__main__':
    main()
