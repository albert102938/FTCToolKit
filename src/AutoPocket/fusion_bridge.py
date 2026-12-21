"""Glue between Fusion 360 and the pure-Python pocket engine.

Speed matters in big designs, so:

* the plate outline is read straight from the B-Rep face (no sketch, no
  projection, nothing that triggers a recompute of the design);
* the live preview is drawn with custom graphics (just lines on screen);
* only when you press OK are the pockets drawn and cut, once;
* they are drawn in several small sketches, not one big one: the time
  Fusion takes to find a sketch's profiles grows much faster than its
  number of curves;
* each sketch is drawn with one SVG import, not one API call per curve;
* fastest of all, the cut needs no sketch: every pocket is built as a solid
  in memory (no design, no timeline, no screen), and one Combine cuts them
  all from the plate.
"""

import math
import os
import tempfile
import time
import traceback

import adsk.core
import adsk.fusion

from .pocketing import engine
from .pocketing import geom as G
from .pocketing.engine import Piece
from .pocketing.prims import Arc, Line, clean_loop

STROKE_TOL = 0.0005  # cm


# ---------------------------------------------------------------------------
# selection helpers
# ---------------------------------------------------------------------------

def is_planar(face):
    try:
        return face.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType
    except Exception:
        return False


def plate_face_from_selection(entity):
    """Accept a planar face, or a body (then use its largest planar face)."""
    face = adsk.fusion.BRepFace.cast(entity)
    if face:
        return face if is_planar(face) else None
    body = adsk.fusion.BRepBody.cast(entity)
    if body:
        best = None
        for f in body.faces:
            if is_planar(f) and (best is None or f.area > best.area):
                best = f
        return best
    return None


def native(entity):
    try:
        n = entity.nativeObject
        return n if n else entity
    except Exception:
        return entity


# ---------------------------------------------------------------------------
# coordinate frames
# ---------------------------------------------------------------------------

class Frame(object):
    """Orthonormal frame: local (x, y, z) <-> parent space."""

    def __init__(self, o, x, y, z):
        self.o = (o.x, o.y, o.z) if hasattr(o, 'x') else tuple(o)
        self.x = (x.x, x.y, x.z) if hasattr(x, 'x') else tuple(x)
        self.y = (y.x, y.y, y.z) if hasattr(y, 'x') else tuple(y)
        self.z = (z.x, z.y, z.z) if hasattr(z, 'x') else tuple(z)

    @staticmethod
    def identity():
        return Frame((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))

    @staticmethod
    def from_matrix(m):
        o, x, y, z = m.getAsCoordinateSystem()
        return Frame(o, x, y, z)

    def to_parent(self, p):
        x, y, z = p
        o, a, b, c = self.o, self.x, self.y, self.z
        return (o[0] + a[0] * x + b[0] * y + c[0] * z,
                o[1] + a[1] * x + b[1] * y + c[1] * z,
                o[2] + a[2] * x + b[2] * y + c[2] * z)

    def to_local(self, p):
        d = (p[0] - self.o[0], p[1] - self.o[1], p[2] - self.o[2])
        return (sum(d[i] * self.x[i] for i in range(3)),
                sum(d[i] * self.y[i] for i in range(3)),
                sum(d[i] * self.z[i] for i in range(3)))


def _t(p):
    return (p.x, p.y, p.z)


def plate_frame(face):
    """2D working frame on the (native) plate face, z = outward normal."""
    plane = adsk.core.Plane.cast(face.geometry)
    ok, n = face.evaluator.getNormalAtPoint(face.pointOnFace)
    if not ok:
        n = plane.normal
    n.normalize()
    u = plane.uDirection.copy()
    d = u.dotProduct(n)
    u = adsk.core.Vector3D.create(u.x - n.x * d, u.y - n.y * d, u.z - n.z * d)
    u.normalize()
    v = n.crossProduct(u)
    return Frame(plane.origin, u, v, n)


def occurrence_frame(face_sel):
    """Component space -> root space for the selected (maybe proxy) face."""
    try:
        occ = face_sel.assemblyContext
        if occ:
            try:
                return Frame.from_matrix(occ.transform2)
            except Exception:
                return Frame.from_matrix(occ.transform)
    except Exception:
        pass
    return Frame.identity()


# ---------------------------------------------------------------------------
# reading geometry
# ---------------------------------------------------------------------------

def _curve_piece(geo, evaluator, frame, to_comp=None):
    def loc(p):
        q = _t(p)
        if to_comp is not None:
            q = to_comp(q)
        l = frame.to_local(q)
        return (l[0], l[1])

    ct = geo.curveType
    if ct == adsk.core.Curve3DTypes.Line3DCurveType:
        ln = adsk.core.Line3D.cast(geo)
        return Piece('line', [loc(ln.startPoint), loc(ln.endPoint)])
    ok, p0, p1 = evaluator.getParameterExtents()
    ok, pts = evaluator.getStrokes(p0, p1, STROKE_TOL)
    pts = [loc(p) for p in pts]
    if ct == adsk.core.Curve3DTypes.Circle3DCurveType:
        c = adsk.core.Circle3D.cast(geo)
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        return Piece('circle', pts, loc(c.center), c.radius)
    if ct == adsk.core.Curve3DTypes.Arc3DCurveType:
        a = adsk.core.Arc3D.cast(geo)
        return Piece('arc', pts, loc(a.center), a.radius)
    return Piece('curve', pts)


def read_plate(face, frame):
    """Outer loop + holes of a native planar face, in frame coordinates."""
    outer = None
    holes = []
    for lp in face.loops:
        pieces = []
        for ce in lp.coEdges:
            e = ce.edge
            pieces.append(_curve_piece(e.geometry, e.evaluator, frame))
        # 10 micron: spline edges (e.g. from a DXF) may not meet exactly
        loops = engine.chain_pieces(pieces, tol=1e-3)
        if not loops:
            continue
        if lp.isOuter and outer is None:
            # the outline is the biggest loop of the face's outer boundary
            areas = [abs(G.signed_area(engine.loop_points(l))) for l in loops]
            k = max(range(len(loops)), key=lambda i: areas[i])
            outer = loops[k]
            holes.extend(l for i, l in enumerate(loops) if i != k)
        else:
            holes.extend(loops)
    if outer is None:
        raise RuntimeError('Could not read the outline of the selected face.')
    return outer, holes


