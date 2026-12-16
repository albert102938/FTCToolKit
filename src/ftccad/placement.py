"""Placing a drive (belt or chain) on two shafts picked in the design.

An axis is a point and a unit direction, in Fusion's centimetres. The
plain-Python part (``frame``) turns two axes into the drive's own frame and
is tested outside Fusion; ``axis_of`` reads an axis off whatever was picked.
"""

import math

MM = 0.1               # centimetres per millimetre
PARALLEL = math.sin(math.radians(0.5))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    n = math.sqrt(_dot(a, a))
    return _mul(a, 1.0 / n) if n > 1e-12 else None


def frame(ax1, ax2, offset_mm=0.0):
    """The drive's frame on two shafts, or an error message.

    ``ax1``, ``ax2``: (point, direction) in cm. The frame's origin is on
    shaft 1, ``offset_mm`` along it from the picked point; z runs along the
    shafts, x points across to shaft 2, y = z x x. Returns a dict with
    ``origin``, ``ex``, ``ey``, ``ez`` (cm) and ``dist`` (shaft to shaft, mm),
    plus ``base``, the point the offset is measured from."""
    (p1, u1), (p2, u2) = ax1, ax2
    u1, u2 = _unit(u1), _unit(u2)
    if u1 is None or u2 is None:
        return 'A picked shaft has no direction.'
    if math.sqrt(_dot(_cross(u1, u2), _cross(u1, u2))) > PARALLEL:
        return 'The two shafts must be parallel.'
    d = _sub(p2, p1)
    across = _sub(d, _mul(u1, _dot(d, u1)))
    dist = math.sqrt(_dot(across, across))
    if dist < 1.0 * MM:
        return 'Pick two different shafts (these two are on the same axis).'
    ex = _mul(across, 1.0 / dist)
    ey = _cross(u1, ex)
    return {'base': p1, 'origin': _add(p1, _mul(u1, offset_mm * MM)), 'ex': ex, 'ey': ey,
            'ez': u1, 'dist': dist / MM}


def to_world(fr, x, y, z):
    """A point given in the frame (mm) in the design (cm)."""
    o = fr['origin']
    return _add(o, _add(_mul(fr['ex'], x * MM), _add(_mul(fr['ey'], y * MM), _mul(fr['ez'], z * MM))))


def turned_axes(fr, angle):
    """The frame's x / y axes turned by ``angle`` about its z."""
    c, s = math.cos(angle), math.sin(angle)
    ax = _add(_mul(fr['ex'], c), _mul(fr['ey'], s))
    ay = _add(_mul(fr['ex'], -s), _mul(fr['ey'], c))
    return ax, ay, fr['ez']


def _project(p, o, u):
    """``p`` dropped onto the line through ``o`` along unit ``u``."""
    return _add(o, _mul(u, _dot(_sub(p, o), u)))


def _xyz(p):
    return (p.x, p.y, p.z)


