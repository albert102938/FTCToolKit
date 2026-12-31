"""DXF export, the DXF half of the Export tool (FTCExport.py).

Pick any number of plates (bodies) and export the outline of each, its
biggest flat face with every hole in it, as its own DXF file, all into one
folder: ready for the CNC router or laser. File names come from the bodies
(or their components), or from a name you type with a number added, with
the plate thickness so the files can be sorted by sheet. Plates that are
exactly the same (moved, turned or mirrored) go in one file, with how many
to cut in its name.

The files are written straight from the plate's edges: nothing is made in
the design (no sketch, no change of units), so Fusion has nothing to
compute and a plate takes a fraction of a second, even on a slow laptop.

With Nest on sheets, the plates are also laid out on sheets of the size you
give, as few as possible, each sheet a DXF of its own in a sub-folder; see
nesting.py.
"""

import math
import os
import re
import subprocess
import sys
import traceback

import adsk.core
import adsk.fusion

from .ftccad import addin
from . import nesting as NEST

HERE = os.path.dirname(os.path.abspath(__file__))


def _default_folder():
    home = os.path.expanduser('~')
    base = os.path.join(home, 'Desktop')
    return os.path.join(base if os.path.isdir(base) else home, 'FTC DXF')


class ExportTool(addin.Tool):
    CMD_ID = 'FTCExportDXFCmd'
    NAME = 'FTC DXF Export'
    TIP = ('Export many plates at once: one DXF per plate (its flat face with all its holes), all '
           'in one folder, ready for CNC.')
    OK_TEXT = 'Export'
    DEFAULTS = {'folder': '', 'thickness_in_name': True, 'merge_same': True, 'open_folder': True,
                'nest': False, 'sheet_w': 600.0, 'sheet_h': 400.0, 'nest_gap': 5.0,
                'nest_margin': 5.0}

    def __init__(self, here):
        addin.Tool.__init__(self, here)
        self.plates = {}          # read plates, for this dialog: entity token -> plate

    def build_inputs(self, inputs, d):
        sel = inputs.addSelectionInput('bodies', 'Plates', 'Pick the plates to export')
        sel.addSelectionFilter('SolidBodies')
        sel.setSelectionLimits(1, 0)
        sel.tooltip = ('Click every plate to export (window-select works too). Each one becomes a '
                       'DXF of its biggest flat face, holes included.')
        folder = inputs.addStringValueInput('folder', 'Folder', d['folder'] or _default_folder())
        folder.tooltip = 'Where the DXF files go. Made if it does not exist.'
        inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
        self.plates = {}
        name = inputs.addStringValueInput('name', 'File name', d.get('name', ''))
        name.tooltip = ('Leave empty to name the files after the plates. Type a name, e.g. '
                        '"Robot", to get "Robot 1", "Robot 2"... one number per different plate.')
        self.check(inputs, 'merge_same', 'One file for identical plates', d['merge_same'],
                   'Plates that are exactly the same (moved, turned or mirrored) go in one file, '
                   'with how many to cut in its name, e.g. "Side plate - 4 mm - 2 pcs.dxf".')
        self.check(inputs, 'thickness_in_name', 'Thickness in file name', d['thickness_in_name'],
                   'Adds the plate thickness, e.g. "Side plate - 4 mm.dxf", so the files can be '
                   'grouped by sheet.')
        self.check(inputs, 'nest', 'Nest on sheets', d['nest'],
                   'Also lay the plates out on sheets of the size you give, as few sheets as '
                   'possible: one DXF per sheet, in a folder of their own.')
        g = inputs.addGroupCommandInput('g_nest', 'Sheet')
        g.isExpanded = True
        gi = g.children
        self.length(gi, 'sheet_w', 'Sheet width', d['sheet_w'], 'The sheet the plates are cut from.')
        self.length(gi, 'sheet_h', 'Sheet height', d['sheet_h'])
        self.length(gi, 'nest_gap', 'Space between plates', d['nest_gap'],
                    'At least the cutter diameter, plus a little to hold the sheet together.')
        self.length(gi, 'nest_margin', 'Margin from the edge', d['nest_margin'],
                    'Kept free all round the sheet (clamps, uneven edges).')
        self.check(inputs, 'open_folder', 'Open the folder when done', d['open_folder'])

    def read(self, inputs):
        sel = inputs.itemById('bodies')
        d = {'bodies': [sel.selection(i).entity for i in range(sel.selectionCount)],
             'folder': inputs.itemById('folder').value.strip(),
             'name': inputs.itemById('name').value.strip(),
             'merge_same': inputs.itemById('merge_same').value,
             'thickness_in_name': inputs.itemById('thickness_in_name').value,
             'open_folder': inputs.itemById('open_folder').value,
             'nest': inputs.itemById('nest').value,
             'sheet_w': self.mm(inputs, 'sheet_w'), 'sheet_h': self.mm(inputs, 'sheet_h'),
             'nest_gap': self.mm(inputs, 'nest_gap'), 'nest_margin': self.mm(inputs, 'nest_margin'),
             'preview': False}            # nothing to preview: OK does the export
        return d

    def update_visibility(self, inputs, d):
        inputs.itemById('g_nest').isVisible = bool(d['nest'])

    def on_input(self, inputs, changed_id):
        if changed_id != 'browse':
            return
        inputs.itemById('browse').value = False
        dlg = self.ui.createFolderDialog()
        dlg.title = 'Folder for the DXF files'
        start = inputs.itemById('folder').value
        if os.path.isdir(start):
            dlg.initialDirectory = start
        if dlg.showDialog() == adsk.core.DialogResults.DialogOK:
            inputs.itemById('folder').value = dlg.folder

    def validate(self, d):
        if not d['bodies']:
            return 'Pick at least one plate.'
        if not d['folder']:
            return 'Choose a folder for the DXF files.'
        for b in d['bodies']:
            if flat_face(b) is None:
                return '"%s" has no flat face to export.' % b.name
        if d.get('nest'):
            if d['sheet_w'] <= 0 or d['sheet_h'] <= 0:
                return 'Give the sheet a size.'
            if d['nest_gap'] < 0 or d['nest_margin'] < 0:
                return 'The space between plates and the margin cannot be negative.'
            if 2 * d['nest_margin'] >= min(d['sheet_w'], d['sheet_h']):
                return 'The margin leaves no room on the sheet.'
        return ''

    def plate(self, body):
        """The plate read from the body (once per dialog: picking more plates
        or typing a name doesn't read them again)."""
        try:
            key = body.entityToken
        except Exception:
            key = id(body)
        if key not in self.plates:
            self.plates[key] = read_plate(body)
        return self.plates[key]

    def files(self, d):
        """[(file name, plate, how many)], one per file to write."""
        plates = [self.plate(b) for b in d['bodies']]
        groups = group_plates(plates) if d['merge_same'] else [[i] for i in range(len(plates))]
        names = group_names([[plates[i] for i in g] for g in groups], d.get('name', ''),
                            d['thickness_in_name'])
        return [(n, plates[g[0]], len(g)) for n, g in zip(names, groups)]

    def info(self, d):
        if not d['bodies']:
            return 'Pick the plates to export.'
        try:
            names = [f[0] for f in self.files(d)]
        except Exception:
            names = file_names(d['bodies'], d['thickness_in_name'])
        n = len(d['bodies'])
        head = '<b>%d DXF file%s</b>' % (len(names), '' if len(names) == 1 else 's')
        if len(names) != n:
            head += ' for %d plates' % n
        lines = [head + ' into %s:' % (d['folder'] or '(no folder)')]
        shown = names[:12]
        lines.extend(shown)
        if len(names) > len(shown):
            lines.append('... and %d more' % (len(names) - len(shown)))
        if d.get('nest'):
            try:
                lines += ['', self.nest_text(d, self.nesting(d))]
            except Exception:
                pass
        return '<br>'.join(lines)

    def nesting(self, d):
        files = self.files(d)
        return NEST.nest([(plate, count) for _n, plate, count in files], d['sheet_w'],
                         d['sheet_h'], d['nest_gap'], d['nest_margin'])

    @staticmethod
    def nest_text(d, res):
        n = len(res['sheets'])
        size = '%s x %s mm' % (_g(d['sheet_w']), _g(d['sheet_h']))
        text = '<b>Nested: %d sheet%s</b> of %s' % (n, '' if n == 1 else 's', size)
        per_t = {}
        for sh in res['sheets']:
            per_t[sh['t']] = per_t.get(sh['t'], 0) + 1
        if len(per_t) > 1:
            text += ' (' + ', '.join('%s: %d' % (_mm(t) if t else '?', c)
                                     for t, c in per_t.items()) + ')'
        if n:
            text += ', %d%% of the sheets used' % round(100 * res['used'])
        if res['too_big']:
            text += ('<br>Too big for the sheet: ' +
                     ', '.join(sorted(set(p['label'] for p in res['too_big']))))
        return text

    def make(self, design, d):
        folder = d['folder']
        os.makedirs(folder, exist_ok=True)
        self.plates = {}             # read them afresh: the design may have changed
        done, failed, open_ends, files = [], [], [], []
        try:
            files = self.files(d)
        except Exception:
            # a plate that can't be read: each on its own, to say which one
            for body, name in zip(d['bodies'], file_names(d['bodies'], d['thickness_in_name'])):
                try:
                    files.append((name, read_plate(body), 1))
                except Exception:
                    failed.append('%s: %s' % (name, traceback.format_exc().strip().splitlines()[-1]))
        for name, plate, _count in files:
            try:
                n_open = write_plate(plate, os.path.join(folder, name))
                done.append(name)
                if n_open:
                    open_ends.append(name)
            except Exception:
                failed.append('%s: %s' % (name, traceback.format_exc().strip().splitlines()[-1]))
        msg = 'Exported %d DXF file%s to\n%s' % (len(done), '' if len(done) == 1 else 's', folder)
        if d.get('nest') and files:
            try:
                msg += '\n\n' + self.write_sheets(d, folder, files)
            except Exception:
                failed.append('Nesting: %s' % traceback.format_exc().strip().splitlines()[-1])
        same = sum(c for _n, _p, c in files) - len(files)
        if same:
            msg += ('\n\n%d plate%s identical to another one: in the same file, with how many '
                    'to cut in its name.' % (same, ' is' if same == 1 else 's are'))
        if open_ends:
            msg += ('\n\nSome outlines do not close (gaps over 0.02 mm), check:\n' +
                    '\n'.join(open_ends))
        if failed:
            msg += '\n\nCould not export:\n' + '\n'.join(failed)
        self.ui.messageBox(msg, self.NAME)
        if d['open_folder'] and done:
            open_folder(folder)

    def write_sheets(self, d, folder, files):
        """The nested sheets, one DXF each, in a folder of their own; returns
        the line for the message."""
        res = NEST.nest([(plate, count) for _n, plate, count in files], d['sheet_w'],
                        d['sheet_h'], d['nest_gap'], d['nest_margin'])
        sub = os.path.join(folder, safe('Nested sheets %s x %s mm' % (_g(d['sheet_w']),
                                                                   _g(d['sheet_h']))))
        os.makedirs(sub, exist_ok=True)
        for f in os.listdir(sub):            # sheets of an earlier export: replaced
            if f.lower().endswith('.dxf') and ' sheet ' in (' ' + f.lower()):
                try:
                    os.remove(os.path.join(sub, f))
                except Exception:
                    pass
        names = sheet_names(res['sheets'], d.get('name', ''))
        for name, sheet in zip(names, res['sheets']):
            outlines, circles = NEST.sheet_shapes(sheet)
            with open(os.path.join(sub, name), 'w', newline='\r\n') as f:
                f.write(dxf_text(outlines, circles))
        text = self.nest_text(d, res).replace('<b>', '').replace('</b>', '').replace('<br>', '\n')
        return text + '\nin ' + sub


