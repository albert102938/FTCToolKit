"""Glue between Fusion 360 and the pure-Python pocket engine."""


import adsk.core
import adsk.fusion

from .pocketing import engine
from .pocketing.engine import Piece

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
# reading geometry
# ---------------------------------------------------------------------------

def _xy(p):
    return (p.x, p.y)


def curve_to_piece(curve):
    """Sketch curve (in sketch space) -> engine Piece."""
    line = adsk.fusion.SketchLine.cast(curve)
    if line:
        return Piece('line', [_xy(line.startSketchPoint.geometry), _xy(line.endSketchPoint.geometry)])
    geo = curve.geometry
    ev = geo.evaluator
    ok, p0, p1 = ev.getParameterExtents()
    ok, pts = ev.getStrokes(p0, p1, STROKE_TOL)
    pts = [_xy(p) for p in pts]
    circ = adsk.fusion.SketchCircle.cast(curve)
    if circ:
        c = _xy(circ.centerSketchPoint.geometry)
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        return Piece('circle', pts, c, circ.radius)
    arc = adsk.fusion.SketchArc.cast(curve)
    if arc:
        # Fusion arcs run counter-clockwise from start to end
        c = _xy(arc.centerSketchPoint.geometry)
        s = _xy(arc.startSketchPoint.geometry)
        e = _xy(arc.endSketchPoint.geometry)
        if pts and (abs(pts[0][0] - e[0]) + abs(pts[0][1] - e[1]) <
                    abs(pts[0][0] - s[0]) + abs(pts[0][1] - s[1])):
            pts.reverse()
        pts[0] = s
        pts[-1] = e
        return Piece('arc', pts, c, arc.radius)
    return Piece('curve', pts)


def project_entities(sketch, entities):
    """Project entities into the sketch; returns the created sketch curves."""
    curves = []
    for ent in entities:
        res = sketch.project(ent)
        for k in range(res.count):
            c = adsk.fusion.SketchCurve.cast(res.item(k))
            if c:
                curves.append(c)
    return curves


def read_plate(sketch, face, keepout_entities):
    """Returns (outer, holes, keepouts) as engine piece loops in sketch space."""
    # the sketch may already hold auto-projected edges (user preference)
    for c in [sketch.sketchCurves.item(i) for i in range(sketch.sketchCurves.count)]:
        try:
            c.deleteMe()
        except Exception:
            pass

    plate_curves = project_entities(sketch, [face])
    pieces = [curve_to_piece(c) for c in plate_curves]
    loops = engine.chain_pieces(pieces)
    outer, holes = engine.split_outer(loops)
    for c in plate_curves:
        try:
            c.isConstruction = True
        except Exception:
            try:
                c.deleteMe()
            except Exception:
                pass

    keepouts = []
    if keepout_entities:
        ents = []
        for e in keepout_entities:
            prof = adsk.fusion.Profile.cast(e)
            if prof:
                for lp in prof.profileLoops:
                    for pc in lp.profileCurves:
                        ents.append(pc.sketchEntity)
            else:
                ents.append(e)
        ko_curves = project_entities(sketch, ents)
        ko_loops = engine.chain_pieces([curve_to_piece(c) for c in ko_curves])
        keepouts.extend(ko_loops)
        for c in ko_curves:
            try:
                c.deleteMe()
            except Exception:
                pass
    return outer, holes, keepouts


# ---------------------------------------------------------------------------
# writing geometry
# ---------------------------------------------------------------------------

def _p3(p):
    return adsk.core.Point3D.create(p[0], p[1], 0)


def _d2(sp, p):
    g = sp.geometry
    return (g.x - p[0]) ** 2 + (g.y - p[1]) ** 2