# -- reading an axis off a picked entity (needs Fusion) ------------------------
def axis_of(entity):
    """(point, unit direction) in cm for a picked shaft, or None.

    * a cylindrical face (a round shaft, a bore): its axis, at the middle of
      the face;
    * a solid body (a hex, REX or D shaft): its long axis through its centre
      (the axis of its round face when it has one, as a D shaft does);
    * a construction axis or a sketch line: that line, at its middle."""
    import adsk.core
    import adsk.fusion

    face = adsk.fusion.BRepFace.cast(entity)
    if face:
        cyl = adsk.core.Cylinder.cast(face.geometry)
        if not cyl:
            return None
        u = _unit(_xyz(cyl.axis))
        o = _xyz(cyl.origin)
        if cyl.radius < 0.2 and face.body:
            # a small round: the rounded corner of a REX or hex shaft? then the
            # shaft's own axis, not the corner's
            whole = _body_axis(adsk, face.body)
            if whole and abs(_dot(whole[1], u)) > 1 - 1e-4:
                c = whole[0]
                off = _sub(_project(c, o, u), c)
                if math.sqrt(_dot(off, off)) > 2 * cyl.radius:
                    return _project(_xyz(face.centroid), c, whole[1]), whole[1]
        return _project(_xyz(face.centroid), o, u), u

    body = adsk.fusion.BRepBody.cast(entity)
    if body:
        return _body_axis(adsk, body)

    axis = adsk.fusion.ConstructionAxis.cast(entity)
    if axis:
        line = axis.geometry
        p, u = _xyz(line.origin), _unit(_xyz(line.direction))
        ctx = axis.assemblyContext
        if ctx:      # an axis inside a sub-component: into the design's space
            m = ctx.transform2 if hasattr(ctx, 'transform2') else ctx.transform
            pt = adsk.core.Point3D.create(*p)
            v = adsk.core.Vector3D.create(*u)
            pt.transformBy(m)
            v.transformBy(m)
            p, u = _xyz(pt), _unit(_xyz(v))
        return p, u

    line = adsk.fusion.SketchLine.cast(entity)
    if line:
        g = line.worldGeometry
        a, b = _xyz(g.startPoint), _xyz(g.endPoint)
        u = _unit(_sub(b, a))
        return (_mul(_add(a, b), 0.5), u) if u else None
    return None


def _body_axis(adsk, body):
    props = body.physicalProperties
    c = _xyz(props.centerOfMass)
    ok, a1, a2, a3 = props.getPrincipalAxes()
    ok2, i1, i2, i3 = props.getPrincipalMomentsOfInertia()
    if not (ok and ok2):
        return None
    # a shaft turns most easily about its length
    u = _unit(_xyz(min(((i1, a1), (i2, a2), (i3, a3)), key=lambda t: t[0])[1]))
    # a round face around the middle (a D shaft's) gives the exact axis;
    # the small rounds on a REX shaft's corners are off-centre and are skipped
    best = None
    for i in range(body.faces.count):
        cyl = adsk.core.Cylinder.cast(body.faces.item(i).geometry)
        if not cyl:
            continue
        v = _unit(_xyz(cyl.axis))
        if v is None or abs(_dot(v, u)) < 1 - 1e-6:
            continue
        o = _xyz(cyl.origin)
        off = _sub(c, _project(c, o, v))
        if math.sqrt(_dot(off, off)) < 0.5 * cyl.radius and (best is None or cyl.radius > best[0]):
            best = (cyl.radius, o, v)
    if best:
        return _project(c, best[1], best[2]), u
    return c, u


# -- a part between two faces, on a centre (spacers) --------------------------
def between(plane1, plane2, center):
    """The frame of a part that runs from one face to the other along a
    centre line, or an error message.

    ``plane1``, ``plane2``: (point, normal) of the two faces, in cm.
    ``center``: (point, direction or None) in cm; with no direction (a point
    or a circle's centre picked) it runs square to the faces. The frame's
    origin is where the centre line meets face 1, z points to face 2; the
    dict also has ``length`` in mm."""
    (o1, n1), (o2, n2) = plane1, plane2
    n1, n2 = _unit(n1), _unit(n2)
    if n1 is None or n2 is None:
        return 'A picked face is not flat.'
    if math.sqrt(_dot(_cross(n1, n2), _cross(n1, n2))) > PARALLEL:
        return 'The two faces must be parallel.'
    p, u = center
    u = _unit(u) if u is not None else n1
    if u is None or abs(_dot(u, n1)) < math.cos(math.radians(0.5)):
        return 'The shaft must be square to the faces.'
    t1 = _dot(n1, _sub(o1, p)) / _dot(n1, u)
    t2 = _dot(n2, _sub(o2, p)) / _dot(n2, u)
    if t2 < t1:
        u, t1, t2 = _mul(u, -1.0), -t1, -t2
    length = (t2 - t1) / MM
    if length < 0.01:
        return 'The two faces are in the same plane: pick the faces to fit the spacer between.'
    # any x square to the axis
    ref = (1.0, 0.0, 0.0) if abs(u[0]) < 0.9 else (0.0, 1.0, 0.0)
    ex = _unit(_sub(ref, _mul(u, _dot(ref, u))))
    origin = _add(p, _mul(u, t1))
    return {'origin': origin, 'base': origin, 'ex': ex, 'ey': _cross(u, ex), 'ez': u,
            'length': length}


