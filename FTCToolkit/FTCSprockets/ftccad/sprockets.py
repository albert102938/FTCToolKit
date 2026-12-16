"""Roller chain sprockets (ANSI tooth form, millimetres).

Every roller seat is an arc a little larger than the roller (ANSI: seat
diameter 1.005 Dr + 0.003 in); each tooth flank is an arc centred on the
neighbouring roller, so it runs tangent into the seat; the tips are cut at
the ANSI outside diameter P (0.6 + cot(180/N)).
"""

import math

from . import shapes as S


class Chain(object):
    def __init__(self, key, label, pitch, roller, width, inner, pin, plate_t, plate_h,
                 plastic=False):
        self.key, self.label = key, label
        self.pitch = pitch      # chain pitch
        self.roller = roller    # roller diameter
        self.width = width      # suggested sprocket tooth width
        self.inner = inner      # width between the inner plates (roller length)
        self.pin = pin          # pin diameter
        self.plate_t = plate_t  # link plate thickness
        self.plate_h = plate_h  # link plate height
        self.plastic = plastic  # moulded plastic chain (thicker, taller plates)

    @property
    def short(self):
        return self.label.split(' (')[0]


# goBILDA uses 8 mm pitch chain (ISO 05B): steel (3308 series) and moulded
# plastic (3309 series), both on the same sprockets. Steel sizes are ISO 606
# 05B. The plastic chain follows goBILDA's link drawing: 6.5 mm tall plates,
# 9 mm wide overall, Ø3 mm pins, a Ø5 mm roller, and every link the same
# cranked shape (see plastic_link). #25 is what ServoCity uses; #35 for
# heavier drives.
CHAINS = [
    Chain('05b', '8 mm goBILDA steel (05B)', 8.0, 5.0, 2.6, 3.0, 2.31, 0.8, 7.1),
    Chain('05bp', '8 mm goBILDA plastic (3309)', 8.0, 5.0, 2.6, 3.1, 3.0, 1.45, 6.5, plastic=True),
    Chain('25', '#25 (1/4 in, ServoCity)', 6.35, 3.30, 2.8, 3.18, 2.31, 0.76, 5.9),
    Chain('35', '#35 (3/8 in)', 9.525, 5.08, 4.3, 4.77, 3.58, 1.27, 9.0),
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


# -- tooth side profile ---------------------------------------------------------
def tooth_chamfer(chain, teeth, thickness):
    """The ANSI tooth side profile: each face of the teeth is rounded off
    towards the tip by an arc of radius Rc = P (in a plane through the axis),
    so the tip is narrower than the plate by ``g`` on each side and the chain
    slides onto the teeth. Returns (r_start, r_tip, g, Rc): the arc leaves the
    flat face at radius r_start and reaches the outside radius g in from the
    face. None when the plate is too thin for it."""
    P = chain.pitch
    g = min(0.1 * P, 0.3 * thickness)
    if g <= 0.05:
        return None
    Rc = P
    Ro = outer_radius(chain, teeth)
    run = math.sqrt(2 * Rc * g - g * g)
    return Ro - run, Ro, g, Rc


def chamfer_section(chain, teeth, thickness, top=True):
    """The ring cut away by the tooth side profile on one face, as a closed
    loop in the (radius, z) plane, z = 0 on the bottom face. Revolved about
    the axis it trims every tooth at once."""
    c = tooth_chamfer(chain, teeth, thickness)
    if c is None:
        return None
    r0, Ro, g, Rc = c
    over = 1.0
    if top:
        z = thickness
        cen = (r0, z - Rc)
        p0, p1 = (r0, z), (Ro, z - g)
        arc = S.arc_from_to(cen, Rc, p0, p1, ccw=False)
        return [arc, S.Line(p1, (Ro + over, z - g)), S.Line((Ro + over, z - g), (Ro + over, z + over)),
                S.Line((Ro + over, z + over), (r0, z + over)), S.Line((r0, z + over), p0)]
    cen = (r0, Rc)
    p0, p1 = (r0, 0.0), (Ro, g)
    return [S.Line(p0, (r0, -over)), S.Line((r0, -over), (Ro + over, -over)),
            S.Line((Ro + over, -over), (Ro + over, g)), S.Line((Ro + over, g), p1),
            S.arc_from_to(cen, Rc, p1, p0, ccw=False)]


# -- chain around two sprockets -------------------------------------------------
def chain_layout(chain, n1, n2, links):
    """A tight chain of ``links`` pitches around sprocket 1 (at the origin)
    and sprocket 2 (on +x): every roller sits in a seat of a sprocket or on a
    straight span, and every link is exactly one pitch long.

    The chain is laid out symmetric about the line of centres: w1 links wrap
    sprocket 1, w2 wrap sprocket 2 and k run straight on each side
    (w1 + w2 + 2k = links); the centre distance then follows from the span
    length k * P. Of the splits that give a real chain the one whose spans
    best rest on both sprockets (no seat beyond the span line) is used.

    Returns (C, phase1, phase2, rollers): the centre distance, the turn of
    each sprocket (its profile has a seat on +x) and the roller centres in
    order around the chain (counter-clockwise), or None if nothing fits."""
    P = chain.pitch
    R1, R2 = pitch_radius(chain, n1), pitch_radius(chain, n2)
    s1, s2 = 2 * math.pi / n1, 2 * math.pi / n2
    best = None
    for w1 in range(1, n1):
        for w2 in range(1, n2):
            rest = links - w1 - w2
            if rest < 2 or rest % 2:
                continue
            k = rest // 2
            a = math.pi - w1 * s1 / 2.0          # top roller of sprocket 1
            b = w2 * s2 / 2.0                   # top roller of sprocket 2
            A = (R1 * math.cos(a), R1 * math.sin(a))
            dy = R2 * math.sin(b) - A[1]
            L = k * P
            if L * L <= dy * dy:
                continue
            C = A[0] - R2 * math.cos(b) + math.sqrt(L * L - dy * dy)
            if C < R1 + R2 + 0.2 * P:
                continue
            B = (C + R2 * math.cos(b), R2 * math.sin(b))
            # how far a seat of either sprocket pokes past the upper span line
            ux, uy = (A[0] - B[0]) / L, (A[1] - B[1]) / L
            nx, ny = uy, -ux                    # up, away from the sprockets

            def poke(cx, R, ang0, step, n):
                worst = 0.0
                for j in range(n):
                    q = (cx + R * math.cos(ang0 + j * step), R * math.sin(ang0 + j * step))
                    worst = max(worst, (q[0] - B[0]) * nx + (q[1] - B[1]) * ny)
                return worst
            score = max(poke(0.0, R1, a, s1, n1), poke(C, R2, b, s2, n2))
            if best is None or score < best[0] - 1e-9:
                best = (score, w1, w2, k, a, b, C)
    if best is None:
        return None
    _sc, w1, w2, k, a, b, C = best
    A = (R1 * math.cos(a), R1 * math.sin(a))
    B = (C + R2 * math.cos(b), R2 * math.sin(b))
    rollers = []
    for j in range(w1):                         # round sprocket 1, top to bottom
        rollers.append(S.polar(R1, a + j * s1))
    A2 = (A[0], -A[1])
    B2 = (B[0], -B[1])
    for j in range(k):                          # lower span, left to right
        t = j / float(k)
        rollers.append((A2[0] + (B2[0] - A2[0]) * t, A2[1] + (B2[1] - A2[1]) * t))
    for j in range(w2):                         # round sprocket 2, bottom to top
        q = S.polar(R2, -b + j * s2)
        rollers.append((C + q[0], q[1]))
    for j in range(k):                          # upper span, right to left
        t = j / float(k)
        rollers.append((B[0] + (A[0] - B[0]) * t, B[1] + (A[1] - B[1]) * t))
    return C, a, b, rollers


def link_plate(chain, c1, c2, height=None, waist=0.39):
    """Outline of a link plate joining roller centres c1 and c2: round ends
    and a waist, like a real chain plate (counter-clockwise)."""
    h = height or chain.plate_h
    re = h / 2.0
    hw = waist * h                              # half height at the waist
    d = S.dist(c1, c2)
    ux, uy = (c2[0] - c1[0]) / d, (c2[1] - c1[1]) / d
    nx, ny = -uy, ux
    m = ((c1[0] + c2[0]) / 2.0, (c1[1] + c2[1]) / 2.0)
    Rw = ((d / 2.0) ** 2 + hw * hw - re * re) / (2 * (re - hw))
    wt = (m[0] + nx * (hw + Rw), m[1] + ny * (hw + Rw))
    wb = (m[0] - nx * (hw + Rw), m[1] - ny * (hw + Rw))

    def touch(w, c):
        L = S.dist(w, c)
        return (w[0] + (c[0] - w[0]) * Rw / L, w[1] + (c[1] - w[1]) * Rw / L)
    t1t, t2t = touch(wt, c1), touch(wt, c2)
    t1b, t2b = touch(wb, c1), touch(wb, c2)
    return [S.arc_from_to(c2, re, t2b, t2t, ccw=True),
            S.arc_from_to(wt, Rw, t2t, t1t, ccw=False),
            S.arc_from_to(c1, re, t1t, t1b, ccw=True),
            S.arc_from_to(wb, Rw, t1b, t2b, ccw=False)]


# ---------------------------------------------------------------------------
# goBILDA plastic chain: every link is one moulded piece. Its narrow end holds
# the roller between two plates with a pin sticking out of each; the plates
# then step outwards (a Z-shaped joggle) into the wide end, which wraps round
# the next link's narrow end and takes its pins. Overall width 9 mm.
PLASTIC_WIDTH = 9.0
PLASTIC_GAP = 0.1      # between a narrow end and the wide end round it
PLASTIC_PIN_CLEAR = 0.1   # pin to hole, each side: every link its own body


def plastic_layers(chain):
    """Heights (mm, from the chain's centre plane, upper side; the lower side
    mirrors it) of the parts of a plastic link: roller, narrow plate, joggle,
    wide plate and pin, each as (z0, z1). The joggle spans both plates'
    heights and the wide plate reaches back over it, so the pieces of one
    link overlap and join into one solid."""
    zi = chain.inner / 2.0                  # roller ends / narrow plate inside
    zn = zi + chain.plate_t                 # narrow plate outside
    zo = PLASTIC_WIDTH / 2.0                # wide plate outside
    return {'roller': (-zi, zi), 'narrow': (zi, zn), 'joggle': (zi, zo),
            'wide': (zn + PLASTIC_GAP, zo), 'pin': (-zo, zo)}


def plastic_link(chain, c1, c2):
    """Plan outlines of one plastic link from roller c1 (its narrow end) to
    roller c2 (its wide end): (narrow, joggle, wide). The narrow plate runs
    from round c1 to the joggle, the joggle is the step across the plate,
    the wide plate runs from the joggle's outer step to round c2, where
    plastic_hole goes through it. The joggle sits just
    clear of the round ends of the links on either side, so neighbouring
    links never overlap however far the chain bends."""
    h = chain.plate_h / 2.0
    d = S.dist(c1, c2)
    xo, xi = h + PLASTIC_GAP, d - h - PLASTIC_GAP   # outer and inner step
    ux, uy = (c2[0] - c1[0]) / d, (c2[1] - c1[1]) / d

    def at(x, y):
        return (c1[0] + ux * x - uy * y, c1[1] + uy * x + ux * y)

    def box(x0, x1):
        a, b, c, e = at(x0, -h), at(x1, -h), at(x1, h), at(x0, h)
        return [S.Line(a, b), S.Line(b, c), S.Line(c, e), S.Line(e, a)]
    narrow = [S.Line(at(0, -h), at(xi, -h)), S.Line(at(xi, -h), at(xi, h)),
              S.Line(at(xi, h), at(0, h)),
              S.arc_from_to(c1, h, at(0, h), at(0, -h), ccw=True)]
    joggle = box(xo, xi)
    wide = [S.Line(at(xo, -h), at(d, -h)),
            S.arc_from_to(c2, h, at(d, -h), at(d, h), ccw=True),
            S.Line(at(d, h), at(xo, h)), S.Line(at(xo, h), at(xo, -h))]
    return narrow, joggle, wide


def plastic_pin(chain):
    """Diameter of a plastic link's pins: a little under its holes
    (chain.pin), so the next link turns freely on them."""
    return chain.pin - 2 * PLASTIC_PIN_CLEAR