# -- the plates ----------------------------------------------------------------
def flat_face(body):
    """The biggest planar face of a body (the plate's top or bottom), or
    None."""
    best, area = None, 0.0
    for i in range(body.faces.count):
        f = body.faces.item(i)
        if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType and f.area > area:
            best, area = f, f.area
    return best


def _key(obj):
    try:
        return obj.tempId
    except Exception:
        return id(obj)


def _coplanar(a, b):
    try:
        return a.isCoPlanarTo(b)
    except Exception:
        return False


def plate_faces(body):
    """The plate's side: its biggest planar face and every face in the same
    plane. A plate made from several sketch profiles, or split earlier, has
    its top in several faces; each holds some of the holes and pockets."""
    f0 = flat_face(body)
    if f0 is None:
        return []
    out = [f0]
    for i in range(body.faces.count):
        f = body.faces.item(i)
        if (f is not f0 and _key(f) != _key(f0)
                and f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType
                and _coplanar(f0.geometry, f.geometry)):
            out.append(f)
    return out


def plate_edges(faces):
    """Every edge round the faces, once; an edge between two of them (a
    seam in the middle of the plate) is left out."""
    inside = set(_key(f) for f in faces)
    seen, out = set(), []
    for f in faces:
        for li in range(f.loops.count):
            loop = f.loops.item(li)
            for ei in range(loop.edges.count):
                e = loop.edges.item(ei)
                k = _key(e)
                if k in seen:
                    continue
                seen.add(k)
                around = [_key(e.faces.item(j)) for j in range(e.faces.count)]
                if len(around) > 1 and all(a in inside for a in around):
                    continue
                out.append(e)
    return out


