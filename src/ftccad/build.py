"""Building the parts in Fusion from the loops in ``shapes`` (millimetres in,
Fusion's centimetres out)."""

import math

import adsk.core
import adsk.fusion

from . import shapes as S

MM = 0.1   # centimetres per millimetre
NEW = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
JOIN = adsk.fusion.FeatureOperations.JoinFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation


def vi(mm):
    return adsk.core.ValueInput.createByReal(mm * MM)


def new_component(design, name, x=0.0, y=0.0, z=0.0, angle=0.0, frame=None,
                  parent=None):
    """A new component in the root (or in the component ``parent``), placed at (x, y, z) mm and turned by
    ``angle`` about Z; with ``frame`` (see ``placement.frame``) those are
    in the frame, not the design: on the picked shafts."""
    m = adsk.core.Matrix3D.create()
    if frame is not None:
        m = frame_matrix(frame, x, y, z, angle)
    else:
        if angle:
            m.setToRotation(angle, adsk.core.Vector3D.create(0, 0, 1),
                            adsk.core.Point3D.create(0, 0, 0))
        m.translation = adsk.core.Vector3D.create(x * MM, y * MM, z * MM)
    occ = (parent or design.rootComponent).occurrences.addNewComponent(m)
    comp = occ.component
    comp.name = name
    return occ, comp


def frame_matrix(frame, x=0.0, y=0.0, z=0.0, angle=0.0):
    """The placement of a part at (x, y, z) mm in ``frame``, turned by
    ``angle`` about its z."""
    from . import placement as PL
    m = adsk.core.Matrix3D.create()
    o = PL.to_world(frame, x, y, z)
    ax, ay, az = PL.turned_axes(frame, angle)
    m.setWithCoordinateSystem(adsk.core.Point3D.create(*o), adsk.core.Vector3D.create(*ax),
                              adsk.core.Vector3D.create(*ay), adsk.core.Vector3D.create(*az))
    return m


def add_copy(design, comp, frame, parent=None):
    """Another occurrence of ``comp`` (the same part, not a new one),
    placed in ``frame``, in the root or in the component ``parent``."""
    return (parent or design.rootComponent).occurrences.addExistingComponent(comp, frame_matrix(frame))


def plane_at(comp, z):
    if abs(z) < 1e-9:
        return comp.xYConstructionPlane
    planes = comp.constructionPlanes
    inp = planes.createInput()
    inp.setByOffset(comp.xYConstructionPlane, vi(z))
    return planes.add(inp)


class Sketch(object):
    """A sketch on an XY plane at height z (mm), drawing in component x/y mm."""

    def __init__(self, comp, z=0.0, name=None):
        self.comp = comp
        self.z = z
        self.sk = comp.sketches.add(plane_at(comp, z))
        if name:
            self.sk.name = name
        # how component x/y map into this sketch (worked out once, so the
        # thousands of points of a gear need no API call each)
        o = self.sk.modelToSketchSpace(adsk.core.Point3D.create(0, 0, z * MM))
        ex = self.sk.modelToSketchSpace(adsk.core.Point3D.create(1, 0, z * MM))
        ey = self.sk.modelToSketchSpace(adsk.core.Point3D.create(0, 1, z * MM))
        self._o = (o.x, o.y)
        self._ex = (ex.x - o.x, ex.y - o.y)
        self._ey = (ey.x - o.x, ey.y - o.y)

    def pt(self, p):
        x, y = p[0] * MM, p[1] * MM
        return adsk.core.Point3D.create(self._o[0] + self._ex[0] * x + self._ey[0] * y,
                                        self._o[1] + self._ex[1] * x + self._ey[1] * y, 0)

    def draw(self, loop):
        """Draw a closed loop as connected sketch curves."""
        curves = self.sk.sketchCurves
        if len(loop) == 1 and loop[0].kind == 'circle':
            return [curves.sketchCircles.addByCenterRadius(self.pt(loop[0].c), loop[0].r * MM)]
        pieces = [pc for pc in loop if not _degenerate(pc)]
        try:
            self.sk.isComputeDeferred = True
        except Exception:
            pass
        try:
            return self._draw(curves, pieces)
        finally:
            try:
                self.sk.isComputeDeferred = False
            except Exception:
                pass

    def _draw(self, curves, pieces):
        out = []
        first = cur = None
        n = len(pieces)
        for i, pc in enumerate(pieces):
            start = cur if cur is not None else self.pt(pc.start)
            end = first if (i == n - 1 and first is not None) else self.pt(pc.end)
            if pc.kind == 'line':
                c = curves.sketchLines.addByTwoPoints(start, end)
                s_pt, e_pt = c.startSketchPoint, c.endSketchPoint
            elif pc.kind == 'arc':
                c = curves.sketchArcs.addByThreePoints(start, self.pt(pc.mid), end)
                s_pt, e_pt = _ends(c, self.pt(pc.start), self.pt(pc.end))
            else:
                coll = adsk.core.ObjectCollection.create()
                coll.add(start)
                for p in pc.pts[1:-1]:
                    coll.add(self.pt(p))
                coll.add(end)
                c = curves.sketchFittedSplines.add(coll)
                s_pt, e_pt = c.startSketchPoint, c.endSketchPoint
            if first is None:
                first = s_pt
            cur = e_pt
            out.append(c)
        return out

    def profiles(self):
        return [self.sk.profiles.item(i) for i in range(self.sk.profiles.count)]

    def profile(self, loops=None):
        """The biggest profile, or the biggest one bounded by ``loops`` loops
        (2 = a ring such as a gear with its bore)."""
        best, best_a = None, -1.0
        for p in self.profiles():
            if loops is not None and p.profileLoops.count != loops:
                continue
            a = p.areaProperties(adsk.fusion.CalculationAccuracy.LowCalculationAccuracy).area
            if a > best_a:
                best, best_a = p, a
        return best


