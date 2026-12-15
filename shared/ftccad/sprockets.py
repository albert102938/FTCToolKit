"""Roller chain sprockets (ANSI tooth form, millimetres).

Every roller seat is an arc a little larger than the roller (ANSI: seat
diameter 1.005 Dr + 0.003 in); each tooth flank is an arc centred on the
neighbouring roller, so it runs tangent into the seat; the tips are cut at
the ANSI outside diameter P (0.6 + cot(180/N)).
"""

import math

from . import shapes as S


class Chain(object):
    def __init__(self, key, label, pitch, roller, width):
        self.key, self.label = key, label
        self.pitch = pitch      # chain pitch
        self.roller = roller    # roller diameter
        self.width = width      # suggested sprocket tooth width


CHAINS = [
    Chain('25', '#25 (1/4 in)', 6.35, 3.30, 2.8),
    Chain('35', '#35 (3/8 in)', 9.525, 5.08, 4.3),
    Chain('05b', '05B (8 mm)', 8.0, 5.0, 2.6),
]
BY_KEY = dict((c.key, c) for c in CHAINS)


def pitch_radius(chain, teeth):
    return chain.pitch / (2 * math.sin(math.pi / teeth))


def outer_radius(chain, teeth):
    return 0.5 * chain.pitch * (0.6 + 1.0 / math.tan(math.pi / teeth))


def seat_radius(chain, clearance=0.0):
    return 0.5 * (1.005 * chain.roller + 0.0762) + clearance


def sprocket_profile(chain, teeth, clearance=0.0):
    """Outline with a roller seat centred on the +x axis."""
    N = teeth
    P = chain.pitch
    Rp = pitch_radius(chain, N)
    Ro = outer_radius(chain, N)
    Rs = seat_radius(chain, clearance)
    step = 2 * math.pi / N
    cen = [S.polar(Rp, k * step) for k in range(N)]

    def toward(a, b, d):
        L = S.dist(a, b)
        return (a[0] + (b[0] - a[0]) * d / L, a[1] + (b[1] - a[1]) * d / L)
    loop = []
    for k in range(N):
        c0, c1 = cen[k], cen[(k + 1) % N]
        cm = cen[k - 1]
        t_minus = toward(c0, cm, Rs)
        t_plus = toward(c0, c1, Rs)
        loop.append(S.short_arc(c0, Rs, t_minus, t_plus))          # seat
        # tooth between roller k and k+1
        mid_a = (k + 0.5) * step
        t_next = toward(c1, c0, Rs)
        rf = P - Rs
        x1 = [q for q in S.circle_circle(c1, rf, (0.0, 0.0), Ro)]
        x2 = [q for q in S.circle_circle(c0, rf, (0.0, 0.0), Ro)]
        x1 = min(x1, key=lambda q: S.dist(q, t_plus)) if x1 else None
        x2 = min(x2, key=lambda q: S.dist(q, t_next)) if x2 else None

        def ang(q):
            return (math.atan2(q[1], q[0]) - mid_a + math.pi) % (2 * math.pi) - math.pi
        if x1 is not None and x2 is not None and ang(x1) < -1e-6 and ang(x2) > 1e-6:
            loop.append(S.short_arc(c1, rf, t_plus, x1))
            loop.append(S.short_arc((0.0, 0.0), Ro, x1, x2))
            loop.append(S.short_arc(c0, rf, x2, t_next))
        else:
            # pointed tooth: the flanks meet below the outside diameter
            tip = max(S.circle_circle(c1, rf, c0, rf), key=lambda q: math.hypot(*q))
            loop.append(S.short_arc(c1, rf, t_plus, tip))
            loop.append(S.short_arc(c0, rf, tip, t_next))
    return loop


def chain_links(chain, n1, n2, center):
    """Chain length in pitches (not rounded) for two sprockets."""
    P = chain.pitch
    return (2 * center / P + (n1 + n2) / 2.0
            + P / center * ((n2 - n1) / (2 * math.pi)) ** 2)


def center_for_links(chain, n1, n2, links):
    lo, hi = max(pitch_radius(chain, n1) + pitch_radius(chain, n2), 1e-3), links * chain.pitch
    if chain_links(chain, n1, n2, lo) > links:
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if chain_links(chain, n1, n2, mid) < links:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def check(chain, teeth):
    msgs = []
    if teeth < 8:
        msgs.append('Use at least 8 teeth: small sprockets wear the chain fast and run rough.')
    return msgs