def thickness_mm(body):
    """Plate thickness: volume over the area of the plate's side (exact for
    a plate whose holes and pockets go right through); when a face parallel
    to it is just a bit further than that (countersinks and chamfers took a
    little volume), the distance to that face."""
    faces = plate_faces(body)
    area = sum(f.area for f in faces)
    if area <= 0:
        return None
    f, t = faces[0], body.volume / area
    try:
        p0, n = f.geometry.origin, f.geometry.normal
        for i in range(body.faces.count):
            g = body.faces.item(i).geometry
            if (g.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType
                    or abs(_dot(_v(g.normal), _v(n))) < 1 - 1e-6):
                continue
            far = abs(_dot(_sub(_v(g.origin), _v(p0)), _v(n)))
            if t < far < 1.05 * t:
                t = far
                break
    except Exception:
        pass
    return t * 10.0


def through_radius(edge, r):
    """The radius a hole has all the way through, from its round edge on the
    plate's side (radius ``r``, cm): behind a countersink's cone it is the
    cone's small end. That is what the CNC cuts; the countersink is made
    after."""
    for i in range(edge.faces.count):
        f = edge.faces.item(i)
        if f.geometry.surfaceType != getattr(adsk.core.SurfaceTypes, 'ConeSurfaceType', None):
            continue
        for k in range(f.loops.count):
            es = f.loops.item(k).edges
            for m in range(es.count):
                g = es.item(m).geometry
                if g.curveType == adsk.core.Curve3DTypes.Circle3DCurveType:
                    r = min(r, g.radius)
    return r


