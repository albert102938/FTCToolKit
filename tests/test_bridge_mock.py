"""Exercise fusion_bridge against a tiny fake ``adsk`` API.

Checks the parts that cannot be tested without Fusion as far as possible:
edge projection -> loop chaining -> engine -> sketch drawing, and that every
pocket is drawn as a closed chain of *shared* sketch points (so Fusion sees a
closed profile), including Fusion's habit of flipping clockwise arcs.
"""

import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))


# ---------------------------------------------------------------- fake adsk
class Point3D(object):
    def __init__(self, x, y, z=0.0):
        self.x, self.y, self.z = x, y, z

    @staticmethod
    def create(x, y, z=0.0):
        return Point3D(x, y, z)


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


class SketchPoint(object):
    def __init__(self, p):
        self.geometry = p


class Evaluator(object):
    def __init__(self, pts):
        self.pts = pts

    def getParameterExtents(self):
        return True, 0.0, 1.0

    def getStrokes(self, a, b, tol):
        return True, [Point3D(x, y) for x, y in self.pts]


class Geometry(object):
    def __init__(self, pts):
        self.evaluator = Evaluator(pts)


class Curve(object):
    isConstruction = False
    deleted = False

    def deleteMe(self):
        self.deleted = True


class Line(Curve):
    def __init__(self, a, b):
        self.startSketchPoint, self.endSketchPoint = a, b


class Arc(Curve):
    def __init__(self, s, c, e, r, pts):
        self.startSketchPoint, self.centerSketchPoint, self.endSketchPoint = s, c, e
        self.radius = r
        self.geometry = Geometry(pts)


class CircleC(Curve):
    def __init__(self, c, r, pts):
        self.centerSketchPoint = c
        self.radius = r
        self.geometry = Geometry(pts)


def _caster(cls):
    return staticmethod(lambda o: o if isinstance(o, cls) else None)


def _sp(p):
    return p if isinstance(p, SketchPoint) else SketchPoint(p)


class Lines(object):
    def __init__(self, sk):
        self.sk = sk

    def addByTwoPoints(self, a, b):
        ln = Line(_sp(a), _sp(b))
        self.sk.curves.append(ln)
        return ln


class Arcs(object):
    def __init__(self, sk):
        self.sk = sk

    def addByThreePoints(self, a, m, b):
        A, B = _sp(a), _sp(b)
        pa, pm, pb = A.geometry, m, B.geometry
        # circumcentre
        ax, ay, bx, by, cx, cy = pa.x, pa.y, pm.x, pm.y, pb.x, pb.y
        d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
        uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
        r = math.hypot(ax - ux, ay - uy)
        ccw = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0
        # Fusion arcs always run counter-clockwise from start to end
        s, e = (A, B) if ccw else (B, A)
        arc = Arc(s, SketchPoint(Point3D(ux, uy)), e, r, [])
        self.sk.curves.append(arc)
        return arc


class Circles(object):
    def __init__(self, sk):
        self.sk = sk

    def addByCenterRadius(self, c, r):
        ci = CircleC(SketchPoint(c), r, [])
        self.sk.curves.append(ci)
        return ci


class SketchCurves(object):
    def __init__(self, sk):
        self.sk = sk
        self.sketchLines = Lines(sk)
        self.sketchArcs = Arcs(sk)
        self.sketchCircles = Circles(sk)

    @property
    def count(self):
        return len(self.sk.curves)

    def item(self, i):
        return self.sk.curves[i]


class Face(object):
    def __init__(self, outer, holes):
        self.loops = [outer] + holes


class Sketch(object):
    def __init__(self):
        self.curves = []
        self.sketchCurves = SketchCurves(self)
        self.isComputeDeferred = False

    def project(self, ent):
        out = ObjectCollection()
        for loop in ent.loops:
            for pc in loop:
                if pc.kind == 'line':
                    c = Line(SketchPoint(Point3D(*pc.pts[0])), SketchPoint(Point3D(*pc.pts[-1])))
                elif pc.kind == 'circle':
                    c = CircleC(SketchPoint(Point3D(*pc.center)), pc.radius, pc.pts)
                else:
                    # report arcs the Fusion way: counter-clockwise
                    pts = pc.pts
                    v1 = (pts[0][0] - pc.center[0], pts[0][1] - pc.center[1])
                    v2 = (pts[1][0] - pc.center[0], pts[1][1] - pc.center[1])
                    if v1[0] * v2[1] - v1[1] * v2[0] < 0:
                        pts = list(reversed(pts))
                    c = Arc(SketchPoint(Point3D(*pts[0])), SketchPoint(Point3D(*pc.center)),
                            SketchPoint(Point3D(*pts[-1])), pc.radius, pts)
                self.curves.append(c)
                out.add(c)
        return out


adsk = types.ModuleType('adsk')
core = types.ModuleType('adsk.core')
fusion = types.ModuleType('adsk.fusion')
core.Point3D = Point3D
core.ObjectCollection = ObjectCollection
for name, cls in (('SketchLine', Line), ('SketchArc', Arc), ('SketchCircle', CircleC),
                  ('SketchCurve', Curve), ('Profile', type('P', (), {})),
                  ('BRepFace', Face), ('BRepBody', type('B', (), {}))):
    setattr(fusion, name, type(name, (), {'cast': _caster(cls)}))
adsk.core, adsk.fusion = core, fusion
sys.modules.update({'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion})

from AutoPocket import fusion_bridge as bridge  # noqa: E402
from AutoPocket.pocketing import engine  # noqa: E402
from sample_plates import PLATES  # noqa: E402


def test_roundtrip():
    for name, fn in PLATES.items():
        outer, holes = fn()
        for style in ('triangles', 'voronoi', 'hexagons', 'truss'):
            sk = Sketch()
            o2, h2, ko = bridge.read_plate(sk, Face(outer, holes), [])
            assert len(h2) == len(holes), name
            assert all(c.isConstruction for c in sk.curves)
            s = engine.Settings(style=style, size=2.0, rib=0.3, border=0.4, boss=0.3,
                                corner_radius=0.16, min_pocket=0.45)
            res = engine.generate(o2, h2, s, ko)
            assert res.pockets
            before = len(sk.curves)
            bridge.draw_pockets(sk, res.pockets)
            drawn = sk.curves[before:]
            # walk the drawn entities loop by loop and check connectivity
            k = 0
            for loop in res.pockets:
                ents = drawn[k:k + len(loop)]
                k += len(loop)
                if len(loop) == 1 and loop[0].kind == 'circle':
                    continue
                ends = []
                for ent, pr in zip(ents, loop):
                    s_sp, e_sp = ent.startSketchPoint, ent.endSketchPoint
                    if isinstance(ent, Arc):
                        ga = s_sp.geometry
                        if (ga.x - pr.a[0]) ** 2 + (ga.y - pr.a[1]) ** 2 > 1e-12:
                            s_sp, e_sp = e_sp, s_sp
                    ends.append((s_sp, e_sp))
                for i in range(len(ends)):
                    assert ends[i][0] is ends[i - 1][1], 'pocket loop not connected'
            assert k == len(drawn)


if __name__ == '__main__':
    test_roundtrip()
    print('bridge mock ok')
