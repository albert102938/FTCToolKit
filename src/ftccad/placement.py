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

    occ = adsk.fusion.Occurrence.cast(entity)
    if occ:
        # a whole component (a shaft from goBILDA, linked or not): its shaft
        found = _shaft_axis(adsk, occ)
        return (found[1], found[2]) if found else None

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


def _faces_of(adsk, body):
    """A body's shape, in the design's space (cm), read from its faces and
    edges only, so it works the same for a body in a linked component:
    (round faces [(origin, axis, radius, area)], flat faces [(origin,
    normal, area)], points [(point, radius)]: its corners (radius 0) and the
    centres of its round edges with their radius)."""
    cyls, planes, pts = [], [], []
    for i in range(body.faces.count):
        f = body.faces.item(i)
        g = f.geometry
        cyl = adsk.core.Cylinder.cast(g)
        if cyl:
            cyls.append((_xyz(cyl.origin), _xyz(cyl.axis), cyl.radius, f.area))
            continue
        pl = adsk.core.Plane.cast(g)
        if pl:
            planes.append((_xyz(pl.origin), _xyz(pl.normal), f.area))
    for i in range(body.vertices.count):
        pts.append((_xyz(body.vertices.item(i).geometry), 0.0))
    for i in range(body.edges.count):
        g = body.edges.item(i).geometry
        c = adsk.core.Circle3D.cast(g) or adsk.core.Arc3D.cast(g)
        if c:
            pts.append((_xyz(c.center), c.radius))
            continue
        ln = adsk.core.Line3D.cast(g)
        if ln:
            pts.extend([(_xyz(ln.startPoint), 0.0), (_xyz(ln.endPoint), 0.0)])
    return cyls, planes, pts


def axis_from_faces(cyls, planes, pts, u=None):
    """The long axis (point, unit direction) of a shaft-like body from its
    faces (see ``_faces_of``), or None. With ``u`` given, only the point.

    The direction is the one most of its surface runs along: round faces
    around it, flat faces beside it. The point is the axis of its biggest
    round face along it (a round or D shaft), else the middle of its corners
    (a hex or REX shaft)."""
    if u is None:
        cands = [_unit(a) for _o, a, _r, _ar in cyls]
        side = [_unit(n) for _o, n, _a in planes][:40]
        for i in range(len(side)):
            for j in range(i + 1, len(side)):
                c = _cross(side[i], side[j])
                if math.sqrt(_dot(c, c)) > 0.1:
                    cands.append(_unit(c))
        best = None
        for v in cands:
            if v is None:
                continue
            score = sum(ar for _o, a, _r, ar in cyls if abs(_dot(_unit(a), v)) > 1 - 1e-4)
            score += sum(ar for _o, n, ar in planes if abs(_dot(_unit(n), v)) < 1e-4)
            if best is None or score > best[0] + 1e-12:
                best = (score, v)
        if best is None:
            return None
        u = best[1]
    u = _unit(u)
    along = [(o, r) for o, a, r, _ar in cyls if abs(_dot(_unit(a), u)) > 1 - 1e-4]
    if along:
        o, r = max(along, key=lambda t: t[1])
        if r >= 0.15:                 # not a small round on a corner
            return o, u
    if not pts:
        return (along[0][0], u) if along else None
    n = float(len(pts))
    mid = tuple(sum(q[k] for q, _r in pts) / n for k in range(3))
    return mid, u


def shaft_extent(p, u, pts):
    """(lo, hi, width) of a body along the line ``p`` + t ``u`` (cm): where
    it starts and ends along it, and how wide it is across it."""
    lo = hi = None
    reach = 0.0
    for q, r in pts:
        t = _dot(_sub(q, p), u)
        lo = t if lo is None else min(lo, t)
        hi = t if hi is None else max(hi, t)
        off = _sub(q, _project(q, p, u))
        reach = max(reach, math.sqrt(_dot(off, off)) + r)
    if lo is None:
        return None
    return lo, hi, 2 * reach


def is_shaft(lo, hi, width):
    """A body this long for its width is a shaft (a plate or a bearing with a
    hole in it is not)."""
    return width > 0 and hi - lo >= 1.5 * width


