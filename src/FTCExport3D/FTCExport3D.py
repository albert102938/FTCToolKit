"""FTC 3D Print Export (Fusion 360 add-in).

Pick any number of parts (bodies) to 3D print and export each one as an
STL or 3MF file, all into one folder, ready for the slicer. Like DXF Export:
file names come from the bodies (or their components), or from a name you
type with a number added; parts that are exactly the same (moved or turned,
not mirrored: a mirrored part is a different print) go in one file, with how
many to print in its name.

Fusion makes the mesh (the export itself); finding identical parts only
reads the bodies.
"""

import array
import math
import os
import re
import struct
import subprocess
import sys
import time
import traceback

import adsk.core
import adsk.fusion

from .ftccad import addin

HERE = os.path.dirname(os.path.abspath(__file__))

FORMATS = [('stl', 'STL'), ('3mf', '3MF')]
QUALITY = [('high', 'High (smooth curves)'), ('medium', 'Medium'), ('low', 'Low (small files)')]


def _default_folder():
    home = os.path.expanduser('~')
    base = os.path.join(home, 'Desktop')
    return os.path.join(base if os.path.isdir(base) else home, 'FTC 3D print')


class Export3DTool(addin.Tool):
    CMD_ID = 'FTCExport3DCmd'
    NAME = 'FTC 3D Print Export'
    TIP = ('Export many parts at once for 3D printing: one STL or 3MF per part, all in one folder; '
           'identical parts once, with how many to print in the name.')
    OK_TEXT = 'Export'
    DEFAULTS = {'folder': '', 'format': 'stl', 'quality': 'high', 'merge_same': True,
                'open_folder': True}

    def __init__(self, here):
        addin.Tool.__init__(self, here)
        self.parts = {}           # read parts, for this dialog: entity token -> part

    def build_inputs(self, inputs, d):
        self.parts = {}
        sel = inputs.addSelectionInput('bodies', 'Parts', 'Pick the parts to export')
        sel.addSelectionFilter('SolidBodies')
        sel.setSelectionLimits(1, 0)
        sel.tooltip = ('Click every part to print (window-select works too). Each one becomes a '
                       'file of its own.')
        folder = inputs.addStringValueInput('folder', 'Folder', d['folder'] or _default_folder())
        folder.tooltip = 'Where the files go. Made if it does not exist.'
        inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
        name = inputs.addStringValueInput('name', 'File name', d.get('name', ''))
        name.tooltip = ('Leave empty to name the files after the parts. Type a name, e.g. '
                        '"Robot", to get "Robot 1", "Robot 2"... one number per different part.')
        self.choice(inputs, 'format', 'Format', FORMATS, d['format'],
                    'STL: read by every slicer. 3MF: smaller, and it carries its units.')
        self.choice(inputs, 'quality', 'Mesh quality', QUALITY, d['quality'],
                    'How closely the triangles follow curved faces. High for gears and round '
                    'parts; Low for big, flat parts.')
        self.check(inputs, 'merge_same', 'One file for identical parts', d['merge_same'],
                   'Parts that are exactly the same (moved or turned) go in one file, with how many '
                   'to print in its name, e.g. "Spacer - 4 pcs.stl". A mirrored part is a '
                   'different part.')
        self.check(inputs, 'open_folder', 'Open the folder when done', d['open_folder'])

    def read(self, inputs):
        sel = inputs.itemById('bodies')
        return {'bodies': [sel.selection(i).entity for i in range(sel.selectionCount)],
                'folder': inputs.itemById('folder').value.strip(),
                'name': inputs.itemById('name').value.strip(),
                'format': self.key_of(inputs.itemById('format'), FORMATS),
                'quality': self.key_of(inputs.itemById('quality'), QUALITY),
                'merge_same': inputs.itemById('merge_same').value,
                'open_folder': inputs.itemById('open_folder').value,
                'preview': False}

    def on_input(self, inputs, changed_id):
        if changed_id != 'browse':
            return
        inputs.itemById('browse').value = False
        dlg = self.ui.createFolderDialog()
        dlg.title = 'Folder for the 3D print files'
        start = inputs.itemById('folder').value
        if os.path.isdir(start):
            dlg.initialDirectory = start
        if dlg.showDialog() == adsk.core.DialogResults.DialogOK:
            inputs.itemById('folder').value = dlg.folder

    def validate(self, d):
        if not d['bodies']:
            return 'Pick at least one part.'
        if not d['folder']:
            return 'Choose a folder for the files.'
        return ''

    def part(self, body):
        try:
            key = body.entityToken
        except Exception:
            key = id(body)
        if key not in self.parts:
            self.parts[key] = Part(body)
        return self.parts[key]

    def files(self, d):
        """[(file name, body, how many)], one per file to write."""
        parts = [self.part(b) for b in d['bodies']]
        groups = group_parts(parts) if d['merge_same'] else [[i] for i in range(len(parts))]
        names = group_names([[parts[i] for i in g] for g in groups], d.get('name', ''),
                            '.' + d['format'])
        return [(n, d['bodies'][g[0]], len(g)) for n, g in zip(names, groups)]

    def info(self, d):
        if not d['bodies']:
            return 'Pick the parts to export.'
        try:
            names = [f[0] for f in self.files(d)]
        except Exception:
            return 'Pick the parts to export.'
        n = len(d['bodies'])
        head = '<b>%d %s file%s</b>' % (len(names), d['format'].upper(),
                                        '' if len(names) == 1 else 's')
        if len(names) != n:
            head += ' for %d parts' % n
        lines = [head + ' into %s:' % (d['folder'] or '(no folder)')]
        lines += names[:12]
        if len(names) > 12:
            lines.append('... and %d more' % (len(names) - 12))
        return '<br>'.join(lines)

    def make(self, design, d):
        folder = d['folder']
        os.makedirs(folder, exist_ok=True)
        start = time.time()
        # the parts read for the preview are kept: nothing changed since
        files = self.files(d)
        em = design.exportManager
        done, failed = [], []
        scale = None                  # the STL units, found on the first file
        for name, body, _count in files:
            path = os.path.join(folder, name)
            try:
                scale = export_part(em, body, path, d['format'], d['quality'], scale)
                done.append(name)
            except Exception:
                failed.append('%s: %s' % (name, traceback.format_exc().strip().splitlines()[-1]))
        msg = 'Exported %d %s file%s in %.1f s to\n%s' % (
            len(done), d['format'].upper(), '' if len(done) == 1 else 's',
            time.time() - start, folder)
        same = sum(c for _n, _b, c in files) - len(files)
        if same:
            msg += ('\n\n%d part%s identical to another one: in the same file, with how many '
                    'to print in its name.' % (same, ' is' if same == 1 else 's are'))
        if failed:
            msg += '\n\nCould not export:\n' + '\n'.join(failed)
        self.ui.messageBox(msg, self.NAME)
        if d['open_folder'] and done:
            open_folder(folder)


