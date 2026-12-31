"""Run the four FTC add-ins against a small fake ``adsk`` API.

Checks what can be checked without Fusion: every dialog builds, reads back
the values it was given, validates and describes itself; and every part is
built as sketches whose curves form closed chains (each sketch point shared
by exactly two curves), with the features called in a sensible order, both
with Sweep's twist angle and with the loft fallback for helical gears.
"""

import importlib
import json
import math
import os
import re
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import build as BUILD  # noqa: E402
# the add-ins as Fusion loads them, put together in a scratch folder
BUILT = BUILD.build(tempfile.mkdtemp(prefix='ftc_build_'))
sys.path.insert(0, BUILT)


# ---------------------------------------------------------------- adsk.core
class Point3D(object):
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    @classmethod
    def create(cls, x=0.0, y=0.0, z=0.0):
        return cls(x, y, z)

    def distanceTo(self, o):
        return math.sqrt((self.x - o.x) ** 2 + (self.y - o.y) ** 2 + (self.z - o.z) ** 2)


class Vector3D(Point3D):
    pass


class Matrix3D(object):
    def __init__(self):
        self.translation = Vector3D()
        self.rotation = 0.0

    @classmethod
    def create(cls):
        return cls()

    def setToRotation(self, angle, axis, origin):
        self.rotation = angle
        return True

    def setWithCoordinateSystem(self, origin, x, y, z):
        self.translation = Vector3D(origin.x, origin.y, origin.z)
        self.axes = [(v.x, v.y, v.z) for v in (x, y, z)]
        for v in self.axes:      # a right-handed set of unit vectors
            assert abs(sum(c * c for c in v) - 1) < 1e-9
        cx = (self.axes[0][1] * self.axes[1][2] - self.axes[0][2] * self.axes[1][1],
              self.axes[0][2] * self.axes[1][0] - self.axes[0][0] * self.axes[1][2],
              self.axes[0][0] * self.axes[1][1] - self.axes[0][1] * self.axes[1][0])
        assert all(abs(cx[i] - self.axes[2][i]) < 1e-9 for i in range(3))
        return True


class ValueInput(object):
    def __init__(self, real=None, text=None):
        self.real, self.text = real, text

    @classmethod
    def createByReal(cls, v):
        return cls(real=float(v))

    @classmethod
    def createByString(cls, s):
        m = re.match(r'\s*([-0-9.eE]+)\s*(deg|mm)?', s)
        v = float(m.group(1))
        if m.group(2) == 'deg':
            v = math.radians(v)
        elif m.group(2) == 'mm':
            v *= 0.1
        return cls(real=v, text=s)


class ObjectCollection(list):
    @classmethod
    def create(cls):
        return cls()

    def add(self, o):
        self.append(o)


# ------------------------------------------------------- dialog inputs (fake)
class Input(object):
    def __init__(self, id_, value=None):
        self.id = id_
        self.value = value
        self.isVisible = True
        self.tooltip = ''


class ListItem(object):
    def __init__(self, name, sel):
        self.name, self.isSelected = name, sel


class ListItems(object):
    def __init__(self):
        self.items = []

    def add(self, name, sel, icon=''):
        self.items.append(ListItem(name, sel))

    def clear(self):
        self.items = []

    @property
    def count(self):
        return len(self.items)

    def item(self, i):
        return self.items[i]


class DropDown(Input):
    def __init__(self, id_):
        Input.__init__(self, id_)
        self.listItems = ListItems()

    @property
    def selectedItem(self):
        for it in self.listItems.items:
            if it.isSelected:
                return it
        return None


class Selection(Input):
    """A selection input holding picked entities (``picked``)."""

    def __init__(self, id_):
        Input.__init__(self, id_)
        self.picked = []
        self.filters = []
        self.limits = None

    def addSelectionFilter(self, f):
        self.filters.append(f)

    def setSelectionLimits(self, lo, hi):
        self.limits = (lo, hi)

    @property
    def selectionCount(self):
        return len(self.picked)

    def selection(self, i):
        return types.SimpleNamespace(entity=self.picked[i])

    def clearSelection(self):
        self.picked = []
        return True

    def addSelection(self, e):
        self.picked.append(e)
        return True


class Distance(Input):
    def setManipulator(self, origin, direction):
        self.manipulator = ((origin.x, origin.y, origin.z), (direction.x, direction.y, direction.z))


class Inputs(object):
    def __init__(self, registry):
        self.reg = registry

    def addSelectionInput(self, id_, label, prompt):
        return self._add(Selection(id_))

    def addDistanceValueCommandInput(self, id_, label, vi):
        return self._add(Distance(id_, vi.real))

    def addStringValueInput(self, id_, label, text):
        return self._add(Input(id_, text))

    def _add(self, inp):
        assert inp.id not in self.reg, 'duplicate input id %s' % inp.id
        self.reg[inp.id] = inp
        return inp

    def addValueInput(self, id_, label, unit, vi):
        return self._add(Input(id_, vi.real))

    def addIntegerSpinnerCommandInput(self, id_, label, lo, hi, step, val):
        assert lo <= val <= hi, (id_, val)
        return self._add(Input(id_, int(val)))

    def addFloatSpinnerCommandInput(self, id_, label, unit, lo, hi, step, val):
        return self._add(Input(id_, float(val)))

    def addBoolValueInput(self, id_, label, is_check, icon, val):
        return self._add(Input(id_, bool(val)))

    def addDropDownCommandInput(self, id_, label, style):
        return self._add(DropDown(id_))

    def addGroupCommandInput(self, id_, label):
        g = self._add(Input(id_))
        g.children = Inputs(self.reg)
        g.isExpanded = True
        return g

    def addTextBoxCommandInput(self, id_, label, text, rows, ro):
        t = self._add(Input(id_))
        t.formattedText = text
        t.isFullWidth = False
        return t

    def itemById(self, id_):
        return self.reg.get(id_)


core = types.ModuleType('adsk.core')
core.Point3D, core.Vector3D, core.Matrix3D = Point3D, Vector3D, Matrix3D
core.ValueInput, core.ObjectCollection = ValueInput, ObjectCollection
core.DropDownStyles = types.SimpleNamespace(TextListDropDownStyle=0)
for _n in ('CommandCreatedEventHandler', 'CommandEventHandler', 'InputChangedEventHandler',
           'ValidateInputsEventHandler'):
    setattr(core, _n, object)


# ----------------------------------------------------------- adsk.fusion
class Ops(object):
    NewBodyFeatureOperation = 'new'
    JoinFeatureOperation = 'join'
    CutFeatureOperation = 'cut'


class Plane(object):
    """origin + sketch x / y axes in component space (cm)."""

    def __init__(self, o, ex, ey):
        self.o, self.ex, self.ey = o, ex, ey


class SketchPoint(object):
    def __init__(self, p):
        self.geometry = Point3D(p.x, p.y, 0.0)


class Curve(object):
    def __init__(self, kind, a, b, pts, center=None, radius=None):
        self.kind, self.startSketchPoint, self.endSketchPoint = kind, a, b
        self.pts, self.center, self.radius = pts, center, radius


def _sp(p):
    return p if isinstance(p, SketchPoint) else SketchPoint(p)


def _xy(p):
    g = p.geometry if isinstance(p, SketchPoint) else p
    return (g.x, g.y)


class Curves(object):
    def __init__(self, sk):
        self.sk = sk
        self.sketchLines = types.SimpleNamespace(addByTwoPoints=self.line)
        self.sketchArcs = types.SimpleNamespace(addByThreePoints=self.arc)
        self.sketchCircles = types.SimpleNamespace(addByCenterRadius=self.circle)
        self.sketchFittedSplines = types.SimpleNamespace(add=self.spline)

    def _keep(self, c):
        self.sk.curves.append(c)
        return c

    def line(self, a, b):
        a, b = _sp(a), _sp(b)
        return self._keep(Curve('line', a, b, [_xy(a), _xy(b)]))

    def arc(self, a, m, b):
        a, b = _sp(a), _sp(b)
        p0, p1, p2 = _xy(a), _xy(m), _xy(b)
        cr = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
        assert abs(cr) > 1e-14, 'collinear arc points'
        pts = [p0, p1, p2]
        if cr < 0:          # Fusion keeps arcs counter-clockwise
            a, b = b, a
            pts = pts[::-1]
        return self._keep(Curve('arc', a, b, pts))

    def circle(self, c, r):
        sp = SketchPoint(c)
        cc = _xy(sp)
        pts = [(cc[0] + r * math.cos(t * math.pi / 32), cc[1] + r * math.sin(t * math.pi / 32))
               for t in range(64)]
        return self._keep(Curve('circle', None, None, pts, cc, r))

    def spline(self, coll):
        assert len(coll) >= 2
        a, b = _sp(coll[0]), _sp(coll[-1])
        return self._keep(Curve('spline', a, b, [_xy(p) for p in coll]))


class Profile(object):
    def __init__(self, loops, area):
        self.profileLoops = types.SimpleNamespace(count=len(loops))
        self.loops = loops
        self._area = area

    def areaProperties(self, acc=None):
        return types.SimpleNamespace(area=self._area)


def _area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                     for i in range(len(pts)))


def _inside(p, pts):
    x, y = p
    c = False
    j = len(pts) - 1
    for i in range(len(pts)):
        if (pts[i][1] > y) != (pts[j][1] > y):
            if x < pts[i][0] + (y - pts[i][1]) * (pts[j][0] - pts[i][0]) / (pts[j][1] - pts[i][1]):
                c = not c
        j = i
    return c


class Sketch(object):
    def __init__(self, plane):
        self.plane = plane
        self.curves = []
        self.isComputeDeferred = False
        self.name = ''
        self.sketchCurves = Curves(self)

    def modelToSketchSpace(self, p):
        o, ex, ey = self.plane.o, self.plane.ex, self.plane.ey
        d = (p.x - o[0], p.y - o[1], p.z - o[2])
        return Point3D(sum(d[i] * ex[i] for i in range(3)), sum(d[i] * ey[i] for i in range(3)), 0)

    def chains(self):
        """Closed loops of curves: every sketch point must join exactly two."""
        loops = []
        deg = {}
        for c in self.curves:
            if c.kind == 'circle':
                loops.append(c.pts)
                continue
            for p in (c.startSketchPoint, c.endSketchPoint):
                deg[id(p)] = deg.get(id(p), 0) + 1
        assert all(v == 2 for v in deg.values()), 'open chain in sketch %s' % self.name
        rest = [c for c in self.curves if c.kind != 'circle']
        while rest:
            c = rest.pop(0)
            start = c.startSketchPoint
            pts = list(c.pts)
            cur = c.endSketchPoint
            while cur is not start:
                nxt = [q for q in rest if q.startSketchPoint is cur or q.endSketchPoint is cur][0]
                rest.remove(nxt)
                seg = nxt.pts if nxt.startSketchPoint is cur else nxt.pts[::-1]
                pts.extend(seg[1:])
                cur = nxt.endSketchPoint if nxt.startSketchPoint is cur else nxt.startSketchPoint
            loops.append(pts[:-1])
        return loops

    @property
    def profiles(self):
        loops = self.chains()
        profs = []
        for i, L in enumerate(loops):
            inner = [M for j, M in enumerate(loops) if j != i and _inside(M[0], L)]
            # only loops directly inside this one
            direct = [M for M in inner if not any(_inside(M[0], K) for K in inner if K is not M)]
            area = abs(_area(L)) - sum(abs(_area(M)) for M in direct)
            profs.append(Profile([L] + direct, area))
        return types.SimpleNamespace(count=len(profs), item=lambda i: profs[i])


class Features(object):
    def __init__(self, comp):
        self.comp = comp
        self.log = comp.log
        self.extrudeFeatures = types.SimpleNamespace(addSimple=self.extrude_simple,
                                                     createInput=self.extrude_input,
                                                     add=self.extrude_add)
        self.sweepFeatures = types.SimpleNamespace(createInput=self.sweep_input, add=self.sweep)
        self.loftFeatures = types.SimpleNamespace(createInput=self.loft_input, add=self.loft)
        self.revolveFeatures = types.SimpleNamespace(createInput=self.revolve_input, add=self.revolve)
        self.baseFeatures = types.SimpleNamespace(add=self.base_feature)
        self.chamferFeatures = types.SimpleNamespace(createInput2=self.chamfer_input,
                                                     add=self.chamfer)

    def chamfer_input(self):
        inp = types.SimpleNamespace(sets=[])

        def add(edges, dist, tangent):
            inp.sets.append((list(edges), dist.real))
        inp.chamferEdgeSets = types.SimpleNamespace(addEqualDistanceChamferEdgeSet=add)
        return inp

    def chamfer(self, inp):
        for edges, _d in inp.sets:
            if any(getattr(e, 'blocked', False) for e in edges):
                raise RuntimeError('chamfer failed')
        self.log.append(('chamfer', inp.sets))
        return types.SimpleNamespace(name='')

    def base_feature(self):
        bf = types.SimpleNamespace(editing=False, name='')

        def start():
            bf.editing = True

        def finish():
            bf.editing = False
        bf.startEdit, bf.finishEdit = start, finish
        return bf

    def _body(self, op):
        if op == 'new':
            self.comp.bodies.append(object())
        else:
            assert self.comp.bodies, '%s before any body' % op

    def extrude(self, prof, dist, op):
        if isinstance(prof, ObjectCollection):
            assert len(prof) and all(isinstance(p, Profile) for p in prof), 'no profile to extrude'
        else:
            assert isinstance(prof, Profile), 'no profile to extrude'
        assert dist.real > 0
        self._body(op)
        self.log.append(('extrude', op, dist.real, prof))
        return object()

    def extrude_simple(self, prof, dist, op):
        assert op != 'cut', 'a cut must be limited to its part (createInput)'
        return self.extrude(prof, dist, op)

    def extrude_input(self, prof, op):
        inp = types.SimpleNamespace(prof=prof, op=op, dist=None, participantBodies=None)

        def ext(sym, v):
            inp.dist = v
        inp.setDistanceExtent = ext
        return inp

    def extrude_add(self, inp):
        _cuts_own(self.comp, inp)
        return self.extrude(inp.prof, inp.dist, inp.op)

    def revolve_input(self, profs, axis, op):
        assert axis == 'z-axis'
        assert len(profs) and all(isinstance(p, Profile) for p in profs)
        inp = types.SimpleNamespace(profs=profs, op=op, angle=None)

        def ext(sym, v):
            inp.angle = v.real
        inp.setAngleExtent = ext
        return inp

    def revolve(self, inp):
        assert abs(inp.angle - 2 * math.pi) < 1e-9
        _cuts_own(self.comp, inp)
        self._body(inp.op)
        self.log.append(('revolve', inp.op, len(inp.profs), inp.profs))
        return object()

    def createPath(self, line, chain=True):
        return types.SimpleNamespace(line=line)

    def sweep_input(self, prof, path, op):
        assert isinstance(prof, Profile)
        return SweepFeatureInput(prof, path, op)

    def sweep(self, si):
        self._body(si.op)
        self.log.append(('sweep', si.op, si.twistAngle.real, si.prof))
        return object()

    def loft_input(self, op):
        return types.SimpleNamespace(op=op, loftSections=ObjectCollection(), isSolid=False)

    def loft(self, li):
        assert li.isSolid and len(li.loftSections) >= 2
        assert all(isinstance(p, Profile) for p in li.loftSections)
        self._body(li.op)
        self.log.append(('loft', li.op, len(li.loftSections), None))
        return object()


class SweepFeatureInput(object):
    twistAngle = None     # a property on the class, as in Fusion's API

    def __init__(self, prof=None, path=None, op=None):
        self.prof, self.path, self.op = prof, path, op
        self.twistAngle = ValueInput(0.0)


