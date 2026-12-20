"""FTC Export (Fusion 360 add-in).

One tool for every file a robot's parts are made from. Pick first what to
export, then the parts:

* **DXF** (plates for the CNC router or laser): one DXF per plate, its flat
  face with every hole, optionally nested on sheets. See dxf.py.
* **3D print** (STL or 3MF for the slicer): one file per part. See
  print3d.py.

Either way, identical parts go in one file with how many to make in its
name, the files can be named after the parts or numbered from a name you
type, and everything goes into one folder (one for DXF, one for 3D print,
each remembered).

While picking, the parts already picked can be hidden, so the rest is
easier to see and click; they come back when the dialog closes. A part
picked by mistake is dropped with Undo last pick (or Ctrl+Z, Cmd+Z on a
Mac), the last one first.

This file is only the dialog: dxf.py and print3d.py do the work, each
exactly as when they were tools of their own.
"""

import os

import adsk.core

from .ftccad import addin
from . import dxf as DXF
from . import print3d as P3D

HERE = os.path.dirname(os.path.abspath(__file__))

KINDS = [('dxf', 'DXF: plates for the CNC'), ('3d', '3D print: STL or 3MF')]
DXF_ONLY = ('thickness_in_name', 'nest', 'g_nest')
P3D_ONLY = ('format', 'quality')


def _default_folder(kind):
    return DXF._default_folder() if kind == 'dxf' else P3D._default_folder()