class SectionSketch(Sketch):
    """A sketch on the component's XZ plane drawing in (radius, z) mm, for
    profiles turned about the Z axis."""

    def __init__(self, comp, name=None):
        self.comp = comp
        self.z = 0.0
        self.sk = comp.sketches.add(comp.xZConstructionPlane)
        if name:
            self.sk.name = name
        o = self.sk.modelToSketchSpace(adsk.core.Point3D.create(0, 0, 0))
        ex = self.sk.modelToSketchSpace(adsk.core.Point3D.create(1, 0, 0))
        ey = self.sk.modelToSketchSpace(adsk.core.Point3D.create(0, 0, 1))
        self._o = (o.x, o.y)
        self._ex = (ex.x - o.x, ex.y - o.y)
        self._ey = (ey.x - o.x, ey.y - o.y)


def revolve_cut(comp, loops, name=None):
    """Cut the rings made by turning each (radius, z) loop once about Z."""
    loops = [lp for lp in loops if lp]
    if not loops:
        return None
    sk = SectionSketch(comp, name)
    for lp in loops:
        sk.draw(lp)
    coll = adsk.core.ObjectCollection.create()
    for p in sk.profiles():
        coll.add(p)
    rev = comp.features.revolveFeatures
    inp = rev.createInput(coll, comp.zConstructionAxis, CUT)
    inp.setAngleExtent(False, adsk.core.ValueInput.createByReal(2 * math.pi))
    _own_bodies(comp, inp)
    return rev.add(inp)


def _own_bodies(comp, inp):
    """A cut changes only the part being made: never a plate, shaft or
    anything else of the design it happens to touch."""
    inp.participantBodies = bodies(comp)


def extrude_all(comp, sk, height, op=NEW):
    """Extrude every profile of a sketch (many separate loops) at once."""
    coll = adsk.core.ObjectCollection.create()
    for p in sk.profiles():
        coll.add(p)
    return extrude(comp, coll, height, op)


def _degenerate(pc):
    if pc.kind == 'line':
        return S.dist(pc.a, pc.b) < 1e-5
    if pc.kind == 'arc':
        return abs(pc.sweep * pc.r) < 1e-5
    if pc.kind == 'spline':
        return len(pc.pts) < 2 or S.dist(pc.pts[0], pc.pts[-1]) < 1e-6 and len(pc.pts) < 3
    return False


def _ends(curve, p_start, p_end):
    """The sketch points of a curve at our start and end (Fusion keeps arcs
    counter-clockwise, so a clockwise arc comes back reversed)."""
    a, b = curve.startSketchPoint, curve.endSketchPoint
    if a.geometry.distanceTo(p_end) < b.geometry.distanceTo(p_end):
        return b, a
    return a, b


def extrude(comp, profile, height, op=NEW):
    """Extrude up by ``height`` mm from the profile's plane. A cut changes
    only this component's own bodies."""
    ext = comp.features.extrudeFeatures
    if op != CUT:
        return ext.addSimple(profile, vi(height), op)
    inp = ext.createInput(profile, op)
    inp.setDistanceExtent(False, vi(height))
    _own_bodies(comp, inp)
    return ext.add(inp)