def label(body):
    """A name for the plate: the body's, or its component's when the body
    is the component's only one (``Body1`` says little)."""
    comp = body.parentComponent
    root = comp.parentDesign.rootComponent if comp else None
    if comp is None or comp == root:
        return body.name
    if comp.bRepBodies.count == 1:
        return comp.name
    return '%s - %s' % (comp.name, body.name)


def _g(v):
    return ('%.1f' % v).rstrip('0').rstrip('.')


def sheet_names(sheets, name=''):
    """A file name per nested sheet: the name (if any), the thickness and
    the sheet's number among the sheets of that thickness:
    "Robot - 4 mm - sheet 1 of 2.dxf"."""
    total, seen, out = {}, {}, []
    for sh in sheets:
        total[sh['t']] = total.get(sh['t'], 0) + 1
    for sh in sheets:
        seen[sh['t']] = seen.get(sh['t'], 0) + 1
        bits = [name] if name else []
        if sh['t']:
            bits.append(_mm(sh['t']))
        bits.append('sheet %d of %d' % (seen[sh['t']], total[sh['t']]))
        out.append(safe(' - '.join(bits)) + '.dxf')
    return out


def _mm(t):
    # (+ a hair: 1/8 in = 3.175 mm reads 3.18, not 3.17)
    return '%s mm' % ('%.2f' % (t + 1e-6)).rstrip('0').rstrip('.')


