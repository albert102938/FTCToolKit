"""Command plumbing shared by the FTC add-ins: the toolbar button, the dialog
events, remembering the last settings, and a live preview whose result is
kept when OK is pressed (so nothing is built twice)."""

import json
import os
import traceback

import adsk.core
import adsk.fusion

MM = 0.1


class Tool(object):
    """Subclass and fill in: CMD_ID, NAME, TIP, DEFAULTS, build_inputs,
    read, info, validate, make."""

    CMD_ID = ''
    NAME = ''
    TIP = ''
    PANEL = 'SolidCreatePanel'     # None: no toolbar button (the FTC Toolkit menu opens it)
    WORKSPACE = 'FusionSolidEnvironment'
    OK_TEXT = 'Create'
    DEFAULTS = {}

    def __init__(self, here):
        self.here = here
        self.resources = os.path.join(here, 'resources')
        self.settings_file = os.path.join(here, 'settings.json')
        self.log_file = os.path.join(here, 'last_run.log')
        self.app = None
        self.ui = None
        self.handlers = []
        self.last = None
        self.last_changed = None

    # -- to fill in ------------------------------------------------------------
    def build_inputs(self, inputs, d):
        raise NotImplementedError

    def read(self, inputs):
        raise NotImplementedError

    def info(self, d):
        return ''

    def validate(self, d):
        return ''

    def make(self, design, d):
        raise NotImplementedError

    def update_visibility(self, inputs, d):
        pass

    def on_input(self, inputs, changed_id):
        pass

    # -- helpers for build_inputs ---------------------------------------------
    @staticmethod
    def length(group, id_, label, mm, tip=''):
        v = group.addValueInput(id_, label, 'mm', adsk.core.ValueInput.createByReal(mm * MM))
        if tip:
            v.tooltip = tip
        return v

    @staticmethod
    def angle(group, id_, label, deg, tip=''):
        v = group.addValueInput(id_, label, 'deg', adsk.core.ValueInput.createByString('%g deg' % deg))
        if tip:
            v.tooltip = tip
        return v

    @staticmethod
    def integer(group, id_, label, lo, hi, val, tip=''):
        v = group.addIntegerSpinnerCommandInput(id_, label, lo, hi, 1, int(val))
        if tip:
            v.tooltip = tip
        return v

    @staticmethod
    def check(group, id_, label, val, tip=''):
        v = group.addBoolValueInput(id_, label, True, '', bool(val))
        if tip:
            v.tooltip = tip
        return v

    @staticmethod
    def choice(group, id_, label, options, key, tip=''):
        dd = group.addDropDownCommandInput(id_, label, adsk.core.DropDownStyles.TextListDropDownStyle)
        for k, text in options:
            dd.listItems.add(text, k == key, '')
        if tip:
            dd.tooltip = tip
        return dd

    @staticmethod
    def key_of(inp, options):
        item = inp.selectedItem
        if item is not None:
            for k, text in options:
                if text == item.name:
                    return k
        return options[0][0]

    @staticmethod
    def mm(inputs, id_):
        return inputs.itemById(id_).value / MM

    # -- shaft bore, mounting holes and hub (gears, pulleys, sprockets) ----------
    BORE_DEFAULTS = {'bore_preset': 'rex8', 'bore_dia': 14.0, 'bore_clear': 0.1,
                     'pattern': 'none', 'hub_dia': 0.0, 'hub_len': 0.0}

    def bore_inputs(self, inputs, d, hub=True):
        from . import bores as BO
        g = inputs.addGroupCommandInput('g_bore', 'Shaft bore and mounting' + (' and hub' if hub else ''))
        g.isExpanded = True
        c = g.children
        self.choice(c, 'bore_preset', 'Shaft', BO.SHAFT_KEYS, d['bore_preset'],
                    '8 mm REX: goBILDA\'s shaft (7 mm hex with rounded corners). '
                    'Round hole: any diameter, e.g. 14 mm for a goBILDA 8 mm bearing.')
        self.length(c, 'bore_dia', 'Hole diameter', d['bore_dia'],
                    '14 mm fits goBILDA\'s 8 mm bore flanged bearings.')
        self.length(c, 'bore_clear', 'Clearance', d['bore_clear'],
                    'Added on every side of the bore. About 0.1 mm for a 3D-printed part.')
        self.choice(c, 'pattern', 'Mounting holes', BO.PATTERN_KEYS, d['pattern'],
                    'goBILDA 16 mm square pattern: 4 holes for M4 screws, to bolt the part to a '
                    'goBILDA hub (use a 14 mm round hole for the hub\'s boss).')
        if hub:
            self.length(c, 'hub_dia', 'Hub diameter', d['hub_dia'], '0 = no hub.')
            self.length(c, 'hub_len', 'Hub length', d['hub_len'], 'Hub sticking out of one face.')

    def read_bore(self, inputs, d):
        from . import bores as BO
        d['bore_preset'] = self.key_of(inputs.itemById('bore_preset'), BO.SHAFT_KEYS)
        d['pattern'] = self.key_of(inputs.itemById('pattern'), BO.PATTERN_KEYS)
        for k in ('bore_dia', 'bore_clear', 'hub_dia', 'hub_len'):
            if inputs.itemById(k):
                d[k] = self.mm(inputs, k)

    def bore_changed(self, inputs, changed_id):
        """Nothing to fill in any more: kept so the tools can call it."""
        return None

    def bore_visibility(self, inputs, d):
        inputs.itemById('bore_dia').isVisible = d.get('bore_preset') == 'round'

    def bore_loop(self, d):
        from . import bores as BO
        return BO.shaft_loop(d['bore_preset'], d['bore_dia'], d['bore_clear'])

    @staticmethod
    def select(inp, options, key):
        """Select the item of a drop-down whose key is ``key``."""
        name = dict(options).get(key)
        for i in range(inp.listItems.count):
            it = inp.listItems.item(i)
            it.isSelected = it.name == name

    def bore_problem(self, d, room):
        """A message if the bore, the mounting holes or the hub don't fit
        inside radius ``room``."""
        from . import bores as BO
        r = BO.shaft_radius(d['bore_preset'], d['bore_dia'], d['bore_clear'])
        if r >= room:
            return 'The bore is too big for this part.'
        if BO.pattern_radius(d.get('pattern', 'none')) >= room:
            return ('The mounting holes do not fit inside this part: make it bigger or choose '
                    'no mounting holes.')
        if d.get('pattern', 'none') != 'none' and r > 11.3 - 2.15 - 0.8:
            return 'The bore runs into the mounting holes: use a smaller bore.'
        if d.get('hub_dia', 0) > 0 and d['hub_dia'] / 2.0 <= r + 0.5:
            return 'The hub must be bigger than the bore.'
        return ''

    # -- two picked shafts and a move arrow along them (belts, chains) ---------
    def shaft_inputs(self, inputs):
        g = inputs.addGroupCommandInput('g_shafts', 'Place on shafts (optional)')
        g.isExpanded = True
        c = g.children
        sel = c.addSelectionInput('shafts', 'Shafts',
                                  'Pick two parallel shafts: a round face, a shaft body or '
                                  'component, an axis or a sketch line')
        for f in ('CylindricalFaces', 'SolidBodies', 'Occurrences', 'ConstructionLines',
                  'SketchLines'):
            sel.addSelectionFilter(f)
        sel.setSelectionLimits(0, 2)
        sel.tooltip = ('Pick shaft 1, then shaft 2: a round shaft or bore face, a hex / REX / D '
                       'shaft body or its component (a linked one too: click it in the browser), '
                       'a construction axis or a sketch line. The drive is built on '
                       'them, at their distance apart. Pick nothing to build it at the origin.')
        off = c.addDistanceValueCommandInput('offset', 'Move along shafts',
                                             adsk.core.ValueInput.createByReal(0.0))
        off.tooltip = 'Drag the arrow, or type a distance, to slide the drive along the shafts.'
        try:
            off.hasMinimumValue = False
            off.hasMaximumValue = False
        except Exception:
            pass
        off.isVisible = False

    def read_shafts(self, inputs, d):
        """``d['place']``: the drive's frame on two picked shafts, None
        (nothing picked) or an error message; ``d['offset']`` in mm."""
        from . import placement as PL
        sel = inputs.itemById('shafts')
        off = inputs.itemById('offset')
        d['offset'] = off.value / MM if off else 0.0
        d['place'] = None
        if not sel or sel.selectionCount == 0:
            return
        if sel.selectionCount == 1:
            d['place'] = 'Pick the second shaft (or clear the selection).'
            return
        axes = [PL.axis_of(sel.selection(i).entity) for i in range(2)]
        if None in axes:
            d['place'] = 'Could not find the axis of a picked shaft.'
            return
        d['place'] = PL.frame(axes[0], axes[1], d['offset'])

    def shafts_changed(self, inputs, changed_id):
        """Put the move arrow on shaft 1 once both shafts are picked."""
        if changed_id != 'shafts':
            return
        d = {}
        self.read_shafts(inputs, d)
        fr = d['place']
        off = inputs.itemById('offset')
        if isinstance(fr, dict):
            off.setManipulator(adsk.core.Point3D.create(*fr['base']),
                               adsk.core.Vector3D.create(*fr['ez']))

    @staticmethod
    def placed(d):
        """The frame when the drive goes on picked shafts, else None."""
        fr = d.get('place')
        return fr if isinstance(fr, dict) else None

    @staticmethod
    def place_problem(d):
        fr = d.get('place')
        return fr if isinstance(fr, str) else ''

    def shaft_visibility(self, inputs, d):
        inputs.itemById('offset').isVisible = self.placed(d) is not None

    # -- settings --------------------------------------------------------------
    SETTINGS_VERSION = 2     # older saved settings (other bore options) are dropped

    def load(self):
        d = dict(self.DEFAULTS)
        try:
            with open(self.settings_file) as f:
                saved = json.load(f)
            if saved.get('_version') == self.SETTINGS_VERSION:
                for k, v in saved.items():
                    if k in d:
                        d[k] = v
        except Exception:
            pass
        return d

    def save(self, d):
        try:
            # only the tool's own settings: never picked shafts or bodies,
            # which belong to this design only
            out = dict((k, v) for k, v in d.items() if k in self.DEFAULTS)
            out['_version'] = self.SETTINGS_VERSION
            with open(self.settings_file, 'w') as f:
                json.dump(out, f, indent=2)
        except Exception:
            pass

    # -- events ------------------------------------------------------------------
    def _refresh(self, inputs):
        d = self.read(inputs)
        self.last = d
        self.update_visibility(inputs, d)
        box = inputs.itemById('info')
        if box:
            msg = self.validate(d)
            box.formattedText = ('<b>%s</b><br>' % msg if msg else '') + self.info(d)
        return d

    def quick_preview(self, design, d):
        """Show the result drawn on screen only (custom graphics), without
        building it into the design; True when done. OK then builds it once.
        The default: no, the preview builds the parts."""
        return False

    def view(self, design, d):
        """Change how the design looks while the dialog is open (at every
        preview, whatever the inputs say). Fusion undoes it when the
        dialog closes; ``unview`` makes sure. Default: nothing."""

    def unview(self):
        """Put back what ``view`` changed (the dialog is closing)."""

    def on_key(self, inputs, key, modifiers):
        """A key pressed in the dialog; True if the tool used it."""
        return False

    def clear_graphics(self):
        """Take away what ``quick_preview`` drew."""
        g, self.graphics = getattr(self, 'graphics', None), None
        if g is not None:
            try:
                g.deleteMe()
            except Exception:
                pass

    def _log(self):
        try:
            with open(self.log_file, 'w') as f:
                f.write(traceback.format_exc())
        except Exception:
            pass

    def run(self, context):
        tool = self
        self.app = adsk.core.Application.get()
        self.ui = self.app.userInterface

        class Created(adsk.core.CommandCreatedEventHandler):
            def notify(self, args):
                try:
                    cmd = args.command
                    cmd.okButtonText = tool.OK_TEXT
                    inputs = cmd.commandInputs
                    tool.last_changed = None
                    tool.build_inputs(inputs, tool.load())
                    box = inputs.addTextBoxCommandInput('info', '', '', 5, True)
                    box.isFullWidth = True
                    tool._refresh(inputs)
                    events = [(cmd.execute, Execute()), (cmd.executePreview, Preview()),
                              (cmd.inputChanged, Changed()), (cmd.validateInputs, Validate()),
                              (cmd.destroy, Destroy())]
                    if type(tool).on_key is not Tool.on_key:
                        try:
                            events.append((cmd.keyDown, Key()))
                        except Exception:
                            pass
                    for event, h in events:
                        event.add(h)
                        tool.handlers.append(h)
                except Exception:
                    tool.ui.messageBox('%s failed to start:\n%s' % (tool.NAME, traceback.format_exc()))

        key_base = getattr(adsk.core, 'KeyboardEventHandler', None)

        class Key(key_base if isinstance(key_base, type) else object):
            def notify(self, args):
                try:
                    inputs = args.firingEvent.sender.commandInputs
                    if tool.on_key(inputs, args.keyCode, args.modifierMask):
                        tool._refresh(inputs)
                except Exception:
                    tool._log()

        class Execute(adsk.core.CommandEventHandler):
            def notify(self, args):
                try:
                    tool.clear_graphics()
                    tool.unview()
                    d = tool.read(args.command.commandInputs)
                    tool.make(adsk.fusion.Design.cast(tool.app.activeProduct), d)
                    tool.save(d)
                except Exception:
                    tool._log()
                    args.executeFailed = True
                    tool.ui.messageBox('%s failed:\n%s' % (tool.NAME, traceback.format_exc()))

        class Preview(adsk.core.CommandEventHandler):
            def notify(self, args):
                inputs = args.command.commandInputs
                try:
                    tool.clear_graphics()
                    d = tool.read(inputs)
                    try:
                        tool.view(adsk.fusion.Design.cast(tool.app.activeProduct), d)
                    except Exception:
                        tool._log()
                    if not d.get('preview', True) or tool.validate(d):
                        return
                    if tool.quick_preview(adsk.fusion.Design.cast(tool.app.activeProduct), d):
                        tool.save(d)
                        args.isValidResult = False     # OK builds the parts, once
                        return
                    # while the move arrow is dragged: a light stand-in, quick
                    # to rebuild at every step; OK then builds the real parts
                    d['light'] = tool.last_changed == 'offset'
                    tool.make(adsk.fusion.Design.cast(tool.app.activeProduct), d)
                    tool.save(d)
                    # OK keeps this result instead of building it again
                    args.isValidResult = not d['light']
                except Exception as e:
                    tool._log()
                    box = inputs.itemById('info')
                    if box:
                        box.formattedText = '<b>Preview failed:</b> %s: %s' % (type(e).__name__, e)

        class Changed(adsk.core.InputChangedEventHandler):
            def notify(self, args):
                try:
                    inputs = args.input.parentCommand.commandInputs
                    tool.last_changed = args.input.id
                    tool.on_input(inputs, args.input.id)
                    tool._refresh(inputs)
                except Exception:
                    tool._log()

        class Validate(adsk.core.ValidateInputsEventHandler):
            def notify(self, args):
                try:
                    inputs = args.firingEvent.sender.commandInputs
                    args.areInputsValid = not tool.validate(tool.read(inputs))
                except Exception:
                    args.areInputsValid = False

        class Destroy(adsk.core.CommandEventHandler):
            def notify(self, args):
                tool.clear_graphics()
                try:
                    tool.unview()
                except Exception:
                    tool._log()
                try:
                    tool.app.activeViewport.refresh()
                except Exception:
                    pass

        try:
            cmd_def = self.ui.commandDefinitions.itemById(self.CMD_ID)
            if cmd_def:
                cmd_def.deleteMe()
            cmd_def = self.ui.commandDefinitions.addButtonDefinition(
                self.CMD_ID, self.NAME, self.TIP, self.resources)
            clip = os.path.join(self.resources, 'toolclip.png')
            if os.path.exists(clip):
                try:
                    cmd_def.toolClipFilename = clip      # picture in the hover tooltip
                except Exception:
                    pass
            h = Created()
            cmd_def.commandCreated.add(h)
            self.handlers.append(h)
            ws = self.ui.workspaces.itemById(self.WORKSPACE)
            panel = ws.toolbarPanels.itemById(self.PANEL) if ws and self.PANEL else None
            if panel and not panel.controls.itemById(self.CMD_ID):
                panel.controls.addCommand(cmd_def)
        except Exception:
            if self.ui:
                self.ui.messageBox('%s failed to load:\n%s' % (self.NAME, traceback.format_exc()))

    def stop(self, context):
        try:
            ws = self.ui.workspaces.itemById(self.WORKSPACE)
            panel = ws.toolbarPanels.itemById(self.PANEL) if ws and self.PANEL else None
            ctrl = panel.controls.itemById(self.CMD_ID) if panel else None
            if ctrl:
                ctrl.deleteMe()
            cmd_def = self.ui.commandDefinitions.itemById(self.CMD_ID)
            if cmd_def:
                cmd_def.deleteMe()
            self.handlers[:] = []
        except Exception:
            if self.ui:
                self.ui.messageBox('%s failed to unload:\n%s' % (self.NAME, traceback.format_exc()))
