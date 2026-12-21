"""Auto Pocket - automatic lightening pockets for flat plates (Fusion 360 add-in).

Select the flat face of a plate (or the plate body), pick a pattern and the
rib / border / hole-boss sizes, and the add-in draws a sketch of filleted
pockets and cuts them through the plate.
"""

import json
import math
import os
import random
import sys
import tempfile
import time
import traceback

import adsk.core
import adsk.fusion

from .pocketing import engine, patterns
from . import fusion_bridge as bridge

CMD_ID = 'AutoPocketCmd'
CMD_NAME = 'Auto Pocket'
CMD_TIP = ('Automatically pocket a flat plate to make it lighter while keeping '
           'ribs, borders and material around holes.')
PANEL_IDS = ['SolidModifyPanel']
WORKSPACE_ID = 'FusionSolidEnvironment'

HERE = os.path.dirname(os.path.abspath(__file__))
RESOURCES = os.path.join(HERE, 'resources')
MAC = sys.platform == 'darwin'


def _data_dir():
    """Where settings and logs go: next to the add-in, or, where that folder
    can't be written (a Mac keeps Fusion out of Downloads, Desktop and
    Documents unless allowed), a folder of the user's own."""
    try:
        probe = os.path.join(HERE, '.write_test')
        with open(probe, 'w') as f:
            f.write('ok')
        os.remove(probe)
        return HERE
    except Exception:
        pass
    home = os.path.expanduser('~')
    base = (os.path.join(home, 'Library', 'Application Support') if MAC else
            os.environ.get('APPDATA') or tempfile.gettempdir())
    folder = os.path.join(base, 'FTC Toolkit', 'Auto Pocket')
    try:
        os.makedirs(folder, exist_ok=True)
        return folder
    except Exception:
        return tempfile.gettempdir()


DATA = _data_dir()
SETTINGS_FILE = os.path.join(DATA, 'settings.json')
SETTINGS_VERSION = 3
LOG_FILE = os.path.join(DATA, 'last_run.log')
# the plate and settings of the last run, to reproduce a problem outside Fusion
CASE_FILE = os.path.join(DATA, 'last_plate.json')

OPERATIONS = [
    ('through', 'Cut through plate (fastest)'),
    ('depth', 'Cut to depth'),
    ('sketch', 'Sketch only (pocket outlines)'),
]

MIRROR_HOLES = [
    ('', 'No'),
    ('one', 'Yes, with the fewest new holes'),
    ('other', 'Yes, across the other line'),
    ('both', 'Yes, across both lines'),
]

# id, label, default (cm), tooltip
LENGTH_INPUTS = [
    ('size', 'Pocket size', 2.5,
     'Approximate size of one pocket (cell spacing). Smaller = more, smaller pockets.'),
    ('rib', 'Rib width', 0.3,
     'Width of the ribs left between neighbouring pockets.'),
    ('border', 'Edge frame width', 0.4,
     'Width of the solid frame that runs parallel to the plate outline, the '
     'same everywhere. Set it independently of the rib width (e.g. wider).'),
    ('boss', 'Material around holes', 0.3,
     'Ring of material kept around every bolt hole and keep-out region. '
     'Big holes (from the hub diameter up, e.g. bearings) get a ring as wide '
     'as the ribs instead.'),
    ('corner_radius', 'Corner radius', 0.16,
     'Fillet on every pocket corner. Use at least your end mill radius '
     '(1/8" bit = 1.6 mm).'),
    ('min_pocket', 'Min pocket width', 0.5,
     'Pockets narrower than this are left solid (tool must fit).'),
]

DEFAULTS = {
    'style': 'truss', 'angle': 0.0, 'anchor': True, 'hub_dia': 0.6, 'fill': True,
    'seed': 1, 'randomness': 0.6, 'relax': 2, 'rib_angle': 35, 'symmetry': True,
    'mirror_holes': '',
    'operation': 'through', 'depth': 0.15, 'preview': True,
}
for _id, _label, _val, _tip in LENGTH_INPUTS:
    DEFAULTS[_id] = _val

_app = None
_ui = None
_handlers = []


# ---------------------------------------------------------------------------
# settings persistence
# ---------------------------------------------------------------------------