def read_keepouts(entities, frame, occ):
    """Selected sketch profiles / curves -> loops in frame coordinates."""
    curves = []
    for e in entities:
        prof = adsk.fusion.Profile.cast(e)
        if prof:
            for lp in prof.profileLoops:
                for pc in lp.profileCurves:
                    curves.append(pc.sketchEntity)
        else:
            c = adsk.fusion.SketchCurve.cast(e)
            if c:
                curves.append(c)
    pieces = []
    for c in curves:
        geo = c.worldGeometry  # root space
        pieces.append(_curve_piece(geo, geo.evaluator, frame, occ.to_local))
    return engine.chain_pieces(pieces, tol=1e-3)


# ---------------------------------------------------------------------------
# engine (cached)
# ---------------------------------------------------------------------------

_cache = {}


def _fingerprint(loops):
    fp = []
    for lp in loops:
        pts = engine.loop_points(lp)
        fp.append((len(pts), round(sum(p[0] for p in pts), 6), round(sum(p[1] for p in pts), 6)))
    return tuple(fp)


class Job(object):
    """Everything needed for one run, computed once per settings change."""

    def __init__(self, face_sel, keepout_sel, settings, case_file=None):
        self.face_sel = face_sel
        self.face = native(face_sel)
        self.frame = plate_frame(self.face)
        self.occ = occurrence_frame(face_sel)
        outer, holes = read_plate(self.face, self.frame)
        keepouts = read_keepouts(keepout_sel, self.frame, self.occ)
        self.outer, self.holes, self.keepouts, self.settings = outer, holes, keepouts, settings
        key = (_fingerprint([outer] + holes + keepouts), settings.key())
        res = _cache.get(key)
        if res is None:
            if case_file:
                # saved before computing, so a part that fails or hangs can
                # still be sent for diagnosis
                try:
                    engine.dump_case(case_file, outer, holes, keepouts, settings)
                except Exception:
                    pass
            res = engine.generate(outer, holes, settings, keepouts)
            _cache.clear()
            _cache[key] = res
        self.res = res


# ---------------------------------------------------------------------------
# preview: custom graphics only (fast, nothing added to the design)
# ---------------------------------------------------------------------------

_preview = []


def clear_preview():
    while _preview:
        g = _preview.pop()
        try:
            if g.isValid:
                g.deleteMe()
        except Exception:
            pass


def show_preview(design, job):
    clear_preview()
    res = job.res
    if not res.polys:
        return
    root = design.rootComponent
    grp = root.customGraphicsGroups.add()
    _preview.append(grp)
    lift = 0.002  # draw just above the face so it is not hidden by it
    # pockets orange, holes added on the other side blue
    for polys, rgb in ((res.polys, (255, 110, 0)), (res.hole_polys, (0, 110, 255))):
        coords = []
        strips = []
        for poly in polys:
            pts = poly + [poly[0]]
            for x, y in pts:
                p = job.occ.to_parent(job.frame.to_parent((x, y, lift)))
                coords.extend(p)
            strips.append(len(pts))
        if not strips:
            continue
        cg = adsk.fusion.CustomGraphicsCoordinates.create(coords)
        lines = grp.addLines(cg, [], True, strips)
        lines.color = adsk.fusion.CustomGraphicsSolidColorEffect.create(
            adsk.core.Color.create(rgb[0], rgb[1], rgb[2], 255))
        lines.weight = 2
        try:
            lines.depthPriority = 1
        except Exception:
            pass
    try:
        adsk.core.Application.get().activeViewport.refresh()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# final: sketch + cut
# ---------------------------------------------------------------------------

def _sketch_mapper(sketch, job):
    """frame (x, y) -> sketch space Point3D, verified against Fusion."""
    sk = Frame.from_matrix(sketch.transform)  # sketch space -> component space

    def via_transform(x, y):
        q = sk.to_local(job.frame.to_parent((x, y, 0.0)))
        return adsk.core.Point3D.create(q[0], q[1], 0.0)

    def via_api(x, y):
        p = job.frame.to_parent((x, y, 0.0))
        return sketch.modelToSketchSpace(adsk.core.Point3D.create(p[0], p[1], p[2]))

    # check with one real vertex of the face, projected by Fusion itself
    try:
        vert = None
        for lp in job.face.loops:
            for ce in lp.coEdges:
                vert = ce.edge.startVertex
                break
            if vert:
                break
        proj = sketch.project(vert)
        sp = adsk.fusion.SketchPoint.cast(proj.item(0))
        truth = sp.geometry
        loc = job.frame.to_local(_t(vert.geometry))
        for fn in (via_transform, via_api):
            q = fn(loc[0], loc[1])
            if abs(q.x - truth.x) + abs(q.y - truth.y) < 1e-4:
                try:
                    sp.deleteMe()
                except Exception:
                    pass
                return fn
        try:
            sp.deleteMe()
        except Exception:
            pass
    except Exception:
        pass
    return via_transform


def _sanitize(loop):
    """Avoid geometry Fusion refuses (tiny lines, almost-flat arcs) without
    opening the loop: removed pieces are bridged by a neighbour."""
    return clean_loop(list(loop), 0.002)