def disc(comp, z, height, radius, op=JOIN, name=None):
    sk = Sketch(comp, z, name)
    sk.draw([S.Circle((0.0, 0.0), radius)])
    return extrude(comp, sk.profile(), height, op)


def cut_loop(comp, loop, z, height, name=None):
    """Cut a loop (a bore) from z up through ``height`` mm."""
    if not loop:
        return None
    sk = Sketch(comp, z, name)
    sk.draw(loop)
    return extrude(comp, sk.profile(), height, CUT)


def has_twist_sweep():
    return hasattr(adsk.fusion.SweepFeatureInput, 'twistAngle')


def twisted(comp, loop, z0, length, twist, op=NEW, name=None, sections=None):
    """A prism of the loop from z0 over ``length`` mm (negative = downwards)
    whose section turns by ``twist`` radians about Z on the way, like a
    helical gear. Uses Sweep with a twist angle where Fusion offers it, else
    a loft through turned copies of the loop."""
    if has_twist_sweep() and sections is None:
        sk = Sketch(comp, z0, name)
        sk.draw(loop)
        prof = sk.profile()
        psk = comp.sketches.add(comp.xZConstructionPlane)
        a = psk.modelToSketchSpace(adsk.core.Point3D.create(0, 0, z0 * MM))
        b = psk.modelToSketchSpace(adsk.core.Point3D.create(0, 0, (z0 + length) * MM))
        line = psk.sketchCurves.sketchLines.addByTwoPoints(a, b)
        path = comp.features.createPath(line, False)
        si = comp.features.sweepFeatures.createInput(prof, path, op)
        # the twist turns the section about the path, which runs down for a
        # negative length: keep the turn about +Z the same either way
        si.twistAngle = adsk.core.ValueInput.createByReal(twist if length > 0 else -twist)
        return comp.features.sweepFeatures.add(si)
    n = sections or max(2, int(math.ceil(abs(twist) / math.radians(6))))
    n = min(n, 16)
    li = comp.features.loftFeatures.createInput(op)
    for i in range(n + 1):
        t = i / float(n)
        sk = Sketch(comp, z0 + length * t, name)
        sk.draw(S.rotate_loop(loop, twist * t))
        li.loftSections.add(sk.profile())
    li.isSolid = True
    return comp.features.loftFeatures.add(li)


def prism(comp, loop, z0, length, op=NEW, name=None):
    sk = Sketch(comp, z0, name)
    sk.draw(loop)
    return extrude(comp, sk.profile(), length, op)


def solid_body(plan):
    """A body built in memory from ``standoffs.solid_plan``-style steps
    (mm): no sketch, no feature, nothing else in the design touched."""
    tbm = adsk.fusion.TemporaryBRepManager.get()
    kinds = {'intersect': adsk.fusion.BooleanTypes.IntersectionBooleanType,
             'subtract': adsk.fusion.BooleanTypes.DifferenceBooleanType}
    if any(step[0] == 'union' for step in plan):
        kinds['union'] = adsk.fusion.BooleanTypes.UnionBooleanType
    body = None
    for step in plan:
        tool = _solid(tbm, step)
        if body is None:
            body = tool
        elif not tbm.booleanOperation(body, tool, kinds[step[0]]):
            raise RuntimeError('could not %s a %s' % step[:2])
    return body


def _solid(tbm, step):
    P = adsk.core.Point3D.create
    if step[1] == 'cone':
        _op, _k, z0, r0, z1, r1 = step
        try:
            return tbm.createCylinderOrCone(P(0, 0, z0 * MM), r0 * MM, P(0, 0, z1 * MM), r1 * MM)
        except Exception:
            if min(r0, r1) > 0:
                raise
            # a cone to a point: just short of it
            return tbm.createCylinderOrCone(P(0, 0, z0 * MM), max(r0, 1e-3) * MM,
                                            P(0, 0, z1 * MM), max(r1, 1e-3) * MM)
    if step[1] == 'part':
        return solid_body(step[2])
    if step[1] == 'sphere':
        return tbm.createSphere(P(0, 0, step[2] * MM), step[3] * MM)
    if step[1] == 'bar':
        _op, _k, ang, long_, width, z0, z1 = step
    else:
        _op, _k, ang, width, z0, z1 = step
        long_, width = width, 100 * width
    box = adsk.core.OrientedBoundingBox3D.create(
        P(0, 0, (z0 + z1) / 2.0 * MM), adsk.core.Vector3D.create(math.cos(ang), math.sin(ang), 0),
        adsk.core.Vector3D.create(-math.sin(ang), math.cos(ang), 0), long_ * MM, width * MM,
        (z1 - z0) * MM)
    return tbm.createBox(box)