def draw_pockets(sketch, pockets):
    lines = sketch.sketchCurves.sketchLines
    arcs = sketch.sketchCurves.sketchArcs
    circles = sketch.sketchCurves.sketchCircles
    sketch.isComputeDeferred = True
    try:
        for loop in pockets:
            if len(loop) == 1 and loop[0].kind == 'circle':
                circles.addByCenterRadius(_p3(loop[0].c), loop[0].r)
                continue
            first = None
            prev = None
            n = len(loop)
            for i, pr in enumerate(loop):
                start = prev if prev is not None else _p3(pr.a)
                end = first if (i == n - 1 and first is not None) else _p3(pr.b)
                if pr.kind == 'line':
                    ent = lines.addByTwoPoints(start, end)
                    s_sp, e_sp = ent.startSketchPoint, ent.endSketchPoint
                else:
                    ent = arcs.addByThreePoints(start, _p3(pr.mid()), end)
                    s_sp, e_sp = ent.startSketchPoint, ent.endSketchPoint
                    if _d2(s_sp, pr.a) > _d2(e_sp, pr.a):
                        s_sp, e_sp = e_sp, s_sp
                if first is None:
                    first = s_sp
                prev = e_sp
    finally:
        sketch.isComputeDeferred = False


def cut_pockets(comp, sketch, body, face, through, depth):
    profiles = adsk.core.ObjectCollection.create()
    for prof in sketch.profiles:
        profiles.add(prof)
    if profiles.count == 0:
        return None
    extrudes = comp.features.extrudeFeatures
    ext_in = extrudes.createInput(profiles, adsk.fusion.FeatureOperations.CutFeatureOperation)

    # cut into the material: opposite the face's outward normal
    direction = adsk.fusion.ExtentDirections.NegativeExtentDirection
    try:
        ok, fn = face.evaluator.getNormalAtPoint(face.pointOnFace)
        sn = sketch.xDirection.crossProduct(sketch.yDirection)
        if ok and fn.dotProduct(sn) < 0:
            direction = adsk.fusion.ExtentDirections.PositiveExtentDirection
    except Exception:
        pass

    if through:
        extent = adsk.fusion.ThroughAllExtentDefinition.create()
    else:
        extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(depth))
    ext_in.setOneSideExtent(extent, direction)
    ext_in.participantBodies = [body]
    return extrudes.add(ext_in)


# ---------------------------------------------------------------------------
# full operation
# ---------------------------------------------------------------------------

_cache = {}


def _fingerprint(loops):
    fp = []
    for lp in loops:
        pts = engine.loop_points(lp)
        fp.append((len(pts), round(sum(p[0] for p in pts), 6), round(sum(p[1] for p in pts), 6)))
    return tuple(fp)


def run(face_sel, keepout_sel, settings, operation, depth, name):
    """Create the sketch (and cut). Returns (result, sketch, feature)."""
    face = native(face_sel)
    body = face.body
    comp = body.parentComponent
    sketch = comp.sketches.add(face)
    sketch.name = name
    ko = [native(e) for e in keepout_sel]
    outer, holes, keepouts = read_plate(sketch, face, ko)
    if outer is None:
        raise RuntimeError('Could not read the outline of the selected face.')

    key = (_fingerprint([outer] + holes + keepouts), settings.key())
    res = _cache.get(key)
    if res is None:
        res = engine.generate(outer, holes, settings, keepouts)
        _cache.clear()
        _cache[key] = res

    draw_pockets(sketch, res.pockets)
    feature = None
    if operation != 'sketch' and res.pockets:
        feature = cut_pockets(comp, sketch, body, face, operation == 'through', depth)
        if feature:
            feature.name = name
    return res, sketch, feature


def group_timeline(design, sketch, feature, name):
    try:
        if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
            return
        i0 = sketch.timelineObject.index
        i1 = feature.timelineObject.index if feature else i0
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
    if res.dropped:
        txt += '<br>%d tiny/unmachinable pockets skipped' % res.dropped
    txt += '<br><i>computed in %.1f s</i>' % res.seconds
    return txt