class Component(object):
    def __init__(self, design):
        self.design = design
        self.name = ''
        self.log = []
        self.bodies = []
        self.sketch_list = []
        self.xYConstructionPlane = Plane((0, 0, 0), (1, 0, 0), (0, 1, 0))
        self.xZConstructionPlane = Plane((0, 0, 0), (1, 0, 0), (0, 0, -1))
        self.zConstructionAxis = 'z-axis'
        self.attrs = {}
        self.attributes = types.SimpleNamespace(
            add=lambda g, k, v: self.attrs.__setitem__(k, v))
        comp = self

        class _Planes(object):
            def createInput(self):
                inp = types.SimpleNamespace()

                def set_off(base, v):
                    inp.plane = Plane((base.o[0], base.o[1], base.o[2] + v.real), base.ex, base.ey)
                inp.setByOffset = set_off
                return inp

            def add(self, inp):
                return inp.plane
        self.constructionPlanes = _Planes()

        class _Sketches(object):
            def add(self, plane):
                sk = Sketch(plane)
                comp.sketch_list.append(sk)
                return sk
        self.sketches = _Sketches()
        self.features = Features(self)

    @property
    def occurrences(self):
        return self.design.rootComponent.occurrences_in(self)

    @property
    def bRepBodies(self):
        comp = self

        def add(body, base=None):
            assert base is None or base.editing, 'a body added outside its base feature edit'
            comp.bodies.append(body)
            comp.log.append(('base', 'new', body))
            return body
        return types.SimpleNamespace(count=len(self.bodies), item=lambda i: self.bodies[i], add=add)


def _cuts_own(comp, inp):
    """A cut may only change the component's own bodies (never a plate or a
    shaft it touches)."""
    if inp.op == 'cut':
        assert getattr(inp, 'participantBodies', None) == comp.bodies, 'cut not limited to its part'


class Design(object):
    def __init__(self):
        self.components = []
        design = self

        class _Occs(object):
            def __init__(self, parent=None):
                self.parent = parent

            def addNewComponent(self, m):
                c = Component(design)
                c.transform, c.parent = m, self.parent
                design.components.append(c)
                return types.SimpleNamespace(component=c)

            def addExistingComponent(self, comp, m):
                design.copies.append((comp, m))
                return types.SimpleNamespace(component=comp)
        self.copies = []
        self.drawn = []

        class _Graphics(object):
            def add(self):
                group = types.SimpleNamespace(items=[], deleted=False)

                def add_body(body):
                    g = types.SimpleNamespace(body=body, transform=None, color=None)
                    group.items.append(g)
                    return g

                def delete():
                    group.deleted = True
                group.addBRepBody, group.deleteMe = add_body, delete
                design.drawn.append(group)
                return group
        self.rootComponent = types.SimpleNamespace(occurrences=_Occs(), occurrences_in=_Occs,
                                                   customGraphicsGroups=_Graphics())


fusion = types.ModuleType('adsk.fusion')
fusion.FeatureOperations = Ops
fusion.CalculationAccuracy = types.SimpleNamespace(LowCalculationAccuracy=0)
fusion.SweepFeatureInput = SweepFeatureInput
fusion.Design = types.SimpleNamespace(cast=lambda x: x)
fusion.Component = types.SimpleNamespace(cast=lambda x: x)


class Axis(object):
    """A picked construction axis: a point and a direction (cm)."""

    def __init__(self, p, u):
        self.geometry = types.SimpleNamespace(origin=Point3D(*p), direction=Vector3D(*u))
        self.assemblyContext = None


def _caster(cls):
    return types.SimpleNamespace(cast=lambda e: e if isinstance(e, cls) else None)


class FlatFace(object):
    """A picked planar face: a point on it and its normal (cm)."""

    def __init__(self, p, n):
        self.geometry = PlaneGeom(Point3D(*p), Vector3D(*n))


class PlaneGeom(object):
    def __init__(self, origin, normal):
        self.origin, self.normal = origin, normal


class Point(object):
    """A picked sketch point (cm)."""

    def __init__(self, p):
        self.worldGeometry = Point3D(*p)


fusion.ConstructionAxis = _caster(Axis)
fusion.SketchPoint = _caster(Point)
for _n in ('BRepFace', 'BRepBody', 'SketchLine', 'BRepEdge', 'SketchCircle', 'SketchArc',
           'ConstructionPoint', 'Occurrence'):
    setattr(fusion, _n, _caster(type(_n, (), {})))
core.Cylinder = _caster(type('Cylinder', (), {}))


class TempSolid(object):
    """A body made in memory: the steps it was made from."""

    def __init__(self, kind, *args):
        self.steps = [(kind,) + args]


class TempBRep(object):
    """Fusion's TemporaryBRepManager: simple solids and booleans."""
    fail = False

    def createCylinderOrCone(self, p0, r0, p1, r1):
        if TempBRep.fail:
            raise RuntimeError('no')
        return TempSolid('cone', p0.z, r0, p1.z, r1)

    def createBox(self, box):
        return TempSolid('box', box.length, box.width, box.height)

    def createSphere(self, c, r):
        return TempSolid('sphere', c.z, r)

    def copy(self, body):
        out = TempSolid('copy')
        out.steps = list(body.steps)
        return out

    def booleanOperation(self, target, tool, kind):
        target.steps.append((kind,) + tuple(tool.steps[0]))
        return True


fusion.TemporaryBRepManager = types.SimpleNamespace(get=TempBRep)
fusion.CustomGraphicsSolidColorEffect = types.SimpleNamespace(create=lambda c: ('solid', c))
core.Color = types.SimpleNamespace(create=lambda r, g, b, a: (r, g, b, a))
fusion.BooleanTypes = types.SimpleNamespace(IntersectionBooleanType='intersect',
                                            DifferenceBooleanType='subtract',
                                            UnionBooleanType='union')
fusion.DesignTypes = types.SimpleNamespace(ParametricDesignType='parametric')
core.OrientedBoundingBox3D = types.SimpleNamespace(
    create=lambda c, l_, w, length, width, height: types.SimpleNamespace(
        length=length, width=width, height=height))
core.Plane = _caster(PlaneGeom)
core.SurfaceTypes = types.SimpleNamespace(PlaneSurfaceType='plane', CylinderSurfaceType='cylinder',
                                          ConeSurfaceType='cone')
core.DialogResults = types.SimpleNamespace(DialogOK=0)
core.Curve3DTypes = types.SimpleNamespace(Line3DCurveType='line', Arc3DCurveType='arc',
                                          Circle3DCurveType='circle', NurbsCurve3DCurveType='nurbs')
fusion.DistanceUnits = types.SimpleNamespace(MillimeterDistanceUnits='mm')

adsk = types.ModuleType('adsk')
adsk.core, adsk.fusion = core, fusion
sys.modules['adsk'] = adsk
sys.modules['adsk.core'] = core
sys.modules['adsk.fusion'] = fusion


# ----------------------------------------------------------------- helpers
def load(name):
    return importlib.import_module('%s.%s' % (name, name))


def dialog(tool, overrides=None):
    """Build the dialog from the defaults (+ overrides), read it back."""
    d = dict(tool.DEFAULTS)
    d.update(overrides or {})
    reg = {}
    inputs = Inputs(reg)
    tool.build_inputs(inputs, d)
    inputs.addTextBoxCommandInput('info', '', '', 5, True)
    back = tool.read(inputs)
    for k, v in d.items():
        got = back.get(k)
        if got is None and k in ('hub_dia', 'hub_len'):
            continue          # the belt dialog has no hub
        if isinstance(v, float):
            assert abs(got - v) < 1e-9, (k, v, got)
        else:
            assert got == v, (k, v, got)
    tool._refresh(inputs)
    return back, inputs


def build(tool, d):
    design = Design()
    tool.make(design, d)
    for comp in design.components:
        for sk in comp.sketch_list:
            # (a sweep path is a single open line)
            if sk.curves and not (len(sk.curves) == 1 and sk.curves[0].kind == 'line'):
                sk.chains()
    return design


def ops(comp):
    return [(e[0], e[1]) for e in comp.log]


# ------------------------------------------------------------------- tests
def test_gears():
    tool = load('FTCGears').tool
    for over in ({}, {'type': 'helical', 'mate': 31}, {'type': 'double', 'teeth': 13, 'mate': 40,
                                                         'hub_dia': 14.0, 'hub_len': 5.0},
                 {'bore_preset': 'round', 'bore_dia': 14.0, 'teeth': 40, 'pattern': 'gb16'},
                 {'bore_preset': 'hex5', 'teeth': 8, 'module': 2.0, 'shift': 0.4},
                 {'bore_preset': 'd6', 'teeth': 30, 'module': 1.5, 'pattern': 'gb16'}):
        d, _inp = dialog(tool, over)
        assert tool.validate(d) == '', (over, tool.validate(d))
        assert 'pitch' in tool.info(d)
        des = build(tool, d)
        assert len(des.components) == (2 if d['mate'] else 1)
        for comp in des.components:
            o = ops(comp)
            assert o[0][1] == 'new' and all(x[1] in ('cut', 'join') for x in o[1:]), o
            # the teeth stay inside the outside diameter (sketch in cm)
            teeth = [sk for sk in comp.sketch_list if sk.curves]
            ra = max(math.hypot(*p) for sk in teeth[:1] for c in sk.curves for p in c.pts)
            g1, g2 = tool.gears(d)
            assert ra <= max(g.ra for g in (g1, g2) if g) * 0.1 + 1e-6
        if d['type'] != 'spur':
            sw = [e for c in des.components for e in c.log if e[0] == 'sweep']
            assert sw and all(abs(e[2]) > 0 for e in sw)
            # the mating gear twists the other way
            if d['mate']:
                a = [e[2] for e in des.components[0].log if e[0] == 'sweep']
                b = [e[2] for e in des.components[1].log if e[0] == 'sweep']
                assert a[0] * b[0] < 0
    # the loft fallback when Sweep has no twist angle
    saved = fusion.SweepFeatureInput
    fusion.SweepFeatureInput = type('SweepFeatureInput', (), {})
    try:
        d, _ = dialog(tool, {'type': 'double', 'mate': 20})
        des = build(tool, d)
        assert [e[0] for e in des.components[0].log][:2] == ['loft', 'loft']
    finally:
        fusion.SweepFeatureInput = saved
    # problems are reported, not built
    d, _ = dialog(tool, {'teeth': 6, 'module': 0.5, 'bore_preset': 'round', 'bore_dia': 8.0})
    assert tool.validate(d)
    d, _ = dialog(tool, {'teeth': 20, 'pattern': 'gb16'})        # holes outside a small gear
    assert tool.validate(d)


def test_pulleys():
    tool = load('FTCPulleys').tool
    for over in ({}, {'profile': 'htd5', 'teeth': 24, 'belt_width': 9.0, 'flanges': 'one'},
                 {'profile': 'gt3', 'flanges': 'none', 'hub_dia': 16.0, 'hub_len': 6.0},
                 {'profile': 'htd5', 'teeth': 40, 'pattern': 'gb16', 'bore_preset': 'round',
                  'bore_dia': 14.0}):
        d, _ = dialog(tool, over)
        assert tool.validate(d) == '', (over, tool.validate(d))
        des = build(tool, d)
        o = ops(des.components[0])
        assert o[0] == ('extrude', 'new') and o[-1] == ('extrude', 'cut'), o
        n_flanges = {'both': 2, 'one': 1, 'none': 0}[d['flanges']]
        assert len(o) == (2 + n_flanges + (1 if d['hub_dia'] > 0 else 0)
                          + (1 if d['pattern'] != 'none' else 0)), o


def test_belts():
    tool = load('FTCBelts').tool
    for over in ({}, {'mode': 'center', 'center': 75.0, 'n2': 40},
                 {'profile': 'htd5', 'n1': 18, 'n2': 36, 'belt_teeth': 80, 'pulleys': False,
                  'belt_width': 9.0},
                 {'teeth_shown': False}):
        d, _ = dialog(tool, over)
        assert tool.validate(d) == '', (over, tool.validate(d))
        assert 'centre distance' in tool.info(d)
        des = build(tool, d)
        belt = des.components[-1]
        assert ops(belt) == [('extrude', 'new')]
        prof = belt.log[0][3]
        assert prof.profileLoops.count == 2
        assert len(des.components) == (3 if d['pulleys'] else 1)
        if d['pulleys']:
            assert abs(des.components[1].transform.translation.x * 10 - tool.belt(d)[1]) < 1e-6
    d, _ = dialog(tool, {'belt_teeth': 30, 'n1': 40, 'n2': 40})
    assert tool.validate(d)


def test_sprockets():
    tool = load('FTCSprockets').tool
    SP = sys.modules['FTCSprockets.ftccad.sprockets']
    for over in ({}, {'mate': 30, 'links': 70}, {'chain': '35', 'thickness': 4.3, 'teeth': 12,
                                                  'mate': 20, 'mode': 'center', 'center': 120.0},
                 {'hub_dia': 22.0, 'hub_len': 4.0, 'teeth': 18},
                 {'chain': '05bp', 'teeth': 18, 'bore_preset': 'round', 'bore_dia': 14.0,
                  'pattern': 'gb16'},
                 {'chamfer': False, 'teeth': 10, 'bore_preset': 'hex5'}):
        d, _ = dialog(tool, over)
        assert tool.validate(d) == '', (over, tool.validate(d))
        des = build(tool, d)
        assert len(des.components) == (2 if d['mate'] else 1)
        for comp in des.components:
            o = ops(comp)
            assert o[0] == ('extrude', 'new'), o
            rev = [e for e in comp.log if e[0] == 'revolve']
            assert len(rev) == (1 if d['chamfer'] else 0), o
            if rev:
                # both faces, each a ring outside the roller seats
                assert rev[0][2] == 2
                for prof in rev[0][3]:
                    r_min = min(p[0] for p in prof.loops[0]) * 10
                    assert r_min > SP.pitch_radius(SP.BY_KEY[d['chain']], d['teeth']) - 3
            holes = [e for e in comp.log if e[0] == 'extrude' and e[1] == 'cut'
                     and isinstance(e[3], ObjectCollection)]
            assert len(holes) == (1 if d['pattern'] == 'gb16' else 0)
            if holes:
                assert len(holes[0][3]) == 4
        if d['mate'] and d['path']:
            names = [sk.name for sk in des.components[0].sketch_list]
            assert any(n.startswith('Chain pitch line') for n in names)
        if d['mate']:
            links, C, _a, _b, rollers = tool.drive(d)
            assert len(rollers) == links
            assert abs(des.components[1].transform.translation.x * 10 - C) < 1e-6
            if d['mode'] == 'center':
                assert links % 2 == 0 and C >= d['center'] - 0.1
    # mounting holes that don't fit are refused
    d, _ = dialog(tool, {'teeth': 10, 'pattern': 'gb16', 'bore_preset': 'round'})
    assert tool.validate(d)