def _unique(bases):
    out, seen = [], {}
    for base in bases:
        base = safe(base)
        n = seen.get(base.lower(), 0) + 1
        seen[base.lower()] = n
        out.append('%s%s.dxf' % (base, '' if n == 1 else ' (%d)' % n))
    return out


def file_names(bodies, with_thickness=True):
    """One file name per body, all different."""
    bases = []
    for b in bodies:
        base = label(b)
        t = thickness_mm(b) if with_thickness else None
        if t:
            base += ' - ' + _mm(t)
        bases.append(base)
    return _unique(bases)


def group_names(groups, name='', with_thickness=True):
    """One file name per group of identical plates (each a list of plates,
    as read_plate gives them): the first plate's label, or ``name`` and the
    group's number ("Robot 1", "Robot 2"... "Robot 01" from ten files on, so
    they sort right); then the thickness and, for a group of more than one,
    how many to cut ("- 2 pcs")."""
    width = len(str(len(groups))) if len(groups) >= 10 else 1
    bases = []
    for k, g in enumerate(groups):
        base = '%s %0*d' % (name, width, k + 1) if name else g[0]['label']
        if with_thickness and g[0]['t']:
            base += ' - ' + _mm(g[0]['t'])
        if len(g) > 1:
            base += ' - %d pcs' % len(g)
        bases.append(base)
    return _unique(bases)


def safe(name):
    """A file name every system accepts."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    return name or 'Plate'


# -- reading the plate ----------------------------------------------------------
# Only geometry is read here (no sketch, nothing in the timeline): reading a
# body makes Fusion compute nothing.

GAP = 0.02        # mm: curve ends closer than this are the same point
STROKE = 0.001    # cm: how closely a spline or ellipse is followed (0.01 mm)


def _v(p):
    return (p.x, p.y, p.z)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    n = math.sqrt(_dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else None


def _up():
    """The design's up direction (Y or Z, a Fusion preference)."""
    try:
        prefs = adsk.core.Application.get().preferences.generalPreferences
        if prefs.defaultModelingOrientation == \
                adsk.core.DefaultModelingOrientations.YUpModelingOrientation:
            return (0.0, 1.0, 0.0)
    except Exception:
        pass
    return (0.0, 0.0, 1.0)


def frame(face, up=None):
    """(origin, x, y) of a 2D view of the face from outside the plate: a
    plate lying flat keeps the design's X to the right, a standing one has
    up as up."""
    p = face.pointOnFace
    n = None
    try:
        ok, nv = face.evaluator.getNormalAtPoint(p)
        if ok:
            n = _unit(_v(nv))
    except Exception:
        n = None
    if n is None:
        n = _unit(_v(face.geometry.normal))
    up = up or _up()
    if abs(_dot(n, up)) > 0.9:
        right = (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0)
        x = _unit(_sub(right, tuple(n[i] * _dot(right, n) for i in range(3))))
    else:
        y = _unit(_sub(up, tuple(n[i] * _dot(up, n) for i in range(3))))
        x = _cross(y, n)
    y = _cross(n, x)
    return _v(p), x, y


def _to2d(fr, p):
    """A point (cm, 3D) in the face's view, in mm."""
    o, x, y = fr
    d = _sub(_v(p) if hasattr(p, 'x') else p, o)
    return (_dot(d, x) * 10.0, _dot(d, y) * 10.0)


