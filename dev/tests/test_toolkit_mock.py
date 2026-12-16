"""Load the FTC Toolkit add-in against a fake Fusion user interface.

Checks the wiring that tests of the separate tools can't: the toolkit
registers one toolbar button and, without buttons of their own, a command for
every tool under the toolkit's ids; the menu lists all six tools; clicking one
closes the menu and starts that tool; stopping removes everything. Also checks
that the copies inside FTCToolkit/ match the separate add-ins.
"""

import importlib
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import build as BUILD  # noqa: E402
# the add-ins as Fusion loads them, put together in a scratch folder
BUILT = BUILD.build(tempfile.mkdtemp(prefix='ftc_build_'))
sys.path.insert(0, BUILT)


class Event(object):
    def __init__(self):
        self.handlers = []

    def add(self, h):
        self.handlers.append(h)
        return True

    def fire(self, args):
        for h in list(self.handlers):
            h.notify(args)


class CmdDef(object):
    def __init__(self, ui, id_, name, tip, res):
        self.ui, self.id, self.name, self.tooltip, self.resourceFolder = ui, id_, name, tip, res
        self.commandCreated = Event()
        self.toolClipFilename = ''

    def execute(self, *a):
        self.ui.executed.append(self.id)
        self.ui.activeCommand = self.id
        return True

    def deleteMe(self):
        del self.ui.defs[self.id]


class Defs(object):
    def __init__(self, ui):
        self.ui = ui

    def itemById(self, id_):
        return self.ui.defs.get(id_)

    def addButtonDefinition(self, id_, name, tip, res):
        assert id_ not in self.ui.defs, 'duplicate command id ' + id_
        assert os.path.isdir(res), res
        d = CmdDef(self.ui, id_, name, tip, res)
        self.ui.defs[id_] = d
        return d


class Control(object):
    def __init__(self, panel, cmd_def):
        self.panel, self.id = panel, cmd_def.id
        self.isPromoted = self.isPromotedByDefault = False

    def deleteMe(self):
        self.panel.ctrls.remove(self)


class Controls(object):
    def __init__(self, panel):
        self.panel = panel

    def itemById(self, id_):
        return next((c for c in self.panel.ctrls if c.id == id_), None)

    def addCommand(self, cmd_def):
        c = Control(self.panel, cmd_def)
        self.panel.ctrls.append(c)
        return c


class Panel(object):
    def __init__(self, id_):
        self.id, self.ctrls = id_, []
        self.controls = Controls(self)


class UI(object):
    def __init__(self):
        self.defs, self.executed, self.terminated = {}, [], 0
        self.activeCommand = 'SelectCommand'
        self.commandDefinitions = Defs(self)
        self.panels = {}

        ui = self

        class _Panels(object):
            def itemById(self, id_):
                return ui.panels.setdefault(id_, Panel(id_))
        ws = types.SimpleNamespace(toolbarPanels=_Panels())
        self.workspaces = types.SimpleNamespace(itemById=lambda id_: ws)

    def terminateActiveCommand(self):
        self.terminated += 1
        self.activeCommand = 'SelectCommand'
        return True

    def messageBox(self, text, *a):
        raise AssertionError(text)


class App(object):
    def __init__(self):
        self.userInterface = UI()
        self.events, self.queue = {}, []

    def registerCustomEvent(self, id_):
        assert id_ not in self.events
        self.events[id_] = Event()
        return self.events[id_]

    def unregisterCustomEvent(self, id_):
        if id_ not in self.events:
            raise RuntimeError('not registered')
        del self.events[id_]
        return True

    def fireCustomEvent(self, id_, info=''):
        # Fusion delivers it later, once the current event handler returns
        self.queue.append((id_, info))
        return True

    def pump(self):
        while self.queue:
            id_, info = self.queue.pop(0)
            self.events[id_].fire(types.SimpleNamespace(additionalInfo=info))


APP = App()


class _Handler(object):
    pass


class _Anything(object):
    """Stands in for any adsk name the add-ins only touch at import."""

    def __getattr__(self, attr):
        return _Anything()

    def __call__(self, *a, **k):
        return _Anything()


