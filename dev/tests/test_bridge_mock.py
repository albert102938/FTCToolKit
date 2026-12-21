"""Exercise fusion_bridge against a small fake ``adsk`` API.

Covers what can be checked without Fusion: reading the plate straight from a
B-Rep face lying in a rotated, offset plane; mapping the result into a sketch
whose axes differ from the face's; drawing every pocket as a closed chain of
shared sketch points (including Fusion flipping clockwise arcs); and that the
drawn geometry lands exactly where the engine put it in 3D.
"""

import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src'))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))


# ---------------------------------------------------------------- fake adsk
class Vec(object):
    def __init__(self, x, y, z):
        self.x, self.y, self.z = float(x), float(y), float(z)

    @classmethod
    def create(cls, x=0.0, y=0.0, z=0.0):
        return cls(x, y, z)

    def copy(self):
        return type(self)(self.x, self.y, self.z)

    def normalize(self):
        l = math.sqrt(self.x ** 2 + self.y ** 2 + self.z ** 2)
        self.x, self.y, self.z = self.x / l, self.y / l, self.z / l
        return True

    def dotProduct(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def crossProduct(self, o):
        return Vec(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)

    def distanceTo(self, o):
        return math.sqrt((self.x - o.x) ** 2 + (self.y - o.y) ** 2 + (self.z - o.z) ** 2)


class Point3D(Vec):
    pass


class Matrix(object):
    def __init__(self, o, x, y, z):
        self.cs = (o, x, y, z)

    def getAsCoordinateSystem(self):
        return self.cs

    def apply(self, l):  # local (x, y, z) tuple -> parent Point3D
        o, x, y, z = self.cs
        return Point3D(o.x + x.x * l[0] + y.x * l[1] + z.x * l[2],
                       o.y + x.y * l[0] + y.y * l[1] + z.y * l[2],
                       o.z + x.z * l[0] + y.z * l[1] + z.z * l[2])

    def inverse_apply(self, p):  # parent Point3D -> local Point3D
        o, x, y, z = self.cs
        d = Vec(p.x - o.x, p.y - o.y, p.z - o.z)
        return Point3D(d.dotProduct(x), d.dotProduct(y), d.dotProduct(z))


class ObjectCollection(list):
    @staticmethod
    def create():
        return ObjectCollection()

    def add(self, o):
        self.append(o)

    @property
    def count(self):
        return len(self)

    def item(self, i):
        return self[i]


class Curve3DTypes(object):
    Line3DCurveType, Arc3DCurveType, Circle3DCurveType, NurbsCurve3DCurveType = range(4)


class Geo(object):
    """Edge geometry in component space."""

    def __init__(self, kind, pts3, center=None, radius=None):
        self.curveType = {'line': 0, 'arc': 1, 'circle': 2}.get(kind, 3)
        self.startPoint, self.endPoint = pts3[0], pts3[-1]
        self.center, self.radius = center, radius
        self.pts3 = pts3
        self.evaluator = self

    def getParameterExtents(self):
        return True, 0.0, 1.0

    def getStrokes(self, a, b, tol):
        return True, list(self.pts3)


class Vertex(object):
    def __init__(self, p):
        self.geometry = p


class Edge(object):
    def __init__(self, geo):
        self.geometry = geo
        self.evaluator = geo
        self.startVertex = Vertex(geo.startPoint)


class CoEdge(object):
    def __init__(self, edge):
        self.edge = edge


class Loop(object):
    def __init__(self, edges, outer):
        self.coEdges = [CoEdge(e) for e in edges]
        self.isOuter = outer


class Plane(object):
    def __init__(self, origin, normal, u):
        self.origin, self.normal, self.uDirection = origin, normal, u
        self.surfaceType = 0


class SketchPoint(object):
    def __init__(self, p):
        self.geometry = p

    def deleteMe(self):
        pass


class Curve(object):
    def deleteMe(self):
        self.sk.curves.remove(self)


class Line(Curve):
    def __init__(self, sk, a, b):
        self.sk, self.startSketchPoint, self.endSketchPoint = sk, a, b


class Arc(Curve):
    def __init__(self, sk, s, m, e, c, r):
        self.sk, self.startSketchPoint, self.endSketchPoint = sk, s, e
        self.mid, self.centerSketchPoint, self.radius = m, c, r


class CircleC(Curve):
    def __init__(self, sk, c, r):
        self.sk, self.centerSketchPoint, self.radius = sk, c, r


def _sp(p):
    return p if isinstance(p, SketchPoint) else SketchPoint(p)


class Lines(object):
    def __init__(self, sk):
        self.sk = sk

    @property
    def count(self):
        return len([c for c in self.sk.curves if isinstance(c, Line)])

    def item(self, i):
        return [c for c in self.sk.curves if isinstance(c, Line)][i]

    def addByTwoPoints(self, a, b):
        ln = Line(self.sk, _sp(a), _sp(b))
        self.sk.curves.append(ln)
        return ln


class Arcs(object):
    def __init__(self, sk):
        self.sk = sk

    def addByThreePoints(self, a, m, b):
        A, B = _sp(a), _sp(b)
        pa, pb = A.geometry, B.geometry
        ax, ay, bx, by, cx, cy = pa.x, pa.y, m.x, m.y, pb.x, pb.y
        d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        if abs(d) < 1e-14:
            raise RuntimeError('collinear arc')
        ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
        uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
        ccw = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0
        s, e = (A, B) if ccw else (B, A)  # Fusion arcs run counter-clockwise
        arc = Arc(self.sk, s, m, e, SketchPoint(Point3D(ux, uy, 0)), math.hypot(ax - ux, ay - uy))
        self.sk.curves.append(arc)
        return arc


class Circles(object):
    def __init__(self, sk):
        self.sk = sk

    def addByCenterRadius(self, c, r):
        ci = CircleC(self.sk, SketchPoint(c), r)
        self.sk.curves.append(ci)
        return ci


class SketchCurves(object):
    def __init__(self, sk):
        self.sk = sk
        self.sketchLines, self.sketchArcs, self.sketchCircles = Lines(sk), Arcs(sk), Circles(sk)

    @property
    def count(self):
        return len(self.sk.curves)

    def item(self, i):
        return self.sk.curves[i]


class Sketch(object):
    def deleteMe(self):
        self.deleted = True

    def __init__(self, transform):
        self.curves = []
        self.sketchCurves = SketchCurves(self)
        self.isComputeDeferred = False
        self.transform = transform
        self.name = ''

    @property
    def profiles(self):
        """Closed chains of curves, like Fusion's profiles (no tolerance)."""
        adj = {}
        n_circ = 0
        for c in self.curves:
            if isinstance(c, CircleC):
                n_circ += 1
                continue
            a, b = c.startSketchPoint.geometry, c.endSketchPoint.geometry
            ka, kb = (round(a.x, 9), round(a.y, 9)), (round(b.x, 9), round(b.y, 9))
            adj.setdefault(ka, []).append(kb)
            adj.setdefault(kb, []).append(ka)
        seen = set()
        loops = 0
        for k in adj:
            if k in seen:
                continue
            comp, stack = [], [k]
            seen.add(k)
            while stack:
                q = stack.pop()
                comp.append(q)
                for r in adj[q]:
                    if r not in seen:
                        seen.add(r)
                        stack.append(r)
            if all(len(adj[q]) == 2 for q in comp):
                loops += 1
        out = ObjectCollection()
        for _ in range(loops + n_circ):
            out.add(types.SimpleNamespace(profileLoops=types.SimpleNamespace(count=1)))
        return out

    def project(self, vertex):
        out = ObjectCollection()
        out.add(SketchPoint(self.transform.inverse_apply(vertex.geometry)))
        return out

    def modelToSketchSpace(self, p):
        return self.transform.inverse_apply(p)


class Sketches(object):
    def __init__(self, transform):
        self.transform = transform
        self.made = []
        self.sketch_cls = Sketch

    def add(self, face):
        sk = self.sketch_cls(self.transform)
        self.made.append(sk)
        return sk

    addWithoutEdges = add

    def live(self):
        return [sk for sk in self.made if not getattr(sk, 'deleted', False)]


def _parse_path(d):
    import re
    toks = re.findall(r'[MLAZ]|-?[0-9.]+(?:e-?[0-9]+)?', d)
    out, i, cmd = [], 0, None
    while i < len(toks):
        t = toks[i]
        if t in 'MLAZ':
            cmd = t
            i += 1
            if cmd == 'Z':
                out.append(('Z',))
            continue
        n = {'M': 2, 'L': 2, 'A': 7}[cmd]
        out.append((cmd,) + tuple(float(x) for x in toks[i:i + n]))
        i += n
    return out


class SvgSketch(Sketch):
    """A sketch whose importSVG maps SVG units like some Fusion might:
    ``mode`` 'bbox': px units, y flipped, content box corner placed at the
    position; 'origin': mm units, no flip, origin at the position."""
    mode = 'bbox'
    imports = 0

    def importSVG(self, path, xpos, ypos, scale):
        import re
        type(self).imports += 1
        text = open(path).read()
        paths = [_parse_path(d) for d in re.findall(r' d="([^"]+)"', text)]
        pts = [c[-2:] for p in paths for c in p if c[0] != 'Z']
        umin = min(p[0] for p in pts)
        vmax = max(p[1] for p in pts)
        if self.mode == 'bbox':
            unit = 2.54 / 96

            def T(u, v):
                return Point3D((u - umin) * unit * scale + xpos, (vmax - v) * unit * scale + ypos, 0)
        else:
            def T(u, v):
                return Point3D(u * 0.1 * scale + xpos + 0.3, v * 0.1 * scale + ypos - 1.2, 0)
        lines, arcs = self.sketchCurves.sketchLines, self.sketchCurves.sketchArcs
        for p in paths:
            cur = start = None
            for c in p:
                if c[0] == 'M':
                    cur = start = c[1:]
                elif c[0] == 'L':
                    lines.addByTwoPoints(T(*cur), T(*c[1:]))
                    cur = c[1:]
                elif c[0] == 'Z':
                    if math.hypot(cur[0] - start[0], cur[1] - start[1]) > 1e-9:
                        lines.addByTwoPoints(T(*cur), T(*start))
                    cur = start
                else:
                    r, fa, fs, b = c[1], c[4], c[5], c[6:8]
                    a = cur
                    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    half = math.hypot(dx, dy) / 2
                    h = math.sqrt(max(0.0, r * r - half * half))
                    left = (-dy / (2 * half), dx / (2 * half))
                    sg = 1 if fs != fa else -1
                    cx, cy = mx + sg * h * left[0], my + sg * h * left[1]
                    a0 = math.atan2(a[1] - cy, a[0] - cx)
                    a1 = math.atan2(b[1] - cy, b[0] - cx)
                    sw = (a1 - a0) % (2 * math.pi) if fs else -((a0 - a1) % (2 * math.pi))
                    am = a0 + sw / 2
                    m = (cx + r * math.cos(am), cy + r * math.sin(am))
                    arcs.addByThreePoints(T(*a), T(*m), T(*b))
                    cur = b
        return True


class Face(object):
    def __init__(self, plane_m, outer, holes, sketch_m):
        o, x, y, z = plane_m.cs
        self.geometry = Plane(o, z, x)
        self.pointOnFace = o
        self.evaluator = self
        self.m = plane_m

        def edges(loop):
            out = []
            for pc in loop:
                pts3 = [plane_m.apply((p[0], p[1], 0.0)) for p in pc.pts]
                c = plane_m.apply((pc.center[0], pc.center[1], 0.0)) if pc.center else None
                out.append(Edge(Geo(pc.kind, pts3, c, pc.radius)))
            return out

        self.loops = [Loop(edges(outer), True)] + [Loop(edges(h), False) for h in holes]
        comp = types.SimpleNamespace(sketches=Sketches(sketch_m))
        self.body = types.SimpleNamespace(parentComponent=comp)
        self.nativeObject = None
        self.assemblyContext = None

    def getNormalAtPoint(self, p):
        return True, self.m.cs[3].copy()


# ------------------------------------------------ fake in-memory B-Rep
def _sub(a, b):
    return (a.x - b.x, a.y - b.y, a.z - b.z)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


class FLine3D(object):
    def __init__(self, a, b):
        self.a, self.b = a, b

    def samples(self):
        return [self.a, self.b]


class FArc3D(object):
    fail_flat = False  # refuse almost straight arcs, like a strict kernel

    def __init__(self, a, m, b):
        self.a, self.m, self.b = a, m, b
        ab, ac = _sub(m, a), _sub(b, a)
        n = _cross(ab, ac)
        nn = _dot(n, n)
        if nn < 1e-18:
            raise RuntimeError('collinear arc')
        t1 = _cross(ac, n)
        t2 = _cross(n, ab)
        la, lc = _dot(ab, ab), _dot(ac, ac)
        self.c = tuple(getattr(a, k) + (la * t1[i] + lc * t2[i]) / (2 * nn)
                       for i, k in enumerate('xyz'))
        u = (a.x - self.c[0], a.y - self.c[1], a.z - self.c[2])
        self.r = math.sqrt(_dot(u, u))
        self.u = tuple(x / self.r for x in u)
        nl = math.sqrt(nn)
        self.n = tuple(x / nl for x in n)
        self.v = _cross(self.n, self.u)
        e = (b.x - self.c[0], b.y - self.c[1], b.z - self.c[2])
        ang = math.atan2(_dot(e, self.v), _dot(e, self.u)) % (2 * math.pi)
        self.sweep = ang if ang > 1e-12 else 2 * math.pi

    @staticmethod
    def make(a, m, b):
        arc = FArc3D(a, m, b)
        if FArc3D.fail_flat and arc.sweep < math.radians(30):
            return None
        return arc

    def samples(self, k=32):
        out = []
        for i in range(k + 1):
            t = self.sweep * i / k
            ct, st = math.cos(t), math.sin(t)
            out.append(Point3D(*(self.c[j] + self.r * (ct * self.u[j] + st * self.v[j])
                                 for j in range(3))))
        out[0], out[-1] = self.a, self.b
        return out


class FPlane(object):
    def __init__(self, o, n):
        self.o, self.n = o, n


class FCylinder(object):
    def __init__(self, o, axis, r):
        self.o, self.axis, self.r = o, axis, r


class _Coll(list):
    def __init__(self, make):
        list.__init__(self)
        self.make = make

    def add(self, *a):
        it = self.make(*a)
        self.append(it)
        return it

    @property
    def count(self):
        return len(self)

    def item(self, i):
        return self[i]


class FVertexDef(object):
    def __init__(self, p):
        self.p = p


class FEdgeDef(object):
    def __init__(self, v0, v1, curve):
        if curve is None:
            raise RuntimeError('no curve')
        ends = curve.samples()
        assert ends[0].distanceTo(v0.p) < 1e-9 and ends[-1].distanceTo(v1.p) < 1e-9, \
            'edge curve does not run from its start vertex to its end vertex'
        self.v0, self.v1, self.curve = v0, v1, curve


class FCoEdgeDef(object):
    def __init__(self, edge, opposed):
        self.edge, self.opposed = edge, opposed

    def start(self):
        return self.edge.v1 if self.opposed else self.edge.v0

    def end(self):
        return self.edge.v0 if self.opposed else self.edge.v1

    def samples(self):
        pts = self.edge.curve.samples()
        return pts[::-1] if self.opposed else pts


class FLoopDef(object):
    def __init__(self):
        self.bRepCoEdgeDefinitions = _Coll(FCoEdgeDef)


class FFaceDef(object):
    def __init__(self, surf, rev):
        self.surf, self.rev = surf, rev
        self.loopDefinitions = _Coll(FLoopDef)


class FShellDef(object):
    def __init__(self):
        self.faceDefinitions = _Coll(FFaceDef)


class FLumpDef(object):
    def __init__(self):
        self.shellDefinitions = _Coll(FShellDef)


def _newell(pts):
    n = [0.0, 0.0, 0.0]
    for i in range(len(pts)):
        a, b = pts[i - 1], pts[i]
        n[0] += (a.y - b.y) * (a.z + b.z)
        n[1] += (a.z - b.z) * (a.x + b.x)
        n[2] += (a.x - b.x) * (a.y + b.y)
    return tuple(0.5 * x for x in n)


def _polygon(loop):
    pts = []
    for co in loop.bRepCoEdgeDefinitions:
        pts.extend(co.samples()[:-1])
    return pts


class FTempBody(object):
    """A checked temporary solid: lumps and volume."""

    def __init__(self, lumps, volume):
        self.lumps, self.volume, self.isSolid = lumps, volume, True


class FBodyDef(object):
    max_lumps = None  # refuse bigger definitions, to test the fallbacks

    def __init__(self):
        self.lumpDefinitions = _Coll(FLumpDef)
        self.doFullHealing = True
        self.outcomeInfo = []

    @staticmethod
    def create():
        return FBodyDef()

    def createVertexDefinition(self, p):
        return FVertexDef(p)

    def createEdgeDefinitionByCurve(self, v0, v1, curve):
        return FEdgeDef(v0, v1, curve)

    def createBody(self):
        try:
            if FBodyDef.max_lumps and len(self.lumpDefinitions) > FBodyDef.max_lumps:
                raise ValueError('too many lumps for this test')
            volume = sum(self._lump_volume(l) for l in self.lumpDefinitions)
        except (AssertionError, ValueError) as e:
            self.outcomeInfo = ['{"description": "%s"}' % e]
            return None
        return FTempBody(len(self.lumpDefinitions), volume)

    @staticmethod
    def _lump_volume(lump):
        """Checks a closed, outward-facing shell and returns its volume."""
        uses = {}
        vol = 0.0
        for shell in lump.shellDefinitions:
            for face in shell.faceDefinitions:
                for loop in face.loopDefinitions:
                    cos = loop.bRepCoEdgeDefinitions
                    for k, co in enumerate(cos):
                        uses.setdefault(id(co.edge), []).append(co.opposed)
                        if co.end() is not cos[(k + 1) % len(cos)].start():
                            raise AssertionError('loop not closed')
                    pts = _polygon(loop)
                    area = _newell(pts)
                    if isinstance(face.surf, FPlane):
                        n = (face.surf.n.x, face.surf.n.y, face.surf.n.z)
                        vol += _dot((pts[0].x, pts[0].y, pts[0].z), area) / 3.0
                    else:
                        # the side of a pocket: a cylinder strip between two arcs
                        bot = cos[0].samples()
                        top = cos[2].samples()[::-1]
                        ax = face.surf.axis
                        mid = bot[len(bot) // 2]
                        rad = _sub(mid, face.surf.o)
                        a = (ax.x, ax.y, ax.z)
                        rad = tuple(rad[i] - _dot(rad, a) * a[i] for i in range(3))
                        n = rad
                        for i in range(len(bot) - 1):
                            quad = [bot[i], bot[i + 1], top[i + 1], top[i]]
                            q = _newell(quad)
                            vol += _dot((quad[0].x, quad[0].y, quad[0].z), q) / 3.0
                    if face.rev:
                        n = tuple(-x for x in n)
                    if _dot(n, area) <= 0:
                        raise AssertionError('face loop runs clockwise seen from outside')
        for flags in uses.values():
            if sorted(flags) != [False, True]:
                raise AssertionError('edge not used once each way')
        if vol <= 0:
            raise AssertionError('shell inside out')
        return vol


class FTBM(object):
    unions = 0

    @staticmethod
    def get():
        return FTBM()

    def booleanOperation(self, a, b, kind):
        assert kind == 'union'
        FTBM.unions += 1
        a.lumps += b.lumps
        a.volume += b.volume
        return True


class FFeature(object):
    def __init__(self, comp, kind):
        self.comp, self.kind, self.name = comp, kind, ''
        self.timelineObject = types.SimpleNamespace(index=len(comp.timeline))
        self.healthState = 0
        comp.timeline.append(self)

    def deleteMe(self):
        self.comp.timeline.remove(self)
        if self.kind == 'combine':
            self.comp.plate.volume = self.before


class FBaseFeature(FFeature):
    def __init__(self, comp):
        FFeature.__init__(self, comp, 'base')
        self.editing = False
        self.added = []
        self.bodies = ObjectCollection()

    def startEdit(self):
        self.editing = True

    def finishEdit(self):
        self.editing = False
        for b in self.added:
            self.bodies.add(b)


class FBaseFeatures(object):
    def __init__(self, comp):
        self.comp = comp

    def add(self):
        return FBaseFeature(self.comp)


class FCombines(object):
    fail = False

    def __init__(self, comp):
        self.comp = comp

    def createInput(self, target, tools):
        return types.SimpleNamespace(target=target, tools=list(tools), operation=None,
                                     isKeepToolBodies=True)

    def add(self, ci):
        if FCombines.fail:
            raise RuntimeError('Fusion refused the combine')
        assert ci.target is self.comp.plate and ci.operation == 1 and not ci.isKeepToolBodies
        f = FFeature(self.comp, 'combine')
        f.input = ci
        f.before = self.comp.plate.volume
        self.comp.plate.volume -= 0.5 * sum(t.temp.volume for t in ci.tools)
        return f


class FDesignBody(object):
    def __init__(self, temp):
        self.temp = temp


class FBodies(object):
    def __init__(self, comp):
        self.comp = comp

    def add(self, temp, bf=None):
        assert bf is not None and bf.editing, 'bodies go into a base feature in a parametric design'
        b = FDesignBody(temp)
        bf.added.append(b)
        return b


def _solid_face(plate_m, outer, holes, sketch_m, thickness=0.6):
    """A face whose plate body and component know about features."""
    face = Face(plate_m, outer, holes, sketch_m)
    comp = face.body.parentComponent
    comp.timeline = []
    comp.features = types.SimpleNamespace(baseFeatures=FBaseFeatures(comp),
                                          combineFeatures=FCombines(comp))
    comp.bRepBodies = FBodies(comp)
    comp.parentDesign = types.SimpleNamespace(designType='parametric')
    corners = [plate_m.apply((p[0], p[1], z)) for p in engine.loop_points(outer)
               for z in (0.0, -thickness)]
    lo = Point3D(*(min(getattr(c, k) for c in corners) for k in 'xyz'))
    hi = Point3D(*(max(getattr(c, k) for c in corners) for k in 'xyz'))
    plate = types.SimpleNamespace(parentComponent=comp, volume=100.0,
                                  boundingBox=types.SimpleNamespace(minPoint=lo, maxPoint=hi))
    comp.plate = plate
    face.body = plate
    return face


def _caster(cls):
    return staticmethod(lambda o: o if isinstance(o, cls) else None)


adsk = types.ModuleType('adsk')
core = types.ModuleType('adsk.core')
fusion = types.ModuleType('adsk.fusion')
core.Point3D, core.Vector3D, core.ObjectCollection = Point3D, Vec, ObjectCollection
core.Curve3DTypes = Curve3DTypes
core.Plane = type('Plane', (), {'cast': _caster(Plane), 'create': staticmethod(FPlane)})
for nm in ('Line3D', 'Arc3D', 'Circle3D'):
    setattr(core, nm, type(nm, (), {'cast': _caster(Geo)}))
core.Line3D.create = staticmethod(FLine3D)
core.Arc3D.createByThreePoints = staticmethod(FArc3D.make)
core.Cylinder = types.SimpleNamespace(create=FCylinder)
core.SurfaceTypes = types.SimpleNamespace(PlaneSurfaceType=0)
fusion.ExtentDirections = types.SimpleNamespace(NegativeExtentDirection=0, PositiveExtentDirection=1)
fusion.FeatureOperations = types.SimpleNamespace(CutFeatureOperation=1)
fusion.BRepBodyDefinition = FBodyDef
fusion.TemporaryBRepManager = FTBM
fusion.BooleanTypes = types.SimpleNamespace(UnionBooleanType='union')
fusion.DesignTypes = types.SimpleNamespace(ParametricDesignType='parametric')
fusion.FeatureHealthStates = types.SimpleNamespace(ErrorFeatureHealthState=2)
for name, cls in (('SketchCurve', Curve), ('SketchPoint', SketchPoint),
                  ('Profile', type('P', (), {})), ('BRepFace', Face),
                  ('BRepBody', type('B', (), {}))):
    setattr(fusion, name, type(name, (), {'cast': _caster(cls)}))
adsk.core, adsk.fusion = core, fusion
sys.modules.update({'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion})

from AutoPocket import fusion_bridge as bridge  # noqa: E402
from AutoPocket.pocketing import engine  # noqa: E402
from sample_plates import PLATES  # noqa: E402


def _frame(origin, angle, tilt):
    """A rotated, tilted orthonormal frame."""
    ca, sa, ct, st = math.cos(angle), math.sin(angle), math.cos(tilt), math.sin(tilt)
    x = Vec(ca, sa, 0)
    y = Vec(-sa * ct, ca * ct, st)
    z = x.crossProduct(y)
    return Matrix(Point3D(*origin), x, y, z)


def test_roundtrip():
    plate_m = _frame((3.0, -2.0, 5.0), 0.5, 0.3)
    # the sketch lies in the face plane but has its own origin and axes
    o, x, y, z = plate_m.cs
    ca, sa = math.cos(1.1), math.sin(1.1)
    sx = Vec(x.x * ca + y.x * sa, x.y * ca + y.y * sa, x.z * ca + y.z * sa)
    sy = z.crossProduct(sx)
    sketch_m = Matrix(plate_m.apply((4.0, -7.0, 0.0)), sx, sy, z)

    for name, fn in PLATES.items():
        outer, holes = fn()
        face = Face(plate_m, outer, holes, sketch_m)
        for style in ('triangles', 'voronoi', 'hexagons', 'truss'):
            s = engine.Settings(style=style, size=2.2, rib=0.3, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.5)
            job = bridge.Job(face, [], s)
            assert len(job.res.pockets) > 5, (name, style)
            rules = []
            orig = bridge._arc_swapped

            def spy(rule, *a):
                if not rules or rules[-1] is not rule:
                    rules.append(rule)
                return orig(rule, *a)
            bridge._arc_swapped = spy
            face.body.parentComponent.sketches.made = []
            try:
                sketches, feats, failed = bridge.run(job, 'sketch', 0.0, 'test')
            finally:
                bridge._arc_swapped = orig
            assert failed == 0, (name, style, failed)
            # the CCW arc rule is learnt once for all sketches, so most arcs
            # skip the slow reads
            assert len(rules) == 1, rules
            assert all(r.get('trusted') and not r.get('broken') for r in rules), rules
            groups = bridge.pocket_groups(job.res.pockets)
            assert len(sketches) == len(groups)
            assert sketches == face.body.parentComponent.sketches.live()
            for sketch, idx in zip(sketches, groups):
                _check_drawn(sketch, [job.res.pockets[i] for i in idx], plate_m, sketch_m, outer)


def _check_drawn(sketch, pockets, plate_m, sketch_m, outer):
    drawn = sketch.curves
    # 1) connectivity, loop by loop
    k = 0
    for loop in pockets:
        loop = bridge._sanitize(loop)
        if len(loop) == 1 and loop[0].kind == 'circle':
            k += 1
            continue
        ents = drawn[k:k + len(loop)]
        k += len(loop)
        ends = []
        for ent, pr in zip(ents, loop):
            s_sp, e_sp = ent.startSketchPoint, ent.endSketchPoint
            if isinstance(ent, Arc):
                q = sketch_m.inverse_apply(plate_m.apply((pr.a[0], pr.a[1], 0.0)))
                if s_sp.geometry.distanceTo(q) > e_sp.geometry.distanceTo(q):
                    s_sp, e_sp = e_sp, s_sp
            ends.append((s_sp, e_sp))
        for i in range(len(ends)):
            assert ends[i][0] is ends[i - 1][1], 'pocket loop not connected'
    assert k == len(drawn)
    # 2) placement: every drawn point, taken back to 3D, lies on the
    #    face plane, inside the plate outline
    outer_pts = engine.loop_points(outer)
    from AutoPocket.pocketing import geom as G
    for ent in drawn[:50]:
        sp = getattr(ent, 'startSketchPoint', None) or ent.centerSketchPoint
        g = sp.geometry
        assert abs(g.z) < 1e-9
        w = sketch_m.apply((g.x, g.y, 0.0))
        loc = plate_m.inverse_apply(w)
        assert abs(loc.z) < 1e-9
        assert G.point_in_poly((loc.x, loc.y), outer_pts)


def _svg_face(mode):
    plate_m = _frame((1.0, 2.0, -3.0), 0.2, 0.4)
    o, x, y, z = plate_m.cs
    sketch_m = Matrix(plate_m.apply((2.0, 1.0, 0.0)), x, y, z)
    outer, holes = PLATES['ftc_round']()
    SvgSketch.mode = mode
    face = Face(plate_m, outer, holes, sketch_m)
    face.body.parentComponent.sketches.sketch_cls = SvgSketch
    return face, plate_m, sketch_m, outer


def test_svg_import():
    """The SVG path: calibration copes with units, mirroring and placement,
    each small sketch is one import, and every pocket lands where the engine
    put it, as a closed profile."""
    from AutoPocket.pocketing import geom as G
    for mode in ('bbox', 'origin'):
        face, plate_m, sketch_m, outer = _svg_face(mode)
        for style in ('truss', 'voronoi'):
            s = engine.Settings(style=style, size=2.5, rib=0.35, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.5)
            job = bridge.Job(face, [], s)
            SvgSketch.imports = 0
            steps = []
            sketches, feats, failed = bridge.run(
                job, 'sketch', 0.0, 'test', progress=lambda t, v, m: steps.append((t, v, m)))
            st = bridge.run.last_stats
            assert st['method'] == 'svg', (mode, style, st)
            assert failed == 0
            groups = bridge.pocket_groups(job.res.pockets)
            assert len(sketches) == len(groups) == st['svg_groups'] > 1, (len(sketches), st)
            # calibration (a few tiny imports) + one import per sketch
            assert SvgSketch.imports <= 5 + len(sketches), SvgSketch.imports
            # the user sees every sketch being drawn
            assert len(steps) >= len(sketches) + 1 and steps[-1][2] == len(sketches)
            total = 0
            for sketch, idx in zip(sketches, groups):
                pk = [job.res.pockets[i] for i in idx]
                n = sum(len(bridge._sanitize(lp)) for lp in pk)
                assert len(sketch.curves) == n, (len(sketch.curves), n)
                assert n <= bridge.CURVES_PER_SKETCH or len(pk) == 1
                assert sketch.profiles.count == len(pk)
                total += len(pk)
            assert total == len(job.res.pockets) == st['profiles']
            outer_pts = engine.loop_points(outer)
            for sketch in sketches:
                for ent in sketch.curves:
                    for sp in (ent.startSketchPoint, ent.endSketchPoint):
                        w = sketch_m.apply((sp.geometry.x, sp.geometry.y, 0.0))
                        loc = plate_m.inverse_apply(w)
                        assert abs(loc.z) < 1e-9
                        assert G.point_in_poly((loc.x, loc.y), outer_pts)
                        assert G.poly_boundary_dist((loc.x, loc.y), outer_pts) > s.border - 1e-3


def test_pocket_groups():
    """Groups are small, hold every pocket once, and are made of neighbours."""
    outer, holes = PLATES['ftc_round']()
    s = engine.Settings(style='voronoi', size=1.6, rib=0.3, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.4)
    pockets = engine.generate(outer, holes, s).pockets
    for limit in (40, 150, 10 ** 6):
        groups = bridge.pocket_groups(pockets, limit)
        assert sorted(i for g in groups for i in g) == list(range(len(pockets)))
        for g in groups:
            assert sum(len(pockets[i]) for i in g) <= limit or len(g) == 1
        if limit == 10 ** 6:
            assert len(groups) == 1
    # neighbours: a group spans much less than the plate
    groups = bridge.pocket_groups(pockets, 40)
    assert len(groups) >= 4

    def span(idx):
        xs = [p[0] for i in idx for pr in pockets[i] for p in (pr.a, pr.b)]
        ys = [p[1] for i in idx for pr in pockets[i] for p in (pr.a, pr.b)]
        return (max(xs) - min(xs)) * (max(ys) - min(ys))
    assert sum(span(g) for g in groups) < 1.5 * span(range(len(pockets)))
    assert bridge.pocket_groups([], 40) == []


class BrokenSvgSketch(SvgSketch):
    """Leaves one pocket open in the n-th import that carries pockets."""
    broken = 2
    count = 0

    def importSVG(self, path, xpos, ypos, scale):
        ok = SvgSketch.importSVG(self, path, xpos, ypos, scale)
        if len(self.curves) > 2:
            type(self).count += 1
            if type(self).count == type(self).broken:
                self.curves.pop()
        return ok


def test_one_bad_sketch_is_redrawn_alone():
    face, plate_m, sketch_m, outer = _svg_face('bbox')
    comp = face.body.parentComponent
    comp.sketches.sketch_cls = BrokenSvgSketch
    BrokenSvgSketch.count = 0
    s = engine.Settings(style='truss', size=2.5, rib=0.35, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    job = bridge.Job(face, [], s)
    sketches, feats, failed = bridge.run(job, 'sketch', 0.0, 'test')
    st = bridge.run.last_stats
    assert failed == 0
    assert st['api_groups'] == 1 and st['svg_groups'] == len(sketches) - 1, st
    assert st['method'] == 'svg+api'
    assert sketches == comp.sketches.live()
    groups = bridge.pocket_groups(job.res.pockets)
    for sketch, idx in zip(sketches, groups):
        assert sketch.profiles.count == len(idx)


def test_stop_removes_everything():
    face, plate_m, sketch_m, outer = _svg_face('origin')
    comp = face.body.parentComponent
    s = engine.Settings(style='truss', size=2.5, rib=0.35, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    job = bridge.Job(face, [], s)
    lines = []

    def progress(text, value, maximum):
        return value < 2  # Stop pressed while the third sketch is drawn
    try:
        bridge.run(job, 'sketch', 0.0, 'test', progress=progress, log=lines.append)
    except bridge.Cancelled:
        pass
    else:
        raise AssertionError('not stopped')
    assert len(comp.sketches.made) >= 2
    assert comp.sketches.live() == []
    assert lines and lines[0].startswith('Preparing')


def _solid_setup(name='ftc_round'):
    plate_m = _frame((3.0, -2.0, 5.0), 0.5, 0.3)
    o, x, y, z = plate_m.cs
    sketch_m = Matrix(plate_m.apply((4.0, -7.0, 0.0)), x, y, z)
    outer, holes = PLATES[name]()
    return _solid_face(plate_m, outer, holes, sketch_m)


def _pocket_area(job):
    return sum(bridge._ccw(bridge._sanitize(lp))[1] for lp in job.res.pockets)


def test_solid_cut():
    """Cut: every pocket is a closed prism facing outwards (checked face by
    face) in one solid made in memory, and one Combine cuts it out."""
    for name in ('ftc_round', 'gearbox', 'rail', 'side'):
        for style in ('truss', 'voronoi', 'hexagons', 'triangles'):
            face = _solid_setup(name)
            comp = face.body.parentComponent
            s = engine.Settings(style=style, size=2.2, rib=0.3, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.5)
            job = bridge.Job(face, [], s)
            lines = []
            sketches, feats, failed = bridge.run(job, 'through', 0.0, 'AP', log=lines.append)
            assert bridge.run.last_stats['method'] == 'solid', (name, style, lines)
            assert failed == 0 and sketches == [] and comp.sketches.made == []
            assert [f.kind for f in feats] == ['base', 'combine']
            assert comp.timeline == feats
            tools = feats[1].input.tools
            assert len(tools) == 1, len(tools)  # joined into one body
            assert tools[0].temp.lumps == len(job.res.pockets)
            assert face.body.volume < 100.0
            # through: the tool reaches past both faces of the plate
            h = bridge._depth_along(face.body, job.frame) + 2 * bridge.SOLID_MARGIN
            assert h > 0.6 + 2 * bridge.SOLID_MARGIN - 1e-9
            want = _pocket_area(job) * h
            assert abs(tools[0].temp.volume - want) < 0.01 * want, (tools[0].temp.volume, want)


def test_solid_cut_to_depth():
    face = _solid_setup()
    s = engine.Settings(style='voronoi', size=2.5, rib=0.35, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    job = bridge.Job(face, [], s)
    sketches, feats, failed = bridge.run(job, 'depth', 0.3, 'AP')
    tool = feats[1].input.tools[0].temp
    want = _pocket_area(job) * (0.3 + bridge.SOLID_MARGIN)
    assert abs(tool.volume - want) < 0.01 * want, (tool.volume, want)


def test_solid_cut_falls_back_pocket_by_pocket():
    """A refused solid only costs its own pockets a retry: alone, then with
    the arcs made of short lines; the pieces are joined into one body."""
    s = engine.Settings(style='truss', size=2.2, rib=0.3, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    try:
        FBodyDef.max_lumps = 1
        FArc3D.fail_flat = True
        FTBM.unions = 0
        face = _solid_setup()
        job = bridge.Job(face, [], s)
        lines = []
        sketches, feats, failed = bridge.run(job, 'through', 0.0, 'AP', log=lines.append)
    finally:
        FBodyDef.max_lumps = None
        FArc3D.fail_flat = False
    assert bridge.run.last_stats['method'] == 'solid' and failed == 0
    assert any('refused' in ln for ln in lines)
    tools = feats[1].input.tools
    assert len(tools) == 1 and tools[0].temp.lumps == len(job.res.pockets)
    assert FTBM.unions == len(job.res.pockets) - 1


def test_refused_combine_falls_back_to_sketches():
    face = _solid_setup()
    comp = face.body.parentComponent
    s = engine.Settings(style='truss', size=2.2, rib=0.3, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    job = bridge.Job(face, [], s)
    lines = []
    try:
        FCombines.fail = True
        sketches, feats, failed = bridge.run(job, 'through', 0.0, 'AP', log=lines.append)
    finally:
        FCombines.fail = False
    assert comp.timeline == []          # the pocket solids were removed again
    assert face.body.volume == 100.0
    assert sketches and bridge.run.last_stats['method'] != 'solid'
    assert any('Combine failed' in ln for ln in lines)


def test_stop_while_building_adds_nothing():
    face = _solid_setup()
    comp = face.body.parentComponent
    s = engine.Settings(style='voronoi', size=1.6, rib=0.3, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.4)
    job = bridge.Job(face, [], s)
    try:
        bridge.run(job, 'through', 0.0, 'AP', progress=lambda t, v, m: v < 1)
    except bridge.Cancelled:
        pass
    else:
        raise AssertionError('not stopped')
    assert comp.timeline == [] and comp.sketches.made == []


def test_progress_dialog_on_mac_and_windows():
    """Windows: the dialog, with Stop. Mac: no dialog and no event pumping
    (the cut runs to the end). A Stop reported before anyone could press it
    is never obeyed."""
    import importlib
    core = sys.modules['adsk.core']
    for n in ('CommandCreatedEventHandler', 'CommandEventHandler', 'InputChangedEventHandler',
              'ValidateInputsEventHandler'):
        if not hasattr(core, n):
            setattr(core, n, object)
    AP = importlib.import_module('AutoPocket.AutoPocket')
    pumped = []
    sys.modules['adsk'].doEvents = lambda: pumped.append(1)

    class PD(object):
        def __init__(self, cancelled):
            self.wasCancelled, self.shown = cancelled, 0

        def show(self, *a):
            self.shown += 1

        def hide(self):
            pass
    made = []

    def ui(cancelled):
        def create():
            made.append(PD(cancelled))
            return made[-1]
        return types.SimpleNamespace(createProgressDialog=create)
    AP._ui = ui(False)
    p = AP.Progress(enabled=True)               # Windows
    assert p('step', 0, 3) is True and made[-1].shown == 1 and pumped
    made[-1].wasCancelled = True                # the user presses Stop
    assert p('step', 1, 3) is False
    AP._ui = ui(True)                           # "cancelled" from the start
    p = AP.Progress(enabled=True)
    assert p('step', 0, 3) is True and p('step', 1, 3) is True
    del pumped[:]
    AP._ui = ui(False)
    n = len(made)
    p = AP.Progress(enabled=False)              # a Mac
    assert p('step', 0, 3) is True and len(made) == n and not pumped
    p.hide()
    AP.MAC = True
    assert AP.Progress().pd is None
    AP.MAC = sys.platform == 'darwin'
    assert os.path.isdir(AP.DATA)


def test_sliver_edges_in_outline():
    """CAD files can have edges under a micron long where arcs meet. They
    must not become loops of their own and push the outline out."""
    from AutoPocket.pocketing.engine import Piece
    outer, holes = PLATES['ftc_round']()
    pieces = list(outer)
    for k in (0, len(pieces) // 2):
        e = pieces[k].pts[-1]
        sliver = Piece('arc', [e, (e[0] + 4e-5, e[1]), (e[0] + 9e-5, e[1])],
                       (e[0] + 4e-5, e[1] - 50.0), 50.0)
        pieces.insert(k + 1, sliver)
    pieces = pieces[-1:] + pieces[:-1]
    pieces.insert(0, pieces.pop(2))  # a sliver is the face's first edge
    face = _solid_setup()
    plate_m = _frame((3.0, -2.0, 5.0), 0.5, 0.3)
    o, x, y, z = plate_m.cs
    sketch_m = Matrix(plate_m.apply((4.0, -7.0, 0.0)), x, y, z)
    face = _solid_face(plate_m, pieces, holes, sketch_m)
    s = engine.Settings(style='triangles', size=2.2, rib=0.3, border=0.4, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    job = bridge.Job(face, [], s)
    assert len(job.holes) == len(holes), len(job.holes)
    assert len(job.outer) == len(outer), len(job.outer)
    assert len(job.res.pockets) > 5
    sketches, feats, failed = bridge.run(job, 'through', 0.0, 'AP')
    assert bridge.run.last_stats['method'] == 'solid' and failed == 0


def test_mirrored_holes_are_cut_through():
    """The holes added on the other side go through the plate, also when the
    pockets are cut to a depth; the sketch way draws and cuts them too."""
    from sample_plates import rounded_rect, circle
    plate_m = _frame((3.0, -2.0, 5.0), 0.5, 0.3)
    o, x, y, z = plate_m.cs
    sketch_m = Matrix(plate_m.apply((4.0, -7.0, 0.0)), x, y, z)
    outer = rounded_rect(0, 0, 16, 10, 0.5)
    holes = [circle((4, 7), 0.7), circle((2, 2), 0.2), circle((14, 2), 0.2)]
    s = engine.Settings(style='truss', mirror_holes='one')
    for op, depth in (('through', 0.0), ('depth', 0.3)):
        face = _solid_face(plate_m, outer, holes, sketch_m)
        job = bridge.Job(face, [], s)
        assert len(job.res.holes) == 1
        sketches, feats, failed = bridge.run(job, op, depth, 'AP')
        assert bridge.run.last_stats['method'] == 'solid' and failed == 0
        vol = sum(t.temp.volume for t in feats[1].input.tools)
        full = bridge._depth_along(face.body, job.frame) + 2 * bridge.SOLID_MARGIN
        h = full if op == 'through' else depth + bridge.SOLID_MARGIN
        want = _pocket_area(job) * h + math.pi * 0.49 * full
        assert abs(vol - want) < 0.01 * want, (op, vol, want)
    face = _solid_face(plate_m, outer, holes, sketch_m)
    job = bridge.Job(face, [], s)
    sketches, feats, failed = bridge.run(job, 'sketch', 0.0, 'AP', fast=False)
    assert failed == 0 and sketches[-1].name.endswith('mirrored holes')


if __name__ == '__main__':
    test_roundtrip()
    test_svg_import()
    test_pocket_groups()
    test_one_bad_sketch_is_redrawn_alone()
    test_stop_removes_everything()
    test_solid_cut()
    test_solid_cut_to_depth()
    test_mirrored_holes_are_cut_through()
    test_solid_cut_falls_back_pocket_by_pocket()
    test_refused_combine_falls_back_to_sketches()
    test_stop_while_building_adds_nothing()
    test_sliver_edges_in_outline()
    test_progress_dialog_on_mac_and_windows()
    print('bridge mock ok')