def test_chains():
    tool = load('FTCChains').tool
    SP = sys.modules['FTCChains.ftccad.sprockets']
    for over in ({}, {'mode': 'center', 'center': 120.0, 'n1': 14, 'n2': 30},
                 {'chain': '35', 'thickness': 4.3, 'n1': 12, 'n2': 24, 'links': 50,
                  'sprockets': False},
                 {'chain': '05bp', 'n1': 9, 'n2': 15, 'links': 40,
                  'chamfer': False, 'bore_preset': 'hex5'},
                 {'chain': '25', 'thickness': 2.8, 'n1': 18, 'n2': 36, 'links': 70,
                  'bore_preset': 'round', 'bore_dia': 14.0, 'pattern': 'gb16'}):
        d, _ = dialog(tool, over)
        assert tool.validate(d) == '', (over, tool.validate(d))
        assert 'centre distance' in tool.info(d)
        des = build(tool, d)
        links, C, _a, _b, rollers = tool.layout(d)
        assert len(rollers) == links and links % 2 == 0
        chain = des.components[-1]
        assert len(des.components) == (3 if d['sprockets'] else 1)
        if d['sprockets']:
            assert abs(des.components[1].transform.translation.x * 10 - C) < 1e-6
        o = ops(chain)
        counts = [len(e[3]) for e in chain.log]
        if SP.BY_KEY[d['chain']].plastic:
            assert o == ([('extrude', 'new')] + [('extrude', 'join')] * 6 +
                         [('extrude', 'cut')] * 2 + [('extrude', 'join')]), o
            assert counts == [links] * 10, counts
        else:
            assert o == [('extrude', 'new')] + [('extrude', 'join')] * 5, o
            assert counts == [links, links // 2, links // 2, links // 2, links // 2, links], counts
        if d['mode'] == 'center':
            assert C >= d['center'] - 0.1
    # odd steel chains are refused, odd plastic ones are fine
    d, _ = dialog(tool, {'links': 61})
    assert tool.validate(d)
    d, _ = dialog(tool, {'links': 61, 'chain': '05bp'})
    assert tool.validate(d) == '', tool.validate(d)
    des = build(tool, d)
    assert [len(e[3]) for e in des.components[-1].log] == [61] * 10
    d, _ = dialog(tool, {'mode': 'center', 'center': 101.0, 'chain': '05bp'})
    exact = SP.chain_links(SP.BY_KEY['05bp'], d['n1'], d['n2'], 101.0)
    assert tool.links_for(d) == math.ceil(exact - 1e-9)
    d, _ = dialog(tool, {'links': 20, 'n1': 30, 'n2': 30})
    assert tool.validate(d)


def pick(inputs, *axes, offset=0.0):
    """Pick construction axes (point, direction in cm) in a dialog, slide the
    drive by ``offset`` mm and fire the input-changed handler."""
    sel = inputs.itemById('shafts')
    sel.picked = [Axis(p, u) for p, u in axes]
    inputs.itemById('offset').value = offset * 0.1
    return sel


def test_drive_on_picked_shafts():
    """Belts and chains built on two picked shafts: pulley / sprocket 1 on
    shaft 1, pulley / sprocket 2 on shaft 2, everything moved along them."""
    for name in ('FTCBelts', 'FTCChains'):
        tool = load(name).tool
        d, inputs = dialog(tool)
        sel = inputs.itemById('shafts')
        assert sel.limits == (0, 2) and 'CylindricalFaces' in sel.filters
        assert not inputs.itemById('offset').isVisible
        # shafts along y, 9 cm apart in x, at z = 2 cm; drive moved 5 mm along them
        p1, p2, u = (1.0, 0.0, 2.0), (10.0, 3.0, 2.0), (0.0, 1.0, 0.0)
        pick(inputs, (p1, u), (p2, u), offset=5.0)
        tool.on_input(inputs, 'shafts')
        assert inputs.itemById('offset').manipulator == (p1, u)
        d = tool._refresh(inputs)
        assert inputs.itemById('offset').isVisible and not inputs.itemById('mode').isVisible
        assert tool.validate(d) == '', tool.validate(d)
        assert abs(d['place']['dist'] - 90.0) < 1e-9
        assert '90.000 mm' in tool.info(d)
        des = build(tool, d)
        assert len(des.components) == 3
        for comp, shaft in zip(des.components[:2], (p1, p2)):
            t = comp.transform
            # on the shaft's axis (x, z), moved 5 mm along it in y (less the
            # centring of the drive, which runs along the shaft too)
            assert abs(t.translation.x - shaft[0]) < 1e-9 and abs(t.translation.z - shaft[2]) < 1e-9
            assert t.axes[2] == u
            assert 0.0 < t.translation.y < 0.5, t.translation.y
        assert des.components[2].transform.axes[2] == u
        # while the arrow is dragged: three plain bodies, in the same places
        light = build(tool, dict(d, light=True))
        assert [len(c.log) for c in light.components] == [1, 1, 1]
        for a, b in zip(light.components, des.components):
            assert abs(a.transform.translation.x - b.transform.translation.x) < 1e-9
        # the belt or chain fits the shafts' distance
        C = tool.belt(d)[1] if name == 'FTCBelts' else tool.layout(d)[1]
        assert abs(C - 90.0) < 5.0
        # one shaft is not enough; crossed shafts are refused
        pick(inputs, (p1, u))
        assert 'second shaft' in tool.validate(tool.read(inputs))
        pick(inputs, (p1, u), (p2, (1.0, 0.0, 0.0)))
        assert 'parallel' in tool.validate(tool.read(inputs))
        pick(inputs, (p1, u), ((1.0, 5.0, 2.0), u))
        assert 'different shafts' in tool.validate(tool.read(inputs))
        # nothing picked: back to the origin, picked shafts are not remembered
        pick(inputs)
        d = tool._refresh(inputs)
        assert d['place'] is None and inputs.itemById('mode').isVisible
        tool.save(dict(d, place={'dist': 1}, offset=3.0))
        assert 'place' not in json.load(open(tool.settings_file))


# ---------------------------------------------------------------- spacers
def test_spacers():
    tool = load('FTCSpacers').tool
    d, inputs = dialog(tool)
    assert 'Pick the two faces' in tool.validate(d)
    faces, center = inputs.itemById('faces'), inputs.itemById('center')
    assert faces.limits == (2, 2) and 'PlanarFaces' in faces.filters
    assert center.limits == (1, 1) and 'CircularEdges' in center.filters
    # plates facing each other at z = 1 cm and z = 3.4 cm (normals pointing
    # at each other), a shaft along z at (2, 1)
    faces.picked = [FlatFace((0, 0, 3.4), (0, 0, -1)), FlatFace((5, 5, 1.0), (0, 0, 1))]
    center.picked = [Axis((2.0, 1.0, -7.0), (0.0, 0.0, 1.0))]
    d = tool._refresh(inputs)
    assert tool.validate(d) == '', tool.validate(d)
    assert abs(d['place']['length'] - 24.0) < 1e-9
    assert '24.00 mm' in tool.info(d)
    des = build(tool, d)
    comp = des.components[0]
    t = comp.transform
    # on the shaft, starting at the face it was picked first, running to the other
    got = (t.translation.x, t.translation.y, t.translation.z)
    assert all(abs(a - b) < 1e-9 for a, b in zip(got, (2.0, 1.0, 3.4))), got
    assert t.axes[2] == (0.0, 0.0, -1.0)
    assert ops(comp) == [('extrude', 'new')]
    assert abs(comp.log[0][2] - 2.4) < 1e-9 and comp.log[0][3].profileLoops.count == 2
    # a gap at each end makes it shorter and starts it further in
    inputs.itemById('gap').value = 0.02
    d = tool.read(inputs)
    des = build(tool, d)
    assert abs(des.components[0].log[0][2] - 2.36) < 1e-9
    assert abs(des.components[0].transform.translation.z - 3.38) < 1e-9
    # sizes follow what the spacer sits on: over a shaft or past its end
    PLm = sys.modules['FTCSpacers.ftccad.placement']
    PLm._real_shaft_span = getattr(PLm, '_real_shaft_span', PLm.shaft_span)
    PLm.shaft_span = lambda e: getattr(e, 'span', None)
    shaft = Axis((2.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    shaft.span = ((2.0, 1.0, 0.0), (0.0, 0.0, 1.0), 0.0, 5.0)      # z = 0 .. 5 cm
    center.picked = [shaft]
    inputs.itemById('gap').value = 0.0
    tool.on_input(inputs, 'center')
    d = tool._refresh(inputs)
    assert (d['inner'], d['outer']) == (8.2, 11.0) and d['where'] == 'over'
    assert 'over the shaft' in tool.info(d)
    # a shaft of known size: its size + 0.2 mm, and a 2 mm wall
    def close(d, inner, outer):
        return abs(d['inner'] - inner) < 1e-9 and abs(d['outer'] - outer) < 1e-9
    PLm._real_shaft_profile = getattr(PLm, '_real_shaft_profile', PLm.shaft_profile)
    PLm.shaft_profile = lambda e: getattr(e, 'profile', None)
    shaft.profile = {'kind': 'round', 'dia': 6.0}
    tool.on_input(inputs, 'center')
    d = tool._refresh(inputs)
    assert close(d, 6.2, 10.2) and 'Ø6 mm' in tool.info(d)
    # a REX shaft (7 mm across the flats, the flats facing 0, 60, 120 deg)
    shaft.profile = {'kind': 'hex', 'flat': 7.0, 'dia': 8.0, 'normal': (1.0, 0.0, 0.0)}
    tool.on_input(inputs, 'center')
    d = tool._refresh(inputs)
    assert close(d, 8.2, 12.2), (d['inner'], d['outer'])
    assert 'hex 7 mm across the flats' in tool.info(d)
    # Fusion reports the sizes the tool fills in as changes: not typed by hand,
    # so a smaller shaft picked next still sets them
    tool.on_input(inputs, 'inner')
    tool.on_input(inputs, 'outer')
    shaft.profile = {'kind': 'round', 'dia': 6.0}
    tool.on_input(inputs, 'center')
    assert close(tool._refresh(inputs), 6.2, 10.2)
    shaft.profile = {'kind': 'hex', 'flat': 7.0, 'dia': 8.0, 'normal': (1.0, 0.0, 0.0)}
    tool.on_input(inputs, 'center')
    # a hex hole: the same sizes, the inside now across its corners
    hole = inputs.itemById('hole')
    for it in hole.listItems.items:
        it.isSelected = it.name == 'Hex'
    tool.on_input(inputs, 'hole')
    d = tool._refresh(inputs)
    assert d['hole'] == 'hex' and close(d, 8.2, 12.2), (d['inner'], d['outer'])
    assert tool.validate(d) == '' and 'hex Ø8.2 / Ø12.2' in tool.info(d)
    assert '7.1 mm across the flats' in tool.info(d)
    des = build(tool, d)
    comp = des.components[0]
    assert comp.name.startswith('Spacer hex 8.2 x 12.2')
    # turned so the hole's flats face the shaft's: a flat at 0 deg
    ax = comp.transform.axes[0]
    turn = math.degrees(math.atan2(ax[1], ax[0])) + 30.0
    assert abs((turn + 1e-9) % 60.0) < 1e-6 or abs(turn % 60.0 - 60.0) < 1e-6, turn
    # the hex's corners on the 8.2 mm circle
    import FTCSpacers.ftccad.bores as BOm
    pts = [pc.a for pc in BOm.bore_loop('hex', d['inner'] * math.cos(math.pi / 6))]
    assert all(abs(math.hypot(*q) - 4.1) < 1e-9 for q in pts)
    for it in hole.listItems.items:
        it.isSelected = it.name == 'Round'
    shaft.profile = None
    tool.on_input(inputs, 'hole')
    shaft.span = ((2.0, 1.0, 0.0), (0.0, 0.0, 1.0), -4.0, 1.0)     # ends at face 1
    tool.on_input(inputs, 'center')
    d = tool._refresh(inputs)
    assert (d['inner'], d['outer']) == (4.2, 8.0) and d['where'] == 'past'
    # sizes typed by hand stay
    inputs.itemById('outer').value = 1.0
    tool.on_input(inputs, 'outer')
    shaft.span = ((2.0, 1.0, 0.0), (0.0, 0.0, 1.0), 0.0, 5.0)
    tool.on_input(inputs, 'faces')
    d = tool.read(inputs)
    assert (d['inner'], d['outer']) == (8.2, 10.0)      # the inside still follows the pick
    # a point for the centre: square to the faces
    center.picked = [Point((1.0, 1.0, 2.0))]
    d = tool.read(inputs)
    assert tool.validate(d) == '' and abs(d['place']['length'] - 24.0) < 1e-9
    assert d['where'] == 'none' and 'not a shaft' in tool.info(d)
    # tilted faces, a tilted shaft, a wall too thin
    faces.picked[1] = FlatFace((0, 0, 1.0), (0, 0.5, 1))
    assert 'parallel' in tool.validate(tool.read(inputs))
    faces.picked[1] = FlatFace((5, 5, 1.0), (0, 0, 1))
    center.picked = [Axis((0, 0, 0), (0.0, 0.3, 1.0))]
    assert 'square' in tool.validate(tool.read(inputs))
    center.picked = [Axis((0, 0, 0), (0.0, 0.0, 1.0))]
    inputs.itemById('outer').value = 0.45        # 4.5 mm over a 4.2 mm hole
    assert '0.8 mm bigger' in tool.validate(tool.read(inputs))


def test_shaft_span_reads_a_shaft_body():
    """placement on fake shaft bodies read from their faces and edges only:
    a sharp hex shaft, a round 6 mm shaft (no corners at all), a plate with a
    hole (not a shaft) and a shaft inside a linked component (only the
    component, or a face, can be picked)."""
    PLm = importlib.import_module('FTCSpacers.ftccad.placement')
    for name in ('shaft_span', 'shaft_profile'):
        if hasattr(PLm, '_real_' + name):
            setattr(PLm, name, getattr(PLm, '_real_' + name))

    class Circ(object):
        def __init__(self, center, normal, radius):
            self.center, self.normal, self.radius = center, normal, radius

    class Cyl(object):
        def __init__(self, o, a, r):
            self.origin, self.axis, self.radius = o, a, r

    class Pl(object):
        def __init__(self, o, n):
            self.origin, self.normal = o, n

    class Ln(object):
        def __init__(self, a, b):
            self.startPoint, self.endPoint = a, b

    class FakeFace(object):
        def __init__(self, body, geometry, area):
            self.body, self.geometry, self.area = body, geometry, area

    class FakeEdge(object):
        def __init__(self, body, geometry):
            self.body, self.geometry = body, geometry

    def coll(xs):
        return types.SimpleNamespace(count=len(xs), item=lambda i: xs[i])

    class FakeBody(object):
        def __init__(self, name, faces, edges, verts):
            self.name = name
            self.faces = coll([FakeFace(self, g, a) for g, a in faces])
            self.edges = coll([FakeEdge(self, g) for g in edges])
            self.vertices = coll([types.SimpleNamespace(geometry=Point3D(*v)) for v in verts])

    class FakeOcc(object):
        def __init__(self, bodies, children=()):
            self.bRepBodies, self.childOccurrences = coll(bodies), coll(list(children))

    P, V = Point3D, Vector3D

    def round_shaft(c, z0, z1, r):
        """A round shaft along z at (c), z0 .. z1 cm."""
        return FakeBody('Round', [(Cyl(P(c[0], c[1], z0), V(0, 0, 1), r), 6.3 * r * (z1 - z0)),
                                  (Pl(P(c[0], c[1], z0), V(0, 0, -1)), 3.14 * r * r),
                                  (Pl(P(c[0], c[1], z1), V(0, 0, 1)), 3.14 * r * r)],
                         [Circ(P(c[0], c[1], z0), V(0, 0, -1), r),
                          Circ(P(c[0], c[1], z1), V(0, 0, 1), r)], [])

    names = ((fusion, 'BRepBody'), (fusion, 'BRepEdge'), (fusion, 'BRepFace'),
             (fusion, 'Occurrence'), (core, 'Circle3D'), (core, 'Arc3D'), (core, 'Line3D'),
             (core, 'Cylinder'), (core, 'Plane'))
    saved = tuple(getattr(m, n, None) for m, n in names)
    fusion.BRepBody, fusion.BRepEdge = _caster(FakeBody), _caster(FakeEdge)
    fusion.BRepFace, fusion.Occurrence = _caster(FakeFace), _caster(FakeOcc)
    core.Circle3D, core.Arc3D, core.Line3D = _caster(Circ), _caster(type('Arc', (), {})), _caster(Ln)
    core.Cylinder, core.Plane = _caster(Cyl), _caster(Pl)
    try:
        # a sharp 8 mm hex (across the corners), z = -1 .. 4 cm at (2, 1)
        R = 0.4
        corners = [(2 + R * math.cos(k * math.pi / 3), 1 + R * math.sin(k * math.pi / 3))
                   for k in range(6)]
        sides = []
        for k in range(6):
            a = k * math.pi / 3 + math.pi / 6
            n = (math.cos(a), math.sin(a), 0.0)
            sides.append((Pl(P(2 + 0.3464 * n[0], 1 + 0.3464 * n[1], 0), V(*n)), 0.4 * 5))
        hexb = FakeBody('Hex', sides + [(Pl(P(2, 1, -1), V(0, 0, -1)), 0.4),
                                        (Pl(P(2, 1, 4), V(0, 0, 1)), 0.4)],
                        [Ln(P(x, y, z), P(x, y, -1 if z > 0 else 4)) for x, y in corners
                         for z in (4.0,)],
                        [(x, y, z) for x, y in corners for z in (-1.0, 4.0)])
        p, u, lo, hi = PLm.shaft_span(hexb)
        assert abs(abs(u[2]) - 1) < 1e-9 and abs(p[0] - 2) < 1e-9 and abs(p[1] - 1) < 1e-9, (p, u)
        ends = sorted(p[2] + t * u[2] for t in (lo, hi))
        assert abs(ends[0] + 1) < 1e-9 and abs(ends[1] - 4) < 1e-9, ends
        prof = PLm.shaft_profile(hexb)
        assert prof['kind'] == 'hex' and abs(prof['flat'] - 6.928) < 1e-2, prof
        # a round 6 mm shaft: no corners, its end circles mark its length
        rnd = round_shaft((2.0, 1.0), -1.0, 4.0, 0.3)
        for pick in (rnd, rnd.faces.item(0), rnd.edges.item(1)):
            p, u, lo, hi = PLm.shaft_span(pick)
            ends = sorted(p[2] + t * u[2] for t in (lo, hi))
            assert abs(ends[0] + 1) < 1e-9 and abs(ends[1] - 4) < 1e-9, (pick, ends)
            assert PLm.shaft_profile(pick) == {'kind': 'round', 'dia': 6.0}
        assert 'span' in PLm.describe(rnd.faces.item(0))
        # a bearing-like ring (a hole, short for its width): not a shaft
        ring = round_shaft((0.0, 0.0), 0.0, 0.7, 1.1)
        assert PLm.shaft_span(ring) is None and PLm.shaft_span(ring.faces.item(0)) is None
        # a plate with a hole in it: not a shaft either
        plate = FakeBody('Plate', [(Cyl(P(1, 0, 0), V(0, 0, 1), 0.2), 0.5),
                                   (Pl(P(0, 0, 0), V(0, 0, -1)), 40), (Pl(P(0, 0, 0.4), V(0, 0, 1)), 40)],
                         [Circ(P(1, 0, 0.4), V(0, 0, 1), 0.2)],
                         [(x, y, z) for x in (-5, 5) for y in (-2, 2) for z in (0, 0.4)])
        assert PLm.shaft_span(plate.faces.item(0)) is None
        # a linked component: picked whole (its shaft found inside it, also in
        # a component inside it), placed on its axis
        occ = FakeOcc([], [FakeOcc([round_shaft((-3.0, 2.0), 0.0, 6.0, 0.3)])])
        p, u, lo, hi = PLm.shaft_span(occ)
        assert abs(p[0] + 3) < 1e-9 and abs(p[1] - 2) < 1e-9 and abs(hi - lo - 6) < 1e-9
        c = PLm.center_of(occ)
        assert abs(c[0][0] + 3) < 1e-9 and abs(abs(c[1][2]) - 1) < 1e-9
        assert PLm.shaft_profile(occ) == {'kind': 'round', 'dia': 6.0}
    finally:
        for (m, n), v in zip(names, saved):
            setattr(m, n, v)


def test_standoffs():
    """Standoffs on the round edges of a plate's holes (on the plate's outer
    side, wherever its face normal points) and on a sketch circle."""
    tool = load('FTCStandoffs').tool
    SOm = importlib.import_module('FTCStandoffs.ftccad.standoffs')

    class Circ(object):
        def __init__(self, center, normal, radius):
            self.center, self.normal, self.radius = Point3D(*center), Vector3D(*normal), radius

    class Pl(object):
        def __init__(self, n):
            self.origin, self.normal = Point3D(0, 0, 0), Vector3D(*n)

    class HoleEdge(object):
        """The round edge of a hole on a plate's face (its surface normal
        ``n``, reversed or not)."""
        def __init__(self, c, n, reversed_=False):
            self.geometry = Circ(c, n, 0.2)
            face = types.SimpleNamespace(geometry=Pl(n), isParamReversed=reversed_)
            wall = types.SimpleNamespace(geometry=object(), isParamReversed=False)
            fs = [wall, face]
            self.faces = types.SimpleNamespace(count=2, item=lambda i: fs[i])

    class SkCircle(object):
        def __init__(self, c, n):
            self.worldGeometry = Circ(c, n, 0.2)

    class PlateFace(object):
        """A plate's top face at z = 0.3 cm with these hole edges."""
        def __init__(self, edges):
            self.geometry, self.isParamReversed = Pl((0, 0, 1)), False
            self.edges = types.SimpleNamespace(count=len(edges), item=lambda i: edges[i])

    names = ((fusion, 'BRepEdge'), (fusion, 'SketchCircle'), (fusion, 'SketchArc'),
             (core, 'Circle3D'), (core, 'Arc3D'), (core, 'Plane'), (fusion, 'BRepFace'))
    saved = tuple(getattr(m, n, None) for m, n in names)
    fusion.BRepEdge, fusion.SketchCircle = _caster(HoleEdge), _caster(SkCircle)
    fusion.BRepFace = _caster(PlateFace)
    fusion.SketchArc = _caster(type('Arc', (), {}))
    core.Circle3D, core.Arc3D, core.Plane = _caster(Circ), _caster(type('A3', (), {})), _caster(Pl)
    try:
        d, inputs = dialog(tool)
        assert d['kind'] == 'rex8' and 'Pick the holes' in tool.validate(d)
        sel = inputs.itemById('circles')
        assert sel.limits == (1, 0) and 'CircularEdges' in sel.filters
        # four holes on the top of a plate at z = 0.3 cm; one face's surface
        # normal points down but it is reversed: its outside is still up
        sel.picked = [HoleEdge((x, y, 0.3), (0, 0, 1)) for x, y in ((0, 0), (3, 0), (0, 3))]
        sel.picked.append(HoleEdge((3, 3, 0.3), (0, 0, -1), reversed_=True))
        d = tool._refresh(inputs)
        assert tool.validate(d) == '', tool.validate(d)
        assert all(fr['ez'] == (0.0, 0.0, 1.0) for fr in d['spots']), [f['ez'] for f in d['spots']]
        info = tool.info(d)
        assert '4 standoffs' in info and '1516-4008-0160' in info and '1 pack' in info, info
        assert 'tapped right through' in info        # 16 mm: the two holes would meet
        # the preview only draws them, from one standoff made in memory: no
        # part in the design until OK
        des = Design()
        assert tool.quick_preview(des, d) is True
        assert not des.components and not des.copies and len(des.drawn) == 1
        drawn = des.drawn[0].items
        assert len(drawn) == 4 and len(set(id(g.body) for g in drawn)) == 1
        assert drawn[3].transform.translation.x == 3.0 and drawn[0].color is not None
        tool.clear_graphics()
        assert des.drawn[0].deleted and tool.graphics is None
        assert tool.quick_preview(des, d) and des.drawn[1].items[0].body is drawn[0].body  # kept
        des = build(tool, d)
        comp = des.components[0]
        assert comp.name == 'Standoff 1516-4008-0160 (REX 16 mm)'
        assert comp.bodies[0] is not drawn[0].body      # a copy goes into the design
        # made in memory and put in one base feature: no sketch, no cut that
        # could touch the plate
        assert ops(comp) == [('base', 'new')] and not comp.sketch_list
        steps = comp.log[0][2].steps
        assert steps[0] == ('cone', 0.0, 0.4, 1.6, 0.4)
        assert [s_[0] for s_ in steps].count('intersect') == 5       # 3 slabs, 2 chamfers
        assert [s_[0] for s_ in steps].count('subtract') == 1         # tapped through
        # if that fails: the timeline way, its cut limited to the standoff
        TempBRep.fail = True
        tool.bodies = {}
        try:
            assert tool.quick_preview(Design(), d) is False     # the preview builds it then
            comp2 = build(tool, d).components[0]
        finally:
            TempBRep.fail = False
            tool.bodies = {}
        assert ops(comp2) == [('extrude', 'new'), ('revolve', 'cut')]
        assert comp2.log[1][2] == 3        # the hole and the two end chamfers
        t = comp.transform.translation
        assert (t.x, t.y, t.z) == (0.0, 0.0, 0.3)
        # the others are copies of the same part, not new ones
        assert len(des.components) == 1 and len(des.copies) == 3
        assert all(c is comp for c, _m in des.copies)
        assert des.copies[-1][1].translation.x == 3.0
        # a long one: blind holes at each end, 9 mm deep
        inputs.itemById('length').value = 4.3
        d = tool.read(inputs)
        assert tool.validate(d) == '' and '9 mm deep' in tool.info(d)
        assert 'Buy 1 pack' in tool.info(d)
        steps = build(tool, d).components[0].log[0][2].steps
        assert [s_[0] for s_ in steps].count('subtract') == 4   # two holes, each with its point
        # a length goBILDA does not sell: say so, and the nearest ones
        inputs.itemById('length').value = 1.7
        msg = tool.validate(tool.read(inputs))
        assert 'does not make a 17 mm 8 mm REX' in msg and 'Nearest: 16 or 18 mm' in msg, msg
        # round 6 mm: 17 mm is not sold either; 7 mm is (REX does not)
        kind = inputs.itemById('kind')
        for it in kind.listItems.items:
            it.isSelected = it.name.startswith('Round')
        tool.on_input(inputs, 'kind')
        assert '3, 4, 5' in inputs.itemById('length').tooltip
        assert 'Nearest: 16 or 18 mm' in tool.validate(tool.read(inputs))
        inputs.itemById('length').value = 0.7
        d = tool.read(inputs)
        assert d['kind'] == 'round6' and tool.validate(d) == ''
        assert '1501-0006-0070' in tool.info(d)
        assert not SOm.is_sold('rex8', 7)
        # flipped: under the plate
        inputs.itemById('flip').value = True
        d = tool.read(inputs)
        assert all(fr['ez'] == (0.0, 0.0, -1.0) for fr in d['spots'])
        # a sketch circle: its sketch's normal
        sel.picked = [SkCircle((1, 1, 0), (0, 1, 0))]
        inputs.itemById('flip').value = False
        d = tool.read(inputs)
        assert d['spots'][0]['ez'] == (0.0, 1.0, 0.0) and d['spots'][0]['origin'] == (1.0, 1.0, 0.0)
        # a plate's face: a standoff on each of its M4 holes (not the big
        # one), none twice when one of its holes is also picked by its edge
        hole_edges = [types.SimpleNamespace(geometry=Circ((x, 0, 0.3), (0, 0, 1), r))
                      for x, r in ((0, 0.215), (2, 0.215), (4, 0.7), (6, 0.2))]
        top = PlateFace(hole_edges)
        sel.picked = [top, HoleEdge((2, 0, 0.3), (0, 0, 1))]
        d = tool.read(inputs)
        assert tool.validate(d) == '' and len(d['spots']) == 3, len(d['spots'])
        assert all(fr['ez'] == (0.0, 0.0, 1.0) for fr in d['spots'])
        sel.picked = [PlateFace(hole_edges[2:3])]
        assert 'No M4 holes' in tool.validate(tool.read(inputs))
        # anything else
        sel.picked = [Point((0, 0, 0))]
        assert 'round edges' in tool.validate(tool.read(inputs))
    finally:
        for (m, n), v in zip(names, saved):
            setattr(m, n, v)


# ------------------------------------------------------------- DXF export
_ids = iter(range(1, 10 ** 6))


class _Geo(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Ring(_Geo):
    pass


class HalfRing(_Geo):
    pass


class Bore(_Geo):
    pass


class ConeWall(_Geo):
    pass


class Flat(_Geo):
    pass


class PFace(_Geo):
    pass


class PEdge(_Geo):
    @property
    def faces(self):
        return _c(self.around)


def _c(items):
    return types.SimpleNamespace(count=len(items), item=lambda i: items[i])


def plate(holes, t=3.0, linked=False, comp=None, tag='p'):
    """A plate's top face at z = t (mm) with these holes: (x, dia) or (x, dia,
    'sunk' dia) or (x, dia, 'halves'); every edge knows its faces, as in a
    B-rep. Its face normal points into the plate, but is reversed."""
    comp = comp or Component(Design())
    occ = types.SimpleNamespace(isReferencedComponent=True, assemblyContext=None) if linked else None
    body = types.SimpleNamespace(parentComponent=comp)

    def ring(x, z, dia, half=False):
        return PEdge(geometry=(HalfRing if half else Ring)(
            center=Point3D(x / 10.0, 0, z / 10.0), normal=Vector3D(0, 0, 1), radius=dia / 20.0),
            body=body, assemblyContext=occ, nativeObject=None, around=[],
            entityToken='%s-%g-%g-%g-%s' % (tag, x, z, dia, id(object()) if half else ''))

    def wall(kind, *edges):
        f = PFace(geometry=kind(), isParamReversed=True, edges=_c(edges))
        for e in edges:
            e.around.append(f)
        return f
    loops = [types.SimpleNamespace(isOuter=True, edges=_c([ring(0, t, 200.0)]))]
    top = PFace(geometry=Flat(normal=Vector3D(0, 0, -1), origin=Point3D(0, 0, t / 10.0)),
                isParamReversed=True, assemblyContext=occ, entityToken=tag + '-top')
    under = PFace(geometry=Flat(normal=Vector3D(0, 0, -1), origin=Point3D(0, 0, 0)),
                  isParamReversed=False, assemblyContext=occ, entityToken=tag + '-under')
    edges = []
    for h in holes:
        x, dia = h[0], h[1]
        halves = len(h) > 2 and h[2] == 'halves'
        sunk = h[2] if len(h) > 2 and not halves else 0
        for _k in range(2 if halves else 1):
            bottom = ring(x, 0, dia, halves)
            if sunk:
                mid, up = ring(x, t - (sunk - dia) / 2.0, dia), ring(x, t, sunk)
                wall(ConeWall, up, mid)
                wall(Bore, mid, bottom)
            else:
                up = ring(x, t, dia, halves)
                wall(Bore, up, bottom)
            up.around.append(top)
            bottom.around.append(under)
            if _k == 0:
                mine = [up]
            else:
                mine.append(up)
        edges.append(mine)
        loops.append(types.SimpleNamespace(isOuter=False, edges=_c(mine)))
    top.loops, under.loops = _c(loops), _c([])
    return types.SimpleNamespace(face=top, edges=[e[0] for e in edges], comp=comp)


def test_screws():
    """Screws in a plate's matching holes: tolerance, lengths, countersinks,
    nuts, and what is refused."""
    tool = load('FTCScrews').tool
    SC = importlib.import_module('FTCScrews.ftccad.screws')
    BLm = importlib.import_module('FTCBuyList.buylist')
    names = ((fusion, 'BRepEdge'), (fusion, 'BRepFace'), (core, 'Circle3D'), (core, 'Arc3D'),
             (core, 'Plane'), (core, 'Cylinder'), (core, 'Cone'))
    saved = tuple(getattr(m, n, None) for m, n in names)
    for (m, n), cls in zip(names, (PEdge, PFace, Ring, HalfRing, Flat, Bore, ConeWall)):
        setattr(m, n, _caster(cls))

    def choose(inputs, id_, options, key):
        for it in inputs.itemById(id_).listItems.items:
            it.isSelected = it.name == dict(options)[key]
        tool.on_input(inputs, id_)

    def fresh(**kw):
        d, inputs = dialog(tool, kw)
        return inputs, inputs.itemById('holes')
    try:
        inputs, sel = fresh()
        assert sel.limits == (1, 0) and sel.filters == ['PlanarFaces', 'CircularEdges']
        assert 'Pick a plate' in tool.validate(tool.read(inputs))
        # one click on the face: every hole near 4.3 mm, printed a bit small or
        # drilled a bit big, one of them drawn as two half circles; not the
        # bearing hole, the M3 one or the one already countersunk
        p = plate([(0, 4.3), (10, 4.0), (20, 4.6), (30, 4.2, 'halves'), (40, 14.0), (50, 3.2),
                   (60, 4.3, 8.0)])
        sel.picked = [p.face]
        d = tool._refresh(inputs)
        assert tool.validate(d) == '', tool.validate(d)
        assert [round(h['dia'], 2) for h in d['holes']] == [4.3, 4.0, 4.6, 4.2]
        assert len(d['others']) == 3 and all(abs(h['depth'] - 3) < 1e-6 for h in d['holes'])
        assert all(h['frame']['ez'] == (0.0, 0.0, 1.0) for h in d['holes'])
        assert all(abs(h['frame']['origin'][2] - 0.3) < 1e-9 for h in d['holes'])
        info = tool.info(d)
        assert '4 screws' in info and '4 x Socket Head Screw M4x8' in info, info   # 3 + 5 mm
        assert '2800-0004-0008' in info and '3 other holes left empty' in info, info
        # a hole picked again by its edge, or from the other side: once
        sel.picked = [p.face, p.edges[0]]
        assert len(tool.read(inputs)['holes']) == 4
        # the preview draws them only
        sel.picked = [p.face]
        d = tool.read(inputs)
        des = Design()
        assert tool.quick_preview(des, d) and not des.components and len(des.drawn[0].items) == 4
        tool.clear_graphics()
        # OK: one part with copies, in one component, known to the Buy List
        des = build(tool, d)
        assert [c.name for c in des.components] == ['Screws M4 (4)',
                                                    '2800-0004-0008 Socket Head Screw M4x8']
        assert des.components[1].parent is des.components[0] and len(des.copies) == 3
        assert des.components[1].attrs == {'maker': 'gobilda', 'sku': '2800-0004-0008',
                                           'title': 'Socket Head Screw M4x8'}
        assert not p.comp.log                              # the plate is not touched
        # a tighter tolerance leaves some out; a wide one takes the smaller too
        inputs.itemById('tol').value = 0.01
        assert len(tool.read(inputs)['holes']) == 2        # 4.3 and 4.2 +- 0.1
        inputs.itemById('tol').value = 2.0
        d = tool.read(inputs)
        assert len(d['holes']) == 4 and min(h['dia'] for h in d['holes']) == 4.0   # never the 3.2
        # more parts under the plate, and lock nuts under those
        inputs.itemById('tol').value = 0.05
        inputs.itemById('extra').value = 0.6
        choose(inputs, 'into', SC.INTO, 'lock')
        d = tool.read(inputs)
        assert all(h['length'] == 16 for h in d['holes'])           # 9 + 4.85 + 0.7
        assert abs(d['holes'][0]['nut']['origin'][2] + 0.6) < 1e-9
        des = build(tool, d)
        assert des.components[2].name == '2812-0004-0007 Lock Nut M4'
        # a length typed by hand: must exist, and says when it is short
        inputs.itemById('auto').value = False
        inputs.itemById('length').value = 1.3
        assert 'no 13 mm long' in tool.validate(tool.read(inputs))
        inputs.itemById('length').value = 1.0
        d = tool.read(inputs)
        assert tool.validate(d) == '' and 'Short' in tool.info(d)

        # countersunk: MISUMI TSARA in a 3 mm plate
        inputs, sel = fresh(family='tsara')
        sel.picked = [p.face]
        d = tool._refresh(inputs)
        assert inputs.itemById('sink').isVisible and inputs.itemById('below').isVisible
        assert tool.validate(d) == '', tool.validate(d)
        assert len(d['holes']) == 5              # the countersunk hole takes one too, uncut
        cut = [h['cut'] for h in d['holes']]
        assert abs(cut[0] - (7.0 - 4.3) / 2) < 1e-9 and cut[4] == 0.0, cut
        assert abs(d['holes'][0]['frame']['origin'][2] - 0.29) < 1e-9     # 0.1 mm under the face
        assert abs(d['holes'][4]['frame']['origin'][2] - (0.3 - 0.06)) < 1e-9   # down in its 8 mm one
        info = tool.info(d)
        assert 'TSARA4-8' in info and 'cuts 4 countersinks, 7 mm wide' in info, info
        des = build(tool, d)
        # one chamfer feature in the plate's own component, by depth
        assert [e[0] for e in p.comp.log] == ['chamfer'] and len(p.comp.log[0][1]) == 4
        assert abs(sum(x for _e, x in p.comp.log[0][1]) - sum(cut) * 0.1) < 1e-4
        assert des.components[1].attrs['maker'] == 'misumi'
        sku, maker = BLm.identify(BLm.Node('k', des.components[1].name))   # by its name alone
        assert (sku, maker) == ('TSARA4-8', 'misumi')
        assert 'HissuCode=TSARA4-8' in BLm.search_link(maker, sku)
        assert BLm.maker_name('misumi') == 'MISUMI'
        # one hole too near an edge: the others are cut, and it says so
        p2 = plate([(0, 4.3), (10, 4.3)], tag='q')
        p2.edges[1].blocked = True
        said = []
        tool.ui = types.SimpleNamespace(messageBox=said.append)
        sel.picked = [p2.face]
        build(tool, tool.read(inputs))
        tool.ui = None
        assert [e[0] for e in p2.comp.log] == ['chamfer'] and '1 countersink could' in said[0], said
        # the same plate used twice: cut once
        p3 = plate([(0, 4.3)], tag='same')
        p4 = plate([(100, 4.3)], comp=p3.comp, tag='same2')
        p4.edges[0].nativeObject = p3.edges[0]
        sel.picked = [p3.face, p4.face]
        build(tool, tool.read(inputs))
        assert len(p3.comp.log) == 1 and len(p3.comp.log[0][1][0][0]) == 1
        # a plate too thin for an ordinary countersunk head, not for TSARA
        thin = plate([(0, 4.3)], t=2.0, tag='thin')
        sel.picked = [thin.face]
        assert tool.validate(tool.read(inputs)) == ''
        choose(inputs, 'family', SC.KEYS, 'flat')
        msg = tool.validate(tool.read(inputs))
        assert 'too thin' in msg and 'TSARA' in msg, msg
        # a linked plate cannot be cut; without the countersink it can be used
        sel.picked = [plate([(0, 4.3)], linked=True, tag='l').face]
        assert 'linked' in tool.validate(tool.read(inputs))
        inputs.itemById('sink').value = False
        assert tool.validate(tool.read(inputs)) == ''

        # wrong thread for the holes, a size not made, a hole too big
        inputs, sel = fresh(size='M5', family='socket')
        sel.picked = [plate([(0, 4.3)], tag='m').face]
        msg = tool.validate(tool.read(inputs))
        assert 'No 4.8 to 5.8 mm holes' in msg and '4.3' in msg, msg
        choose(inputs, 'family', SC.KEYS, 'gb_button')
        assert 'only in M4' in tool.validate(tool.read(inputs))
        choose(inputs, 'family', SC.KEYS, 'socket')
        sel.picked = [plate([(0, 14.0)], tag='n').edges[0]]
        assert 'does not fit a 14 mm' in tool.validate(tool.read(inputs))
        # plates of different thickness in one go: a length for each; standard
        # screws are named by their standard
        sel.picked = [plate([(0, 5.3)], t=3, tag='a').face, plate([(50, 5.3)], t=10, tag='b').face]
        d = tool.read(inputs)
        assert [h['length'] for h in d['holes']] == [10, 20]
        des = build(tool, d)
        assert des.components[1].name == 'Socket Head Screw M5x10 (ISO4762-M5x10)'
        # one screw: no extra component round it
        sel.picked = sel.picked[:1]
        assert len(build(tool, tool.read(inputs)).components) == 1
        sel.picked = [Point((0, 0, 0))]
        assert 'Pick flat faces' in tool.validate(tool.read(inputs))
        # every screw on offer has a plan, and its lengths are in order
        for f in SC.FAMILIES:
            for size, ls in f['lengths'].items():
                assert ls == sorted(set(ls)) and SC.solid_plan(f['key'], size, ls[0])
    finally:
        for (m, n), v in zip(names, saved):
            setattr(m, n, v)


def _coll(items):
    return types.SimpleNamespace(count=len(items), item=lambda i: items[i])


class FacePlane(object):
    def __init__(self, z):
        self.surfaceType, self.z = 'plane', z

    def isCoPlanarTo(self, other):
        return getattr(other, 'z', None) == self.z


class P3(object):
    def __init__(self, x, y, z=0.0):
        self.x, self.y, self.z = x, y, z

    def distanceTo(self, o):
        return math.sqrt((self.x - o.x) ** 2 + (self.y - o.y) ** 2 + (self.z - o.z) ** 2)


class Edge(object):
    """A plate edge (cm): a line a-b, an arc a-b round ``c`` through ``mid``,
    a whole circle, or a spline through ``pts``. Its geometry can only be
    read: nothing on it makes Fusion compute."""

    def __init__(self, kind, a=None, b=None, c=None, r=None, mid=None, pts=None, z=0.0):
        self.tempId = next(_ids)
        self.face_list = []
        P = lambda p: P3(p[0], p[1], z) if p is not None else None   # noqa: E731
        self.geometry = types.SimpleNamespace(curveType=kind, center=P(c), radius=r)
        self.startVertex = types.SimpleNamespace(geometry=P(a)) if a else None
        self.endVertex = types.SimpleNamespace(geometry=P(b)) if b else None
        m = P(mid) if mid else (P(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) if a else None)
        line = [P(p) for p in (pts or ([a, b] if a else []))]
        self.evaluator = types.SimpleNamespace(
            getParameterExtents=lambda: (True, 0.0, 1.0),
            getPointAtParameter=lambda t: (True, m),
            getStrokes=lambda t0, t1, tol: (True, line))

    @property
    def faces(self):
        return _coll(self.face_list)


def _rect(x0, y0, x1, y1, z, skip=()):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [Edge('line', pts[i], pts[(i + 1) % 4], z=z) for i in range(4) if i not in skip]


def _slot(x0, x1, y, r, z, gap=0.0):
    """A slot: two lines and two half circles (one line end ``gap`` off)."""
    return [Edge('line', (x0, y - r), (x1, y - r), z=z),
            Edge('arc', (x1, y - r), (x1, y + r), c=(x1, y), r=r, mid=(x1 + r, y), z=z),
            Edge('line', (x1, y + r), (x0 + gap, y + r), z=z),
            Edge('arc', (x0, y + r), (x0, y - r), c=(x0, y), r=r, mid=(x0 - r, y), z=z)]


class Face(object):
    """A flat face: by default a plate 10 cm wide with a bolt hole, a slot
    and a spline-sided cut-out; or the edges given (``shared`` ones belong
    to another face too)."""

    def __init__(self, kind, area, z=0.0, edges=None, shared=()):
        self.geometry = FacePlane(z) if kind == 'plane' else types.SimpleNamespace(surfaceType=kind)
        self.area = area
        self.tempId = next(_ids)
        if edges is None:
            h = area / 10.0
            edges = (_rect(0, 0, 10, h, z) + [Edge('circle', c=(2, h / 2), r=0.2, z=z)] +
                     _slot(4, 6, h / 2, 0.3, z) +
                     [Edge('line', (8, 1), (9, 1), z=z),
                      Edge('nurbs', (9, 1), (8, 1), pts=[(9, 1), (8.9, 1.5), (8.5, 1.7), (8.1, 1.5),
                                                         (8, 1)], z=z)])
        self.edges = list(edges) + list(shared)
        for e in self.edges:
            e.face_list.append(self)
        self.loops = _coll([types.SimpleNamespace(edges=_coll(self.edges))])
        self.pointOnFace = P3(0.0, 0.0, z)
        up = 1.0 if z == 0.0 else -1.0
        self.evaluator = types.SimpleNamespace(
            getNormalAtPoint=lambda p: (True, P3(0.0, 0.0, up)))


class Body(object):
    """A plate: its top and bottom faces (cm2), edges, volume (cm3). With
    ``split``, its top is two faces in the same plane with a seam edge
    between them, each with holes of its own, and one hole whose edges miss
    each other by 5 microns (a plate cut by a tool a hair off)."""

    def __init__(self, name, comp, area, thick_mm, flat=True, split=False):
        self.name, self.parentComponent = name, comp
        kind = 'plane' if flat else 'cylinder'
        if split:
            seam = Edge('line', (6, 0), (6, 8))
            top = [Face(kind, area * 0.6, 0.0, _rect(0, 0, 6, 8, 0.0, skip=(1,)) +
                        [Edge('circle', c=(2, 4), r=0.2)], [seam]),
                   Face(kind, area * 0.4, 0.0, _rect(6, 0, 10, 8, 0.0, skip=(3,)) +
                        _slot(7, 9, 4, 0.3, 0.0, gap=0.0005), [seam])]
        else:
            top = [Face(kind, area, 0.0)]
        # (a split top: the bottom is in pieces too, the top's biggest wins)
        bottom = Face(kind, area * (0.5 if split else 1.0), -thick_mm / 10.0)
        fl = top + [bottom, Face('plane', area * 0.01, 2.0, [])][:2 if flat else 1]
        self.faces = _coll(fl)
        self.top = top
        self.volume = area * thick_mm / 10.0
        comp.bodies.append(self)


class Comp(object):
    def __init__(self, name, design):
        self.name, self.parentDesign, self.bodies = name, design, []

    @property
    def bRepBodies(self):
        return types.SimpleNamespace(count=len(self.bodies))


class ExportDesign(object):
    """A design that fails the test if anything is made in it or its units
    are touched: the export only reads."""

    def __init__(self):
        self.rootComponent = Comp('root', self)

    @property
    def fusionUnitsManager(self):
        raise AssertionError('the units were touched')


def read_dxf(path):
    """(outlines, circles) of a DXF: outlines as (vertices (x, y, bulge),
    closed)."""
    with open(path) as f:
        lines = [ln.strip() for ln in f.read().splitlines()]
    pairs = list(zip(lines[0::2], lines[1::2]))
    assert pairs[0] == ('0', 'SECTION') and pairs[-1] == ('0', 'EOF')
    head = dict((pairs[i][1], pairs[i + 1][1]) for i in range(len(pairs) - 1) if pairs[i][0] == '9')
    assert head['$ACADVER'] == 'AC1009' and head['$INSUNITS'] == '4'     # R12, millimetres
    ents = []
    for code, val in pairs[pairs.index(('2', 'ENTITIES')) + 1:]:
        if code == '0':
            ents.append([val, {}])
        elif ents:
            ents[-1][1][code] = val
    outlines, circles, cur = [], [], None
    for kind, g in ents:
        if kind == 'CIRCLE':
            circles.append(((float(g['10']), float(g['20'])), float(g['40'])))
        elif kind == 'POLYLINE':
            cur = ([], g['70'] == '1')
            outlines.append(cur)
        elif kind == 'VERTEX':
            cur[0].append((float(g['10']), float(g['20']), float(g.get('42', 0))))
    return outlines, circles


def test_dxf_export():
    tool = importlib.import_module('FTCExport.dxf').tool
    messages = []
    tool.ui = types.SimpleNamespace(messageBox=lambda *a: messages.append(a[0]))
    design = ExportDesign()
    root = design.rootComponent
    side = Comp('Side plate', design)
    two = Comp('Bracket', design)
    bodies = [Body('Base plate', root, 120.0, 4.0), Body('Body1', side, 60.0, 3.175),
              Body('Body1', side, 60.0, 3.175), Body('Left', two, 10.0, 2.0),
              Body('Right', two, 10.0, 2.0)]
    side.bodies = side.bodies[:1]       # the same component used twice
    out = tempfile.mkdtemp(prefix='dxf_')
    d, inputs = dialog(tool, {'folder': out, 'open_folder': False, 'merge_same': False})
    assert 'Pick at least one plate' in tool.validate(d)
    inputs.itemById('bodies').picked = list(bodies)
    d = tool._refresh(inputs)
    assert tool.validate(d) == ''
    names = ['Base plate - 4 mm.dxf', 'Side plate - 3.18 mm.dxf', 'Side plate - 3.18 mm (2).dxf',
             'Bracket - Left - 2 mm.dxf', 'Bracket - Right - 2 mm.dxf']
    got = importlib.import_module('FTCExport.dxf').file_names(d['bodies'])
    assert got == names, got
    assert '5 DXF files' in tool.info(d)
    tool.make(design, d)
    assert sorted(os.listdir(out)) == sorted(names)
    assert 'Exported 5 DXF files' in messages[-1] and 'do not close' not in messages[-1]
    # each file: the plate outline, the slot and the spline cut-out as closed
    # outlines (arcs as bulges, the spline as short lines), the hole a circle;
    # in mm, seen from outside the plate's big face
    outl, circles = read_dxf(os.path.join(out, names[0]))
    assert circles == [((20.0, 60.0), 2.0)], circles
    assert len(outl) == 3 and all(closed for _v, closed in outl)
    sizes = sorted(len(v) for v, _c in outl)
    assert sizes == [4, 4, 5], sizes
    slot = [v for v, _c in outl if any(abs(b) > 0 for _x, _y, b in v)]
    assert len(slot) == 1 and sorted(abs(b) for _x, _y, b in slot[0]) == [0, 0, 1, 1]
    plate = [v for v, _c in outl if len(v) == 4 and v is not slot[0]][0]
    assert sorted((x, y) for x, y, _b in plate) == [(0, 0), (0, 120), (100, 0), (100, 120)]
    # a plate whose top is two faces (made from two sketch profiles): the
    # holes of both are in the file, the seam is not, and the outline round
    # both faces is one closed outline; a slot whose edges miss each other by
    # 5 microns is closed
    split = Body('Split plate', root, 80.0, 3.0, split=True)
    assert importlib.import_module('FTCExport.dxf').file_names([split]) == ['Split plate - 3 mm.dxf']
    tool.make(design, dict(d, bodies=[split]))
    outl, circles = read_dxf(os.path.join(out, 'Split plate - 3 mm.dxf'))
    assert len(circles) == 1 and len(outl) == 2 and all(c for _v, c in outl), outl
    assert not any(abs(x - 60) < 1e-6 and 0 < y < 80 for v, _c in outl for x, y, _b in v)
    assert sorted(len(v) for v, _c in outl) == [4, 6]
    # pieces in any order and direction join up; ends 0.02 mm apart or more
    # stay apart (and the user is told)
    mod = importlib.import_module('FTCExport.dxf')
    sq = [[(0, 0, 0.0), (10, 0, None)], [(10, 10, 0.0), (10, 0, None)],
          [(10, 10, 0.5), (0, 10, None)], [(0, 0.005, 0.0), (0, 10, None)]]
    (verts, closed), = mod.chain(sq)
    assert closed and len(verts) == 4
    assert sorted(round(b, 3) for _x, _y, b in verts) == [-0.5, 0, 0, 0] or \
        sorted(round(b, 3) for _x, _y, b in verts) == [0, 0, 0, 0.5]
    assert [c for _v, c in mod.chain([[(0, 0, 0.0), (10, 0, None)],
                                      [(10.05, 0, 0.0), (10, 10, None)]])] == [False, False]
    # without the thickness; a body with no flat face is refused
    assert importlib.import_module('FTCExport.dxf').file_names(bodies[:1], False) == ['Base plate.dxf']
    inputs.itemById('bodies').picked.append(Body('Tube', root, 5.0, 1.0, flat=False))
    assert 'no flat face' in tool.validate(tool.read(inputs))
    # the picked bodies are never saved with the settings (nor the name)
    tool.save(dict(d, name='Robot'))
    saved = json.load(open(tool.settings_file))
    assert 'bodies' not in saved and 'name' not in saved and saved['folder'] == out

    # identical plates: one file, how many to cut in its name
    inputs.itemById('bodies').picked = list(bodies)
    inputs.itemById('merge_same').value = True
    d = tool._refresh(inputs)
    assert '3 DXF files</b> for 5 plates' in tool.info(d), tool.info(d)
    out2 = tempfile.mkdtemp(prefix='dxf_')
    del messages[:]
    tool.make(design, dict(d, folder=out2))
    assert sorted(os.listdir(out2)) == sorted(['Base plate - 4 mm.dxf',
                                               'Side plate - 3.18 mm - 2 pcs.dxf',
                                               'Bracket - Left - 2 mm - 2 pcs.dxf'])
    assert 'Exported 3 DXF files' in messages[-1] and '2 plates are identical' in messages[-1]
    # a name of your own: numbered, one number per different plate
    inputs.itemById('name').value = ' Robot '
    d = tool._refresh(inputs)
    out3 = tempfile.mkdtemp(prefix='dxf_')
    tool.make(design, dict(d, folder=out3))
    assert sorted(os.listdir(out3)) == ['Robot 1 - 4 mm.dxf', 'Robot 2 - 3.18 mm - 2 pcs.dxf',
                                        'Robot 3 - 2 mm - 2 pcs.dxf']
    plates = [{'label': 'P', 't': 3.0, 'outlines': [], 'circles': [((0, 0), 1)]}] * 12
    names = mod.group_names([[p] for p in plates], 'Robot', False)
    assert names[0] == 'Robot 01.dxf' and names[-1] == 'Robot 12.dxf'      # they sort right
    assert mod.group_names([plates[:2]], '', True) == ['P - 3 mm - 2 pcs.dxf']

    # what counts as identical: moved, turned, mirrored yes; anything else no
    def plate(move=(0.0, 0.0), turn=0.0, mirror=False, hole=(30.0, 20.0), t=4.0, r=2.15):
        outline = [(0, 0, 0.0), (80, 0, 0.0), (80, 20, 0.0), (60, 40, 0.4142), (40, 40, 0.0),
                   (0, 40, 0.0)]
        c, sn = math.cos(turn), math.sin(turn)

        def tr(x, y):
            x = -x if mirror else x
            return (c * x - sn * y + move[0], sn * x + c * y + move[1])
        # (mirrored: the outline runs the other way, its arcs' bulges change sign)
        verts = [tr(x, y) + (-b if mirror else b,) for x, y, b in outline]
        return {'label': 'P', 't': t, 'outlines': [(verts, True)],
                'circles': [(tr(*hole), r), (tr(10.0, 10.0), 2.15)]}
    a = plate()
    for other in (plate(move=(500.0, -30.0)), plate(turn=math.radians(37), move=(5.0, 9.0)),
                  plate(mirror=True), plate(mirror=True, turn=2.0, move=(-40.0, 3.0)),
                  plate(turn=math.pi)):
        assert mod.same_plate(a, other)
    for other in (plate(hole=(30.05, 20.0)), plate(t=3.0), plate(r=2.5),
                  dict(a, circles=a['circles'][:1])):
        assert not mod.same_plate(a, other)
    assert mod.group_plates([a, plate(t=3.0), plate(mirror=True), plate(turn=1.0)]) == \
        [[0, 2, 3], [1]]
    # nesting: as few sheets as possible, every plate inside the margin and
    # clear of the others by the gap, the turned ones straightened
    N = importlib.import_module('FTCExport.nesting')
    side = plate(turn=0.5, move=(40.0, -30.0))            # 80 x 40, turned
    res = N.nest([(side, 20), (plate(t=3.0), 1)], 300.0, 200.0, gap=5.0, margin=10.0)
    four = [sh for sh in res['sheets'] if sh['t'] == 4.0]
    assert len(four) == 2 and sum(len(sh['parts']) for sh in four) == 20, len(four)
    assert [sh['t'] for sh in res['sheets']] == [4.0, 4.0, 3.0] and not res['too_big']
    for sh in res['sheets']:
        boxes = []
        for pl, ang, dx, dy in sh['parts']:
            o, _c = N.place_plate(pl, ang, dx, dy)
            pts = [q for verts, _cl in o for i, v in enumerate(verts)
                   for q in N._bulge_points(v[:2], verts[(i + 1) % len(verts)][:2], v[2])]
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            assert min(xs) >= 10 - 1e-6 and max(xs) <= 290 + 1e-6, (min(xs), max(xs))
            assert min(ys) >= 10 - 1e-6 and max(ys) <= 190 + 1e-6, (min(ys), max(ys))
            _a, bw, bh, _h = N.best_turn(pl)                 # turned to its smallest box
            assert abs((max(xs) - min(xs)) * (max(ys) - min(ys)) - bw * bh) < 1.0
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
        for i, a1 in enumerate(boxes):
            for b1 in boxes[i + 1:]:
                assert a1[2] + 5 <= b1[0] + 1e-6 or b1[2] + 5 <= a1[0] + 1e-6 or \
                    a1[3] + 5 <= b1[1] + 1e-6 or b1[3] + 5 <= a1[1] + 1e-6, (a1, b1)
    assert N.nest([(side, 1)], 50.0, 50.0)['too_big'] == [side]
    sq = {'outlines': [([(0, 0, 0.0), (10, 0, 0.0), (10, 10, 0.0), (0, 10, 0.0)], True)],
          'circles': [((5, 5), 1.0)]}
    assert abs(N.area(sq) - (100 - math.pi)) < 1e-9
    half = {'outlines': [([(0, 0, 1.0), (10, 0, 0.0)], True)], 'circles': []}   # half disc
    assert abs(N.area(half) - math.pi * 25 / 2) < 1e-9
    assert mod.sheet_names([{'t': 4.0}, {'t': 4.0}, {'t': 3.0}], 'Robot') == \
        ['Robot - 4 mm - sheet 1 of 2.dxf', 'Robot - 4 mm - sheet 2 of 2.dxf',
         'Robot - 3 mm - sheet 1 of 1.dxf']
    # in the dialog: the sheet size shows only when nesting; the number of
    # sheets is in the box at once; the sheets go to a folder of their own
    assert not inputs.itemById('g_nest').isVisible
    inputs.itemById('name').value = ''
    inputs.itemById('nest').value = True
    inputs.itemById('sheet_w').value = 30.0          # cm: 300 x 200 mm
    inputs.itemById('sheet_h').value = 20.0
    d = tool._refresh(inputs)
    assert inputs.itemById('g_nest').isVisible and d['sheet_w'] == 300.0
    assert 'Nested: ' in tool.info(d) and 'sheets used' in tool.info(d), tool.info(d)
    out4 = tempfile.mkdtemp(prefix='dxf_')
    os.makedirs(os.path.join(out4, 'Nested sheets 300 x 200 mm'))
    open(os.path.join(out4, 'Nested sheets 300 x 200 mm', '4 mm - sheet 9 of 9.dxf'), 'w').close()
    tool.make(design, dict(d, folder=out4))
    sub = os.path.join(out4, 'Nested sheets 300 x 200 mm')
    sheets = sorted(os.listdir(sub))
    assert sheets and all(' - sheet ' in f for f in sheets) and '4 mm - sheet 9 of 9.dxf' not in sheets
    total = sum(len(read_dxf(os.path.join(sub, f))[1]) for f in sheets)
    assert total == 5, total                  # every plate once, its hole with it
    assert 'Nested:' in messages[-1] and sub in messages[-1]
    inputs.itemById('nest_margin').value = 15.0
    assert 'no room' in tool.validate(tool._refresh(inputs))

    # round plates (no corners): the same disc anywhere; a hole moved round it too
    disc = {'label': 'D', 't': 2.0, 'outlines': [], 'circles': [((0, 0), 50.0), ((20, 0), 3.0)]}
    moved = dict(disc, circles=[((7, 7), 50.0), ((7, 27), 3.0)])
    assert mod.same_plate(disc, moved)
    assert not mod.same_plate(disc, dict(disc, circles=[((0, 0), 50.0), ((25, 0), 3.0)]))


def test_part_import():
    mod = load('FTCPartImport')
    PF = mod.PF
    tool = mod.tool
    lib = tempfile.mkdtemp(prefix='parts_')
    d, inputs = dialog(tool, {'library': lib})
    assert 'Paste the link' in tool.validate(d)
    assert not inputs.itemById('model').isVisible
    # just the link (or SKU) and where parts are kept (and a model list, when
    # a page has several)
    for gone in ('maker', 'find', 'file', 'page'):
        assert inputs.itemById(gone) is None, gone

    # a whole SKU or a link is looked up as it is typed; a part of one is not
    calls = []

    def fake_lookup(text, maker='auto', library=None, opener=None, log=None):
        calls.append((text, maker, library))
        if text == '1120-0001':
            raise AssertionError('looked up too early')
        if text == 'REV-99-0000':
            raise PF.FetchError('REV Robotics has no part "REV-99-0000".')
        p = PF.Part()
        p.vendor, p.sku, p.page = PF.BY_KEY['andymark'], 'am-5139', 'https://x/gears'
        p.title = 'Standard 20 DP Gears'
        p.models = [PF.Model('https://x/a.STEP', 'am-3484 14T', 'am-3484'),
                    PF.Model('https://x/b.STEP', 'am-5139 43T', 'am-5139')]
        p.chosen = 1
        return p
    real = PF.lookup, PF.get
    PF.lookup = fake_lookup
    try:
        src = inputs.itemById('source')
        src.value = '1120-0001'
        tool.on_input(inputs, 'source')
        assert not calls and tool.validate(tool._refresh(inputs)) == ''   # looked up on Import
        src.value = 'REV-99-0000'
        tool.on_input(inputs, 'source')
        d = tool._refresh(inputs)
        assert 'has no part' in tool.validate(d)
        src.value = 'https://www.andymark.com/products/standard-20-dp-gears'
        tool.on_input(inputs, 'source')
        d = tool._refresh(inputs)
        assert calls[-1] == (src.value, 'auto', lib), calls
        assert tool.validate(d) == ''
        dd = inputs.itemById('model')
        assert dd.isVisible and [i.name for i in dd.listItems.items] == ['am-3484 14T', 'am-5139 43T']
        assert d['model'] == 1 and '2 models on the page' in tool.info(d)
        # the same text again: not looked up twice
        n = len(calls)
        tool.on_input(inputs, 'source')
        assert len(calls) == n

        # Import: the chosen model, into the active component, named after it
        got = []
        PF.get = lambda part, index=None, library=None, opener=None, log=None, **k: \
            got.append((part.sku, index, library)) or '/lib/am-5139.STEP'
        occ = types.SimpleNamespace(component=types.SimpleNamespace(name='am-5139 43T 20DP',
                                                                    attributes=Attributes()))

        class IM(object):
            def createSTEPImportOptions(self, path):
                return ('opts', path)

            def importToTarget2(self, opts, target):
                self.args = (opts, target)
                return types.SimpleNamespace(count=1, item=lambda i: occ)
        im = IM()
        active = types.SimpleNamespace(occurrences=types.SimpleNamespace(count=0))
        design = types.SimpleNamespace(activeComponent=active, rootComponent='root')
        fired = []
        tool.app = types.SimpleNamespace(importManager=im, activeViewport=types.SimpleNamespace(
            fit=lambda: None), activeProduct=design,
            fireCustomEvent=lambda id_, info: fired.append((id_, info)))
        tool.make(design, d)
        assert got == [('am-5139', 1, lib)]
        # Fusion can't import inside the command: nothing imported yet, the
        # import is asked for once the command is over
        assert not hasattr(im, 'args')
        assert len(fired) == 1 and fired[0][0] == tool.CMD_ID + '_DoImport'
        tool.import_now(fired[0][1])
        assert im.args == (('opts', '/lib/am-5139.STEP'), active)
        assert occ.component.name == 'am-5139 43T'
        # what it is, for the Buy List
        attrs = occ.component.attributes
        assert attrs.itemByName('FTCToolkit', 'sku').value == 'am-5139'
        assert attrs.itemByName('FTCToolkit', 'maker').value == 'andymark'
        assert attrs.itemByName('FTCToolkit', 'page').value == 'https://x/gears'
        # the library folder is a setting; the part is not
        tool.save(d)
        saved = json.load(open(tool.settings_file))
        assert saved['library'] == lib and 'part' not in saved and 'source' not in saved

        # a site that wants a sign-in (Offset Robotics): the user's browser
        # downloads the file; it is imported once it is in Downloads
        p = fake_lookup('x')
        p.vendor = PF.BY_KEY['offset']
        url = 'https://offsetrobotics.com/media/a/Box Tube.stp'

        def needs(part, index=None, library=None, opener=None, log=None, **k):
            raise PF.NeedsBrowser(url, 'Offset Robotics')
        PF.get = needs
        opened, boxes, stored = [], [], []
        real_web, real_find, real_store = mod.webbrowser.open, PF.find_download, PF.store
        mod.webbrowser.open = opened.append
        tool.ui = types.SimpleNamespace(messageBox=lambda *a: boxes.append(a))
        PF.store = lambda part, m, path, library=None: stored.append(path) or '/lib/Box Tube.stp'
        try:
            there = []
            PF.find_download = lambda name, since=0, folder=None: there[0] if there else ''
            d = dict(d, part=p)
            tool.looked_up = d['source']
            del fired[:]
            tool.make(design, d)
            assert opened == [url] and 'signed-in' in boxes[-1][0] and not fired
            got_file = os.path.join(lib, 'Box Tube.stp')
            open(got_file, 'w').write('ISO-10303-21;')
            there.append(got_file)
            for _ in range(50):
                if fired:
                    break
                time.sleep(0.1)
            assert stored == [got_file], stored
            # moved into the library: not left in Downloads
            assert not os.path.exists(got_file)
            open(got_file, 'w').write('ISO-10303-21;')
            assert json.loads(fired[0][1])['step'] == '/lib/Box Tube.stp'
            # already in Downloads: no browser, at once
            del fired[:], opened[:]
            tool.make(design, d)
            assert not opened and json.loads(fired[0][1])['step'] == '/lib/Box Tube.stp'
            open(got_file, 'w').write('ISO-10303-21;')
            # a page only a browser can open (Studica): the page opens; any STEP that
            # arrives after it is the part, not one already in Downloads
            PF.get = lambda *a, **k: (_ for _ in ()).throw(
                PF.NeedsBrowser('https://www.studica.co/bracket', 'Studica', any_file=True))
            asked = []
            PF.find_download = lambda name, since=0, folder=None: asked.append((name, since)) or (
                got_file if since else '/old/part.step')
            del fired[:], opened[:]
            tool.make(design, d)
            assert opened == ['https://www.studica.co/bracket'] and 'Click its STEP' in boxes[-1][0]
            for _ in range(50):
                if fired:
                    break
                time.sleep(0.1)
            assert asked and all(n == '' and t > 0 for n, t in asked), asked
            assert json.loads(fired[0][1])['step'] == '/lib/Box Tube.stp'
            PF.get = needs
            PF.find_download = lambda name, since=0, folder=None: there[0] if there else ''
            # a file that is no model: said once the command is over
            PF.store = lambda *a, **k: (_ for _ in ()).throw(PF.FetchError('not a STEP model'))
            del fired[:]
            tool.make(design, d)
            tool.import_now(fired[0][1])
            assert 'not a STEP model' in boxes[-1][0]
        finally:
            mod.webbrowser.open, PF.find_download, PF.store = real_web, real_find, real_store
        # Offset: the e-mail and password boxes show while the add-in isn't signed in;
        # the password goes to the sign-in, and is never saved
        offset = PF.Part()
        offset.vendor, offset.title, offset.sku = PF.BY_KEY['offset'], 'HexaHub', 'HEXH-HEX-007-05'
        offset.models = [PF.Model('https://offsetrobotics.com/media/a/Hub.stp', 'Hub', 'HEXH')]
        signed = [False]
        real_acc = PF.Account
        PF.Account = lambda *a, **k: types.SimpleNamespace(signed_in=lambda: signed[0])
        try:
            tool.part, tool.looked_up = offset, inputs.itemById('source').value
            tool._fill_models(inputs)
            assert inputs.itemById('email').isVisible and inputs.itemById('password').isVisible
            assert inputs.itemById('password').isPassword
            inputs.itemById('email').value = 'me@team.org'
            inputs.itemById('password').value = 'secret pw'
            d = tool._refresh(inputs)
            assert 'Offset e-mail and password' in tool.info(d)
            seen = []
            PF.get = lambda part, index=None, library=None, opener=None, log=None, **k: \
                seen.append(k.get('sign_in')) or '/lib/Hub.stp'
            del fired[:]
            tool.make(design, dict(d, part=offset))
            assert seen == [('me@team.org', 'secret pw')] and fired
            # a refused sign-in is said; nothing imported
            PF.get = lambda *a, **k: (_ for _ in ()).throw(PF.FetchError('check the e-mail'))
            del fired[:]
            tool.make(design, dict(d, part=offset))
            assert 'check the e-mail' in boxes[-1][0] and not fired
            tool.save(d)
            saved = json.load(open(tool.settings_file))
            assert saved['offset_email'] == 'me@team.org' and 'password' not in saved
            assert 'secret' not in open(tool.settings_file).read()
            # signed in: no boxes
            signed[0] = True
            tool._fill_models(inputs)
            assert not inputs.itemById('email').isVisible and 'Signed in' in tool.info(d)
        finally:
            PF.Account = real_acc
        # the path of a file on this computer works too
        z = os.path.join(lib, 'mine.step')
        open(z, 'w').write('ISO-10303-21;')
        src.value = z
        tool.on_input(inputs, 'source')
        d = tool._refresh(inputs)
        assert d['local'] == z and tool.validate(d) == '' and 'mine.step' in tool.info(d)
    finally:
        PF.lookup, PF.get = real
    assert mod.complete('https://www.gobilda.com/x/') and mod.complete('am-4630')
    assert mod.complete('REV-41-1300') and not mod.complete('REV-41-13')
    assert not mod.complete('1120-0001') and mod.complete('1120-0001-0048')
    assert mod.complete('HEXH-HEX-007-05') and not mod.complete('HEXH-HEX')
    assert mod.complete('PLX-07-0002-0300') and not mod.complete('PLX-07-0002')


class Attributes(object):
    """A component's attributes (group, name -> value)."""

    def __init__(self, values=None):
        self.d = dict(values or {})

    def itemByName(self, group, name):
        if (group, name) not in self.d:
            return None
        a = types.SimpleNamespace(value=self.d[(group, name)])
        return a

    def add(self, group, name, value):
        self.d[(group, name)] = value


class BLComp(object):
    """A component for the Buy List: its own (native) occurrences, and a
    count of how often its occurrences are read."""
    reads = {}

    def __init__(self, name, part_number='', attrs=None, bodies=1, uses=(), hidden=0):
        self.name, self.partNumber, self.description = name, part_number, ''
        self.id = name
        self.attrs = dict(attrs or {})
        self.bRepBodies = types.SimpleNamespace(count=bodies)
        self.kids = []
        for comp, n in uses:
            self.kids += [types.SimpleNamespace(component=comp, name='%s:%d' % (comp.name, k + 1),
                                                isLightBulbOn=True) for k in range(n)]
        for occ in self.kids[len(self.kids) - hidden:]:
            occ.isLightBulbOn = False            # the last ones are hidden

    @property
    def occurrences(self):
        BLComp.reads[self.name] = BLComp.reads.get(self.name, 0) + 1
        return Occs(self.kids)


class Occs(object):
    def __init__(self, occs):
        self.occs = occs
        self.count = len(occs)

    def item(self, i):
        return self.occs[i]


class BLDesign(object):
    def __init__(self, root):
        self.rootComponent = root

    def findAttributes(self, group, name):
        out, todo, seen = [], [self.rootComponent], set()
        while todo:
            c = todo.pop()
            if c.id in seen:
                continue
            seen.add(c.id)
            if group == 'FTCToolkit' and name in c.attrs:
                out.append(types.SimpleNamespace(parent=c, value=c.attrs[name]))
            todo += [o.component for o in c.kids]
        return out


def test_buy_list():
    mod = load('FTCBuyList')
    tool = mod.tool
    BL, PF = mod.BL, mod.PF
    shaft = BLComp('2101-0008-0006')
    chan = BLComp('1120-0001-0048')
    motor = BLComp('5203-2402-0019 Yellow Jacket', uses=[(shaft, 1)])
    plate = BLComp('Side plate')
    hub = BLComp('HEXH-HEX-007-05 Hex Hub')
    drive = BLComp('Drivetrain', bodies=0, uses=[(chan, 2), (motor, 1), (plate, 2)])
    spare = BLComp('Spare drivetrain', uses=[(chan, 5)])
    root = BLComp('Robot', bodies=0, uses=[(drive, 1), (hub, 1), (BLComp('REV-41-1300 Motor'), 1),
                                           (BLComp('Mystery'), 1), (BLComp('REV-31-1595 Hub'), 1),
                                           (spare, 1)], hidden=2)
    design = BLDesign(root)
    BLComp.reads.clear()
    boxes, opened = [], []
    tool.app = types.SimpleNamespace(activeProduct=design,
                                     activeDocument=types.SimpleNamespace(name='Robot 2026 v12'))
    tool.ui = types.SimpleNamespace(messageBox=lambda *a: boxes.append(a[0]))
    out = tempfile.mkdtemp(prefix='buylist_')
    d, inputs = dialog(tool, {'folder': out, 'online': False, 'open': False})
    assert inputs.itemById('name').value == 'Robot 2026 - Buy list'
    # each component read once; a bought part (the motor) not looked into
    assert BLComp.reads == {'Robot': 1, 'Drivetrain': 1, 'Side plate': 1, 'Mystery': 1}, \
        BLComp.reads
    assert tool.validate(d) == ''
    info = tool.info(d)
    assert '4 parts to buy (5 pieces) from 3 makers' in info, info
    assert 'goBILDA: 2 parts, 3 pieces' in info
    assert 'Offset Robotics: 1 part, 1 piece' in info and 'Made' not in info
    real_open, real_lib = mod.open_file, PF.default_library
    mod.open_file = opened.append
    PF.default_library = lambda: os.path.join(out, 'no library')
    try:
        tool.make(design, d)
        path = os.path.join(out, 'Robot 2026 - Buy list.xlsx')
        assert os.path.isfile(path) and 'Saved as' in boxes[-1] and not opened
        # made parts too, as CSV, opened when done
        inputs.itemById('made').value = True
        inputs.itemById('open').value = True
        dd = inputs.itemById('format')
        for it in dd.listItems.items:
            it.isSelected = it.name.startswith('CSV')
        d = tool._refresh(inputs)
        assert d['format'] == 'csv' and 'Made parts' in tool.info(d)
        tool.make(design, d)
        path = os.path.join(out, 'Robot 2026 - Buy list.csv')
        assert opened == [path]
        text = open(path, encoding='utf-8-sig').read()
        assert 'Side plate' in text and 'Mystery' in text and 'Hex Hub' in text
        assert '2101-0008-0006' not in text           # inside the motor
        assert 'REV-31-1595' not in text and 'Spare' not in text   # hidden
        # online: the parts are looked up (here: a site that never answers)
        inputs.itemById('online').value = True
        d = tool._refresh(inputs)
        asked = []
        real_look = BL.look_up_pages
        BL.look_up_pages = lambda items, cache, opener=None, log=None, **k: asked.append(
            sorted(i.sku for i in items if i.sku))
        try:
            tool.make(design, d)
        finally:
            BL.look_up_pages = real_look
        assert asked and 'REV-41-1300' in asked[0]
    finally:
        mod.open_file, PF.default_library = real_open, real_lib
    # a missing folder, and an empty design
    assert 'folder' in tool.validate(dict(d, folder=''))
    tool.nodes, tool.root_key = mod.design_nodes(BLDesign(BLComp('Empty')))
    assert 'nothing to list' in tool.validate(d)
    tool.save(d)
    saved = json.load(open(tool.settings_file))
    assert saved['folder'] == out and 'name' not in saved


def test_build_gives_each_generator_ftccad():
    want = sorted(f for f in os.listdir(os.path.join(BUILD.SRC, 'ftccad')) if f.endswith('.py'))
    for name in BUILD.GENERATORS:
        have = sorted(f for f in os.listdir(os.path.join(BUILT, name, 'ftccad')) if f.endswith('.py'))
        assert have == want, name


class Part3D(object):
    """A solid to print: its corners and edge middles (cm), volume, area,
    box. Made from a point cloud, turned, moved or mirrored."""

    def __init__(self, name, comp, cloud, turn=0.0, move=(0.0, 0.0, 0.0), mirror=False):
        c, s = math.cos(turn), math.sin(turn)
        pts = []
        for x, y, z in cloud:
            x = -x if mirror else x
            pts.append(P3(c * x - s * y + move[0], s * x + c * y + move[1], z + move[2]))
        corners, mids = pts[:len(pts) // 2], pts[len(pts) // 2:]
        self.name, self.parentComponent = name, comp
        self.volume, self.area = 12.5, 40.0
        self.faces = _coll([object()] * 6)
        self.vertices = _coll([types.SimpleNamespace(geometry=p) for p in corners])
        self.edges = _coll([types.SimpleNamespace(evaluator=types.SimpleNamespace(
            getParameterExtents=lambda: (True, 0.0, 2.0),
            getPointAtParameter=lambda t, p=p: (True, p) if t == 1.0 else (False, None)))
            for p in mids])
        self.boundingBox = types.SimpleNamespace(
            minPoint=P3(min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)),
            maxPoint=P3(max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        self.pts = pts
        comp.bodies.append(self)


class ExportManager3D(object):
    """Writes what Fusion would: a binary STL in the design's units (here
    cm, to see it scaled to mm), or a 3MF."""

    def __init__(self):
        self.done = []

    def createSTLExportOptions(self, body, path):
        return types.SimpleNamespace(kind='stl', body=body, filename=path, isBinaryFormat=False,
                                     meshRefinement=None)

    def createC3MFExportOptions(self, body, path):
        return types.SimpleNamespace(kind='3mf', body=body, filename=path, meshRefinement=None)

    def execute(self, o):
        import struct
        self.done.append((o.kind, o.body, o.meshRefinement))
        if o.kind == '3mf':
            open(o.filename, 'wb').write(b'PK 3mf')
            return True
        assert o.isBinaryFormat
        tris = [o.body.pts[i:i + 3] for i in range(0, len(o.body.pts) - 2, 3)]
        out = bytearray(80) + struct.pack('<I', len(tris))
        for t in tris:
            out += struct.pack('<12fH', 0, 0, 0, *[c for p in t for c in (p.x, p.y, p.z)], 0)
        open(o.filename, 'wb').write(bytes(out))
        return True


def _stl_box(path):
    import struct
    data = open(path, 'rb').read()
    n = struct.unpack_from('<I', data, 80)[0]
    vs = [struct.unpack_from('<9f', data, 84 + 50 * i + 12) for i in range(n)]
    return [max(max(t[k::3]) for t in vs) - min(min(t[k::3]) for t in vs) for k in range(3)]


def test_dxf_of_a_countersunk_plate():
    """Countersinks on both sides: the DXF has the holes as they go through,
    and the thickness is the plate's, not a bit less."""
    dx = importlib.import_module('FTCExport.dxf')
    comp = Comp('Plate', ExportDesign())
    b = Body('Plate', comp, 100.0, 3.0)
    sunk = Edge('circle', c=(5, 2), r=0.35)
    plain = Edge('circle', c=(7, 2), r=0.215)
    top = Face('plane', 100.0, 0.0, _rect(0, 0, 10, 10, 0.0) + [sunk, plain])
    under = Face('plane', 99.0, -0.3, _rect(0, 0, 10, 10, -0.3))
    cone = Face('cone', 0.1, 0.0, [Edge('circle', c=(5, 2), r=0.215, z=-0.135)], [sunk])
    b.faces = _coll([top, under, cone])
    for f, z in ((top, 0.0), (under, -0.3)):
        f.geometry.origin, f.geometry.normal = P3(0, 0, z), P3(0, 0, 1)
    b.volume = 100.0 * 0.297
    plate_ = dx.read_plate(b)
    assert sorted(round(r, 4) for _c2, r in plate_['circles']) == [2.15, 2.15], plate_['circles']
    assert abs(plate_['t'] - 3.0) < 1e-9, plate_['t']


def test_export_3d():
    mod = importlib.import_module('FTCExport.print3d')
    tool = mod.tool
    fusion.MeshRefinementSettings = types.SimpleNamespace(
        MeshRefinementHigh='high', MeshRefinementMedium='medium', MeshRefinementLow='low')
    messages = []
    tool.ui = types.SimpleNamespace(messageBox=lambda *a: messages.append(a[0]))
    design = ExportDesign()
    em = ExportManager3D()
    design.exportManager = em
    rnd = __import__('random').Random(7)
    cloud = [(rnd.uniform(-2, 2), rnd.uniform(-1, 1), rnd.uniform(0, 1.5)) for _ in range(40)]
    other = [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 2)) for _ in range(40)]
    bracket, mirrored, spacer = (Comp('Bracket', design), Comp('Bracket mirrored', design),
                                 Comp('Spacer', design))
    parts = [Part3D('Body1', bracket, cloud), Part3D('Body1', spacer, other),
             Part3D('Body1', mirrored, cloud, mirror=True),
             Part3D('Body1', bracket, cloud, turn=2.0, move=(30.0, 5.0, 1.0)),
             Part3D('Body1', spacer, other, turn=0.4, move=(-9.0, 0.0, 0.0)),
             Part3D('Body1', spacer, other, turn=4.0, move=(0.0, 12.0, 3.0))]
    bracket.bodies, mirrored.bodies, spacer.bodies = parts[:1], parts[2:3], parts[1:2]
    out = tempfile.mkdtemp(prefix='print_')
    d, inputs = dialog(tool, {'folder': out, 'open_folder': False})
    assert 'Pick at least one part' in tool.validate(d)
    inputs.itemById('bodies').picked = list(parts)
    d = tool._refresh(inputs)
    assert tool.validate(d) == '' and d['format'] == 'stl' and d['quality'] == 'high'
    # identical parts once, how many in the name; the mirrored one apart
    assert '3 STL files</b> for 6 parts' in tool.info(d), tool.info(d)
    tool.make(design, d)
    names = ['Bracket - 2 pcs.stl', 'Spacer - 3 pcs.stl', 'Bracket mirrored.stl']
    assert sorted(os.listdir(out)) == sorted(names), os.listdir(out)
    assert [b for _k, b, _q in em.done] == [parts[0], parts[1], parts[2]]
    assert all(q == 'high' for _k, _b, q in em.done)
    assert 'Exported 3 STL files' in messages[-1] and '3 parts are identical' in messages[-1]
    # the STL in millimetres, whatever the units Fusion wrote it in
    # (the units found on the first file, and the later ones scaled the same)
    for name, part in (('Bracket - 2 pcs.stl', parts[0]), ('Spacer - 3 pcs.stl', parts[1])):
        got = _stl_box(os.path.join(out, name))
        bb = part.boundingBox
        want = [(getattr(bb.maxPoint, c) - getattr(bb.minPoint, c)) * 10 for c in 'xyz']
        assert all(abs(g - w) < 0.05 * w for g, w in zip(got, want)), (name, got, want)
    # copies of one component are the same part without reading their shape
    a, b = mod.Part(parts[1]), mod.Part(parts[0])
    native = object()
    a.native = b.native = native
    assert mod.same_part(a, b) and a._props is None and a._points is None
    # a name of your own, numbered; 3MF; one file per part
    inputs.itemById('name').value = 'Robot'
    for it in inputs.itemById('format').listItems.items:
        it.isSelected = it.name == '3MF'
    inputs.itemById('merge_same').value = False
    d = tool._refresh(inputs)
    assert d['format'] == '3mf'
    out2 = tempfile.mkdtemp(prefix='print_')
    tool.make(design, dict(d, folder=out2))
    assert sorted(os.listdir(out2)) == ['Robot %d.3mf' % i for i in range(1, 7)]
    # settings: never the parts or the name
    tool.save(d)
    saved = json.load(open(tool.settings_file))
    assert 'bodies' not in saved and 'name' not in saved and saved['format'] == '3mf'
    # STL units: inches are found and scaled, millimetres are left alone
    import struct
    p = os.path.join(out2, 'unit.stl')
    open(p, 'wb').write(bytes(bytearray(80) + struct.pack('<I', 1) +
                              struct.pack('<12fH', 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 2, 0, 0)))
    assert abs(mod.stl_to_mm(p, [0.0, 25.4, 50.8]) - 25.4) < 1e-9
    assert mod.stl_to_mm(p, [0.0, 25.4, 50.8]) == 1.0          # now in mm: left alone



class MeshBody(object):
    """A 2 x 3 x 4 cm box whose mesh comes from a mesh calculator, as
    Fusion gives it: each face with its own nodes (cm)."""

    def __init__(self, name, comp, drop=0, inwards=False):
        self.name, self.parentComponent = name, comp
        self.volume, self.area = 24.0, 52.0
        self.faces, self.edges, self.vertices = _coll([0] * 6), _coll([0] * 12), _coll([0] * 8)
        X, Y, Z = 2.0, 3.0, 4.0
        corners = [(x, y, z) for x in (0, X) for y in (0, Y) for z in (0, Z)]
        quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        xyz, idx = [], []
        for q in quads:
            base = len(xyz) // 3
            for c in q:
                xyz.extend(corners[c])
            for t in ((0, 1, 2), (0, 2, 3)):
                t = (t[0], t[2], t[1]) if inwards else t
                idx.extend(base + k for k in t)
        idx = idx[:len(idx) - 3 * drop]
        mesh = types.SimpleNamespace(nodeCoordinatesAsDouble=xyz, nodeIndices=idx)
        self.calc = types.SimpleNamespace(setQuality=lambda q: True, calculate=lambda: mesh,
                                          surfaceTolerance=None, maxNormalDeviation=None)
        self.meshManager = types.SimpleNamespace(createMeshCalculator=lambda: self.calc)
        self.boundingBox = types.SimpleNamespace(minPoint=P3(0, 0, 0), maxPoint=P3(X, Y, Z))
        self.pts = [P3(*corners[c]) for c in (0, 1, 3, 0, 3, 2)]
        comp.bodies.append(self)


def test_export_3d_quick_mesh():
    """The quick way: Fusion's mesh calculator, the file written here."""
    import struct
    import zipfile
    mod = importlib.import_module('FTCExport.print3d')
    tool = mod.tool
    fusion.MeshRefinementSettings = types.SimpleNamespace(
        MeshRefinementHigh='high', MeshRefinementMedium='medium', MeshRefinementLow='low')
    fusion.TriangleMeshQualityOptions = types.SimpleNamespace(HighQualityTriangleMesh=13)
    messages = []
    tool.ui = types.SimpleNamespace(messageBox=lambda *a: messages.append(a[0]))
    design = ExportDesign()
    em = ExportManager3D()
    design.exportManager = em
    box, inside, holed = (MeshBody('Box', Comp('Box', design)),
                          MeshBody('Inside', Comp('Inside', design), inwards=True),
                          MeshBody('Holed', Comp('Holed', design), drop=1))
    out = tempfile.mkdtemp(prefix='print_')
    d, inputs = dialog(tool, {'folder': out, 'open_folder': False})
    inputs.itemById('bodies').picked = [box, inside, holed]
    inputs.itemById('merge_same').value = False
    d = tool._refresh(inputs)
    tool.make(design, d)
    assert sorted(os.listdir(out)) == ['Box.stl', 'Holed.stl', 'Inside.stl']
    assert box.calc.surfaceTolerance == mod.MESH['high'][0]
    # only the open mesh went to Fusion's exporter, and the message says so
    assert [b for _k, b, _q in em.done] == [holed], em.done
    assert "Fusion's exporter" in messages[-1] and 'Holed.stl' in messages[-1]
    for name in ('Box.stl', 'Inside.stl'):
        data = open(os.path.join(out, name), 'rb').read()
        n = struct.unpack_from('<I', data, 80)[0]
        assert n == 12 and len(data) == 84 + 50 * n
        tris = [struct.unpack_from('<12f', data, 84 + 50 * i) for i in range(n)]
        pts = [c for t in tris for c in t[3:]]
        assert max(pts[0::3]) == 20.0 and max(pts[1::3]) == 30.0 and max(pts[2::3]) == 40.0
        for t in tris:              # every normal points out of the box
            cx, cy, cz = [sum(t[3 + k::3][:3]) / 3.0 for k in range(3)]
            assert t[0] * (cx - 10) + t[1] * (cy - 15) + t[2] * (cz - 20) > 0, (name, t)
        assert abs(mod.volume(*mod.weld([c / 10.0 for c in pts], list(range(3 * n)))) -
                   24000.0) < 1e-6
    # 3MF: a real one, in millimetres, one node per corner
    for it in inputs.itemById('format').listItems.items:
        it.isSelected = it.name == '3MF'
    d = tool._refresh(inputs)
    out2 = tempfile.mkdtemp(prefix='print_')
    em.done[:] = []
    tool.make(design, dict(d, folder=out2))
    z = zipfile.ZipFile(os.path.join(out2, 'Box.3mf'))
    assert sorted(z.namelist()) == ['3D/3dmodel.model', '[Content_Types].xml', '_rels/.rels']
    model = z.read('3D/3dmodel.model').decode()
    assert 'unit="millimeter"' in model and model.count('<vertex ') == 8
    assert model.count('<triangle ') == 12 and 'x="20.0000"' in model
    assert [b for _k, b, _q in em.done] == [holed]
    # points a hair apart are still one point
    pts, tris = mod.weld([0, 0, 0, 1, 0, 0, 0, 1, 0, 1e-9, 0, 0], [0, 1, 2, 3, 2, 1], 6)
    assert len(pts) == 3 and tris == [(0, 1, 2), (0, 2, 1)]


def test_export_one_tool():
    """Export: DXF or 3D print, chosen at the top; each half as on its own."""
    mod = load('FTCExport')
    tool = mod.tool
    fusion.MeshRefinementSettings = types.SimpleNamespace(
        MeshRefinementHigh='high', MeshRefinementMedium='medium', MeshRefinementLow='low')
    fusion.TriangleMeshQualityOptions = types.SimpleNamespace(HighQualityTriangleMesh=13)
    messages = []
    tool.ui = types.SimpleNamespace(messageBox=lambda *a: messages.append(a[0]))
    tool.settings_file = os.path.join(tempfile.mkdtemp(prefix='exp_'), 'settings.json')
    design = ExportDesign()
    design.exportManager = ExportManager3D()
    box = MeshBody('Box', Comp('Box', design))
    dxf_dir, p3d_dir = tempfile.mkdtemp(prefix='dxf_'), tempfile.mkdtemp(prefix='p3d_')
    d = dict(tool.DEFAULTS, folder_dxf=dxf_dir, folder_3d=p3d_dir)
    inputs = Inputs({})
    tool.build_inputs(inputs, d)
    inputs.addTextBoxCommandInput('info', '', '', 5, True)
    d = tool._refresh(inputs)
    # DXF first: its options shown, the 3D ones hidden, its folder
    assert d['kind'] == 'dxf' and d['folder'] == dxf_dir
    assert inputs.itemById('nest').isVisible and not inputs.itemById('format').isVisible
    assert 'Pick at least one plate' in tool.validate(d)
    # 3D print: the other folder, the other options
    for it in inputs.itemById('kind').listItems.items:
        it.isSelected = it.name.startswith('3D')
    tool.on_input(inputs, 'kind')
    inputs.itemById('bodies').picked = [box]
    d = tool._refresh(inputs)
    assert d['kind'] == '3d' and d['folder'] == p3d_dir and d['format'] == 'stl'
    assert inputs.itemById('format').isVisible and not inputs.itemById('nest').isVisible
    assert not inputs.itemById('g_nest').isVisible
    assert tool.validate(d) == '' and '1 STL file</b>' in tool.info(d), tool.info(d)
    tool.make(design, d)
    assert os.listdir(p3d_dir) == ['Box.stl'] and 'Exported 1 STL file' in messages[-1]
    # settings: both folders and the kind; the DXF settings kept
    tool.save(d)
    saved = json.load(open(tool.settings_file))
    assert saved['kind'] == '3d' and saved['folder_3d'] == p3d_dir
    assert saved['folder_dxf'] == dxf_dir and saved['nest'] is False and 'bodies' not in saved
    # back to DXF: its folder again
    inputs.itemById('bodies').picked = []
    for it in inputs.itemById('kind').listItems.items:
        it.isSelected = it.name.startswith('DXF')
    tool.on_input(inputs, 'kind')
    d = tool._refresh(inputs)
    assert d['kind'] == 'dxf' and d['folder'] == dxf_dir

    # hide the picked parts while picking; undo a pick by mistake
    core.KeyCodes = types.SimpleNamespace(ZKeyCode=90)
    core.KeyboardModifiers = types.SimpleNamespace(CtrlKeyboardModifier=1 << 26,
                                                   MetaKeyboardModifier=1 << 28)
    for it in inputs.itemById('kind').listItems.items:
        it.isSelected = it.name.startswith('3D')
    tool.on_input(inputs, 'kind')
    a, b, c = [MeshBody(n, Comp(n, design)) for n in ('A', 'B', 'C')]
    for x in (a, b, c):
        x.isLightBulbOn = True
    occ = types.SimpleNamespace(isLightBulbOn=True,
                                component=types.SimpleNamespace(bRepBodies=_coll([b])))
    b.assemblyContext = occ               # a copy of a part: its occurrence is hidden
    sel = inputs.itemById('bodies')
    inputs.itemById('hide_picked').value = True
    tool.on_input(inputs, 'hide_picked')
    # picked: kept by the tool, out of Fusion's selection (not drawn blue), hidden
    sel.picked = [a, b]
    tool.on_input(inputs, 'bodies')
    assert sel.picked == []
    d = tool._refresh(inputs)
    assert d['bodies'] == [a, b] and '2 parts picked' in tool.info(d)
    tool.view(design, d)
    assert not a.isLightBulbOn and not occ.isLightBulbOn and b.isLightBulbOn and c.isLightBulbOn
    # the next pick: Fusion has undone the last preview (all shown), every
    # pick is hidden again, not only the new one
    a.isLightBulbOn = occ.isLightBulbOn = True
    sel.picked = [c]
    tool.on_input(inputs, 'bodies')
    d = tool._refresh(inputs)
    assert d['bodies'] == [a, b, c] and sel.picked == []
    tool.view(design, d)
    assert not a.isLightBulbOn and not occ.isLightBulbOn and not c.isLightBulbOn
    # ...and when Fusion did not undo it, nothing changes
    tool.view(design, d)
    assert not a.isLightBulbOn and not occ.isLightBulbOn and not c.isLightBulbOn
    # Undo last pick: C goes, and shows again; nothing put back in the selection
    inputs.itemById('unpick').value = True
    tool.on_input(inputs, 'unpick')
    d = tool._refresh(inputs)
    assert d['bodies'] == [a, b] and sel.picked == [] and not inputs.itemById('unpick').value
    tool.view(design, d)
    assert c.isLightBulbOn and not a.isLightBulbOn
    # Ctrl+Z: B goes; a Z alone does nothing
    assert not tool.on_key(inputs, 90, 0)
    assert tool.on_key(inputs, 90, 1 << 26)
    d = tool._refresh(inputs)
    assert d['bodies'] == [a]
    tool.view(design, d)
    assert occ.isLightBulbOn
    # a part hidden before it was picked stays hidden after
    c.isLightBulbOn = False
    sel.picked = [c]
    tool.on_input(inputs, 'bodies')
    d = tool._refresh(inputs)
    tool.view(design, d)
    assert tool.on_key(inputs, 90, 1 << 28)            # Cmd+Z
    d = tool._refresh(inputs)
    tool.view(design, d)
    assert d['bodies'] == [a] and not c.isLightBulbOn
    c.isLightBulbOn = True
    # hiding turned off: the picks selected again, and shown
    inputs.itemById('hide_picked').value = False
    tool.on_input(inputs, 'hide_picked')
    d = tool._refresh(inputs)
    assert d['bodies'] == [a] and sel.picked == [a]
    tool.view(design, d)
    assert a.isLightBulbOn
    inputs.itemById('hide_picked').value = True
    tool.on_input(inputs, 'hide_picked')
    d = tool._refresh(inputs)
    assert sel.picked == [] and d['bodies'] == [a]
    tool.view(design, d)
    assert not a.isLightBulbOn
    tool.unview()
    assert a.isLightBulbOn and tool.hidden == []

if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print(name, 'ok')
