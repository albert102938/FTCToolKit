"""Find solid blocks and uneven edge frame in a pocketing result (dev tool).

Rasterises the plate and measures, for every solid pixel, how far it is from
the nearest pocket, hole and the plate outline. Solid that is farther than
half a rib from any pocket, farther than the edge frame from the outline and
farther than the hole margin from any hole is "excess": a block of material
that the pattern failed to pocket.

    python3 solid_check.py ftc truss [out.png]
"""

import os
import sys

import numpy as np
from matplotlib.path import Path
from scipy import ndimage

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'AutoPocket'))

from pocketing import engine  # noqa: E402
from sample_plates import PLATES  # noqa: E402


def _mask(polys, X, Y):
    m = np.zeros(X.shape, bool)
    pts = np.column_stack([X.ravel(), Y.ravel()])
    for poly in polys:
        if len(poly) < 3:
            continue
        m |= Path(poly).contains_points(pts).reshape(X.shape)
    return m


def analyse(outer, holes, s, res, px=0.025):
    op = engine.loop_points(outer)
    xs = [p[0] for p in op]
    ys = [p[1] for p in op]
    x = np.arange(min(xs) - 0.2, max(xs) + 0.2, px)
    y = np.arange(min(ys) - 0.2, max(ys) + 0.2, px)
    X, Y = np.meshgrid(x, y)
    plate = _mask([op], X, Y)
    hole = _mask([engine.loop_points(h) for h in holes], X, Y)
    pocket = _mask(res.polys, X, Y)
    plate &= ~hole
    solid = plate & ~pocket
    d_pk = ndimage.distance_transform_edt(~pocket) * px
    d_out = ndimage.distance_transform_edt(plate | pocket) * px
    d_hole = ndimage.distance_transform_edt(~hole) * px
    slack = 0.25 * s.rib + 0.5 * s.corner_radius
    excess = (solid & (d_pk > s.rib * 0.5 + slack) & (d_out > s.border + slack)
              & (d_hole > s.boss + slack))
    # edge frame: just inside the frame there should be pocket, unless a rib
    # or a hole margin meets the frame there
    band = (d_out > s.border + px * 2) & (d_out <= s.border + px * 4) & plate
    near_rib = d_pk <= s.rib * 0.5 + s.corner_radius + px * 4
    gap = band & solid & ~(d_hole <= s.boss + s.corner_radius + px * 4)
    lab, n = ndimage.label(excess)
    blocks = []
    for i in range(1, n + 1):
        comp = lab == i
        area = comp.sum() * px * px
        if area < (s.rib * 0.5) ** 2:
            continue
        cy, cx = np.argwhere(comp).mean(axis=0)
        blocks.append((round(area, 3), (round(x[int(cx)], 2), round(y[int(cy)], 2))))
    gap_frac = (gap & ~near_rib).sum() / max(1, band.sum())
    return {'blocks': sorted(blocks, reverse=True), 'frame_gap': round(float(gap_frac), 4),
            'X': X, 'Y': Y, 'excess': excess, 'gap': gap & ~near_rib, 'plate': plate,
            'pocket': pocket}


def main():
    plate = sys.argv[1] if len(sys.argv) > 1 else 'ftc'
    style = sys.argv[2] if len(sys.argv) > 2 else 'truss'
    outer, holes = PLATES[plate]()
    size = float(os.environ.get('SIZE', 3.0))
    s = engine.Settings(style=style, size=size, rib=float(os.environ.get('RIB', 0.4)), border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    res = engine.generate(outer, holes, s)
    a = analyse(outer, holes, s, res)
    print(style, 'pockets', len(res.pockets), 'time %.2f' % res.seconds,
          'frame gap', a['frame_gap'], 'blocks', len(a['blocks']), a['blocks'][:8])
    if len(sys.argv) > 3:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        img = np.zeros(a['X'].shape + (3,))
        img[a['plate']] = (0.55, 0.57, 0.62)
        img[a['pocket']] = (0.08, 0.1, 0.14)
        img[a['excess']] = (1.0, 0.3, 0.2)
        img[a['gap']] = (1.0, 0.85, 0.1)
        fig = plt.figure(figsize=(14, 9))
        plt.imshow(img, origin='lower', extent=(a['X'][0, 0], a['X'][0, -1], a['Y'][0, 0], a['Y'][-1, 0]))
        plt.title('%s %s: red = solid block, yellow = frame gap' % (plate, style))
        fig.savefig(sys.argv[3], dpi=110, bbox_inches='tight')


if __name__ == '__main__':
    main()
