"""Two-pulley belt drives: length, centre distance and the belt outline
(millimetres). Pulley 1 is at the origin, pulley 2 at (C, 0).

The belt path is the pitch line: two pitch-circle arcs joined by the outer
common tangents. Its length is exact (2 C cos(phi) + R1 (pi + 2 phi) +
R2 (pi - 2 phi), phi = asin((R1 - R2) / C)), so a belt of N teeth fits at
exactly one centre distance.
"""

import math

from . import shapes as S
from . import timing as TM


def path_length(R1, R2, C):
    phi = math.asin(max(-1.0, min(1.0, (R1 - R2) / C)))
    return 2 * C * math.cos(phi) + R1 * (math.pi + 2 * phi) + R2 * (math.pi - 2 * phi)


def center_for_length(R1, R2, L):
    """Centre distance at which the pitch path is L long (None if L is too
    short for the two pulleys)."""
    lo = abs(R1 - R2) + 1e-9
    hi = L / 2.0
    if path_length(R1, R2, max(lo, 1e-9)) > L:
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if path_length(R1, R2, mid) < L:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def belt_center(prof, n1, n2, belt_teeth):
    R1, R2 = TM.pitch_radius(prof, n1), TM.pitch_radius(prof, n2)
    return center_for_length(R1, R2, belt_teeth * prof.pitch)


def belt_teeth_for(prof, n1, n2, center):
    """Exact (fractional) belt tooth count for a centre distance."""
    R1, R2 = TM.pitch_radius(prof, n1), TM.pitch_radius(prof, n2)
    return path_length(R1, R2, center) / prof.pitch


def min_center(prof, n1, n2, margin=1.0):
    """Closest the pulleys can be (outer diameters plus belt and margin)."""
    return (TM.outer_radius(prof, n1) + TM.outer_radius(prof, n2)
            + 2 * prof.thickness + margin)


class Path(object):
    """The path at offset d from the pitch line (d > 0 = away from the
    pulley centres), as four segments travelled counter-clockwise:
    arc on pulley 2, upper straight, arc on pulley 1, lower straight."""

    def __init__(self, R1, R2, C, d=0.0):
        self.R1, self.R2, self.C, self.d = R1 + d, R2 + d, C, d
        self.phi = math.asin((R1 - R2) / C)
        ph = self.phi
        self.n_up = (math.sin(ph), math.cos(ph))
        self.n_dn = (math.sin(ph), -math.cos(ph))
        self.c1, self.c2 = (0.0, 0.0), (C, 0.0)
        a_dn = math.atan2(self.n_dn[1], self.n_dn[0])
        a_up = math.atan2(self.n_up[1], self.n_up[0])
        self.segs = []
        sw2 = math.pi - 2 * ph
        sw1 = math.pi + 2 * ph
        self.segs.append(('arc', self.c2, self.R2, a_dn, sw2))
        p = (self.c2[0] + self.R2 * self.n_up[0], self.R2 * self.n_up[1])
        q = (self.R1 * self.n_up[0], self.R1 * self.n_up[1])
        self.segs.append(('line', p, q))
        self.segs.append(('arc', self.c1, self.R1, a_up, sw1))
        p = (self.R1 * self.n_dn[0], self.R1 * self.n_dn[1])
        q = (self.c2[0] + self.R2 * self.n_dn[0], self.R2 * self.n_dn[1])
        self.segs.append(('line', p, q))
        self.lengths = [self._len(s) for s in self.segs]
        self.length = sum(self.lengths)

    @staticmethod
    def _len(s):
        if s[0] == 'arc':
            return abs(s[2] * s[4])
        return S.dist(s[1], s[2])

    def loop(self):
        out = []
        for s in self.segs:
            if s[0] == 'arc':
                out.append(S.Arc(s[1], s[2], s[3], s[4]))
            else:
                out.append(S.Line(s[1], s[2]))
        return out

    def at(self, i, t):
        """Point, unit tangent (direction of travel) and outward normal at
        fraction t of segment i."""
        s = self.segs[i]
        if s[0] == 'arc':
            a = s[3] + s[4] * t
            n = (math.cos(a), math.sin(a))
            p = (s[1][0] + s[2] * n[0], s[1][1] + s[2] * n[1])
            return p, (-n[1], n[0]), n
        p = (s[1][0] + (s[2][0] - s[1][0]) * t, s[1][1] + (s[2][1] - s[1][1]) * t)
        L = self._len(s)
        tg = ((s[2][0] - s[1][0]) / L, (s[2][1] - s[1][1]) / L)
        return p, tg, (tg[1], -tg[0])


