"""Involute spur and helical gear profiles (millimetres).

The tooth flank is generated the way a gear is cut: a basic rack (ISO 53
style, straight flanks at the pressure angle, rounded tip) rolls on the
pitch circle, and the tooth is what the rack never touches. That gives the
exact involute plus the real root fillet, and the undercut of small gears,
without special cases. For helical gears everything is done in the
transverse plane (transverse module and pressure angle).
"""

import math

from . import shapes as S


class Gear(object):
    """One gear. ``helix`` is in degrees (0 = spur); ``shift`` is the profile
    shift coefficient x; ``backlash`` is the circular backlash of a pair of
    these gears (each tooth is thinned by half of it)."""

    def __init__(self, teeth, module=1.0, pressure=20.0, helix=0.0, shift=0.0,
                 backlash=0.0, addendum=1.0, dedendum=1.25, tip_radius=0.38):
        self.z = int(teeth)
        self.m = float(module)
        self.alpha = math.radians(pressure)
        self.beta = math.radians(helix)
        self.x = float(shift)
        self.backlash = float(backlash)
        self.ha = float(addendum)
        self.hf = float(dedendum)
        self.rho_c = float(tip_radius)   # rack tip radius, x module

    # -- basic sizes -------------------------------------------------------
    @property
    def mt(self):
        return self.m / math.cos(self.beta)

    @property
    def alpha_t(self):
        return math.atan(math.tan(self.alpha) / math.cos(self.beta))

    @property
    def rp(self):
        return self.z * self.mt / 2.0

    @property
    def rb(self):
        return self.rp * math.cos(self.alpha_t)

    @property
    def ra(self):
        return self.rp + self.m * (self.ha + self.x)

    @property
    def rf(self):
        return self.rp - self.m * (self.hf - self.x)

    def lead_angle(self, length):
        """Rotation of the transverse profile over ``length`` of face width."""
        return length * math.tan(self.beta) / self.rp

    # -- the rack ------------------------------------------------------------
    def _rack(self):
        """Rack tooth, in rack coordinates: w = distance from the gear centre
        (the rack's reference line at rp + x m), u along the rack."""
        at = self.alpha_t
        w_ref = self.rp + self.x * self.m
        hw_ref = math.pi * self.mt / 4.0 + self.backlash / 4.0
        rf = self.rf
        ta = math.tan(at)

        def hw(w):
            return hw_ref + (w - w_ref) * ta
        # tip rounding: as big as asked, but it must fit on the tip
        rho = self.rho_c * self.m
        rho_max = hw(rf) / (1.0 / math.cos(at) - ta) if (1.0 / math.cos(at) - ta) > 0 else rho
        rho = max(0.0, min(rho, rho_max * 0.999))
        wc = rf + rho
        uc = hw(wc) - rho / math.cos(at)
        # tangent point of the tip circle on the flank
        nx, ny = -math.sin(at), math.cos(at)       # flank normal (pointing +u)
        wt, ut = wc + rho * nx, uc + rho * ny
        return dict(rf=rf, rho=rho, wc=wc, uc=uc, wt=wt, ut=ut, hw=hw, ta=ta)

    def _space_angle(self, r, rack, phis):
        """Upper edge (largest polar angle) of the tooth space centred on
        angle 0 at radius r: the most the rack ever cuts there."""
        best = -1e9
        for phi in phis:
            a = self._cut_angle(r, phi, rack)
            if a > best:
                best = a
        return best

    def _cut_angle(self, r, phi, k):
        """Largest gear-frame polar angle of the rack tooth (rack moved by phi)
        on the circle of radius r, or -inf if they don't meet."""
        sh = self.rp * phi
        best = -1e9
        rf, rho, wc, uc, wt = k['rf'], k['rho'], k['wc'], k['uc'], k['wt']
        # tip line w = rf, |u - sh| <= uc
        if r >= rf:
            u = math.sqrt(max(0.0, r * r - rf * rf))
            for uu in (u, -u):
                if abs(uu - sh) <= uc + 1e-12:
                    best = max(best, math.atan2(uu, rf))
        # tip roundings
        if rho > 0:
            for sgn in (1.0, -1.0):
                c = (wc, sh + sgn * uc)
                for p in S.circle_circle((0.0, 0.0), r, c, rho):
                    if p[0] <= wt + 1e-12 and sgn * (p[1] - sh) >= uc - 1e-12:
                        best = max(best, math.atan2(p[1], p[0]))
        # flanks u = sh +- hw(w), w >= wt: w^2 + (sh +- hw(w))^2 = r^2
        ta = k['ta']
        hw0 = k['hw'](0.0)
        for sgn in (1.0, -1.0):
            # u = sh + sgn*(hw0 + w ta) = A + B w
            A = sh + sgn * hw0
            B = sgn * ta
            qa = 1 + B * B
            qb = 2 * A * B
            qc = A * A - r * r
            disc = qb * qb - 4 * qa * qc
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            for w in ((-qb + sq) / (2 * qa), (-qb - sq) / (2 * qa)):
                if w >= wt - 1e-12:
                    best = max(best, math.atan2(A + B * w, w))
        return best - phi if best > -1e8 else -1e9

    def space_half_angles(self, n=28):
        """[(r, psi)] from the root to the tip: the tooth space centred on
        angle 0 spans -psi..psi at radius r."""
        rack = self._rack()
        rf, ra = self.rf, self.ra
        # where the rack is still in reach of the gear
        span = (ra + 2 * self.m) / max(self.rp, 1e-9)
        grid = [-span + 2 * span * i / 400.0 for i in range(401)]
        out = []
        for i in range(n + 1):
            t = i / float(n)
            t = t * t * (3 - 2 * t) * 0.35 + t * 0.65    # a bit denser at both ends
            r = rf + (ra - rf) * t
            r = max(r, rf * (1 + 1e-9))
            # coarse search, then golden section around the best
            vals = [self._cut_angle(r, p, rack) for p in grid]
            j = max(range(len(vals)), key=lambda q: vals[q])
            lo = grid[max(0, j - 1)]
            hi = grid[min(len(grid) - 1, j + 1)]
            g = (math.sqrt(5) - 1) / 2
            a, b = hi - g * (hi - lo), lo + g * (hi - lo)
            fa, fb = self._cut_angle(r, a, rack), self._cut_angle(r, b, rack)
            for _ in range(40):
                if fa > fb:
                    hi, b, fb = b, a, fa
                    a = hi - g * (hi - lo)
                    fa = self._cut_angle(r, a, rack)
                else:
                    lo, a, fa = a, b, fb
                    b = lo + g * (hi - lo)
                    fb = self._cut_angle(r, b, rack)
            out.append((r, max(vals[j], fa, fb)))
        return out

    def tooth_tip_half_angle(self):
        return math.pi / self.z - self.space_half_angles(n=2)[-1][1]

    def check(self):
        """Problems with this gear, as text (empty = fine)."""
        msgs = []
        if self.z < 4:
            msgs.append('A gear needs at least 4 teeth.')
        if self.rf <= 0.5 * self.m:
            msgs.append('The root circle is too small for this module and tooth count.')
        if self.z >= 4 and self.tooth_tip_half_angle() <= 0.02 / self.z:
            msgs.append('The teeth come to a point: use more teeth or a smaller profile shift.')
        zmin = round(2.0 / math.sin(self.alpha) ** 2 * math.cos(self.beta) ** 3)
        if self.z < zmin * (1 - self.x) - 1e-9:
            msgs.append('Fewer than %d teeth: the roots are undercut (weaker teeth). '
                        'A profile shift of %.2f avoids it.'
                        % (zmin, max(0.0, (zmin - self.z) / float(zmin))))
        return msgs

    # -- the outline -----------------------------------------------------------
    def profile(self, n=28):
        """The gear outline as a closed loop, with a tooth space centred on the
        +x axis (angle 0)."""
        half = self.space_half_angles(n)
        z = self.z
        pitch = 2 * math.pi / z
        rf, ra = half[0][0], half[-1][0]
        psi_f = half[0][1]
        psi_a = half[-1][1]
        if psi_a >= pitch / 2:        # pointed teeth: stop where they meet
            half = [h for h in half if h[1] < pitch / 2 - 1e-4]
            ra, psi_a = half[-1]
        loop = []
        for k in range(z):
            s = k * pitch
            if psi_f > 1e-9:
                loop.append(S.Arc((0.0, 0.0), rf, s - psi_f, 2 * psi_f))
            up = [S.polar(r, s + p) for r, p in half]
            loop.append(S.Spline(up))
            tip = pitch - 2 * psi_a
            if tip > 1e-9:
                loop.append(S.Arc((0.0, 0.0), ra, s + psi_a, tip))
            down = [S.polar(r, s + pitch - p) for r, p in reversed(half)]
            loop.append(S.Spline(down))
        # make the pieces meet exactly
        for i, pc in enumerate(loop):
            nxt = loop[(i + 1) % len(loop)]
            if pc.kind == 'spline':
                pc.pts[-1] = nxt.start
        return loop


def center_distance(g1, g2):
    """Working centre distance of two external gears (profile shift aware)."""
    a0 = g1.rp + g2.rp
    xs = g1.x + g2.x
    if abs(xs) < 1e-12:
        return a0
    at = g1.alpha_t

    def inv(a):
        return math.tan(a) - a
    target = 2 * math.tan(g1.alpha) * xs / (g1.z + g2.z) + inv(at)
    lo, hi = 1e-6, math.radians(80)
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if inv(mid) < target:
            lo = mid
        else:
            hi = mid
    aw = 0.5 * (lo + hi)
    return a0 * math.cos(at) / math.cos(aw)


def mate_phase(g2):
    """Rotation of gear 2 (built by ``profile``, space on +x) so that, placed
    on the +x side of gear 1 (also unrotated), a tooth of gear 2 points into
    gear 1's space on the line of centres."""
    return math.pi + math.pi / g2.z