def _body_axis(adsk, body):
    """A body's long axis (point, direction) in the design's space, or None."""
    return axis_from_faces(*_faces_of(adsk, body))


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


def _bodies_in(adsk, occ):
    """The solid bodies of a component and of the ones inside it."""
    out = [occ.bRepBodies.item(i) for i in range(occ.bRepBodies.count)]
    for i in range(occ.childOccurrences.count):
        out.extend(_bodies_in(adsk, occ.childOccurrences.item(i)))
    return out


def _shaft_axis(adsk, entity):
    """(body, point, direction) of a picked shaft, in the design's space, or
    None when what was picked is not on a shaft.

    The shaft can be picked by its body, any of its round faces, the round
    edge at its end, or its whole component (all a linked component lets you
    pick). It counts as a shaft when its body is long for its width."""
    import adsk.fusion
    pick = None                          # (point, direction, radius) picked
    face = adsk.fusion.BRepFace.cast(entity)
    edge = adsk.fusion.BRepEdge.cast(entity)
    occ = adsk.fusion.Occurrence.cast(entity)
    if face:
        cyl = adsk.core.Cylinder.cast(face.geometry)
        if not cyl:
            return None
        pick = (_xyz(cyl.origin), _unit(_xyz(cyl.axis)), cyl.radius)
        bodies = [face.body]
    elif edge:
        c = adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)
        if not c:
            return None
        pick = (_xyz(c.center), _unit(_xyz(c.normal)), c.radius)
        bodies = [edge.body]
    elif occ:
        bodies = _bodies_in(adsk, occ)
    else:
        body = adsk.fusion.BRepBody.cast(entity)
        bodies = [body] if body else []
    best = None
    for body in bodies:
        if not body:
            continue
        cyls, planes, pts = _faces_of(adsk, body)
        if pick is not None and pick[2] >= 0.15:
            ax = (pick[0], pick[1])      # a round shaft's face or end: its axis
        else:
            ax = axis_from_faces(cyls, planes, pts, pick[1] if pick else None)
        if ax is None:
            continue
        ext = shaft_extent(ax[0], ax[1], pts)
        if ext is None or not is_shaft(*ext):
            continue
        if best is None or ext[1] - ext[0] > best[0]:
            best = (ext[1] - ext[0], body, ax[0], ax[1])
    return best[1:] if best else None


def shaft_span(entity):
    """For a picked shaft: (point, direction, lo, hi), the shaft running from
    point + lo * direction to point + hi * direction (cm); None when what was
    picked is not on a shaft."""
    import adsk.core
    found = _shaft_axis(adsk, entity)
    if found is None:
        return None
    body, p, u = found
    ext = shaft_extent(p, u, _faces_of(adsk, body)[2])
    return p, u, ext[0], ext[1]


def describe(entity):
    """A few lines on what was picked and how it reads as a shaft, for
    last_run.log when a shaft is not recognised."""
    import adsk.core
    import adsk.fusion
    out = ['picked: %s' % type(entity).__name__]
    occ = adsk.fusion.Occurrence.cast(entity)
    face = adsk.fusion.BRepFace.cast(entity)
    edge = adsk.fusion.BRepEdge.cast(entity)
    if occ:
        bodies = _bodies_in(adsk, occ)
    elif face or edge:
        bodies = [(face or edge).body]
        out.append('its geometry: %s' % type((face or edge).geometry).__name__)
    else:
        bodies = [adsk.fusion.BRepBody.cast(entity)]
    for body in bodies:
        if not body:
            out.append('no body')
            continue
        cyls, planes, pts = _faces_of(adsk, body)
        out.append('body %s: %d faces (%d round, %d flat), %d edges, %d vertices'
                   % (body.name, body.faces.count, len(cyls), len(planes),
                      body.edges.count, body.vertices.count))
        ax = axis_from_faces(cyls, planes, pts)
        out.append('  long axis: %r' % (ax,))
        if ax:
            out.append('  along it (lo, hi, width cm): %r' % (shaft_extent(ax[0], ax[1], pts),))
    out.append('span: %r' % (shaft_span(entity),))
    out.append('profile: %r' % (shaft_profile(entity),))
    return '\n'.join(out)


