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


def _caster(cls):
    return staticmethod(lambda o: o if isinstance(o, cls) else None)


adsk = types.ModuleType('adsk')
core = types.ModuleType('adsk.core')
fusion = types.ModuleType('adsk.fusion')
core.Point3D, core.Vector3D, core.ObjectCollection = Point3D, Vec, ObjectCollection
core.Curve3DTypes = Curve3DTypes
core.Plane = type('Plane', (), {'cast': _caster(Plane)})
for nm in ('Line3D', 'Arc3D', 'Circle3D'):
    setattr(core, nm, type(nm, (), {'cast': _caster(Geo)}))
core.SurfaceTypes = types.SimpleNamespace(PlaneSurfaceType=0)
fusion.ExtentDirections = types.SimpleNamespace(NegativeExtentDirection=0, PositiveExtentDirection=1)
fusion.FeatureOperations = types.SimpleNamespace(CutFeatureOperation=1)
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
            try:
                sketch, feats, failed = bridge.run(job, 'through', 0.0, 'test')
            finally:
                bridge._arc_swapped = orig
            assert failed == 0, (name, style, failed)
            # the CCW arc rule is learnt, so most arcs skip the slow reads
            assert all(r.get('trusted') and not r.get('broken') for r in rules), rules
            drawn = sketch.curves
            # 1) connectivity, loop by loop
            k = 0
            for loop in job.res.pockets:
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


def test_svg_import():
    """The one-call SVG path: calibration copes with units, mirroring and
    placement, and every pocket lands where the engine put it."""
    from AutoPocket.pocketing import geom as G
    plate_m = _frame((1.0, 2.0, -3.0), 0.2, 0.4)
    o, x, y, z = plate_m.cs
    sketch_m = Matrix(plate_m.apply((2.0, 1.0, 0.0)), x, y, z)
    outer, holes = PLATES['ftc_round']()
    for mode in ('bbox', 'origin'):
        SvgSketch.mode = mode
        face = Face(plate_m, outer, holes, sketch_m)
        face.body.parentComponent.sketches.sketch_cls = SvgSketch
        for style in ('truss', 'voronoi'):
            s = engine.Settings(style=style, size=2.5, rib=0.35, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.5)
            job = bridge.Job(face, [], s)
            sketch, feats, failed = bridge.run(job, 'sketch', 0.0, 'test')
            assert bridge.run.last_stats['method'] == 'svg', (mode, style)
            assert failed == 0
            n = sum(len(bridge._sanitize(lp)) for lp in job.res.pockets)
            assert len(sketch.curves) == n, (len(sketch.curves), n)
            # every pocket is a closed profile
            assert sketch.profiles.count == len(job.res.pockets), (
                sketch.profiles.count, len(job.res.pockets))
            outer_pts = engine.loop_points(outer)
            for ent in sketch.curves:
                for sp in (ent.startSketchPoint, ent.endSketchPoint):
                    w = sketch_m.apply((sp.geometry.x, sp.geometry.y, 0.0))
                    loc = plate_m.inverse_apply(w)
                    assert abs(loc.z) < 1e-9
                    assert G.point_in_poly((loc.x, loc.y), outer_pts)
                    assert G.poly_boundary_dist((loc.x, loc.y), outer_pts) > s.border - 1e-3


if __name__ == '__main__':
    test_roundtrip()
    test_svg_import()
    print('bridge mock ok')