def load_settings():
    data = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, 'r') as f:
            saved = json.load(f)
        if saved.get('settings_version', 1) < SETTINGS_VERSION:
            # the operation's default changed: cutting is now the fastest
            saved.pop('operation', None)
        for k, v in saved.items():
            if k in data:
                data[k] = v
    except Exception:
        pass
    return data


def save_settings(data):
    try:
        data = dict(data, settings_version=SETTINGS_VERSION)
        with open(SETTINGS_FILE, 'w') as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# dialog
# ---------------------------------------------------------------------------

def _units_mgr():
    design = adsk.fusion.Design.cast(_app.activeProduct)
    return design.unitsManager if design else None


def _length_expr(cm):
    um = _units_mgr()
    if um:
        return um.formatInternalValue(cm, um.defaultLengthUnits, True)
    return '%g mm' % (cm * 10)


def build_inputs(inputs, d):
    sel = inputs.addSelectionInput('plate', 'Plate',
                                   'Select the flat face of the plate (or the plate body)')
    sel.addSelectionFilter('PlanarFaces')
    sel.addSelectionFilter('SolidBodies')
    sel.setSelectionLimits(1, 1)

    dd = inputs.addDropDownCommandInput('style', 'Pattern', adsk.core.DropDownStyles.TextListDropDownStyle)
    for key, label in patterns.STYLES:
        dd.listItems.add(label, key == d['style'], '')
    dd.tooltip = 'Shape of the pockets'

    g = inputs.addGroupCommandInput('g_geo', 'Ribs and pockets')
    g.isExpanded = True
    for key, label, _default, tip in LENGTH_INPUTS:
        vi = g.children.addValueInput(key, label, _units_mgr().defaultLengthUnits if _units_mgr() else 'mm',
                                      adsk.core.ValueInput.createByString(_length_expr(d[key])))
        vi.tooltip = tip

    g2 = inputs.addGroupCommandInput('g_pat', 'Pattern options')
    g2.isExpanded = True
    ang = g2.children.addValueInput('angle', 'Pattern angle', 'deg',
                                    adsk.core.ValueInput.createByString('%g deg' % math.degrees(d['angle'])))
    ang.tooltip = 'Rotate the pattern.'
    btn = g2.children.addBoolValueInput('randomize', 'Randomize pattern', False,
                                        os.path.join(RESOURCES, 'randomize'), False)
    try:
        btn.text = '  Randomize'
    except Exception:
        pass
    btn.tooltip = 'Try a new random layout (new seed, and a new angle for regular patterns).'
    b = g2.children.addBoolValueInput('anchor', 'Ribs meet in hole centres', True, '', bool(d['anchor']))
    b.tooltip = ('Ribs converge in the centre of every big hole (e.g. a 14 mm bearing), '
                 'like spokes, so the load goes straight from hole to hole.')
    vi = g2.children.addValueInput('hub_dia', 'for holes from \u00d8',
                                   _units_mgr().defaultLengthUnits if _units_mgr() else 'mm',
                                   adsk.core.ValueInput.createByString(_length_expr(d['hub_dia'])))
    vi.tooltip = 'Holes at least this big get ribs meeting in their centre. Smaller (bolt) holes just get a ring.'
    b = g2.children.addBoolValueInput('fill', 'No solid blocks', True, '', bool(d['fill']))
    b.tooltip = ('Merge pockets that would be too small or cut up, so no solid areas wider '
                 'than a rib are left (apart from the edge frame and the rings around holes). '
                 'Where needed, pockets narrower than Min pocket width are still cut, down to '
                 'the tool diameter (2 x corner radius).')
    sp = g2.children.addIntegerSpinnerCommandInput('seed', 'Random seed', 0, 9999, 1, int(d['seed']))
    sp.tooltip = 'Change to get a different layout.'
    fs = g2.children.addFloatSpinnerCommandInput('randomness', 'Randomness', '', 0.0, 1.0, 0.1,
                                                 float(d['randomness']))
    fs.tooltip = '0 = regular honeycomb-like cells, 1 = fully irregular (Voronoi).'
    sp = g2.children.addIntegerSpinnerCommandInput('relax', 'Smoothing passes', 0, 10, 1, int(d['relax']))
    sp.tooltip = 'More passes make Voronoi / truss cells more even.'
    sp = g2.children.addIntegerSpinnerCommandInput('rib_angle', 'Min angle between ribs (\u00b0)',
                                                   0, 60, 5, int(d['rib_angle']))
    sp.tooltip = ('Ribs that would meet at a node at a smaller angle are left out: the fillets '
                  'of the thin pocket between them would fill the node with solid material. '
                  '0 = keep every rib.')
    b = g2.children.addBoolValueInput('symmetry', 'Symmetric pattern on symmetric parts', True, '',
                                      bool(d['symmetry']))
    b.tooltip = ('When the outline and the holes are mirror symmetric (about one line, or two '
                 'like a rectangle with holes in its corners), the pattern is worked out on one '
                 'side and mirrored, so the pockets are symmetric too. Truss also mirrors the '
                 'ribs around holes that are symmetric on their own.')
    dd = g2.children.addDropDownCommandInput('mirror_holes', 'Mirror the holes',
                                             adsk.core.DropDownStyles.TextListDropDownStyle)
    for key, label in MIRROR_HOLES:
        dd.listItems.add(label, key == d['mirror_holes'], '')
    dd.tooltip = 'For a plate with a symmetric outline whose holes are not symmetric.'
    dd.tooltipDescription = (
        'Holes with no mirror image on the other side get one, cut through the plate '
        'together with the pockets (blue in the preview), so the whole part and its '
        'pattern are symmetric. A rectangle has two mirror lines: use the one that needs '
        'the fewest new holes, the other one, or both.')

    g3 = inputs.addGroupCommandInput('g_ko', 'Keep-out regions (optional)')
    g3.isExpanded = False
    ko = g3.children.addSelectionInput('keepout', 'Keep solid',
                                       'Sketch profiles or closed sketch curves that must stay solid')
    ko.addSelectionFilter('Profiles')
    ko.addSelectionFilter('SketchCurves')
    ko.setSelectionLimits(0, 0)
    ko.tooltip = ('Areas that must not be pocketed (motor bodies, standoffs, wire pass-throughs...). '
                  'They get the same material ring as holes.')

    g4 = inputs.addGroupCommandInput('g_out', 'Output')
    g4.isExpanded = True
    op = g4.children.addDropDownCommandInput('operation', 'Operation',
                                             adsk.core.DropDownStyles.TextListDropDownStyle)
    for key, label in OPERATIONS:
        op.listItems.add(label, key == d['operation'], '')
    op.tooltip = 'Cutting is the fastest: no sketch is needed.'
    op.tooltipDescription = (
        'Cut: every pocket is built as one solid in memory and cut from the plate '
        'with a single Combine, with no sketch at all. Sketch only: draws the '
        'pocket outlines in several small sketches, to edit them or cut them '
        'yourself (Extrude, select every pocket profile, Cut); slower on big plates.')
    g4.children.addValueInput('depth', 'Pocket depth',
                              _units_mgr().defaultLengthUnits if _units_mgr() else 'mm',
                              adsk.core.ValueInput.createByString(_length_expr(d['depth'])))
    g4.children.addBoolValueInput('preview', 'Live preview', True, '', bool(d['preview']))

    info = inputs.addTextBoxCommandInput('info', '', 'Select the plate face.', 5, True)
    info.isFullWidth = True
    update_visibility(inputs)