class ExportTool(addin.Tool):
    CMD_ID = 'FTCExportCmd'
    NAME = 'FTC Export'
    TIP = ('Export many plates or parts at once, into one folder: DXF files for the CNC (one per '
           'plate, optionally nested on sheets) or STL / 3MF files for 3D printing. Identical '
           'parts go in one file, with how many to make in its name.')
    OK_TEXT = 'Export'
    DEFAULTS = {'kind': 'dxf', 'folder_dxf': '', 'folder_3d': '',
                'merge_same': True, 'open_folder': True, 'hide_picked': False,
                # DXF
                'thickness_in_name': True, 'nest': False, 'sheet_w': 600.0, 'sheet_h': 400.0,
                'nest_gap': 5.0, 'nest_margin': 5.0,
                # 3D print
                'format': 'stl', 'quality': 'high'}

    def __init__(self, here):
        addin.Tool.__init__(self, here)
        self.parts = {'dxf': DXF.tool, '3d': P3D.tool}
        self.kind = 'dxf'
        self.folders = {}
        self.hidden = []          # what view() hid: bodies or occurrences
        self.picks = []           # the picked bodies, in pick order

    def part(self, kind=None):
        """The tool that does this kind of export, told the Fusion it runs in."""
        t = self.parts[kind or self.kind]
        t.app, t.ui, t.NAME = getattr(self, 'app', None), getattr(self, 'ui', None), self.NAME
        return t

    # -- the dialog ------------------------------------------------------------------
    def build_inputs(self, inputs, d):
        self.kind = d['kind'] if d['kind'] in self.parts else 'dxf'
        self.folders = dict((k, d.get('folder_' + k) or _default_folder(k)) for k in self.parts)
        DXF.tool.plates = {}
        P3D.tool.parts = {}
        self.picks, self.hidden = [], []
        self.choice(inputs, 'kind', 'Export', KINDS, self.kind,
                    'DXF: the flat face of each plate, for the CNC router or laser. 3D print: '
                    'each part as a mesh for the slicer.')
        sel = inputs.addSelectionInput('bodies', 'Parts', 'Pick the plates or parts to export')
        sel.addSelectionFilter('SolidBodies')
        sel.setSelectionLimits(0, 0)     # with Hide picked parts, the picks are kept here
        sel.tooltip = ('Click every plate or part to export (window-select works too). Each one '
                       'becomes a file of its own.')
        self.check(inputs, 'hide_picked', 'Hide picked parts', d['hide_picked'],
                   'Hide each part as you pick it, so the rest of the robot is easier to see and '
                   'click. They all come back when the dialog closes.')
        inputs.addBoolValueInput('unpick', 'Undo last pick', False, '', False)
        inputs.itemById('unpick').tooltip = ('Drop the part picked last (again for the one before). '
                                             'Ctrl+Z does the same (Cmd+Z on a Mac).')
        folder = inputs.addStringValueInput('folder', 'Folder', self.folders[self.kind])
        folder.tooltip = ('Where the files go. Made if it does not exist. DXF and 3D print each '
                          'remember their own.')
        inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
        name = inputs.addStringValueInput('name', 'File name', d.get('name', ''))
        name.tooltip = ('Leave empty to name the files after the parts. Type a name, e.g. '
                        '"Robot", to get "Robot 1", "Robot 2"... one number per different part.')
        # 3D print
        self.choice(inputs, 'format', 'Format', P3D.FORMATS, d['format'],
                    'STL: read by every slicer. 3MF: smaller, and it carries its units.')
        self.choice(inputs, 'quality', 'Mesh quality', P3D.QUALITY, d['quality'],
                    'How closely the triangles follow curved faces. High for gears and round '
                    'parts; Low for big, flat parts.')
        # both
        self.check(inputs, 'merge_same', 'One file for identical parts', d['merge_same'],
                   'Parts that are exactly the same go in one file, with how many to make in its '
                   'name, e.g. "Side plate - 4 mm - 2 pcs.dxf". A mirrored plate is the same DXF; '
                   'a mirrored 3D part is a different print.')
        # DXF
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
        kind = self.key_of(inputs.itemById('kind'), KINDS)
        if kind in self.parts:
            self.kind = kind
        d = self.part().read(inputs)
        d['kind'] = self.kind
        d['hide_picked'] = inputs.itemById('hide_picked').value
        # with Hide picked parts, the picks are kept here and taken out of
        # Fusion's selection (which would still draw them blue), see on_input
        if d['hide_picked']:
            for e in d['bodies']:
                if not any(e == p for p in self.picks):
                    self.picks.append(e)
        else:
            self.picks = list(d['bodies'])
        d['bodies'] = list(self.picks)
        return d

    def update_visibility(self, inputs, d):
        for id_ in DXF_ONLY:
            inputs.itemById(id_).isVisible = self.kind == 'dxf'
        for id_ in P3D_ONLY:
            inputs.itemById(id_).isVisible = self.kind == '3d'
        if self.kind == 'dxf':
            DXF.tool.update_visibility(inputs, d)

    def on_input(self, inputs, changed_id):
        sel = inputs.itemById('bodies')
        if changed_id == 'bodies':
            if inputs.itemById('hide_picked').value and sel.selectionCount:
                self.read(inputs)            # the new picks: kept here...
                sel.clearSelection()         # ...not drawn as selected: hidden (see view)
            return
        if changed_id == 'unpick':
            inputs.itemById('unpick').value = False
            self.unpick(inputs)
            return
        if changed_id == 'hide_picked':
            if inputs.itemById('hide_picked').value:
                if sel.selectionCount:       # picked so far: kept here, hidden
                    self.read(inputs)
                    sel.clearSelection()
            else:
                _select(sel, self.picks)     # shown again, as selected
            return
        if changed_id == 'kind':
            # each kind its own folder: keep the one typed for the other
            folder = inputs.itemById('folder')
            self.folders[self.kind] = folder.value.strip() or self.folders[self.kind]
            new = self.key_of(inputs.itemById('kind'), KINDS)
            if new in self.parts:
                self.kind = new
                folder.value = self.folders[new]
            return
        self.part().on_input(inputs, changed_id)

    def on_key(self, inputs, key, modifiers):
        """Ctrl+Z (Cmd+Z on a Mac): Undo last pick."""
        try:
            K = adsk.core.KeyboardModifiers
            undo = (key == adsk.core.KeyCodes.ZKeyCode and
                    modifiers & (K.CtrlKeyboardModifier | K.MetaKeyboardModifier))
        except Exception:
            return False
        return bool(undo) and self.unpick(inputs)

    def unpick(self, inputs):
        """Drop the part picked last; False if none was."""
        self.read(inputs)
        if not self.picks:
            return False
        self.picks.pop()
        if not inputs.itemById('hide_picked').value:
            _select(inputs.itemById('bodies'), self.picks)
        return True

    # -- hiding the picked parts while the dialog is open ------------------------------
    def view(self, design, d):
        """Every pick hidden, at every preview: Fusion undoes the last
        preview's changes before the next one, so they are hidden again each
        time, not only when picked. Only what this tool hid is shown again;
        a part that was hidden already stays hidden."""
        want = [t for t in (hide_target(b) for b in d['bodies']) if t is not None] \
            if d.get('hide_picked') else []
        mine = []
        for t in self.hidden:
            if any(t == w for w in want):
                mine.append(t)
            else:
                _show(t, True)               # no longer picked (or hiding turned off)
        for t in want:
            if _shown(t):
                _show(t, False)
                if not any(t == m for m in mine):
                    mine.append(t)
        self.hidden = mine

    def unview(self):
        for t in self.hidden:
            _show(t, True)
        self.hidden = []

    def validate(self, d):
        return self.part(d.get('kind')).validate(d)

    def info(self, d):
        text = self.part(d.get('kind')).info(d)
        if d.get('hide_picked') and d['bodies']:
            n = len(d['bodies'])
            text = ('<b>%d part%s picked</b>, hidden until the dialog closes (Undo last pick: '
                    'Ctrl+Z)<br>' % (n, '' if n == 1 else 's')) + text
        return text

    def make(self, design, d):
        self.part(d.get('kind')).make(design, d)

    def save(self, d):
        """The settings of both kinds: what this export didn't show is kept
        as it was."""
        kind = d.get('kind', self.kind)
        out = self.load()
        out.update((k, v) for k, v in d.items() if k in self.DEFAULTS)
        out['kind'] = kind
        if d.get('folder'):
            out['folder_' + kind] = d['folder']
        for k, folder in self.folders.items():
            if k != kind and folder:
                out['folder_' + k] = folder
        addin.Tool.save(self, out)


def _select(sel, entities):
    """Make a selection input hold exactly these entities."""
    sel.clearSelection()
    for e in entities:
        try:
            sel.addSelection(e)
        except Exception:
            pass


def hide_target(body):
    """What to hide for a picked body: its occurrence when that holds only
    this body (a copy of a part: hiding the body itself would hide every
    copy of it), otherwise the body."""
    try:
        occ = body.assemblyContext
        if occ is not None and occ.component.bRepBodies.count == 1:
            return occ
    except Exception:
        pass
    return body


def _shown(t):
    try:
        return bool(t.isLightBulbOn)
    except Exception:
        return False


def _show(t, on):
    try:
        if bool(t.isLightBulbOn) != on:
            t.isLightBulbOn = on
    except Exception:
        pass


tool = ExportTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