# -- names ----------------------------------------------------------------------
def label(body):
    """A name for the part: the body's, or its component's when the body
    is the component's only one (``Body1`` says little)."""
    comp = body.parentComponent
    root = comp.parentDesign.rootComponent if comp else None
    if comp is None or comp == root:
        return body.name
    if comp.bRepBodies.count == 1:
        return comp.name
    return '%s - %s' % (comp.name, body.name)


def safe(name):
    """A file name every system accepts."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    return name or 'Part'


def group_names(groups, name='', ext='.stl'):
    """One file name per group of identical parts: the first part's label,
    or ``name`` and the group's number ("Robot 1"... "Robot 01" from ten
    files on); then, for more than one, how many to print ("- 4 pcs")."""
    width = len(str(len(groups))) if len(groups) >= 10 else 1
    out, seen = [], {}
    for k, g in enumerate(groups):
        base = '%s %0*d' % (name, width, k + 1) if name else g[0].label
        if len(g) > 1:
            base += ' - %d pcs' % len(g)
        base = safe(base)
        n = seen.get(base.lower(), 0) + 1
        seen[base.lower()] = n
        out.append('%s%s%s' % (base, '' if n == 1 else ' (%d)' % n, ext))
    return out


# -- identical parts --------------------------------------------------------------
SAME = 0.01       # mm


class Part(object):
    """What the comparison needs of a body, each read from Fusion only when
    asked: the body it is a copy of (cheapest), then counts, volume and
    area, then its points (dearest)."""

    def __init__(self, body):
        self.body = body
        self.label = label(body)
        try:
            native = body.nativeObject
        except Exception:
            native = None
        self.native = native if native is not None else body
        self._props = self._points = None

    def _read(self):
        if self._props is None:
            b = self.body
            try:
                counts = (b.faces.count, b.edges.count, b.vertices.count)
            except Exception:
                counts = None
            self._props = (counts, b.volume * 1000.0, b.area * 100.0)    # mm3, mm2
        return self._props

    counts = property(lambda self: self._read()[0])
    volume = property(lambda self: self._read()[1])
    area = property(lambda self: self._read()[2])

    @property
    def points(self):
        if self._points is None:
            self._points = body_points(self.body)
        return self._points


def body_points(body):
    """Every corner of the body and the middle of every edge, in mm: two
    bodies are the same part exactly when these match after a move and a
    turn."""
    pts = []
    for i in range(body.vertices.count):
        p = body.vertices.item(i).geometry
        pts.append((p.x * 10.0, p.y * 10.0, p.z * 10.0))
    for i in range(body.edges.count):
        ev = body.edges.item(i).evaluator
        ok, t0, t1 = ev.getParameterExtents()
        if not ok:
            continue
        ok, p = ev.getPointAtParameter((t0 + t1) / 2.0)
        if ok:
            pts.append((p.x * 10.0, p.y * 10.0, p.z * 10.0))
    return pts


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    return math.sqrt(_dot(a, a))


def _frame(p1, p2):
    """A right-handed frame: p1's direction, then p2's part across it."""
    e1 = tuple(c / _norm(p1) for c in p1)
    v = _sub(p2, tuple(c * _dot(p2, e1) for c in e1))
    e2 = tuple(c / _norm(v) for c in v)
    return e1, e2, _cross(e1, e2)


def same_points(a, b, tol=SAME):
    """Is point set ``b`` point set ``a`` moved and turned (never mirrored)?"""
    if len(a) != len(b):
        return False
    if not a:
        return True
    n = float(len(a))
    ca = tuple(sum(p[k] for p in a) / n for k in range(3))
    cb = tuple(sum(p[k] for p in b) / n for k in range(3))
    a = [_sub(p, ca) for p in a]
    b = [_sub(p, cb) for p in b]
    da = sorted(_norm(p) for p in a)
    db = sorted(_norm(p) for p in b)
    if any(abs(x - y) > 2 * tol for x, y in zip(da, db)):
        return False
    far = max(_norm(p) for p in a)
    if far <= tol:
        return True                     # every point at the centre
    # two points to turn a onto b by: of the distances from the centre, the
    # rarest ones (few points of b to try: a gear's 40 teeth give 40, not 160)
    count = {}
    for r in da:
        count[int(r / (5 * tol))] = count.get(int(r / (5 * tol)), 0) + 1

    def rarity(p):
        return (count.get(int(_norm(p) / (5 * tol)), 0), -_norm(p))
    a1 = min((p for p in a if _norm(p) > 0.05 * far), key=rarity)
    r1 = _norm(a1)
    across = [p for p in a if _norm(_cross(p, a1)) / r1 > max(10 * tol, 0.02 * far)]
    if not across:
        return True                     # all on one line: the distances said it all
    a2 = min(across, key=rarity)
    r2, d12 = _norm(a2), _dot(a1, a2)
    fa = _frame(a1, a2)
    # where a's points sit in a's frame
    local = [(_dot(p, fa[0]), _dot(p, fa[1]), _dot(p, fa[2])) for p in a]
    cell = 4 * tol
    grid = {}
    for p in b:
        grid.setdefault(tuple(int(math.floor(c / cell)) for c in p), []).append(p)

    def found(p):
        i, j, k = (int(math.floor(c / cell)) for c in p)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for dk in (-1, 0, 1):
                    for q in grid.get((i + di, j + dj, k + dk), ()):
                        if abs(q[0] - p[0]) <= tol and abs(q[1] - p[1]) <= tol and \
                                abs(q[2] - p[2]) <= tol:
                            return True
        return False

    firsts = [q for q in b if abs(_norm(q) - r1) <= tol]
    seconds = [q for q in b if abs(_norm(q) - r2) <= tol]
    for b1 in firsts:
        for b2 in seconds:
            if abs(_dot(b1, b2) - d12) > 2 * tol * (r1 + r2) or \
                    _norm(_cross(b2, b1)) / r1 <= tol:
                continue
            fb = _frame(b1, b2)
            if all(found(tuple(l[0] * fb[0][k] + l[1] * fb[1][k] + l[2] * fb[2][k]
                               for k in range(3))) for l in local):
                return True
    return False


def same_part(a, b, tol=SAME):
    """Are two parts (Part) the same print: same volume, area and shape,
    moved or turned? A mirrored part is not the same."""
    try:
        if a.native == b.native:
            return True               # copies of one component: the same body
    except Exception:
        pass
    if a.counts and b.counts and a.counts != b.counts:
        return False
    if abs(a.volume - b.volume) > 1e-4 * max(a.volume, 1.0) or \
            abs(a.area - b.area) > 1e-4 * max(a.area, 1.0):
        return False
    return same_points(a.points, b.points, tol)


def group_parts(parts):
    """Indices of the parts, grouped by identical parts, in pick order."""
    groups = []
    for i, p in enumerate(parts):
        for g in groups:
            if same_part(parts[g[0]], p):
                g.append(i)
                break
        else:
            groups.append([i])
    return groups


# -- export -----------------------------------------------------------------------
def export_part(em, body, path, fmt, quality, scale=None):
    """Write one part with Fusion's own mesher (its quality, its watertight
    meshes). For STL, returns the scale to millimetres: found on the first
    file (``scale`` None) and then only applied, as every file of a design
    comes out in the same units."""
    F = adsk.fusion
    refine = {'high': F.MeshRefinementSettings.MeshRefinementHigh,
              'medium': F.MeshRefinementSettings.MeshRefinementMedium,
              'low': F.MeshRefinementSettings.MeshRefinementLow}[quality]
    if fmt == '3mf':
        opts = em.createC3MFExportOptions(body, path)
    else:
        opts = em.createSTLExportOptions(body, path)
        opts.isBinaryFormat = True
    opts.meshRefinement = refine
    if not em.execute(opts):
        raise RuntimeError('Fusion could not export it')
    if fmt != 'stl':
        return scale
    if scale is None:
        bb = body.boundingBox
        size = sorted(abs(getattr(bb.maxPoint, c) - getattr(bb.minPoint, c)) * 10.0
                      for c in 'xyz')
        return stl_to_mm(path, size)
    if scale != 1.0:
        scale_stl(path, scale)
    return scale


# STL has no units: slicers read millimetres. Fusion writes the design's
# units, so a design in inches would print 25.4 times too small.
UNIT_STEPS = (10.0, 25.4, 304.8, 1000.0, 0.1, 1 / 25.4, 1 / 304.8, 0.001)
RECORD = struct.Struct('<12fH')          # one triangle of a binary STL: 50 bytes


def _records(data):
    """The triangles of a binary STL (bytes), or None if it is not one."""
    if len(data) < 84:
        return None
    n = struct.unpack_from('<I', data, 80)[0]
    if n == 0 or len(data) < 84 + RECORD.size * n:
        return None
    return n, memoryview(data)[84:84 + RECORD.size * n]


def _column(body, n, off):
    """One float of every triangle (at byte ``off`` of its record), read
    without a Python loop: four strided byte slices put side by side."""
    raw = bytearray(4 * n)
    for j in range(4):
        raw[j::4] = body[off + j::RECORD.size]
    vals = array.array('f')
    vals.frombytes(bytes(raw))
    if sys.byteorder != 'little':
        vals.byteswap()
    return vals


def stl_to_mm(path, size_mm):
    """Scale a binary STL to millimetres if it is in other units, comparing
    its size with the body's (``size_mm``, sorted). Returns the scale."""
    with open(path, 'rb') as f:
        data = f.read()
    rec = _records(data)
    if rec is None:
        return 1.0                   # not binary: leave it
    n, body = rec
    lo, hi = [], []
    for c in range(3):
        vals = [_column(body, n, 12 + 4 * (3 * k + c)) for k in range(3)]
        lo.append(min(min(v) for v in vals))
        hi.append(max(max(v) for v in vals))
    got = sorted(h - l for h, l in zip(hi, lo))
    big = max(size_mm)
    if big <= 0 or got[-1] <= 0:
        return 1.0
    ratio = big / got[-1]
    if 0.67 < ratio < 1.5:
        return 1.0                   # already millimetres
    scale = min(UNIT_STEPS, key=lambda s: abs(math.log(s / ratio)))
    if abs(math.log(scale / ratio)) > 0.2:
        return 1.0                   # not a units mix-up: leave it
    scale_stl(path, scale, data)
    return scale


def scale_stl(path, scale, data=None):
    """Multiply every corner of a binary STL by ``scale``."""
    if data is None:
        with open(path, 'rb') as f:
            data = f.read()
    rec = _records(data)
    if rec is None:
        return
    out = [bytes(data[:84])]
    for t in RECORD.iter_unpack(rec[1]):
        out.append(RECORD.pack(t[0], t[1], t[2], t[3] * scale, t[4] * scale, t[5] * scale,
                               t[6] * scale, t[7] * scale, t[8] * scale, t[9] * scale,
                               t[10] * scale, t[11] * scale, t[12]))
    with open(path, 'wb') as f:
        f.write(b''.join(out))


def open_folder(folder):
    try:
        if sys.platform.startswith('win'):
            os.startfile(folder)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', folder])
    except Exception:
        pass


tool = Export3DTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
