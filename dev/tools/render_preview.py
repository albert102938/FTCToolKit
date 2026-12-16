"""Render every pattern style on the sample plates to PNG (needs matplotlib).

    python dev/tools/render_preview.py [plate] [out_dir]
"""

import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path  # noqa: E402

from sample_plates import PLATES  # noqa: E402
from pocketing import engine, patterns  # noqa: E402
from pocketing.engine import loop_points  # noqa: E402


def draw(ax, outer, holes, res, title):
    verts = []
    codes = []

    def ring(pts):
        verts.extend(pts + [pts[0]])
        codes.extend([Path.MOVETO] + [Path.LINETO] * (len(pts) - 1) + [Path.CLOSEPOLY])

    ring(loop_points(outer))
    for h in holes:
        ring(loop_points(h))
    for poly in res.polys:
        ring(poly)
    ax.add_patch(PathPatch(Path(verts, codes), facecolor='#b8bcc4', edgecolor='#3a3f47', lw=0.4))
    ax.set_title(title, fontsize=9)
    ax.set_aspect('equal')
    ax.autoscale_view()
    ax.axis('off')


def main():
    plate = sys.argv[1] if len(sys.argv) > 1 else 'gearbox'
    out_dir = sys.argv[2] if len(sys.argv) > 2 else '.'
    outer, holes = PLATES[plate]()
    styles = [k for k, _ in patterns.STYLES]
    cols = 3
    rows = (len(styles) + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 4.2, rows * 4.2 * (0.55 if plate == 'rail' else 1.0)))
    size = {'gearbox': 1.8, 'rail': 2.6, 'round': 2.2, 'side': 2.4}.get(plate, 3.0)
    for ax, st in zip(axes.flat, styles):
        s = engine.Settings(style=st, size=size, rib=0.3, border=0.45, boss=0.3,
                            corner_radius=0.16, min_pocket=0.45)
        res = engine.generate(outer, holes, s)
        draw(ax, outer, holes, res, '%s  %d pockets  -%d%%  %.2fs  drop %d' % (
            st, len(res.pockets), round(res.removed_fraction * 100), res.seconds, res.dropped))
        for w in res.warnings:
            print(st, 'WARNING', w)
    for ax in list(axes.flat)[len(styles):]:
        ax.axis('off')
    fig.tight_layout()
    path = os.path.join(out_dir, 'preview_%s.png' % plate)
    fig.savefig(path, dpi=110)
    print('wrote', path)


if __name__ == '__main__':
    main()