def _ang(c, p):
    return math.atan2(p[1] - c[1], p[0] - c[0])


def _sweep(c, a, m, b):
    """Signed angle (counter-clockwise > 0) from a to b round c, through m."""
    two = 2 * math.pi
    ccw = (_ang(c, b) - _ang(c, a)) % two
    if ccw < 1e-12:
        ccw = two
    if (_ang(c, m) - _ang(c, a)) % two <= ccw:
        return ccw
    return ccw - two


def edge_piece(edge, fr):
    """The edge in the face's view: ('circle', centre, r), or ('path',
    vertices) with each vertex (x, y, bulge to the next one) and the last
    one's bulge None."""
    geo = edge.geometry
    kind = geo.curveType
    T = adsk.core.Curve3DTypes
    ev = edge.evaluator
    sv, evx = edge.startVertex, edge.endVertex
    closed = sv is None or evx is None or sv == evx or \
        (sv.geometry.distanceTo(evx.geometry) < 1e-7)
    if kind == T.Circle3DCurveType:
        c = _to2d(fr, geo.center)
        return ('circle', c, geo.radius * 10.0)
    ok, t0, t1 = ev.getParameterExtents()
    if not closed:
        a, b = _to2d(fr, sv.geometry), _to2d(fr, evx.geometry)
    if kind == T.Line3DCurveType and not closed:
        return ('path', [(a[0], a[1], 0.0), (b[0], b[1], None)])
    if kind == T.Arc3DCurveType and not closed:
        ok, mp = ev.getPointAtParameter((t0 + t1) * 0.5)
        c, m = _to2d(fr, geo.center), _to2d(fr, mp)
        sw = _sweep(c, a, m, b)
        return ('path', [(a[0], a[1], math.tan(sw / 4.0)), (b[0], b[1], None)])
    # splines, ellipses, anything else: followed by short lines
    ok, pts = ev.getStrokes(t0, t1, STROKE)
    pts = [_to2d(fr, p) for p in pts]
    if not closed:
        if math.hypot(pts[0][0] - b[0], pts[0][1] - b[1]) < math.hypot(pts[0][0] - a[0], pts[0][1] - a[1]):
            pts.reverse()
        pts[0], pts[-1] = a, b     # exactly on the edge's ends
    verts = [(p[0], p[1], 0.0) for p in pts]
    verts[-1] = (verts[-1][0], verts[-1][1], None)
    return ('path', verts)


# -- joining the pieces and writing the file (plain Python) ----------------------

def _reverse(verts):
    pts = [v[:2] for v in reversed(verts)]
    bul = [-v[2] for v in reversed(verts[:-1])]
    return [(p[0], p[1], bul[i] if i < len(bul) else None) for i, p in enumerate(pts)]


def chain(paths, gap=GAP):
    """Join paths end to end into outlines. Returns [(vertices, closed)];
    a closed outline's last vertex carries the bulge back to its first.
    Ends closer than ``gap`` (edges of the model that miss each other by a
    hair) are taken as one point, so the outline closes exactly."""
    todo = [list(p) for p in paths if len(p) >= 2]
    ends = {}

    def cell(p):
        return (int(math.floor(p[0] / gap)), int(math.floor(p[1] / gap)))
    for i, p in enumerate(todo):
        for e in (p[0], p[-1]):
            ends.setdefault(cell(e), []).append(i)
    used = [False] * len(todo)

    def near(p):
        cx, cy = cell(p)
        best, bd = None, gap
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in ends.get((cx + dx, cy + dy), ()):
                    if used[i]:
                        continue
                    for rev, e in ((False, todo[i][0]), (True, todo[i][-1])):
                        d = math.hypot(e[0] - p[0], e[1] - p[1])
                        if d <= bd:
                            best, bd = (i, rev), d
        return best
    out = []
    for i in range(len(todo)):
        if used[i]:
            continue
        used[i] = True
        verts = list(todo[i])
        for _ in range(2):
            while True:
                nx = near(verts[-1])
                if nx is None:
                    break
                j, rev = nx
                used[j] = True
                more = _reverse(todo[j]) if rev else todo[j]
                # the joint is the point already there: no gap left
                verts[-1] = (verts[-1][0], verts[-1][1], more[0][2])
                verts.extend(more[1:])
            first, last = verts[0], verts[-1]
            if len(verts) > 2 and math.hypot(first[0] - last[0], first[1] - last[1]) <= gap:
                break
            verts = _reverse(verts)      # then grow the other end
        first, last = verts[0], verts[-1]
        closed = len(verts) > 2 and math.hypot(first[0] - last[0], first[1] - last[1]) <= gap
        if closed:
            # the last point is the first one: its bulge goes on the one before
            verts = verts[:-1]
        out.append((verts, closed))
    return out