def _dd_key(inp, options):
    item = inp.selectedItem
    if item is None:
        return options[0][0]
    for key, label in options:
        if label == item.name:
            return key
    return options[0][0]


def read_inputs(inputs):
    d = {}
    d['style'] = _dd_key(inputs.itemById('style'), patterns.STYLES)
    for key, _l, _d, _t in LENGTH_INPUTS:
        d[key] = inputs.itemById(key).value
    d['angle'] = inputs.itemById('angle').value
    d['anchor'] = inputs.itemById('anchor').value
    d['hub_dia'] = inputs.itemById('hub_dia').value
    d['fill'] = inputs.itemById('fill').value
    d['seed'] = inputs.itemById('seed').value
    d['randomness'] = inputs.itemById('randomness').value
    d['relax'] = inputs.itemById('relax').value
    d['rib_angle'] = inputs.itemById('rib_angle').value
    d['symmetry'] = inputs.itemById('symmetry').value
    d['mirror_holes'] = _dd_key(inputs.itemById('mirror_holes'), MIRROR_HOLES)
    d['operation'] = _dd_key(inputs.itemById('operation'), OPERATIONS)
    d['depth'] = inputs.itemById('depth').value
    d['preview'] = inputs.itemById('preview').value
    return d


def to_settings(d):
    return engine.Settings(style=d['style'], size=d['size'], rib=d['rib'], border=d['border'],
                           boss=d['boss'], corner_radius=d['corner_radius'],
                           min_pocket=d['min_pocket'], angle=d['angle'], anchor=d['anchor'],
                           hub_min_r=d['hub_dia'] * 0.5 - 1e-6, fill=d['fill'],
                           seed=d['seed'], randomness=d['randomness'],
                           relax=d['relax'], rib_angle=float(d['rib_angle']),
                           symmetry=bool(d['symmetry']), mirror_holes=d['mirror_holes'])


