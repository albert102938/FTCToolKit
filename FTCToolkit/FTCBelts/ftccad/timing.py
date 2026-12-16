"""Timing belt pulleys: GT2, GT3 and HTD 5M (millimetres).

Each groove is built from arcs and lines: a round bottom (the belt tooth
tip), two flanks that open slightly towards the outside, and fillets onto
the pulley's outer diameter. The sizes follow the published belt tooth
dimensions (pitch, pitch line offset, tooth height, tip radius); the flank
angle and fillets are close approximations, so print a test pulley first
and adjust ``clearance`` if the belt is tight or loose.
"""

import math

from . import shapes as S


class Profile(object):
    def __init__(self, key, label, pitch, pld, height, tip_r, flank_deg, fillet, thickness,
                 widths):
        self.key, self.label = key, label
        self.pitch = pitch            # belt pitch
        self.pld = pld                # pitch line to tooth land (belt) / OD (pulley)
        self.height = height          # belt tooth height
        self.tip_r = tip_r            # radius of the belt tooth tip
        self.flank = math.radians(flank_deg)  # flank opening from the groove axis
        self.fillet = fillet          # land fillet radius
        self.thickness = thickness    # total belt thickness (back + tooth)
        self.widths = widths          # common belt widths


PROFILES = [
    Profile('gt2', 'GT2 (2 mm)', 2.0, 0.254, 0.75, 0.555, 10.0, 0.15, 1.38, (6.0, 9.0)),
    Profile('gt3', 'GT3 (3 mm)', 3.0, 0.381, 1.14, 0.85, 10.0, 0.25, 2.41, (9.0, 15.0)),
    Profile('htd5', 'HTD 5M (5 mm)', 5.0, 0.5715, 2.06, 1.525, 3.0, 0.43, 3.6, (9.0, 15.0)),
]
BY_KEY = dict((p.key, p) for p in PROFILES)


def pitch_radius(prof, teeth):
    return teeth * prof.pitch / (2 * math.pi)


def outer_radius(prof, teeth):
    return pitch_radius(prof, teeth) - prof.pld


def _groove(prof, teeth, clearance):
    """One groove centred on the +x axis, as pieces from its lower land
    fillet to its upper one, plus the angles where it leaves the OD."""
    R = outer_radius(prof, teeth)
    rt = prof.tip_r + clearance
    h = prof.height + clearance
    f = prof.flank
    rf = prof.fillet
    cx = R - h + rt                 # centre of the round bottom (on the x axis)
    # upper flank: tangent to the bottom circle, direction (cos f, sin f)
    n = (-math.sin(f), math.cos(f))
    T = (cx + rt * n[0], rt * n[1])
    d = (math.cos(f), math.sin(f))
    # fillet centre: on the flank offset by rf into the material, at R - rf
    P = (T[0] + rf * n[0], T[1] + rf * n[1])
    Rc = R - rf
    # |P + t d| = Rc
    b = P[0] * d[0] + P[1] * d[1]
    c = P[0] ** 2 + P[1] ** 2 - Rc * Rc
    t = -b + math.sqrt(max(0.0, b * b - c))
    C = (P[0] + t * d[0], P[1] + t * d[1])
    F1 = (C[0] - rf * n[0], C[1] - rf * n[1])          # fillet on the flank
    F2 = (C[0] * R / Rc, C[1] * R / Rc)                 # fillet on the OD
    if t < 0 or (F1[0] - T[0]) * d[0] + (F1[1] - T[1]) * d[1] < 0:
        # the round bottom reaches the OD before the flank starts (small
        # pulley): the fillet joins the bottom circle directly
        cands = S.circle_circle((0.0, 0.0), Rc, (cx, 0.0), rt + rf)
        C = max(cands, key=lambda q: q[1])
        k = rt / (rt + rf)
        T = (cx + (C[0] - cx) * k, C[1] * k)
        F1 = T
        F2 = (C[0] * R / Rc, C[1] * R / Rc)
    flank_up = S.Line(T, F1)
    fil_up = S.arc_from_to(C, rf, F1, F2, ccw=True)
    a_od = math.atan2(F2[1], F2[0])
    mirror = lambda p: (p[0], -p[1])
    Tm, F1m, F2m, Cm = mirror(T), mirror(F1), mirror(F2), mirror(C)
    fil_dn = S.arc_from_to(Cm, rf, F2m, F1m, ccw=True)
    flank_dn = S.Line(F1m, Tm)
    bottom = S.arc_from_to((cx, 0.0), rt, Tm, T, ccw=False)
    pieces = [fil_dn, flank_dn, bottom, flank_up, fil_up]
    return [p for p in pieces if not (p.kind == 'line' and S.dist(p.a, p.b) < 1e-9)], a_od


def pulley_profile(prof, teeth, clearance=0.0, phase=0.0):
    """Outline of the toothed part: grooves centred at phase + k*pitch angle."""
    R = outer_radius(prof, teeth)
    g, a_od = _groove(prof, teeth, clearance)
    step = 2 * math.pi / teeth
    loop = []
    for k in range(teeth):
        a = phase + k * step
        loop.extend(S.rotate_loop(g, a))
        land = step - 2 * a_od
        if land > 1e-9:
            loop.append(S.Arc((0.0, 0.0), R, a + a_od, land))
    return loop


def check(prof, teeth, clearance=0.0):
    msgs = []
    if teeth < 8:
        msgs.append('Use at least 8 teeth (10+ for %s): the belt wears fast on tiny pulleys.'
                    % prof.label.split(' ')[0])
    _g, a_od = _groove(prof, teeth, clearance)
    if 2 * a_od >= 2 * math.pi / teeth:
        msgs.append('The grooves overlap: too few teeth or too much clearance.')
    return msgs