def _num(v):
    s = ('%.6f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def dxf_text(outlines, circles):
    """A DXF (R12, millimetres) of closed or open outlines (vertices with
    bulges, from chain) and circles ((x, y), r). R12 polylines with bulges
    are read by every CAD, CAM and laser program."""
    xs, ys = [0.0], [0.0]
    for verts, _c in outlines:
        xs += [v[0] for v in verts]
        ys += [v[1] for v in verts]
    for (c, r) in circles:
        xs += [c[0] - r, c[0] + r]
        ys += [c[1] - r, c[1] + r]
    if len(xs) > 1:
        xs, ys = xs[1:], ys[1:]
    out = ['0', 'SECTION', '2', 'HEADER',
           '9', '$ACADVER', '1', 'AC1009',
           '9', '$INSUNITS', '70', '4',
           '9', '$MEASUREMENT', '70', '1',
           '9', '$EXTMIN', '10', _num(min(xs)), '20', _num(min(ys)), '30', '0',
           '9', '$EXTMAX', '10', _num(max(xs)), '20', _num(max(ys)), '30', '0',
           '0', 'ENDSEC',
           '0', 'SECTION', '2', 'TABLES',
           '0', 'TABLE', '2', 'LTYPE', '70', '1',
           '0', 'LTYPE', '2', 'CONTINUOUS', '70', '0', '3', 'Solid line', '72', '65',
           '73', '0', '40', '0.0',
           '0', 'ENDTAB',
           '0', 'TABLE', '2', 'LAYER', '70', '1',
           '0', 'LAYER', '2', '0', '70', '0', '62', '7', '6', 'CONTINUOUS',
           '0', 'ENDTAB',
           '0', 'ENDSEC',
           '0', 'SECTION', '2', 'ENTITIES']
    for (c, r) in circles:
        out += ['0', 'CIRCLE', '8', '0', '10', _num(c[0]), '20', _num(c[1]), '30', '0',
                '40', _num(r)]
    for verts, closed in outlines:
        out += ['0', 'POLYLINE', '8', '0', '66', '1', '10', '0', '20', '0', '30', '0',
                '70', '1' if closed else '0']
        for v in verts:
            out += ['0', 'VERTEX', '8', '0', '10', _num(v[0]), '20', _num(v[1]), '30', '0']
            if v[2]:
                out += ['42', _num(v[2])]
        out += ['0', 'SEQEND', '8', '0']
    out += ['0', 'ENDSEC', '0', 'EOF']
    return '\n'.join(out) + '\n'


def read_plate(body):
    """The plate's side in 2D (mm): {'outlines', 'circles', 't' (thickness,
    mm), 'label'}. Only reads the body."""
    faces = plate_faces(body)
    if not faces:
        raise RuntimeError('no flat face')
    fr = frame(faces[0])
    paths, circles = [], []
    for e in plate_edges(faces):
        piece = edge_piece(e, fr)
        if piece[0] == 'circle':
            circles.append((piece[1], through_radius(e, piece[2] / 10.0) * 10.0))
        else:
            paths.append(piece[1])
    return {'outlines': chain(paths), 'circles': circles, 't': thickness_mm(body),
            'label': label(body)}


def write_plate(plate, path):
    """Write the plate's DXF. Returns how many outlines could not be closed
    (0 for a sound plate)."""
    with open(path, 'w', newline='\r\n') as f:
        f.write(dxf_text(plate['outlines'], plate['circles']))
    return sum(1 for _v2, closed in plate['outlines'] if not closed)


def export_body(body, path):
    """Write the DXF of the plate's side; see write_plate."""
    return write_plate(read_plate(body), path)


# -- identical plates -------------------------------------------------------------
SAME = 0.01       # mm: two plates are the same if every point matches this closely


def shape_points(plate):
    """The plate as points (x, y, r): every outline corner and the middle of
    every arc (r = 0), every round hole's centre (r = its radius). Two plates
    are the same exactly when these match after a move, turn or mirror."""
    pts = []
    for verts, closed in plate['outlines']:
        n = len(verts)
        for i, v in enumerate(verts):
            pts.append((v[0], v[1], 0.0))
            if v[2] and (closed or i < n - 1):
                q = verts[(i + 1) % n]
                cx, cy = q[0] - v[0], q[1] - v[1]
                pts.append(((v[0] + q[0]) / 2 + v[2] / 2 * cy,
                            (v[1] + q[1]) / 2 - v[2] / 2 * cx, 0.0))
    for (c, r) in plate['circles']:
        pts.append((c[0], c[1], r))
    return pts


def _centred(pts):
    n = float(len(pts))
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    return [(p[0] - cx, p[1] - cy, p[2]) for p in pts]


def _fits(a, b, tol):
    """Is point set ``a`` (centred) ``b`` (centred) turned about the centre?"""
    cell = 4 * tol
    grid = {}
    for p in b:
        grid.setdefault((int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))), []).append(p)

    def found(x, y, r):
        i, j = int(math.floor(x / cell)), int(math.floor(y / cell))
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for q in grid.get((i + di, j + dj), ()):
                    if abs(q[0] - x) <= tol and abs(q[1] - y) <= tol and abs(q[2] - r) <= tol:
                        return True
        return False

    ref = max(a, key=lambda p: p[0] * p[0] + p[1] * p[1])
    ra = math.hypot(ref[0], ref[1])
    if ra <= tol:                   # every point at the centre
        turns = [0.0]
    else:
        turns = [math.atan2(q[1], q[0]) - math.atan2(ref[1], ref[0]) for q in b
                 if abs(math.hypot(q[0], q[1]) - ra) <= tol and abs(q[2] - ref[2]) <= tol]
    for t in turns:
        c, s = math.cos(t), math.sin(t)
        if all(found(c * p[0] - s * p[1], s * p[0] + c * p[1], p[2]) for p in a):
            return True
    return False