def update_visibility(inputs):
    style = _dd_key(inputs.itemById('style'), patterns.STYLES)
    organic = style in ('voronoi', 'truss')
    inputs.itemById('hub_dia').isVisible = inputs.itemById('anchor').value
    inputs.itemById('relax').isVisible = organic
    inputs.itemById('randomness').isVisible = style == 'voronoi'
    inputs.itemById('angle').isVisible = style not in ('truss',)
    inputs.itemById('rib_angle').isVisible = style == 'truss'
    inputs.itemById('mirror_holes').isVisible = inputs.itemById('symmetry').value
    op = _dd_key(inputs.itemById('operation'), OPERATIONS)
    inputs.itemById('depth').isVisible = op == 'depth'


def selections(inputs):
    plate = inputs.itemById('plate')
    face = bridge.plate_face_from_selection(plate.selection(0).entity) if plate.selectionCount else None
    ko = inputs.itemById('keepout')
    kos = [ko.selection(i).entity for i in range(ko.selectionCount)]
    return face, kos


def validate(inputs):
    d = read_inputs(inputs)
    face, _ = selections(inputs)
    if face is None:
        return False, 'Select the flat face of a plate.'
    if d['rib'] <= 0:
        return False, 'Rib width must be greater than zero.'
    if d['size'] <= d['rib'] + 2 * d['corner_radius']:
        return False, 'Pocket size must be larger than rib width + 2 x corner radius.'
    if d['border'] < 0 or d['boss'] < 0 or d['corner_radius'] < 0 or d['min_pocket'] < 0:
        return False, 'Sizes cannot be negative.'
    if d['min_pocket'] < 2 * d['corner_radius']:
        return False, 'Min pocket width must be at least 2 x corner radius (the tool must fit).'
    if d['operation'] == 'depth' and d['depth'] <= 0:
        return False, 'Pocket depth must be greater than zero.'
    return True, ''


def execute(inputs, final):
    d = read_inputs(inputs)
    face, kos = selections(inputs)
    settings = to_settings(d)
    label = dict(patterns.STYLES)[d['style']].split(' (')[0]
    name = 'Auto Pocket - %s' % label
    design = adsk.fusion.Design.cast(_app.activeProduct)
    job = bridge.Job(face, kos, settings, CASE_FILE)
    res = job.res
    info = inputs.itemById('info')
    if info:
        info.formattedText = bridge.describe(res)
    if not final:
        bridge.show_preview(design, job)
        return res

    bridge.clear_preview()
    save_settings(d)
    if res.warnings:
        _ui.messageBox('\n'.join(res.warnings), CMD_NAME)
        return res
    if not res.pockets:
        _ui.messageBox('No pockets fit on this plate with the current settings.\n'
                       'Try a smaller pocket size, rib width, border or hole margin.', CMD_NAME)
        return res
    log = RunLog(res, d)
    progress = Progress()
    try:
        sketches, features, failed = bridge.run(job, d['operation'], d['depth'], name,
                                                progress=progress, log=log.line)
        log.line('Grouping in the timeline')
        bridge.group_timeline(design, sketches, features, name)
    except bridge.Cancelled:
        progress.hide()
        log.line('Stopped by the user: everything made was removed')
        _ui.messageBox('Stopped. Nothing was added to the design.', CMD_NAME)
        return res
    except Exception:
        log.line('Failed:\n' + traceback.format_exc())
        raise
    finally:
        progress.hide()
    log.done()
    try:
        engine.dump_case(CASE_FILE, job.outer, job.holes, job.keepouts, job.settings, res)
    except Exception:
        pass
    problems = []
    if failed and not sketches:
        problems.append('%d of %d pockets could not be made and were left out.'
                        % (failed, len(res.pockets)))
    elif failed:
        problems.append('%d of %d pockets could not be drawn as closed outlines. '
                        'Check the sketch before cutting.' % (failed, len(res.pockets)))
    if d['operation'] != 'sketch' and not features:
        problems.append('The sketch was created but Fusion refused the cut. You can '
                        'select the pocket profiles in the sketch and Extrude > Cut them.')
    if problems:
        _ui.messageBox('\n\n'.join(problems), CMD_NAME)
    return res