def _module(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    m.__getattr__ = lambda attr: _Anything()     # anything else: a stand-in
    return m


core = _module('adsk.core', Application=types.SimpleNamespace(get=lambda: APP),
               CommandCreatedEventHandler=_Handler, CommandEventHandler=_Handler,
               InputChangedEventHandler=_Handler, ValidateInputsEventHandler=_Handler,
               CustomEventHandler=_Handler, SelectionEventHandler=_Handler,
               DropDownStyles=types.SimpleNamespace(TextListDropDownStyle=0,
                                                    LabeledIconDropDownStyle=1))
fusion = _module('adsk.fusion')
adsk = _module('adsk', core=core, fusion=fusion)
sys.modules.update({'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion})


# ------------------------------------------------------------- the menu
class BoolInput(object):
    def __init__(self, id_, label, res):
        self.id, self.label, self.resourceFolder = id_, label, res
        self.tooltip = self.tooltipDescription = self.toolClipFilename = ''


class Inputs(object):
    def __init__(self):
        self.items = []

    def addBoolValueInput(self, id_, label, is_check, res, value):
        assert not is_check, 'menu rows are buttons, not check boxes'
        assert os.path.isfile(os.path.join(res, '32x32.png')), res
        b = BoolInput(id_, label, res)
        self.items.append(b)
        return b


def test_toolkit():
    kit_dir = os.path.join(BUILT, 'FTCToolkit')
    # Fusion must list only the toolkit: no other manifest inside it
    manifests = [f for b, ds, fs in os.walk(kit_dir) for f in fs if f.endswith('.manifest')]
    assert manifests == ['FTCToolkit.manifest'], manifests
    kit = importlib.import_module('FTCToolkit.FTCToolkit')
    ui = APP.userInterface
    kit.run(None)
    ids = sorted(ui.defs)
    assert kit.MENU_ID in ids
    tools = [i for i in ids if i != kit.MENU_ID]
    assert len(tools) == 9 and all(i.startswith('FTCToolkit_') for i in tools), ids
    # one toolbar button, the menu; none for the tools themselves
    ctrls = [c.id for p in ui.panels.values() for c in p.ctrls]
    assert ctrls == [kit.MENU_ID], ctrls
    assert os.path.isfile(ui.defs[kit.MENU_ID].toolClipFilename)
    for i in tools:
        assert os.path.isfile(os.path.join(ui.defs[i].resourceFolder, '32x32.png')), i
        assert os.path.isfile(ui.defs[i].toolClipFilename), i

    # open the menu
    cmd = types.SimpleNamespace(commandInputs=Inputs(), inputChanged=Event(),
                                isOKButtonVisible=True, cancelButtonText='',
                                setDialogInitialSize=lambda w, h: True)
    ui.activeCommand = kit.MENU_ID
    ui.defs[kit.MENU_ID].commandCreated.fire(types.SimpleNamespace(command=cmd))
    rows = cmd.commandInputs.items
    assert [r.label for r in rows] == ['Auto Pocket', 'Gear Generator', 'Pulley Generator',
                                       'Belt Generator', 'Sprocket Generator', 'Chain Generator',
                                       'Spacer Generator', 'Standoff Generator', 'DXF Export']
    assert not cmd.isOKButtonVisible
    assert all(os.path.isfile(r.toolClipFilename) for r in rows)

    # pick each tool in turn: the menu closes, the tool starts
    for r, key in zip(rows, [k for k, _l, _t, _f in kit.TOOLS]):
        ui.activeCommand = kit.MENU_ID
        before = ui.terminated
        cmd.inputChanged.fire(types.SimpleNamespace(input=r))
        assert ui.executed == [] or ui.executed[-1] != kit._cmd_id(key)
        APP.pump()
        assert ui.terminated == before + 1
        assert ui.executed[-1] == kit._cmd_id(key)
    assert len(set(ui.executed)) == 9

    kit.stop(None)
    assert ui.defs == {}, sorted(ui.defs)
    assert not [c for p in ui.panels.values() for c in p.ctrls]
    assert kit.PICK_EVENT not in APP.events


if __name__ == '__main__':
    test_toolkit()
    print('test_toolkit ok')