def shaft_profile(entity):
    """The cross-section of a picked shaft (see ``profile_from``), or None."""
    import adsk.core
    found = _shaft_axis(adsk, entity)
    if found is None:
        return None
    body, p, u = found
    cyls, planes, pts = _faces_of(adsk, body)
    # round edges around the shaft (its ends, also when its round face is not
    # a true cylinder, as in some imported shafts) count like round faces
    rounds = [(o, a, r) for o, a, r, _ar in cyls]
    for i in range(body.edges.count):
        c = adsk.core.Circle3D.cast(body.edges.item(i).geometry)
        if c:
            rounds.append((_xyz(c.center), _xyz(c.normal), c.radius))
    return profile_from(p, u, rounds, [(o, n) for o, n, _a in planes])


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


# -- a part standing on a circle (standoffs) ----------------------------------
def circle_on_plate(entity):
    """(centre, normal) in cm of a picked circle: a round edge of a plate's
    hole (the normal pointing out of the plate, away from it) or a sketch
    circle (the sketch's normal); None for anything else."""
    import adsk.core
    import adsk.fusion
    edge = adsk.fusion.BRepEdge.cast(entity)
    if edge:
        c = adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)
        if not c:
            return None
        n = _unit(_xyz(c.normal))
        for i in range(edge.faces.count):
            f = edge.faces.item(i)
            pl = adsk.core.Plane.cast(f.geometry)
            if not pl:
                continue
            m = _unit(_xyz(pl.normal))
            if m is None or abs(_dot(m, n)) < 1 - 1e-4:
                continue
            # the face's outward side: away from the plate
            return _xyz(c.center), _mul(m, -1.0) if f.isParamReversed else m
        return _xyz(c.center), n
    for kind in (adsk.fusion.SketchCircle, adsk.fusion.SketchArc):
        circ = kind.cast(entity)
        if circ:
            g = circ.worldGeometry
            return _xyz(g.center), _unit(_xyz(g.normal))
    return None


def standing(center, normal, flip=False):
    """The frame of a part standing on ``center`` (cm), its z along
    ``normal`` (the other way with ``flip``)."""
    u = _unit(normal)
    if flip:
        u = _mul(u, -1.0)
    ref = (1.0, 0.0, 0.0) if abs(u[0]) < 0.9 else (0.0, 1.0, 0.0)
    ex = _unit(_sub(ref, _mul(u, _dot(ref, u))))
    return {'origin': center, 'base': center, 'ex': ex, 'ey': _cross(u, ex), 'ez': u}


M4_HOLE = (3.9, 5.0)        # mm: the holes a standoff's M4 screw goes through


def holes_on_face(entity, dia=M4_HOLE):
    """[(centre, normal)] in cm of the round holes of a picked flat face
    whose diameter is within ``dia`` (mm), the normal pointing out of the
    face; None when ``entity`` is not a flat face."""
    import adsk.core
    import adsk.fusion
    face = adsk.fusion.BRepFace.cast(entity)
    if not face:
        return None
    pl = adsk.core.Plane.cast(face.geometry)
    if not pl:
        return None
    n = _unit(_xyz(pl.normal))
    if face.isParamReversed:
        n = _mul(n, -1.0)
    out = []
    for i in range(face.edges.count):
        c = adsk.core.Circle3D.cast(face.edges.item(i).geometry)
        if c and dia[0] <= 2 * c.radius / MM <= dia[1]:
            out.append((_xyz(c.center), n))
    return out


# -- the holes of a plate, read right through (screws) -------------------------
def _circle(adsk, edge):
    """(centre, radius) in cm of a round edge or a part of one, else None."""
    c = adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)
    return (_xyz(c.center), c.radius) if c else None


def _flat_normal(adsk, face):
    """The outward normal of a flat face, else None."""
    pl = adsk.core.Plane.cast(face.geometry)
    if not pl:
        return None
    n = _unit(_xyz(pl.normal))
    return _mul(n, -1.0) if face.isParamReversed else n