def plane_of(face):
    """(point, normal) in cm of a flat face, or None."""
    import adsk.core
    pl = adsk.core.Plane.cast(face.geometry)
    if not pl:
        return None
    return _xyz(pl.origin), _xyz(pl.normal)


def center_of(entity):
    """(point, direction or None) in cm of a picked centre: everything
    ``axis_of`` takes, plus a circular edge or sketch circle (its centre and
    axis) and a sketch or construction point (a point only)."""
    import adsk.core
    import adsk.fusion

    edge = adsk.fusion.BRepEdge.cast(entity)
    if edge:
        c = adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)
        if not c:
            return None
        o, u = _xyz(c.center), _unit(_xyz(c.normal))
        if c.radius < 0.2 and edge.body:
            # the rounded corner at the end of a REX or hex shaft: the shaft's axis
            whole = _body_axis(adsk, edge.body)
            if whole and abs(_dot(whole[1], u)) > 1 - 1e-4:
                off = _sub(_project(whole[0], o, u), whole[0])
                if math.sqrt(_dot(off, off)) > 2 * c.radius:
                    return _project(o, whole[0], whole[1]), whole[1]
        return o, u
    for kind in (adsk.fusion.SketchCircle, adsk.fusion.SketchArc):
        circ = kind.cast(entity)
        if circ:
            g = circ.worldGeometry
            return _xyz(g.center), _xyz(g.normal)
    sp = adsk.fusion.SketchPoint.cast(entity)
    if sp:
        return _xyz(sp.worldGeometry), None
    cp = adsk.fusion.ConstructionPoint.cast(entity)
    if cp:
        pt = cp.geometry
        ctx = cp.assemblyContext
        if ctx:
            pt = pt.copy()
            pt.transformBy(ctx.transform2 if hasattr(ctx, 'transform2') else ctx.transform)
        return _xyz(pt), None
    return axis_of(entity)


def shaft_span(entity):
    """For a picked shaft: (point, direction, lo, hi), the shaft running from
    point + lo * direction to point + hi * direction (cm); None when what was
    picked is not on a shaft.

    The shaft can be picked by its body, any of its round faces or the round
    edge at its end. A body counts as a shaft when it is long along the
    picked axis (a plate with a hole in it does not)."""
    import adsk.core
    import adsk.fusion
    face = adsk.fusion.BRepFace.cast(entity)
    edge = adsk.fusion.BRepEdge.cast(entity)
    body = adsk.fusion.BRepBody.cast(entity)
    if face:
        body = face.body
    elif edge:
        if not (adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)):
            return None
        body = edge.body
    if not body:
        return None
    ax = _body_axis(adsk, body)
    if ax is None:
        return None
    p, u = ax
    picked = center_of(entity)
    if picked is None or picked[1] is None or abs(_dot(_unit(picked[1]), u)) < 1 - 1e-4:
        return None              # the body's long way is not along the pick: not a shaft
    # through proxies, vertex geometry is in the design's space
    ts = [_dot(_sub(_xyz(body.vertices.item(i).geometry), p), u)
          for i in range(body.vertices.count)]
    if not ts:
        return None
    return p, u, min(ts), max(ts)


def over_shaft(fr, span, tol_mm=0.1):
    """True when a part with frame ``fr`` (``between``) sits over the shaft
    ``span`` (``shaft_span``), False when it is past the shaft's end (in line
    with it, like a spacer under a screw into the shaft's end)."""
    p, u, lo, hi = span
    a = _dot(_sub(fr['origin'], p), u)
    b = a + _dot(fr['ez'], u) * fr['length'] * MM
    a, b = min(a, b), max(a, b)
    return min(b, hi) - max(a, lo) > tol_mm * MM
