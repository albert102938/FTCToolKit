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


def _native(entity):
    """(the entity in its own component, the transform from there into the
    design, or None). A shaft inside a linked component (or any other) is
    picked through a stand-in whose measurements do not all come in the
    design's space; measuring the component's own body and moving the result
    with the component's position always agrees."""
    ctx = getattr(entity, 'assemblyContext', None)
    native = getattr(entity, 'nativeObject', None) if ctx else None
    if not ctx or native is None:
        return entity, None
    return native, (ctx.transform2 if hasattr(ctx, 'transform2') else ctx.transform)


def _moved(adsk, m, p=None, v=None):
    """A point and / or direction (cm) moved by the transform ``m``."""
    out = []
    if p is not None:
        q = adsk.core.Point3D.create(*p)
        q.transformBy(m)
        out.append(_xyz(q))
    if v is not None:
        w = adsk.core.Vector3D.create(*v)
        w.transformBy(m)
        out.append(_unit(_xyz(w)))
    return out[0] if len(out) == 1 else tuple(out)


def _body_axis(adsk, body):
    native, m = _native(body)
    if m is not None:
        ax = _body_axis(adsk, native)
        return None if ax is None else _moved(adsk, m, ax[0], ax[1])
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


def _picked_body(adsk, entity):
    """The body of a shaft picked by its body, a round face or a round edge."""
    import adsk.fusion
    face = adsk.fusion.BRepFace.cast(entity)
    edge = adsk.fusion.BRepEdge.cast(entity)
    if face:
        return face.body
    if edge:
        if not (adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)):
            return None
        return edge.body
    return adsk.fusion.BRepBody.cast(entity) or None


def _shaft_axis(adsk, entity):
    """(body, point, direction, transform) of a picked shaft, or None when
    what was picked is not along a body's long way (a plate with a hole).

    The body, point and direction are in the shaft's own component, with
    the transform into the design (or None): see ``_native``."""
    entity, m = _native(entity)
    body = _picked_body(adsk, entity)
    if not body:
        return None
    ax = _body_axis(adsk, body)
    if ax is None:
        return None
    p, u = ax
    picked = center_of(entity)
    if picked is None or picked[1] is None or abs(_dot(_unit(picked[1]), u)) < 1 - 1e-4:
        return None
    return body, p, u, m


def shaft_span(entity):
    """For a picked shaft: (point, direction, lo, hi), the shaft running from
    point + lo * direction to point + hi * direction (cm); None when what was
    picked is not on a shaft.

    The shaft can be picked by its body, any of its round faces or the round
    edge at its end. A body counts as a shaft when it is long along the
    picked axis (a plate with a hole in it does not)."""
    import adsk.core
    found = _shaft_axis(adsk, entity)
    if found is None:
        return None
    body, p, u, m = found
    ts = [_dot(_sub(q, p), u) for q in _body_points(adsk, body)]
    if not ts:
        return None
    if m is not None:
        p, u = _moved(adsk, m, p, u)
    return p, u, min(ts), max(ts)


def _body_points(adsk, body):
    """Points that mark a body's extent (cm): its corners, and the centres
    and ends of its edges. A round shaft has no corners at all: its ends are
    full circles, so their centres are what mark them."""
    pts = [_xyz(body.vertices.item(i).geometry) for i in range(body.vertices.count)]
    for i in range(body.edges.count):
        g = body.edges.item(i).geometry
        c = adsk.core.Circle3D.cast(g) or adsk.core.Arc3D.cast(g)
        if c:
            pts.append(_xyz(c.center))
            continue
        ln = adsk.core.Line3D.cast(g)
        if ln:
            pts.extend([_xyz(ln.startPoint), _xyz(ln.endPoint)])
    return pts


def describe(entity):
    """A few lines on what was picked and how it reads as a shaft, for
    last_run.log when a shaft is not recognised."""
    import adsk.core
    out = ['picked: %s' % type(entity).__name__]
    native, m = _native(entity)
    out.append('in a sub-component: %s' % (m is not None))
    body = _picked_body(adsk, native)
    if not body:
        return '\n'.join(out + ['no body found for it'])
    out.append('body: %s, %d faces, %d edges, %d vertices'
               % (body.name, body.faces.count, body.edges.count, body.vertices.count))
    kinds = {}
    for i in range(body.faces.count):
        k = type(body.faces.item(i).geometry).__name__
        kinds[k] = kinds.get(k, 0) + 1
    out.append('faces: %s' % kinds)
    out.append('long axis: %r' % (_body_axis(adsk, body),))
    out.append('picked centre: %r' % (center_of(entity),))
    out.append('span: %r' % (shaft_span(entity),))
    out.append('profile: %r' % (shaft_profile(entity),))
    return '\n'.join(out)