class Progress(object):
    """Fusion's progress dialog, with a Stop button.

    Not on a Mac: there, letting Fusion handle its events (``adsk.doEvents``)
    while the command runs, which the dialog needs to be redrawn and to see
    Stop, can stop the cut half way; the cut runs without the dialog. A Stop
    reported before the user could press it is ignored, too."""

    def __init__(self, enabled=None):
        self.pd = None
        self.shown = False
        self.trust_stop = True
        if enabled is None:
            enabled = not MAC
        if not enabled:
            return
        try:
            pd = _ui.createProgressDialog()
            pd.isCancelButtonShown = True
            pd.cancelButtonText = 'Stop'
            pd.isBackgroundTranslucent = False
            self.pd = pd
        except Exception:
            self.pd = None

    def __call__(self, text, value, maximum):
        """Show a step; False once the user pressed Stop."""
        if self.pd is None:
            return True
        try:
            first = not self.shown
            if first:
                self.pd.show(CMD_NAME, text, 0, max(1, maximum), 0)
                self.shown = True
            else:
                self.pd.maximumValue = max(1, maximum)
                self.pd.message = text
            self.pd.progressValue = min(value, max(1, maximum))
            adsk.doEvents()
            stop = bool(self.pd.wasCancelled)
            if first and stop:
                # "cancelled" before anyone could press Stop: this Fusion
                # reports it wrongly; never stop on it
                self.trust_stop = False
            return not (stop and self.trust_stop)
        except Exception:
            return True

    def hide(self):
        if self.pd is not None and self.shown:
            try:
                self.pd.hide()
            except Exception:
                pass
            self.shown = False


class RunLog(object):
    """last_run.log, written line by line as each step starts: if Fusion
    hangs on a step, the file shows which one."""

    def __init__(self, res, d):
        self.t0 = time.time()
        self.write('w', 'Auto Pocket run\npockets: %d\noperation: %s\nengine: %.2f s\n\n' % (
            len(res.pockets), d['operation'], res.seconds))

    def write(self, mode, text):
        try:
            with open(LOG_FILE, mode) as f:
                f.write(text)
        except Exception:
            pass

    def line(self, text):
        self.write('a', '%7.2f s  %s\n' % (time.time() - self.t0, text))

    def done(self):
        st = getattr(bridge.run, 'last_stats', {})
        self.line('Done')
        self.write('a', '\nmethod: %s\nsketches: %s (SVG import: %s, curve by curve: %s)\n'
                        'closed profiles: %s\ndrawing: %.2f s\ncut: %.2f s\n' % (
                            st.get('method'), st.get('sketches'), st.get('svg_groups'),
                            st.get('api_groups'), st.get('profiles'), st.get('draw_s', 0.0),
                            st.get('cut_s', 0.0)))


# ---------------------------------------------------------------------------
# event handlers
# ---------------------------------------------------------------------------