def same_plate(a, b, tol=SAME):
    """Are two plates (as read_plate gives them) the same part: same
    thickness and the same outline and holes, moved, turned or mirrored?"""
    if (a['t'] is None) != (b['t'] is None) or (a['t'] and abs(a['t'] - b['t']) > tol):
        return False
    pa, pb = shape_points(a), shape_points(b)
    if len(pa) != len(pb) or not pa:
        return False
    pa, pb = _centred(pa), _centred(pb)
    # quick no: the distances from the centre must be the same
    da = sorted(math.hypot(p[0], p[1]) for p in pa)
    db = sorted(math.hypot(p[0], p[1]) for p in pb)
    if any(abs(x - y) > 2 * tol for x, y in zip(da, db)):
        return False
    return _fits(pa, pb, tol) or _fits(pa, [(-p[0], p[1], p[2]) for p in pb], tol)


def group_plates(plates):
    """Indices of the plates, grouped by identical plates, in pick order."""
    groups = []
    for i, p in enumerate(plates):
        for g in groups:
            if same_plate(plates[g[0]], p):
                g.append(i)
                break
        else:
            groups.append([i])
    return groups


def open_folder(folder):
    try:
        if sys.platform.startswith('win'):
            os.startfile(folder)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', folder])
    except Exception:
        pass


# the part of the Export tool (FTCExport.py) that does this kind of file;
# no command of its own
tool = ExportTool(HERE)
