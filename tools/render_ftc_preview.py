"""Overview picture of the FTC gear / pulley / belt / sprocket generators
(needs matplotlib): python3 tools/render_ftc_preview.py docs/ftc_tools.png"""

import math
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import matplotlib  # noqa: E402
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

from ftccad import bores as BO, drive as DR, gears as GR, shapes as S  # noqa: E402
from ftccad import sprockets as SP, timing as TM  # noqa: E402

BLUE, BLUE2, GREY, DARK = '#89cbfa', '#b2dfff', '#bbbbbb', '#3b4453'


def fill(ax, loop, holes=(), color=BLUE, dx=0.0, rot=0.0, lw=0.5):
    def tr(pts):
        pts = [S.rot(p, rot) for p in pts]
        return [p[0] + dx for p in pts], [p[1] for p in pts]
    xs, ys = tr(S.loop_points(loop, 0.01))
    ax.fill(xs, ys, color=color, zorder=2)
    ax.plot(xs + xs[:1], ys + ys[:1], color='k', lw=lw, zorder=3)
    for h in holes:
        if h:
            hx, hy = tr(S.loop_points(h, 0.01))
            ax.fill(hx, hy, color='white', zorder=4)
            ax.plot(hx + hx[:1], hy + hy[:1], color='k', lw=lw, zorder=5)


def main(out):
    fig, axs = plt.subplots(2, 3, figsize=(21, 13))
    for ax in axs.flat:
        ax.set_aspect('equal')
        ax.axis('off')
    # gears: a 12 / 30 pair, module 1, hex bores
    g1, g2 = GR.Gear(12, 1.0, backlash=0.1), GR.Gear(30, 1.0, backlash=0.1)
    a = GR.center_distance(g1, g2)
    ax = axs[0, 0]
    fill(ax, g1.profile(), [BO.bore_loop('hex', 5, clearance=0.1)])
    fill(ax, g2.profile(), [BO.bore_loop('rhex', 8, 8.8, 0.1)], BLUE2, dx=a, rot=GR.mate_phase(g2))
    ax.set_title('Gears: 12T + 30T, module 1, centre distance %.1f mm\n'
                 '(12T: undercut root generated like a real cutter)' % a, fontsize=14)
    # helical: transverse profile plus how it turns over the face
    ax = axs[0, 1]
    g = GR.Gear(16, 1.0, helix=25)
    w = 10.0
    tw = g.lead_angle(w / 2)
    for k, (col, ang) in enumerate(((BLUE2, -tw), (BLUE, 0.0))):
        fill(ax, g.profile(), [BO.bore_loop('hex', 5, clearance=0.1)] if k else [], col, rot=ang)
    ax.set_title('Double helical 16T, 25°: the section turns %.1f° from the middle\n'
                 'to each face (light = face, dark = middle)' % math.degrees(tw), fontsize=14)
    # pulleys
    ax = axs[0, 2]
    x = 0.0
    for key, n in (('gt2', 20), ('gt3', 16), ('htd5', 14)):
        p = TM.BY_KEY[key]
        r = TM.outer_radius(p, n)
        x += r + 2
        fill(ax, TM.pulley_profile(p, n), [BO.bore_loop('hex', 5, clearance=0.1)], dx=x)
        ax.text(x, -r - 4, '%s %dT\nOD %.2f' % (p.label.split(' (')[0], n, 2 * r), ha='center', fontsize=12)
        x += r + 2
    ax.set_title('Pulleys: GT2, GT3, HTD 5M', fontsize=14)
    # belt drive
    ax = axs[1, 0]
    p = TM.BY_KEY['gt2']
    outer, inner, C, ph1, ph2 = DR.belt_loops(p, 20, 36, 90)
    for n, ph, cx in ((20, ph1, 0.0), (36, ph2, C)):
        fill(ax, TM.pulley_profile(p, n, 0.0, ph), [BO.bore_loop('hex', 5, clearance=0.1)], dx=cx, lw=0.3)
    po = S.loop_points(outer, 0.01)
    pi = S.loop_points(inner, 0.01)
    ax.fill([q[0] for q in po], [q[1] for q in po], color=DARK, zorder=6)
    ax.fill([q[0] for q in pi], [q[1] for q in pi], color='white', zorder=6)
    for n, ph, cx in ((20, ph1, 0.0), (36, ph2, C)):
        pts = S.loop_points(TM.pulley_profile(p, n, 0.0, ph), 0.01)
        ax.fill([q[0] + cx for q in pts], [q[1] for q in pts], color=BLUE, zorder=7)
    ax.set_title('Belt: GT2 90T on 20T + 36T, centre distance %.3f mm' % C, fontsize=14)
    # zoom of the belt teeth
    ax = axs[1, 1]
    for n, ph, cx in ((20, ph1, 0.0),):
        pts = S.loop_points(TM.pulley_profile(p, n, 0.0, ph), 0.005)
        ax.fill([q[0] + cx for q in pts], [q[1] for q in pts], color=BLUE, zorder=2)
    ax.fill([q[0] for q in po], [q[1] for q in po], color=DARK, zorder=3)
    ax.fill([q[0] for q in pi], [q[1] for q in pi], color='white', zorder=3)
    pts = S.loop_points(TM.pulley_profile(p, 20, 0.0, ph1), 0.005)
    ax.fill([q[0] for q in pts], [q[1] for q in pts], color=BLUE, zorder=4)
    ax.set_xlim(-2, 9)
    ax.set_ylim(2, 9)
    ax.set_title('Belt teeth sit in the pulley grooves (zoom)', fontsize=14)
    # sprockets with the chain path and rollers
    ax = axs[1, 2]
    ch = SP.BY_KEY['25']
    n1, n2, links = 12, 24, 40
    C = SP.center_for_links(ch, n1, n2, links)
    fill(ax, SP.sprocket_profile(ch, n1, 0.05), [BO.bore_loop('hex', 5, clearance=0.1)])
    fill(ax, SP.sprocket_profile(ch, n2, 0.05), [BO.bore_loop('hex', 5, clearance=0.1)], dx=C, rot=math.pi)
    path = S.loop_points(DR.Path(SP.pitch_radius(ch, n1), SP.pitch_radius(ch, n2), C).loop(), 0.01)
    ax.plot([q[0] for q in path] + [path[0][0]], [q[1] for q in path] + [path[0][1]], 'r--', lw=0.8, zorder=6)
    for n, cx, rot in ((n1, 0.0, 0.0), (n2, C, math.pi)):
        for k in range(n):
            c = S.polar(SP.pitch_radius(ch, n), rot + 2 * math.pi * k / n)
            ax.add_patch(plt.Circle((c[0] + cx, c[1]), ch.roller / 2, fill=False, color='r', lw=0.6, zorder=7))
    ax.set_title('#25 sprockets 12T + 24T, %d links: centre distance %.2f mm' % (links, C), fontsize=14)
    fig.tight_layout()
    fig.savefig(out, dpi=60)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'docs', 'ftc_tools.png'))