class CreatedHandler(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = args.command
            cmd.isExecutedWhenPreEmpted = False
            cmd.okButtonText = 'Pocket'
            build_inputs(cmd.commandInputs, load_settings())
            for event, handler in ((cmd.execute, ExecuteHandler()),
                                   (cmd.executePreview, PreviewHandler()),
                                   (cmd.inputChanged, InputChangedHandler()),
                                   (cmd.validateInputs, ValidateHandler()),
                                   (cmd.destroy, DestroyHandler())):
                event.add(handler)
                _handlers.append(handler)
        except Exception:
            _ui.messageBox('Auto Pocket failed to start:\n' + traceback.format_exc())


class ExecuteHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            execute(args.command.commandInputs, True)
        except Exception:
            args.executeFailed = True
            args.executeFailedMessage = 'Auto Pocket failed.'
            _ui.messageBox('Auto Pocket failed:\n%s\nThe steps are in %s - please send that '
                           'file and %s.' % (traceback.format_exc(), LOG_FILE,
                                             os.path.basename(CASE_FILE)))


class PreviewHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        inputs = args.command.commandInputs
        try:
            if not inputs.itemById('preview').value:
                return
            ok, _msg = validate(inputs)
            if not ok:
                return
            execute(inputs, False)
        except Exception as e:
            bridge.clear_preview()
            info = inputs.itemById('info')
            if info:
                info.formattedText = '<b>Preview failed:</b> %s: %s' % (type(e).__name__, e)
            try:
                with open(LOG_FILE, 'w') as f:
                    f.write(traceback.format_exc())
            except Exception:
                pass


def randomize(inputs):
    seed = inputs.itemById('seed')
    seed.value = random.randint(0, 9999)
    style = _dd_key(inputs.itemById('style'), patterns.STYLES)
    period = {'triangles': 60.0, 'hexagons': 60.0, 'pentagons': 90.0}.get(style)
    if period:
        inputs.itemById('angle').value = math.radians(random.uniform(0.0, period))


class InputChangedHandler(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            # args.inputs is only the group holding the changed input
            inputs = args.input.parentCommand.commandInputs
            update_visibility(inputs)
            if args.input.id == 'randomize':
                randomize(inputs)
            if args.input.id in ('plate',):
                face, _ = selections(inputs)
                plate = inputs.itemById('plate')
                if plate.selectionCount and face is None:
                    inputs.itemById('info').formattedText = \
                        '<b>That selection has no flat face.</b> Pick a planar face or a plate body.'
        except Exception:
            pass


class ValidateHandler(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            inputs = args.firingEvent.sender.commandInputs
            ok, msg = validate(inputs)
            args.areInputsValid = ok
            info = inputs.itemById('info')
            if not ok and info:
                info.formattedText = msg
        except Exception:
            args.areInputsValid = False


class DestroyHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        bridge.clear_preview()


# ---------------------------------------------------------------------------
# add-in lifecycle
# ---------------------------------------------------------------------------

def run(context):
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface
        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()
        cmd_def = _ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_TIP, RESOURCES)
        clip = os.path.join(RESOURCES, 'toolclip.png')
        if os.path.exists(clip):
            cmd_def.toolClipFilename = clip
        handler = CreatedHandler()
        cmd_def.commandCreated.add(handler)
        _handlers.append(handler)

        ws = _ui.workspaces.itemById(WORKSPACE_ID)
        for pid in PANEL_IDS:
            panel = ws.toolbarPanels.itemById(pid) if ws else None
            if panel and not panel.controls.itemById(CMD_ID):
                ctrl = panel.controls.addCommand(cmd_def)
                try:
                    ctrl.isPromoted = True
                    ctrl.isPromotedByDefault = True
                except Exception:
                    pass
    except Exception:
        if _ui:
            _ui.messageBox('Auto Pocket failed to load:\n' + traceback.format_exc())


def stop(context):
    try:
        ws = _ui.workspaces.itemById(WORKSPACE_ID)
        for pid in PANEL_IDS:
            panel = ws.toolbarPanels.itemById(pid) if ws else None
            ctrl = panel.controls.itemById(CMD_ID) if panel else None
            if ctrl:
                ctrl.deleteMe()
        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()
        _handlers.clear()
    except Exception:
        if _ui:
            _ui.messageBox('Auto Pocket failed to unload:\n' + traceback.format_exc())
