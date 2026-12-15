"""Glue between Fusion 360 and the pure-Python pocket engine.

Speed matters in big designs, so:

* the plate outline is read straight from the B-Rep face (no sketch, no
  projection, nothing that triggers a recompute of the design);
* the live preview is drawn with custom graphics (just lines on screen);
* only when you press OK is a sketch created and the pockets cut, once.
"""

import math

import adsk.core
import adsk.fusion

from .pocketing import engine
from .pocketing.engine import Piece
from .pocketing.prims import Line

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
        loops = engine.chain_pieces(pieces)
        if not loops:
            continue
        if lp.isOuter and outer is None:
            outer = loops[0]
            holes.extend(loops[1:])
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

    def __init__(self, face_sel, keepout_sel, settings):
        self.face_sel = face_sel
        self.face = native(face_sel)
        self.frame = plate_frame(self.face)
        self.occ = occurrence_frame(face_sel)
        outer, holes = read_plate(self.face, self.frame)
        keepouts = read_keepouts(keepout_sel, self.frame, self.occ)
        key = (_fingerprint([outer] + holes + keepouts), settings.key())
        res = _cache.get(key)
        if res is None:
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
    coords = []
    strips = []
    for poly in res.polys:
        pts = poly + [poly[0]]
        for x, y in pts:
            p = job.occ.to_parent(job.frame.to_parent((x, y, lift)))
            coords.extend(p)
        strips.append(len(pts))
    cg = adsk.fusion.CustomGraphicsCoordinates.create(coords)
    lines = grp.addLines(cg, [], True, strips)
    lines.color = adsk.fusion.CustomGraphicsSolidColorEffect.create(
        adsk.core.Color.create(255, 110, 0, 255))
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
    """Avoid geometry Fusion refuses: tiny lines and almost-flat arcs."""
    if len(loop) == 1 and loop[0].kind == 'circle':
        return loop
    out = []
    for pr in loop:
        if pr.kind == 'arc' and (abs(pr.sweep) < math.radians(1.5) or pr.length() < 0.003):
            pr = Line(pr.a, pr.b)
        if pr.kind == 'line' and pr.length() < 0.0005:
            continue  # neighbours get glued by the shared sketch points
        out.append(pr)
    if len(out) < 2 or (len(out) < 3 and all(p.kind == 'line' for p in out)):
        return None
    return out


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


def draw_pockets(sketch, pockets, mp):
    """Draw every pocket; a pocket Fusion refuses is skipped, not fatal."""
    failed = 0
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


def cut_pockets(comp, sketch, body, job, through, depth):
    """One cut feature for all pockets ([] if Fusion refuses it)."""
    profiles = [p for p in sketch.profiles if p.profileLoops.count == 1]
    if not profiles:
        return []
    # cut into the material, i.e. against the face's outward normal
    direction = adsk.fusion.ExtentDirections.NegativeExtentDirection
    try:
        sk = Frame.from_matrix(sketch.transform)
        n = job.frame.z
        if sum(sk.z[i] * n[i] for i in range(3)) < 0:
            direction = adsk.fusion.ExtentDirections.PositiveExtentDirection
    except Exception:
        pass

    # a single attempt: splitting a refused cut into batches made Fusion
    # recompute the cut many times, which could take minutes on big plates
    try:
        return [_extrude(comp, profiles, body, through, depth, direction)]
    except Exception:
        return []


def run(job, operation, depth, name):
    """Create the sketch and the cut. Returns (sketch, features, failed)."""
    face = job.face
    body = face.body
    comp = body.parentComponent
    sketch = comp.sketches.add(face)
    sketch.name = name
    # some users auto-project face edges into new sketches: they would form
    # extra profiles (the whole face!), so remove them
    for c in [sketch.sketchCurves.item(i) for i in range(sketch.sketchCurves.count)]:
        try:
            c.deleteMe()
        except Exception:
            pass
    mp = _sketch_mapper(sketch, job)
    failed = draw_pockets(sketch, job.res.pockets, mp)
    features = []
    if operation != 'sketch' and job.res.pockets:
        features = cut_pockets(comp, sketch, body, job, operation == 'through', depth)
        for k, f in enumerate(features):
            f.name = name if len(features) == 1 else '%s (%d)' % (name, k + 1)
    return sketch, features, failed


def group_timeline(design, sketch, features, name):
    try:
        if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
            return
        i0 = sketch.timelineObject.index
        i1 = max([f.timelineObject.index for f in features] + [i0])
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
    txt += '<br><i>computed in %.1f s</i>' % res.seconds
    return txt
