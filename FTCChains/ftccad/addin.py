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
    PANEL = 'SolidCreatePanel'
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

    # -- shaft bore and hub (gears, pulleys, sprockets) ---------------------------
    BORE_DEFAULTS = {'bore_preset': 'hex5', 'bore': 'hex', 'bore_size': 5.0, 'bore_size2': 0.0,
                     'bore_clear': 0.1, 'hub_dia': 0.0, 'hub_len': 0.0}

    def bore_inputs(self, inputs, d, hub=True):
        from . import bores as BO
        g = inputs.addGroupCommandInput('g_bore', 'Shaft bore' + (' and hub' if hub else ''))
        g.isExpanded = True
        c = g.children
        self.choice(c, 'bore_preset', 'Shaft', [(k, t) for k, t, _v in BO.PRESETS], d['bore_preset'],
                    'Common FTC shafts; Custom to set the bore yourself.')
        self.choice(c, 'bore', 'Bore type', BO.TYPES, d['bore'])
        self.length(c, 'bore_size', 'Size', d['bore_size'],
                    'Diameter (round, D) or width across flats (hex, rounded hex).')
        self.length(c, 'bore_size2', 'Flat / corner', d['bore_size2'],
                    'D shaft: width across the flat. Rounded hex: diameter across the rounded corners.')
        self.length(c, 'bore_clear', 'Clearance', d['bore_clear'],
                    'Added on every side of the bore. About 0.1 mm for a 3D-printed part.')
        if hub:
            self.length(c, 'hub_dia', 'Hub diameter', d['hub_dia'], '0 = no hub.')
            self.length(c, 'hub_len', 'Hub length', d['hub_len'], 'Hub sticking out of one face.')

    def read_bore(self, inputs, d):
        from . import bores as BO
        opts = [(k, t) for k, t, _v in BO.PRESETS]
        d['bore_preset'] = self.key_of(inputs.itemById('bore_preset'), opts)
        d['bore'] = self.key_of(inputs.itemById('bore'), BO.TYPES)
        for k in ('bore_size', 'bore_size2', 'bore_clear', 'hub_dia', 'hub_len'):
            if inputs.itemById(k):
                d[k] = self.mm(inputs, k)

    def bore_changed(self, inputs, changed_id):
        """Choosing a preset fills in the bore; editing the bore makes it Custom."""
        from . import bores as BO
        presets = dict((k, v) for k, _t, v in BO.PRESETS)
        if changed_id == 'bore_preset':
            key = self.key_of(inputs.itemById('bore_preset'), [(k, t) for k, t, _v in BO.PRESETS])
            v = presets.get(key)
            if v:
                kind, size, size2 = v
                dd = inputs.itemById('bore')
                for i in range(dd.listItems.count):
                    it = dd.listItems.item(i)
                    it.isSelected = it.name == dict(BO.TYPES)[kind]
                inputs.itemById('bore_size').value = size * MM
                inputs.itemById('bore_size2').value = size2 * MM
        elif changed_id in ('bore', 'bore_size', 'bore_size2'):
            dd = inputs.itemById('bore_preset')
            for i in range(dd.listItems.count):
                it = dd.listItems.item(i)
                it.isSelected = it.name == 'Custom'

    def bore_visibility(self, inputs, d):
        kind = d.get('bore')
        inputs.itemById('bore_size').isVisible = kind != 'none'
        inputs.itemById('bore_clear').isVisible = kind != 'none'
        inputs.itemById('bore_size2').isVisible = kind in ('d', 'rhex')

    def bore_loop(self, d):
        from . import bores as BO
        return BO.bore_loop(d['bore'], d['bore_size'], d['bore_size2'], d['bore_clear'])

    @staticmethod
    def select(inp, options, key):
        """Select the item of a drop-down whose key is ``key``."""
        name = dict(options).get(key)
        for i in range(inp.listItems.count):
            it = inp.listItems.item(i)
            it.isSelected = it.name == name

    def pattern_follows_preset(self, inputs):
        """The goBILDA shaft preset brings its bolt pattern along."""
        from . import bores as BO
        pat = inputs.itemById('pattern')
        if pat is None:
            return
        key = self.key_of(inputs.itemById('bore_preset'), [(k, t) for k, t, _v in BO.PRESETS])
        opts = [(k, t) for k, t, _n, _b, _h, _a in BO.PATTERNS]
        if key == 'gobilda':
            self.select(pat, opts, 'gb16')
        elif key != 'custom':
            self.select(pat, opts, 'none')

    def bore_problem(self, d, room):
        """A message if the bore (or hub) doesn't fit inside radius ``room``."""
        from . import bores as BO
        r = BO.outer_size(d['bore'], d['bore_size'], d['bore_size2'], d['bore_clear'])
        if r >= room:
            return 'The bore is too big for this part.'
        if d.get('hub_dia', 0) > 0 and d['hub_dia'] / 2.0 <= r + 0.5:
            return 'The hub must be bigger than the bore.'
        return ''

    # -- settings --------------------------------------------------------------
    def load(self):
        d = dict(self.DEFAULTS)
        try:
            with open(self.settings_file) as f:
                for k, v in json.load(f).items():
                    if k in d:
                        d[k] = v
        except Exception:
            pass
        return d

    def save(self, d):
        try:
            with open(self.settings_file, 'w') as f:
                json.dump(d, f, indent=2)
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
                    tool.build_inputs(inputs, tool.load())
                    box = inputs.addTextBoxCommandInput('info', '', '', 5, True)
                    box.isFullWidth = True
                    tool._refresh(inputs)
                    for event, h in ((cmd.execute, Execute()), (cmd.executePreview, Preview()),
                                     (cmd.inputChanged, Changed()), (cmd.validateInputs, Validate()),
                                     (cmd.destroy, Destroy())):
                        event.add(h)
                        tool.handlers.append(h)
                except Exception:
                    tool.ui.messageBox('%s failed to start:\n%s' % (tool.NAME, traceback.format_exc()))

        class Execute(adsk.core.CommandEventHandler):
            def notify(self, args):
                try:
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
                    d = tool.read(inputs)
                    if not d.get('preview', True) or tool.validate(d):
                        return
                    tool.make(adsk.fusion.Design.cast(tool.app.activeProduct), d)
                    tool.save(d)
                    # OK keeps this result instead of building it again
                    args.isValidResult = True
                except Exception as e:
                    tool._log()
                    box = inputs.itemById('info')
                    if box:
                        box.formattedText = '<b>Preview failed:</b> %s: %s' % (type(e).__name__, e)

        class Changed(adsk.core.InputChangedEventHandler):
            def notify(self, args):
                try:
                    inputs = args.input.parentCommand.commandInputs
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
            panel = ws.toolbarPanels.itemById(self.PANEL) if ws else None
            if panel and not panel.controls.itemById(self.CMD_ID):
                panel.controls.addCommand(cmd_def)
        except Exception:
            if self.ui:
                self.ui.messageBox('%s failed to load:\n%s' % (self.NAME, traceback.format_exc()))

    def stop(self, context):
        try:
            ws = self.ui.workspaces.itemById(self.WORKSPACE)
            panel = ws.toolbarPanels.itemById(self.PANEL) if ws else None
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