def _items(coll):
    return [coll.item(i) for i in range(coll.count)]


def read_hole(edge, n):
    """What is behind a hole's round edge on a flat face (its outward normal
    ``n``), following its wall down: ``center`` and ``normal`` (cm), ``dia``
    (its narrowest), ``depth`` (0 if it could not be read) and ``sunk``, the
    width on the face of a countersink it already has (0: none), in mm.
    Only the hole's own faces are read, so it is quick in any design."""
    import adsk.core
    import adsk.fusion
    c0, r0 = _circle(adsk, edge)
    depth, r, sunk = 0.0, r0, 0.0
    cur, last = edge, None
    for step in range(6):
        best, wall = None, None
        for f in _items(cur.faces):
            if last is not None and f == last:
                continue
            cone = adsk.core.Cone.cast(f.geometry)
            if not cone and not adsk.core.Cylinder.cast(f.geometry):
                continue
            for e in _items(f.edges):
                c = _circle(adsk, e)
                if c is None:
                    continue
                v = _sub(c[0], c0)
                d = -_dot(v, n)
                off = _add(v, _mul(n, d))
                if d > depth + 1e-5 and _dot(off, off) < 1e-6 and (best is None or d > best[0]):
                    best, wall = (d, c[1], e, bool(cone)), f
        if best is None:
            break
        depth, cur, last = best[0], best[2], wall
        if step == 0 and best[3] and best[1] < r0 - 1e-5:
            sunk = 2 * r0
        r = min(r, best[1])
    return {'center': c0, 'normal': n, 'dia': 2 * r / MM, 'depth': depth / MM, 'sunk': sunk / MM,
            'edge': edge}


def _round_hole(adsk, loop):
    """A loop inside a flat face that is one circle (in one piece or drawn as
    two half circles)."""
    if loop.isOuter:
        return False
    cs = [_circle(adsk, e) for e in _items(loop.edges)]
    if not cs or None in cs:
        return False
    c0, r0 = cs[0]
    return all(abs(r - r0) < 1e-5 and _dot(_sub(c, c0), _sub(c, c0)) < 1e-10 for c, r in cs)


def plate_holes(entity):
    """The holes of what was picked, as ``read_hole`` gives them: every round
    hole of a flat face, or the one of a round edge; None for anything else.
    The outline of a round face is not a hole."""
    import adsk.core
    import adsk.fusion
    face = adsk.fusion.BRepFace.cast(entity)
    if face:
        n = _flat_normal(adsk, face)
        if n is None:
            return None
        out = []
        for loop in _items(face.loops):
            if _round_hole(adsk, loop):
                out.append(read_hole(loop.edges.item(0), n))
        return out
    edge = adsk.fusion.BRepEdge.cast(entity)
    if edge and _circle(adsk, edge):
        for f in _items(edge.faces):
            n = _flat_normal(adsk, f)
            if n is None:
                continue
            for loop in _items(f.loops):
                if edge in _items(loop.edges):
                    # not the rim of a round part, nor the end of a slot
                    return [read_hole(edge, n)] if _round_hole(adsk, loop) else None
    return None


def hole_ends(h):
    """The two ends of a hole's axis, rounded, to tell holes apart."""
    far = _sub(h['center'], _mul(h['normal'], h['depth'] * MM))
    return tuple(tuple(round(c, 3) + 0.0 for c in p) for p in (h['center'], far))


def is_linked(entity):
    """The entity is in a linked component, which this design cannot change."""
    occ = getattr(entity, 'assemblyContext', None)
    while occ:
        if getattr(occ, 'isReferencedComponent', False):
            return True
        occ = getattr(occ, 'assemblyContext', None)
    return False


def moved(fr, along_mm):
    """A frame moved along its own z."""
    out = dict(fr)
    out['origin'] = out['base'] = _add(fr['origin'], _mul(fr['ez'], along_mm * MM))
    return out


def is_face(entity):
    import adsk.fusion
    return bool(adsk.fusion.BRepFace.cast(entity))