def copy_body(body):
    """A copy of a body made in memory (the original stays for reuse)."""
    return adsk.fusion.TemporaryBRepManager.get().copy(body)


def show_copies(design, body, frames, rgb=(118, 178, 225)):
    """Draw ``body`` (made in memory) in each frame, on screen only: nothing
    is added to the design. Returns the drawing, to delete later."""
    group = design.rootComponent.customGraphicsGroups.add()
    try:
        color = adsk.fusion.CustomGraphicsSolidColorEffect.create(
            adsk.core.Color.create(rgb[0], rgb[1], rgb[2], 255))
    except Exception:
        color = None
    for fr in frames:
        g = group.addBRepBody(body)
        g.transform = frame_matrix(fr)
        if color is not None:
            g.color = color
    return group


def show_parts(design, parts):
    """Like ``show_copies`` for several bodies: [(body, frames, rgb)], all in
    one drawing."""
    group = design.rootComponent.customGraphicsGroups.add()
    for body, frames, rgb in parts:
        color = None
        try:
            color = adsk.fusion.CustomGraphicsSolidColorEffect.create(
                adsk.core.Color.create(rgb[0], rgb[1], rgb[2], 255))
        except Exception:
            pass
        for fr in frames:
            g = group.addBRepBody(body)
            g.transform = frame_matrix(fr)
            if color is not None:
                g.color = color
    return group


def countersink(holes):
    """Cut countersinks into the plates' own holes: [(edge, depth mm)], each
    a 45 deg chamfer of the hole's edge (so a 90 deg countersink). One
    chamfer feature per plate's component, editable like any other. Returns
    how many could not be cut."""
    parts, seen = [], set()
    for edge, depth in holes:
        native = getattr(edge, 'nativeObject', None) or edge
        comp = native.body.parentComponent
        try:
            tag = native.entityToken
        except Exception:
            tag = id(native)
        if tag in seen:            # the same plate used twice in the design
            continue
        seen.add(tag)
        for p in parts:
            if p[0] == comp:
                break
        else:
            p = (comp, [])
            parts.append(p)
        p[1].append((native, round(depth, 3)))
    failed = 0
    for comp, edges in parts:
        try:
            _chamfer(comp, edges)
        except Exception:
            # one hole too near an edge or another hole stops them all: cut
            # them one by one
            for one in edges:
                try:
                    _chamfer(comp, [one])
                except Exception:
                    failed += 1
    return failed


def _chamfer(comp, edges):
    feats = comp.features.chamferFeatures
    inp = feats.createInput2()
    by_depth = {}
    for e, d in edges:
        by_depth.setdefault(d, []).append(e)
    for d in sorted(by_depth):
        coll = adsk.core.ObjectCollection.create()
        for e in by_depth[d]:
            coll.add(e)
        inp.chamferEdgeSets.addEqualDistanceChamferEdgeSet(coll, vi(d), True)
    feat = feats.add(inp)
    if feat is None:
        raise RuntimeError('no chamfer')
    feat.name = 'Countersinks'
    return feat


def remember(comp, maker, sku, title):
    """Tell the Buy List what this part is (attributes, as Part Import)."""
    for key, value in (('maker', maker), ('sku', sku), ('title', title)):
        try:
            comp.attributes.add('FTCToolkit', key, value)
        except Exception:
            pass


def add_body(design, comp, body, name):
    """Put a body made in memory into ``comp`` (in a base feature, for a
    design with a timeline)."""
    try:
        parametric = design.designType == adsk.fusion.DesignTypes.ParametricDesignType
    except Exception:
        parametric = True
    if not parametric:
        return comp.bRepBodies.add(body)
    bf = comp.features.baseFeatures.add()
    bf.startEdit()
    try:
        out = comp.bRepBodies.add(body, bf)
    finally:
        bf.finishEdit()
    bf.name = name
    return out


def bodies(comp):
    return [comp.bRepBodies.item(i) for i in range(comp.bRepBodies.count)]