def _arc_swapped(rule, ent, a, m, b):
    """True when Fusion stored the arc end->start (arcs are kept CCW).

    The first arcs are checked against their real sketch points (slow API
    reads); once the CCW rule has held for both turning directions it is
    trusted and no more reads are made."""
    cw = (m.x - a.x) * (b.y - m.y) - (m.y - a.y) * (b.x - m.x) < 0
    if rule.get('trusted'):
        return cw
    sp = ent.startSketchPoint.geometry
    ep = ent.endSketchPoint.geometry
    swapped = sp.distanceTo(a) > ep.distanceTo(a)
    if swapped == cw:
        rule[cw] = rule.get(cw, 0) + 1
        if rule.get(True, 0) >= 3 and rule.get(False, 0) >= 3:
            rule['trusted'] = True
    else:
        rule['broken'] = True
        rule[True] = rule[False] = -10 ** 9  # never trust it
    return swapped


def _draw_loop(sketch, loop, mp, arcs_as_lines, arc_rule):
    lines = sketch.sketchCurves.sketchLines
    arcs = sketch.sketchCurves.sketchArcs
    made = []
    try:
        if len(loop) == 1 and loop[0].kind == 'circle':
            made.append(sketch.sketchCurves.sketchCircles.addByCenterRadius(
                mp(*loop[0].c), loop[0].r))
            return True
        first = None
        prev = None
        n = len(loop)
        for i, pr in enumerate(loop):
            last = i == n - 1
            start = prev if prev is not None else mp(*pr.a)
            if pr.kind == 'line':
                end = first if (last and first is not None) else mp(*pr.b)
                ent = lines.addByTwoPoints(start, end)
                made.append(ent)
                s_sp, e_sp = ent.startSketchPoint, ent.endSketchPoint
            elif arcs_as_lines:
                mid = pr.mid()
                l1 = lines.addByTwoPoints(start, mp(*mid))
                made.append(l1)
                end = first if (last and first is not None) else mp(*pr.b)
                l2 = lines.addByTwoPoints(l1.endSketchPoint, end)
                made.append(l2)
                s_sp, e_sp = l1.startSketchPoint, l2.endSketchPoint
            else:
                a, m, b = mp(*pr.a), mp(*pr.mid()), mp(*pr.b)
                end = first if (last and first is not None) else b
                ent = arcs.addByThreePoints(start, m, end)
                made.append(ent)
                s_sp, e_sp = ent.startSketchPoint, ent.endSketchPoint
                if _arc_swapped(arc_rule, ent, a, m, b):
                    s_sp, e_sp = e_sp, s_sp
            if first is None:
                first = s_sp
            prev = e_sp
        return True
    except Exception:
        for ent in made:
            try:
                ent.deleteMe()
            except Exception:
                pass
        return False


def draw_pockets(sketch, pockets, mp, arc_rule=None):
    """Draw every pocket; a pocket Fusion refuses is skipped, not fatal.
    ``arc_rule`` carries what was learnt about arcs from sketch to sketch."""
    failed = 0
    if arc_rule is None:
        arc_rule = {}
    sketch.isComputeDeferred = True
    try:
        for loop in pockets:
            loop = _sanitize(loop)
            if loop is None:
                failed += 1
                continue
            if not _draw_loop(sketch, loop, mp, False, arc_rule):
                if not _draw_loop(sketch, loop, mp, True, arc_rule):
                    failed += 1
    finally:
        sketch.isComputeDeferred = False
    return failed


def _extrude(comp, profiles, body, through, depth, direction):
    extrudes = comp.features.extrudeFeatures
    coll = adsk.core.ObjectCollection.create()
    for p in profiles:
        coll.add(p)
    ext_in = extrudes.createInput(coll, adsk.fusion.FeatureOperations.CutFeatureOperation)
    if through:
        extent = adsk.fusion.ThroughAllExtentDefinition.create()
    else:
        extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(depth))
    ext_in.setOneSideExtent(extent, direction)
    ext_in.participantBodies = [body]
    return extrudes.add(ext_in)


def cut_pockets(comp, sketches, body, job, through, depth, say=None):
    """One cut feature for the pockets of all sketches ([] if Fusion refuses
    it). Only if Fusion refuses one cut for all is each sketch cut on its
    own, so that most pockets still get cut."""
    per = []
    for sk in sketches:
        per.append([p for p in sk.profiles if p.profileLoops.count == 1])
    profiles = [p for ps in per for p in ps]
    if not profiles:
        return []
    # cut into the material, i.e. against the face's outward normal
    direction = adsk.fusion.ExtentDirections.NegativeExtentDirection
    try:
        sk = Frame.from_matrix(sketches[0].transform)
        n = job.frame.z
        if sum(sk.z[i] * n[i] for i in range(3)) < 0:
            direction = adsk.fusion.ExtentDirections.PositiveExtentDirection
    except Exception:
        pass
    try:
        return [_extrude(comp, profiles, body, through, depth, direction)]
    except Exception:
        pass
    out = []
    if len(per) > 1:
        for k, ps in enumerate(per):
            if say:
                say('Fusion refused one cut for all: cutting sketch %d of %d on its own'
                    % (k + 1, len(per)), k, len(per))
            if ps:
                try:
                    out.append(_extrude(comp, ps, body, through, depth, direction))
                except Exception:
                    pass
    return out

# ---------------------------------------------------------------------------
# fast drawing: one SVG import instead of thousands of API calls
# ---------------------------------------------------------------------------

SVG_K = 10.0  # SVG units per cm (1 unit = 1 mm)


