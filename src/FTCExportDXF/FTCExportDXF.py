"""FTC DXF Export (Fusion 360 add-in).

Pick any number of plates (bodies) and export the outline of each, its
biggest flat face with every hole in it, as its own DXF file, all into one
folder: ready for the CNC router or laser. File names come from the bodies
(or their components), with the plate thickness added so the files can be
sorted by sheet.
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
    DEFAULTS = {'folder': '', 'thickness_in_name': True, 'open_folder': True}

    def build_inputs(self, inputs, d):
        sel = inputs.addSelectionInput('bodies', 'Plates', 'Pick the plates to export')
        sel.addSelectionFilter('SolidBodies')
        sel.setSelectionLimits(1, 0)
        sel.tooltip = ('Click every plate to export (window-select works too). Each one becomes a '
                       'DXF of its biggest flat face, holes included.')
        folder = inputs.addStringValueInput('folder', 'Folder', d['folder'] or _default_folder())
        folder.tooltip = 'Where the DXF files go. Made if it does not exist.'
        inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
        self.check(inputs, 'thickness_in_name', 'Thickness in file name', d['thickness_in_name'],
                   'Adds the plate thickness, e.g. "Side plate - 4 mm.dxf", so the files can be '
                   'grouped by sheet.')
        self.check(inputs, 'open_folder', 'Open the folder when done', d['open_folder'])

    def read(self, inputs):
        sel = inputs.itemById('bodies')
        d = {'bodies': [sel.selection(i).entity for i in range(sel.selectionCount)],
             'folder': inputs.itemById('folder').value.strip(),
             'thickness_in_name': inputs.itemById('thickness_in_name').value,
             'open_folder': inputs.itemById('open_folder').value,
             'preview': False}            # nothing to preview: OK does the export
        return d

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
        return ''

    def info(self, d):
        if not d['bodies']:
            return 'Pick the plates to export.'
        names = file_names(d['bodies'], d['thickness_in_name'])
        lines = ['<b>%d DXF file%s</b> into %s:' % (len(names), '' if len(names) == 1 else 's',
                                                   d['folder'] or '(no folder)')]
        shown = names[:12]
        lines.extend(shown)
        if len(names) > len(shown):
            lines.append('... and %d more' % (len(names) - len(shown)))
        return '<br>'.join(lines)

    def make(self, design, d):
        folder = d['folder']
        os.makedirs(folder, exist_ok=True)
        names = file_names(d['bodies'], d['thickness_in_name'])
        done, failed = [], []
        units = design.fusionUnitsManager
        old_units = units.distanceDisplayUnits
        try:
            # DXF files carry the design's units: write them in millimetres
            units.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        except Exception:
            pass
        try:
            for body, name in zip(d['bodies'], names):
                try:
                    export_face(design, plate_faces(body), os.path.join(folder, name))
                    done.append(name)
                except Exception:
                    failed.append('%s: %s' % (name, traceback.format_exc().strip().splitlines()[-1]))
        finally:
            try:
                units.distanceDisplayUnits = old_units
            except Exception:
                pass
        msg = 'Exported %d DXF file%s to\n%s' % (len(done), '' if len(done) == 1 else 's', folder)
        if failed:
            msg += '\n\nCould not export:\n' + '\n'.join(failed)
        self.ui.messageBox(msg, self.NAME)
        if d['open_folder'] and done:
            open_folder(folder)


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
    a plate whose holes and pockets go right through)."""
    area = sum(f.area for f in plate_faces(body))
    if area <= 0:
        return None
    return body.volume / area * 10.0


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


def file_names(bodies, with_thickness=True):
    """One file name per body, all different."""
    out, seen = [], {}
    for b in bodies:
        base = label(b)
        t = thickness_mm(b) if with_thickness else None
        if t:
            # (+ a hair: 1/8 in = 3.175 mm reads 3.18, not 3.17)
            base += ' - %s mm' % ('%.2f' % (t + 1e-6)).rstrip('0').rstrip('.')
        base = safe(base)
        n = seen.get(base.lower(), 0) + 1
        seen[base.lower()] = n
        out.append('%s%s.dxf' % (base, '' if n == 1 else ' (%d)' % n))
    return out


def safe(name):
    """A file name every system accepts."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    return name or 'Plate'


def export_face(design, faces, path):
    """Sketch on the plate's side (``faces``, from plate_faces), every edge
    round it in the sketch, saved as DXF; the sketch is deleted again.

    Each edge is projected on its own: what Fusion projects by itself when
    a sketch is made on a face (only that face's edges, and only with that
    preference on) is cleared first, so no pocket is missed and none is in
    the file twice."""
    root = design.rootComponent
    sk = root.sketches.add(faces[0])
    try:
        sk.isComputeDeferred = True
        curves = sk.sketchCurves
        for i in range(curves.count - 1, -1, -1):
            try:
                curves.item(i).deleteMe()
            except Exception:
                pass
        for e in plate_edges(faces):
            sk.project(e)
        # projected curves are linked to the body: unlink them so they are
        # ordinary lines and arcs in the file
        curves = sk.sketchCurves
        for i in range(curves.count):
            try:
                curves.item(i).isReference = False
            except Exception:
                pass
        close_gaps(sk)
        sk.isComputeDeferred = False
        if not sk.saveAsDXF(path):
            raise RuntimeError('Fusion could not write the file')
    finally:
        sk.deleteMe()


def close_gaps(sk, tol=0.002):
    """Join curve ends that are a hair apart (up to ``tol`` cm, 0.02 mm).

    A plate cut by a tool whose arcs were slightly off has edges that do not
    quite meet; projected, they leave pockets open by a few microns, which a
    CNC program or a sketch profile does not take as closed. Returns the
    number of ends joined."""
    ends = []
    curves = sk.sketchCurves
    for i in range(curves.count):
        c = curves.item(i)
        for attr in ('startSketchPoint', 'endSketchPoint'):
            try:
                sp = getattr(c, attr)
                g = sp.geometry
            except Exception:
                continue
            ends.append((i, sp, g.x, g.y))
    grid = {}
    for k, e in enumerate(ends):
        grid.setdefault((int(e[2] // tol), int(e[3] // tol)), []).append(k)
    joined, gone = 0, set()
    for k, (ci, sp, x, y) in enumerate(ends):
        if k in gone:
            continue
        gx, gy = int(x // tol), int(y // tol)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for m in grid.get((gx + dx, gy + dy), ()):
                    if m <= k or m in gone or ends[m][0] == ci:
                        continue
                    d = math.hypot(ends[m][2] - x, ends[m][3] - y)
                    if 1e-9 < d <= tol:
                        try:
                            if sp.merge(ends[m][1]):
                                gone.add(m)
                                joined += 1
                        except Exception:
                            pass
    return joined


def open_folder(folder):
    try:
        if sys.platform.startswith('win'):
            os.startfile(folder)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', folder])
    except Exception:
        pass


tool = ExportTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