def shaft_profile(entity):
    """The cross-section of a picked shaft (see ``profile_from``), or None."""
    import adsk.core
    found = _shaft_axis(adsk, entity)
    if found is None:
        return None
    body, p, u, m = found
    cyls, planes = [], []
    # round edges around the shaft (its ends, also when its round face is not
    # a true cylinder, as in some imported shafts) count like round faces
    for i in range(body.edges.count):
        c = adsk.core.Circle3D.cast(body.edges.item(i).geometry)
        if c:
            cyls.append((_xyz(c.center), _xyz(c.normal), c.radius))
    for i in range(body.faces.count):
        g = body.faces.item(i).geometry
        cyl = adsk.core.Cylinder.cast(g)
        if cyl:
            cyls.append((_xyz(cyl.origin), _xyz(cyl.axis), cyl.radius))
            continue
        pl = adsk.core.Plane.cast(g)
        if pl:
            planes.append((_xyz(pl.origin), _xyz(pl.normal)))
    prof = profile_from(p, u, cyls, planes)
    if prof and m is not None and 'normal' in prof:
        prof['normal'] = _moved(adsk, m, v=prof['normal'])
    return prof


def profile_from(p, u, cylinders, planes):
    """What a shaft along the line ``p`` + t ``u`` looks like across, from
    its faces (cm): ``cylinders`` [(origin, axis, radius)], ``planes``
    [(origin, normal)]. Returns None, or a dict in mm:

    * ``{'kind': 'round', 'dia': D}``: a round (or D) shaft, D across;
    * ``{'kind': 'hex', 'flat': F, 'dia': D, 'normal': n}``: a hex shaft, F
      across the flats, D across the corners (the rounded corners' circle on
      a REX shaft), ``n`` the direction one flat faces.

    Faces not along the shaft (its ends, chamfers) are left out; so are
    grooves, being smaller than the shaft."""
    u = _unit(u)
    if u is None:
        return None
    # the biggest reach of the round faces along the shaft (a REX shaft's
    # rounded corners included)
    reach = 0.0
    for o, a, r in cylinders:
        a = _unit(a)
        if a is None or abs(_dot(a, u)) < 1 - 1e-4:
            continue
        off = _sub(_project(o, p, u), o)
        reach = max(reach, math.sqrt(_dot(off, off)) + r)
    # the flats along the shaft, grouped by how far they are from the middle
    groups = {}
    for o, n in planes:
        n = _unit(n)
        if n is None or abs(_dot(n, u)) > 1e-4:
            continue
        dist = abs(_dot(n, _sub(o, p)))
        if dist < 1e-4:
            continue
        groups.setdefault(round(dist, 4), []).append(n)
    for dist in sorted(groups, key=lambda k: -len(groups[k])):
        ns = groups[dist]
        # directions of the flats around the shaft, 0..180 deg from the first
        y = _cross(u, ns[0])
        angs = set()
        for n in ns:
            a = math.degrees(math.atan2(_dot(n, y), _dot(n, ns[0]))) % 180.0
            angs.add(int(round(a)) % 180)
        if len(angs) >= 3 and all(min(a % 60, 60 - a % 60) <= 1 for a in angs):
            flat = 2 * dist / MM
            corners = flat / math.cos(math.pi / 6)
            dia = reach * 2 / MM if reach > 0 else corners
            return {'kind': 'hex', 'flat': round(flat, 3), 'dia': round(min(dia, corners), 3),
                    'normal': ns[0]}
    if reach > 0:
        return {'kind': 'round', 'dia': round(reach * 2 / MM, 3)}
    return None


def over_shaft(fr, span, tol_mm=0.1):
    """True when a part with frame ``fr`` (``between``) sits over the shaft
    ``span`` (``shaft_span``), False when it is past the shaft's end (in line
    with it, like a spacer under a screw into the shaft's end)."""
    p, u, lo, hi = span
    a = _dot(_sub(fr['origin'], p), u)
    b = a + _dot(fr['ez'], u) * fr['length'] * MM
    a, b = min(a, b), max(a, b)
    return min(b, hi) - max(a, lo) > tol_mm * MM