def _fmt(v):
    s = ('%.6f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def _svg_doc(paths, box):
    u0, v0, u1, v1 = box
    w, h = u1 - u0, v1 - v0
    head = ('<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="%smm" '
            'height="%smm" viewBox="%s %s %s %s">\n' % (_fmt(w), _fmt(h), _fmt(u0), _fmt(v0),
                                                       _fmt(w), _fmt(h)))
    body = ''.join('<path d="%s" fill="none" stroke="black" stroke-width="0.1"/>\n' % d
                   for d in paths)
    return head + body + '</svg>\n'


def _sketch_loops(pockets, mp):
    """Pockets as primitives in sketch coordinates (tuples), sanitized."""
    out = []
    failed = 0

    def q(p):
        g = mp(*p)
        return (g.x, g.y)
    for loop in pockets:
        loop = _sanitize(loop)
        if loop is None:
            failed += 1
            continue
        if len(loop) == 1 and loop[0].kind == 'circle':
            c = q(loop[0].c)
            e = q((loop[0].c[0] + loop[0].r, loop[0].c[1]))
            out.append([('circle', c, math.hypot(e[0] - c[0], e[1] - c[1]))])
            continue
        prims = []
        for pr in loop:
            if pr.kind == 'line':
                prims.append(('line', q(pr.a), q(pr.b)))
            else:
                a, m, b = q(pr.a), q(pr.mid()), q(pr.b)
                e = q((pr.c[0] + pr.r, pr.c[1]))
                c = q(pr.c)
                prims.append(('arc', a, b, m, math.hypot(e[0] - c[0], e[1] - c[1]),
                              abs(pr.sweep) > math.pi))
        out.append(prims)
    return out, failed


def _svg_paths(loops, sx, sy):
    k = SVG_K

    def uv(p):
        return (sx * k * p[0], sy * k * p[1])

    def pt(p):
        u, v = uv(p)
        return '%s %s' % (_fmt(u), _fmt(v))
    paths = []
    for loop in loops:
        if loop[0][0] == 'circle':
            _, c, r = loop[0]
            R = _fmt(r * k)
            u, v = uv(c)
            paths.append('M %s %s A %s %s 0 1 0 %s %s A %s %s 0 1 0 %s %s Z' % (
                _fmt(u + r * k), _fmt(v), R, R, _fmt(u - r * k), _fmt(v), R, R,
                _fmt(u + r * k), _fmt(v)))
            continue
        # start right after a straight line so that 'Z' itself draws that
        # line and closes the loop exactly
        li = [i for i, pr in enumerate(loop) if pr[0] == 'line']
        if li:
            loop = loop[li[-1] + 1:] + loop[:li[-1] + 1]
        start = pt(loop[0][1])
        d = ['M ' + start]
        n = len(loop)
        for i, pr in enumerate(loop):
            last = i == n - 1
            # the loop must end on exactly the same digits it started on, or
            # Fusion sees a tiny gap and the pocket is not a closed profile
            end = start if last else pt(pr[2])
            if pr[0] == 'line':
                if not last:
                    d.append('L ' + end)
            else:
                _, a, b, m, r, large = pr
                ua, um, ub = uv(a), uv(m), uv(b)
                ccw = (um[0] - ua[0]) * (ub[1] - um[1]) - (um[1] - ua[1]) * (ub[0] - um[0]) > 0
                d.append('A %s %s 0 %d %d %s' % (_fmt(r * k), _fmt(r * k), 1 if large else 0,
                                                 1 if ccw else 0, end))
        d.append('Z')
        paths.append(' '.join(d))
    return paths


def _svg_box(loops, sx, sy):
    xs, ys = [], []
    for loop in loops:
        for pr in loop:
            if pr[0] == 'circle':
                xs += [pr[1][0] - pr[2], pr[1][0] + pr[2]]
                ys += [pr[1][1] - pr[2], pr[1][1] + pr[2]]
            else:
                r = pr[4] if pr[0] == 'arc' else 0.0
                for p in pr[1:3]:
                    xs += [p[0] - r, p[0] + r]
                    ys += [p[1] - r, p[1] + r]
    pad = 1.0
    us = [sx * SVG_K * x for x in (min(xs) - pad, max(xs) + pad)]
    vs = [sy * SVG_K * y for y in (min(ys) - pad, max(ys) + pad)]
    return (min(us), min(vs), max(us), max(vs))


def _calib_path(box):
    u0, v0, u1, v1 = box
    # two lines meeting in the corner (u1, v1): one along u, one along v
    return 'M %s %s L %s %s L %s %s' % (_fmt(u0), _fmt(v1), _fmt(u1), _fmt(v1), _fmt(u1), _fmt(v0))


def _import_svg(sketch, text, xpos, ypos, scale):
    fd, path = tempfile.mkstemp(suffix='.svg', prefix='autopocket_')
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(text)
        return sketch.importSVG(path, xpos, ypos, scale)
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


def _all_curves(sketch):
    sc = sketch.sketchCurves
    return [sc.item(i) for i in range(sc.count)]


def _profile_count(sketch):
    try:
        return sketch.profiles.count
    except Exception:
        return None


def _xy(sp):
    g = sp.geometry
    return (g.x, g.y)


def _read_calibration(curves, box):
    """Map (u, v) -> sketch (x, y) from the two imported calibration lines."""
    if len(curves) != 2:
        return None
    ends = []
    for c in curves:
        try:
            ends.append((_xy(c.startSketchPoint), _xy(c.endSketchPoint)))
        except Exception:
            return None
    corner = None
    for p in ends[0]:
        for q in ends[1]:
            if math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-4:
                corner = p
    if corner is None:
        return None
    others = []
    for e in ends:
        o = e[1] if math.hypot(e[0][0] - corner[0], e[0][1] - corner[1]) < 1e-4 else e[0]
        others.append(o)
    horiz = [o for o in others if abs(o[0] - corner[0]) > abs(o[1] - corner[1])]
    vert = [o for o in others if abs(o[0] - corner[0]) <= abs(o[1] - corner[1])]
    if len(horiz) != 1 or len(vert) != 1:
        return None
    eh, ev = horiz[0], vert[0]
    u0, v0, u1, v1 = box
    if abs(eh[1] - corner[1]) > 1e-4 * abs(eh[0] - corner[0]) + 1e-6:
        return None  # rotated: not supported
    if abs(ev[0] - corner[0]) > 1e-4 * abs(ev[1] - corner[1]) + 1e-6:
        return None
    ax = (corner[0] - eh[0]) / (u1 - u0)
    ay = (corner[1] - ev[1]) / (v1 - v0)
    return ax, corner[0] - ax * u1, ay, corner[1] - ay * v1


def _calibrate(sketch, loops):
    """How this Fusion places SVG data in a sketch.

    Two calibration lines spanning the box of all pockets are imported and
    measured (units, mirroring, placement), and the import arguments are
    corrected until they land exactly where they should. Returns
    ``(sx, sy, xpos, ypos, scale, box)``, or None when SVG import can't be
    used here. The sketch is left empty."""
    sx, sy = 1.0, -1.0
    xpos, ypos, scale = 0.0, 0.0, 1.0
    for _ in range(8):
        box = _svg_box(loops, sx, sy)
        if not _import_svg(sketch, _svg_doc([_calib_path(box)], box), xpos, ypos, scale):
            return None
        curves = _all_curves(sketch)
        m = _read_calibration(curves, box)
        for c in curves:
            c.deleteMe()
        if m is None:
            return None
        ax, bx, ay, by = m
        f, g = abs(ax) * SVG_K, abs(ay) * SVG_K
        if f < 1e-9 or abs(f - g) > 1e-3 * f:
            return None
        if abs(f - 1.0) > 1e-5:
            scale /= f
            continue
        if (ax > 0) != (sx > 0):
            sx = -sx
            continue
        if (ay > 0) != (sy > 0):
            sy = -sy
            continue
        if abs(bx) > 1e-5 or abs(by) > 1e-5:
            xpos -= bx
            ypos -= by
            continue
        return (sx, sy, xpos, ypos, scale, box)
    return None


def _import_group(sketch, loops, cal):
    """Draw some pockets with one SVG import. Returns True when it worked.

    Every import carries the same two calibration lines, so every import
    has the same box and Fusion places it exactly like the calibration one.
    Finding those lines where they belong proves it; they are then removed
    and a sample of the pocket end points is checked too."""
    sx, sy, xpos, ypos, scale, box = cal
    if not loops or _all_curves(sketch):
        return False
    paths = [_calib_path(box)] + _svg_paths(loops, sx, sy)
    if not _import_svg(sketch, _svg_doc(paths, box), xpos, ypos, scale):
        return False
    curves = _all_curves(sketch)
    u0, v0, u1, v1 = box
    calib = {(round(u1 / (sx * SVG_K), 4), round(v1 / (sy * SVG_K), 4)),
             (round(u0 / (sx * SVG_K), 4), round(v1 / (sy * SVG_K), 4)),
             (round(u1 / (sx * SVG_K), 4), round(v0 / (sy * SVG_K), 4))}

    def is_calib(c):
        try:
            a, b = _xy(c.startSketchPoint), _xy(c.endSketchPoint)
        except Exception:
            return False
        return ((round(a[0], 4), round(a[1], 4)) in calib and
                (round(b[0], 4), round(b[1], 4)) in calib)
    order = curves[:2] + curves[-2:] + curves[2:-2]
    removed = 0
    for c in order:
        if removed == 2:
            break
        if is_calib(c):
            c.deleteMe()
            curves.remove(c)
            removed += 1
    expected = sum(len(lp) for lp in loops)
    if removed != 2 or len(curves) < expected * 0.9:
        return False
    # spot check: drawn end points must be where the engine put them
    grid = set()
    for loop in loops:
        for pr in loop:
            for p in ([pr[1]] if pr[0] == 'circle' else pr[1:3]):
                grid.add((int(round(p[0] * 500)), int(round(p[1] * 500))))

    def known(p):
        kx, ky = int(round(p[0] * 500)), int(round(p[1] * 500))
        return any((kx + dx, ky + dy) in grid for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    step = max(1, len(curves) // 30)
    for c in curves[::step]:
        try:
            if hasattr(c, 'centerSketchPoint') and not hasattr(c, 'startSketchPoint'):
                pts = [_xy(c.centerSketchPoint)]
            else:
                pts = [_xy(c.startSketchPoint), _xy(c.endSketchPoint)]
        except Exception:
            continue
        for p in pts:
            if not known(p):
                return False
    return True


# ---------------------------------------------------------------------------
# the final run: pockets in several small sketches
# ---------------------------------------------------------------------------

# The time Fusion needs to find the profiles of a sketch grows much faster
# than its number of curves: one sketch with 2000 curves can take many
# minutes, 15 sketches of 130 curves a few seconds. So the pockets are
# split into groups of neighbours, one small sketch each.
CURVES_PER_SKETCH = 150


class Cancelled(Exception):
    """The user pressed Stop."""


def pocket_groups(pockets, limit=CURVES_PER_SKETCH):
    """The pockets' indices split into groups of neighbours, each with at
    most ``limit`` curves (a single group when they all fit). The plate is
    cut in two across its longer side, then each half again, and so on."""
    items = []
    for i, loop in enumerate(pockets):
        pts = []
        for pr in loop:
            pts.extend([pr.c] if pr.kind == 'circle' else [pr.a, pr.b])
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        items.append((cx, cy, max(1, len(loop)), i))
    out = []

    def split(its):
        total = sum(t[2] for t in its)
        if total <= limit or len(its) < 2:
            out.append(sorted(t[3] for t in its))
            return
        xs = [t[0] for t in its]
        ys = [t[1] for t in its]
        ax = 0 if max(xs) - min(xs) >= max(ys) - min(ys) else 1
        its = sorted(its, key=lambda t: (t[ax], t[1 - ax]))
        acc, cut = 0, 1
        for k, t in enumerate(its):
            acc += t[2]
            if acc * 2 >= total:
                cut = k + 1
                break
        cut = max(1, min(len(its) - 1, cut))
        split(its[:cut])
        split(its[cut:])
    if items:
        split(items)
    return out


def _new_sketch(comp, face, name):
    """An empty sketch on the face: its edges are not projected into it."""
    sketch = None
    try:
        sketch = comp.sketches.addWithoutEdges(face)
    except Exception:
        sketch = None
    if sketch is None:
        sketch = comp.sketches.add(face)
        curves = _all_curves(sketch)
        if curves:
            sketch.isComputeDeferred = True
            for c in curves:
                try:
                    c.deleteMe()
                except Exception:
                    pass
            sketch.isComputeDeferred = False
    sketch.name = name
    return sketch


def _same_place(a, b):
    try:
        fa, fb = Frame.from_matrix(a.transform), Frame.from_matrix(b.transform)
    except Exception:
        return False
    return all(abs(u - v) < 1e-7 for p, q in ((fa.o, fb.o), (fa.x, fb.x), (fa.y, fb.y))
               for u, v in zip(p, q))


# ---------------------------------------------------------------------------
# the fastest cut: the pockets as one solid made in memory, one Combine
# ---------------------------------------------------------------------------

SOLID_CURVES = 400    # curves per in-memory solid (a failure loses only one)
SOLID_MARGIN = 0.05   # cm the tool sticks out past the plate's faces


def _ccw(loop):
    """The loop running counter-clockwise (pocket on its left), as lines and
    arcs only (a circle becomes two half arcs). Returns (loop, area)."""
    if len(loop) == 1 and loop[0].kind == 'circle':
        c, r = loop[0].c, loop[0].r
        a, b = (c[0] + r, c[1]), (c[0] - r, c[1])
        loop = [Arc(a, b, c, r, math.pi), Arc(b, a, c, r, math.pi)]
    pts = []
    for pr in loop:
        pts.extend(pr.points(0.001))
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        area += x0 * y1 - x1 * y0
    area *= 0.5
    if area < 0:
        loop = [pr.reversed() for pr in reversed(loop)]
    return loop, abs(area)


def _as_lines(loop, tol=0.002):
    """The same loop with every arc replaced by short lines."""
    out = []
    for pr in loop:
        if pr.kind == 'arc':
            pts = pr.points(tol) + [pr.b]
            out.extend(Line(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        else:
            out.append(pr)
    return out


def _prisms(loops, frame, z0, z1):
    """One temporary solid holding a prism per loop (frame coordinates,
    counter-clockwise), from height z0 up to z1 along the frame's z.

    Built face by face with BRepBodyDefinition: the B-Rep convention is that
    each face's loop runs counter-clockwise seen from outside the solid, and
    every edge is used once in each direction."""
    core = adsk.core
    P, V = core.Point3D.create, core.Vector3D.create
    up = V(*frame.z)
    down = V(-frame.z[0], -frame.z[1], -frame.z[2])

    def at(p, z):
        return P(*frame.to_parent((p[0], p[1], z)))

    def vec(x, y):
        return V(*(frame.x[i] * x + frame.y[i] * y for i in range(3)))

    def curve(pr, z):
        if pr.kind == 'line':
            return core.Line3D.create(at(pr.a, z), at(pr.b, z))
        return core.Arc3D.createByThreePoints(at(pr.a, z), at(pr.mid(), z), at(pr.b, z))

    bdef = adsk.fusion.BRepBodyDefinition.create()
    for loop in loops:
        n = len(loop)
        vb = [bdef.createVertexDefinition(at(pr.a, z0)) for pr in loop]
        vt = [bdef.createVertexDefinition(at(pr.a, z1)) for pr in loop]
        eb, et, ev = [], [], []
        for i, pr in enumerate(loop):
            j = (i + 1) % n
            eb.append(bdef.createEdgeDefinitionByCurve(vb[i], vb[j], curve(pr, z0)))
            et.append(bdef.createEdgeDefinitionByCurve(vt[i], vt[j], curve(pr, z1)))
            ev.append(bdef.createEdgeDefinitionByCurve(
                vb[i], vt[i], core.Line3D.create(at(pr.a, z0), at(pr.a, z1))))
        faces = bdef.lumpDefinitions.add().shellDefinitions.add().faceDefinitions
        # top, seen from above: the pocket's own counter-clockwise order
        co = faces.add(core.Plane.create(at(loop[0].a, z1), up),
                       False).loopDefinitions.add().bRepCoEdgeDefinitions
        for e in et:
            co.add(e, False)
        # bottom, seen from below: the same edges the other way round
        co = faces.add(core.Plane.create(at(loop[0].a, z0), down),
                       False).loopDefinitions.add().bRepCoEdgeDefinitions
        for e in reversed(eb):
            co.add(e, True)
        # sides, seen from outside: bottom edge forward, up, top edge back, down
        for i, pr in enumerate(loop):
            j = (i + 1) % n
            if pr.kind == 'line':
                dx, dy = pr.b[0] - pr.a[0], pr.b[1] - pr.a[1]
                ln = math.hypot(dx, dy)
                surf, rev = core.Plane.create(at(pr.a, z0), vec(dy / ln, -dx / ln)), False
            else:
                # a cylinder's normal points away from its axis: right for an
                # arc bulging out of the pocket, reversed for one bulging in
                surf, rev = core.Cylinder.create(at(pr.c, z0), up, pr.r), pr.sweep < 0
            co = faces.add(surf, rev).loopDefinitions.add().bRepCoEdgeDefinitions
            co.add(eb[i], False)
            co.add(ev[j], False)
            co.add(et[i], True)
            co.add(ev[i], True)
    return bdef


def _solid(loops, areas, frame, z0, z1, log=None):
    """The prisms as one temporary body, checked by its volume, or None."""
    try:
        bdef = _prisms(loops, frame, z0, z1)
        body = bdef.createBody()
    except Exception:
        body, bdef = None, None
    want = sum(areas) * (z1 - z0)
    got = None
    if body is not None:
        try:
            got = body.volume
        except Exception:
            got = None
    if body is None or got is None or abs(got - want) > 0.03 * want + 1e-9:
        if log:
            info = ''
            try:
                info = '; '.join(bdef.outcomeInfo)[:300] if bdef is not None else ''
            except Exception:
                pass
            log('  in-memory solid of %d pockets refused (volume %s, expected %.4f) %s'
                % (len(loops), got, want, info))
        return None
    return body


def _tool_bodies(job, z0, z1, say, log):
    """Temporary solids of all pockets, from ``z0`` up to ``z1``, and of the
    mirrored holes, which always go through the plate. Returns (bodies,
    failed)."""
    out, failed = _loop_bodies(job.res.pockets, job, z0, z1, say, log)
    if job.res.holes:
        through = -(_depth_along(job.face.body, job.frame) + SOLID_MARGIN)
        more, bad = _loop_bodies(job.res.holes, job, through, z1, say, log)
        out += more
        failed += bad
    # one body is simplest for Fusion; joining far apart solids is cheap
    tbm = adsk.fusion.TemporaryBRepManager.get()
    union = adsk.fusion.BooleanTypes.UnionBooleanType
    while len(out) > 1:
        nxt = []
        for i in range(0, len(out) - 1, 2):
            a, b = out[i], out[i + 1]
            try:
                ok = tbm.booleanOperation(a, b, union)
            except Exception:
                ok = False
            nxt.extend([a] if ok else [a, b])
        if len(out) % 2:
            nxt.append(out[-1])
        if len(nxt) == len(out):
            break  # nothing joins: keep them apart
        out = nxt
    return out, failed


def _loop_bodies(pockets, job, z0, z1, say, log):
    """Solids of the loops: a few big ones, and a pocket that can't be built
    with the others is retried alone, then with its arcs made of short
    lines. Returns (bodies, failed)."""
    loops, areas, failed = [], [], 0
    for loop in pockets:
        loop = _sanitize(loop)
        if loop is None:
            failed += 1
            continue
        loop, area = _ccw(loop)
        loops.append(loop)
        areas.append(area)
    groups = pocket_groups(loops, SOLID_CURVES)
    out = []
    for k, idx in enumerate(groups):
        say('Building the pockets in memory: %d of %d' % (k + 1, len(groups)), k, len(groups))
        body = _solid([loops[i] for i in idx], [areas[i] for i in idx], job.frame, z0, z1, log)
        if body is not None:
            out.append(body)
            continue
        for i in idx:
            body = (_solid([loops[i]], [areas[i]], job.frame, z0, z1, log) or
                    _solid([_as_lines(loops[i])], [areas[i]], job.frame, z0, z1, log))
            if body is None:
                failed += 1
            else:
                out.append(body)
    return out, failed


def _depth_along(body, frame):
    """How far the body reaches below the face plane (cm, > 0)."""
    bb = body.boundingBox
    lo, hi = bb.minPoint, bb.maxPoint
    deepest = 0.0
    for x in (lo.x, hi.x):
        for y in (lo.y, hi.y):
            for z in (lo.z, hi.z):
                deepest = min(deepest, frame.to_local((x, y, z))[2])
    return -deepest


def solid_cut(job, operation, depth, name, say, log):
    """Cut the pockets with one Combine of a solid made in memory.

    Returns ``(features, failed)``, or None when Fusion would not make it
    (nothing is left in the design then)."""
    body = job.face.body
    comp = body.parentComponent
    z1 = SOLID_MARGIN
    if operation == 'through':
        z0 = -(_depth_along(body, job.frame) + SOLID_MARGIN)
    else:
        z0 = -depth
    if z0 >= 0:
        return None
    tools, failed = _tool_bodies(job, z0, z1, say, log)
    if not tools:
        return None
    say('Cutting the plate: one Combine for all pockets', 1, 1)
    try:
        parametric = (comp.parentDesign.designType ==
                      adsk.fusion.DesignTypes.ParametricDesignType)
    except Exception:
        parametric = True
    before = None
    try:
        before = body.volume
    except Exception:
        pass
    made = []
    try:
        if parametric:
            bf = comp.features.baseFeatures.add()
            made.append(bf)
            bf.startEdit()
            try:
                added = [comp.bRepBodies.add(t, bf) for t in tools]
            finally:
                bf.finishEdit()
            bf.name = name + ' - pocket solids'
            try:
                added = [bf.bodies.item(i) for i in range(bf.bodies.count)] or added
            except Exception:
                pass
        else:
            added = [comp.bRepBodies.add(t) for t in tools]
            made.extend(added)
        coll = adsk.core.ObjectCollection.create()
        for b in added:
            coll.add(b)
        combines = comp.features.combineFeatures
        ci = combines.createInput(body, coll)
        ci.operation = adsk.fusion.FeatureOperations.CutFeatureOperation
        ci.isKeepToolBodies = False
        feat = combines.add(ci)
        made.append(feat)
        feat.name = name
        try:
            bad = feat.healthState == adsk.fusion.FeatureHealthStates.ErrorFeatureHealthState
        except Exception:
            bad = False
        after = None
        try:
            after = body.volume
        except Exception:
            pass
        if bad or (before is not None and after is not None and after >= before - 1e-9):
            raise RuntimeError('the Combine removed nothing')
        if log and before is not None and after is not None:
            log('  plate volume %.3f -> %.3f cm3' % (before, after))
    except Exception:
        if log:
            log('  Combine failed: %s' % traceback.format_exc().strip().splitlines()[-1])
        for obj in reversed(made):
            try:
                obj.deleteMe()
            except Exception:
                pass
        return None
    features = [obj for obj in made if hasattr(obj, 'timelineObject')] or [feat]
    return features, failed


def run(job, operation, depth, name, fast=True, progress=None, log=None):
    """Draw the pockets in sketches on the face and, if asked, cut them.

    Returns ``(sketches, features, failed)``. ``progress(text, value,
    maximum)`` is told each step; when it returns False, everything made so
    far is removed and Cancelled is raised. ``log(text)`` gets each step as
    it starts, so a slow step can be found."""
    def say(text, value, maximum):
        if log:
            log(text)
        if progress is not None and progress(text, value, maximum) is False:
            raise Cancelled()

    if fast and operation in ('through', 'depth') and job.res.pockets:
        t0 = time.time()
        res = None
        try:
            res = solid_cut(job, operation, depth, name, say, log)
        except Cancelled:
            raise
        except Exception:
            if log:
                log('  in-memory cut failed: %s' % traceback.format_exc().strip().splitlines()[-1])
        if res is not None:
            run.last_stats = {'method': 'solid', 'sketches': 0, 'svg_groups': 0,
                              'api_groups': 0, 'profiles': None,
                              'draw_s': 0.0, 'cut_s': time.time() - t0}
            return [], res[0], res[1]
        if log:
            log('In-memory cut not possible here: drawing sketches instead')

    face = job.face
    body = face.body
    comp = body.parentComponent
    pockets = job.res.pockets
    groups = pocket_groups(pockets)
    n = len(groups)
    names = [name] if n == 1 else ['%s (%d of %d)' % (name, k + 1, n) for k in range(n)]
    made, features = [], []
    stats = {'sketches': n, 'svg_groups': 0, 'api_groups': 0, 'profiles': 0}
    run.last_stats = stats
    t0 = time.time()
    try:
        say('Preparing %d pockets (%d sketches)' % (len(pockets), n), 0, n)
        first = _new_sketch(comp, face, names[0])
        made.append(first)
        mp = _sketch_mapper(first, job)
        loops, failed = [], 0
        for loop in pockets:
            one, bad = _sketch_loops([loop], mp)
            loops.append(one[0] if one else None)
            failed += bad
        cal = None
        good = [lp for lp in loops if lp is not None]
        if fast and good and hasattr(first, 'importSVG'):
            first.isComputeDeferred = True
            try:
                cal = _calibrate(first, good)
            except Exception:
                cal = None
            finally:
                first.isComputeDeferred = False
            if log:
                log('SVG import: %s' % ('ready' if cal else 'not usable, drawing curve by curve'))
        misses = 0
        arc_rule = {}
        for k, idx in enumerate(groups):
            say('Drawing pockets: sketch %d of %d' % (k + 1, n), k, n)
            sketch = first if k == 0 else _new_sketch(comp, face, names[k])
            if k:
                made.append(sketch)
            g_loops = [loops[i] for i in idx if loops[i] is not None]
            g_pockets = [pockets[i] for i in idx if loops[i] is not None]
            if not g_loops:
                continue
            same = k == 0 or _same_place(first, sketch)
            ok = False
            if cal is not None and same:
                sketch.isComputeDeferred = True
                try:
                    ok = _import_group(sketch, g_loops, cal)
                except Exception:
                    ok = False
                finally:
                    sketch.isComputeDeferred = False
                cnt = _profile_count(sketch) if ok else None
                if ok and cnt is not None and cnt < len(g_loops):
                    ok = False  # a pocket is not closed
                if ok:
                    stats['svg_groups'] += 1
                    stats['profiles'] += cnt or 0
                    misses = 0
                else:
                    misses += 1
                    if misses >= 2:
                        cal = None  # SVG keeps failing here: stop trying it
                    if log:
                        log('  SVG import of this sketch failed: drawing it curve by curve')
                    # start this sketch again and draw it curve by curve
                    made.remove(sketch)
                    try:
                        sketch.deleteMe()
                    except Exception:
                        pass
                    sketch = _new_sketch(comp, face, names[k])
                    made.append(sketch)
                    if k == 0:
                        first = sketch
            if not ok:
                g_mp = mp if same else _sketch_mapper(sketch, job)
                bad = draw_pockets(sketch, g_pockets, g_mp, arc_rule)
                cnt = _profile_count(sketch)
                if cnt is not None:
                    bad = max(bad, len(g_pockets) - cnt)
                    stats['profiles'] += cnt
                failed += bad
                stats['api_groups'] += 1
        stats['method'] = ('svg' if not stats['api_groups'] else
                           'api' if not stats['svg_groups'] else 'svg+api')
        stats['draw_s'] = time.time() - t0
        t1 = time.time()
        if operation != 'sketch' and pockets:
            say('Cutting %d pockets: Fusion is computing the cut' % len(pockets), n, n)
            features = cut_pockets(comp, made, body, job, operation == 'through', depth, say)
            for k, f in enumerate(features):
                f.name = name if len(features) == 1 else '%s (%d)' % (name, k + 1)
            if len(features) == 1:
                # like Fusion does after Extrude: the used sketches are hidden
                for sk in made:
                    try:
                        sk.isVisible = False
                    except Exception:
                        pass
        if job.res.holes:
            # the mirrored holes: a sketch of their own, always cut through
            say('Adding the mirrored holes', n, n)
            sk = _new_sketch(comp, face, name + ' - mirrored holes')
            made.append(sk)
            failed += draw_pockets(sk, job.res.holes, _sketch_mapper(sk, job), arc_rule)
            if operation != 'sketch':
                cut = cut_pockets(comp, [sk], body, job, True, depth, say)
                for f in cut:
                    f.name = name + ' - mirrored holes'
                if cut:
                    features = features + cut
                    try:
                        sk.isVisible = False
                    except Exception:
                        pass
                else:
                    failed += len(job.res.holes)
        stats['cut_s'] = time.time() - t1
    except Cancelled:
        for obj in list(reversed(features)) + list(reversed(made)):
            try:
                obj.deleteMe()
            except Exception:
                pass
        raise
    return made, features, failed


def group_timeline(design, sketches, features, name):
    try:
        if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
            return
        idx = [o.timelineObject.index for o in list(sketches) + list(features)]
        i0, i1 = min(idx), max(idx)
        if i1 > i0:
            grp = design.timeline.timelineGroups.add(i0, i1)
            grp.name = name
    except Exception:
        pass


def describe(res):
    if res.warnings:
        return '<b>' + '<br>'.join(res.warnings) + '</b>'
    pct = int(round(res.removed_fraction * 100))
    txt = '<b>%d pockets</b> &nbsp;·&nbsp; ~%d%% of face area removed' % (len(res.pockets), pct)
    axes = getattr(res, 'axes', ())
    if axes:
        txt += '<br>Symmetric part: pattern mirrored about %d line%s' % (
            len(axes), '' if len(axes) == 1 else 's')
    for note in getattr(res, 'notes', ()):
        txt += '<br>' + note
    txt += '<br><i>computed in %.1f s</i>' % res.seconds
    return txt