def _tooth_outline(prof):
    """Belt tooth in local coordinates (u along the belt, v from the land
    into the pulley), from the land on one side to the land on the other,
    plus the half width it takes on the land."""
    rt, h, f, rf = prof.tip_r, prof.height, prof.flank, prof.fillet
    vc = h - rt
    pts = []
    # right side, then mirrored
    n = (math.cos(f), math.sin(f))            # outward normal of the right flank
    d = (math.sin(f), -math.cos(f))           # down the right flank
    T = (rt * n[0], vc + rt * n[1])
    # fillet centre: flank offset by rf outward, at v = rf
    P = (T[0] + rf * n[0], T[1] + rf * n[1])
    t = (rf - P[1]) / d[1] if abs(d[1]) > 1e-12 else 0.0
    if t < 0:
        # no straight flank: the fillet joins the tip circle directly
        dv = vc - rf
        du = math.sqrt(max(0.0, (rt + rf) ** 2 - dv * dv))
        C = (du, rf)
        k = rt / (rt + rf)
        T = (C[0] * k, vc + (C[1] - vc) * k)
        F1 = T
    else:
        C = (P[0] + t * d[0], P[1] + t * d[1])
        F1 = (C[0] - rf * n[0], C[1] - rf * n[1])
    F2 = (C[0], 0.0)
    right = []
    # tip: from the top (0, h) to T
    a_top = math.pi / 2
    a_T = math.atan2(T[1] - vc, T[0])
    for i in range(1, 7):
        a = a_top + (a_T - a_top) * i / 6.0
        right.append((rt * math.cos(a), vc + rt * math.sin(a)))
    if S.dist(F1, T) > 1e-9:
        right.append(F1)
    a1 = math.atan2(F1[1] - C[1], F1[0] - C[0])
    a2 = -math.pi / 2
    sw = (a2 - a1)
    while sw > 0:
        sw -= 2 * math.pi
    while sw < -2 * math.pi:
        sw += 2 * math.pi
    # the fillet curves from the flank down onto the land, turning away from
    # the tooth (clockwise about its centre seen in u-v)
    if sw < -math.pi:
        sw += 2 * math.pi
    for i in range(1, 5):
        a = a1 + sw * i / 4.0
        right.append((C[0] + rf * math.cos(a), C[1] + rf * math.sin(a)))
    right[-1] = F2
    left = [(-p[0], p[1]) for p in reversed(right)]
    pts = left + [(0.0, h)] + right
    return pts, F2[0]


def belt_loops(prof, n1, n2, belt_teeth, teeth=True, phase=0.0):
    """Outer and inner loops of the belt, and the pulley phases (angles of
    a groove centre on each pulley) that make the teeth line up.

    ``phase`` shifts the teeth along the belt (in pitches)."""
    R1, R2 = TM.pitch_radius(prof, n1), TM.pitch_radius(prof, n2)
    C = center_for_length(R1, R2, belt_teeth * prof.pitch)
    if C is None:
        raise ValueError('That belt is too short for these pulleys.')
    back = prof.thickness - prof.height - prof.pld
    outer = Path(R1, R2, C, back).loop()
    land = Path(R1, R2, C, -prof.pld)
    pitch = Path(R1, R2, C, 0.0)
    # tooth centres: every pitch along the pitch path
    cum = [0.0]
    for L in pitch.lengths:
        cum.append(cum[-1] + L)

    def where(s):
        s = s % pitch.length
        for i in range(4):
            if s <= cum[i + 1] + 1e-12:
                L = pitch.lengths[i]
                return i, (s - cum[i]) / L if L > 0 else 0.0
        return 3, 1.0
    p = prof.pitch
    centres = [(k + phase) * p for k in range(belt_teeth)]
    # pulley phases from the first tooth on each arc
    ph1 = ph2 = 0.0
    for s in centres:
        i, t = where(s)
        if i == 0:
            seg = pitch.segs[0]
            ph2 = seg[3] + seg[4] * t
            break
    for s in centres:
        i, t = where(s)
        if i == 2:
            seg = pitch.segs[2]
            ph1 = seg[3] + seg[4] * t
            break
    if not teeth:
        return outer, land.loop(), C, ph1, ph2
    tooth, half = _tooth_outline(prof)
    lcum = [0.0]
    for L in land.lengths:
        lcum.append(lcum[-1] + L)

    def land_pos(s):
        i, t = where(s)
        return lcum[i] + t * land.lengths[i], i

    def land_at(sig):
        sig = sig % land.length
        for i in range(4):
            if sig <= lcum[i + 1] + 1e-12:
                L = land.lengths[i]
                return land.at(i, (sig - lcum[i]) / L if L > 0 else 0.0)
        return land.at(3, 1.0)

    def place(sig, u, v):
        pt, tg, nrm = land_at(sig + u)
        return (pt[0] - v * nrm[0], pt[1] - v * nrm[1])
    inner = []
    sigs = [land_pos(s)[0] for s in centres]
    nT = len(sigs)
    for k in range(nT):
        a = sigs[k]
        b = sigs[(k + 1) % nT]
        if b <= a:
            b += land.length
        pts = []
        # half land before the tooth (from the midpoint of the previous gap)
        prev = sigs[k - 1]
        if prev >= a:
            prev -= land.length
        m0 = 0.5 * (prev + a)
        g0 = a - half
        nseg = 3
        for j in range(nseg):
            sg = m0 + (g0 - m0) * j / float(nseg)
            pt, _tg, _n = land_at(sg)
            pts.append(pt)
        for (u, v) in tooth:
            pts.append(place(a, u, v))
        g1 = a + half
        m1 = 0.5 * (a + b)
        for j in range(1, nseg + 1):
            sg = g1 + (m1 - g1) * j / float(nseg)
            pt, _tg, _n = land_at(sg)
            pts.append(pt)
        inner.append(S.Spline(pts))
    for i, pc in enumerate(inner):
        pc.pts[-1] = inner[(i + 1) % len(inner)].pts[0]
    return outer, inner, C, ph1, ph2
