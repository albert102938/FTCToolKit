"""Replay a run from AutoPocket/last_plate.json (written on every Pocket).

    python3 replay.py path/to/last_plate.json [out.png] [key=value ...]

Prints the pockets, dropped pieces and their reasons, the frame and hole
checks, and renders the result."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'AutoPocket'))

from pocketing import engine  # noqa: E402
import frame_check as F  # noqa: E402


def main():
    outer, holes, keepouts, s = engine.load_case(sys.argv[1])
    out = None
    for a in sys.argv[2:]:
        if '=' in a:
            k, v = a.split('=', 1)
            cur = getattr(s, k)
            setattr(s, k, (v == '1') if isinstance(cur, bool) else type(cur)(v))
        else:
            out = a
    print('settings', s.__dict__)
    res = engine.generate(outer, holes, s, keepouts)
    print('pockets %d  dropped %d %s  %.2fs' % (len(res.pockets), res.dropped, res.reasons, res.seconds))
    print('frame runs', F.frame_runs(outer, holes, s, res))
    print('weak holes', F.weak_holes(holes, s, res))
    if out:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(16, 10))
        ax.set_aspect('equal')
        ax.fill(*zip(*engine.loop_points(outer)), color='#8a8f99')
        for h in list(holes) + list(keepouts):
            ax.fill(*zip(*engine.loop_points(h)), color='white')
        for p in res.polys:
            ax.fill(*zip(*p), color='#0b1a22')
        fig.savefig(out, dpi=70, bbox_inches='tight')


if __name__ == '__main__':
    main()
