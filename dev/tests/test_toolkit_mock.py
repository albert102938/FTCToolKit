"""Load the FTC Toolkit add-in against a fake Fusion user interface.

Checks the wiring that tests of the separate tools can't: the toolkit
registers a command for every tool under the toolkit's ids and puts them on
its own FTC panel (the menu button and pinned tools as buttons, the rest in
the panel's list); the menu of cards (menu.html) lists every tool and its
pictures; pinning from the menu puts a tool on the panel and is remembered;
clicking a tool closes the menu and starts it; the plain list works too;
stopping removes everything.
"""

import importlib
import json
import os
import re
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
        self.isValid = True

    def deleteMe(self):
        self.panel.ctrls.remove(self)
        self.isValid = False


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
    def __init__(self, ui, id_, name=''):
        self.ui, self.id, self.name, self.ctrls = ui, id_, name, []
        self.controls = Controls(self)

    def deleteMe(self):
        del self.ui.panels[self.id]


NATIVE_PANELS = ('SolidCreatePanel', 'SolidModifyPanel')


class UI(object):
    def __init__(self):
        self.defs, self.executed, self.terminated = {}, [], 0
        self.activeCommand = 'SelectCommand'
        self.commandDefinitions = Defs(self)
        self.panels = {k: Panel(self, k) for k in NATIVE_PANELS}

        ui = self

        class _Panels(object):
            def itemById(self, id_):
                return ui.panels.get(id_)

            def add(self, id_, name, pos, before):
                assert id_ not in ui.panels, 'panel added twice'
                ui.panels[id_] = Panel(ui, id_, name)
                return ui.panels[id_]
        tab = types.SimpleNamespace(toolbarPanels=_Panels())
        ws = types.SimpleNamespace(toolbarPanels=_Panels(),
                                   toolbarTabs=types.SimpleNamespace(
                                       itemById=lambda id_: tab if id_ == 'SolidTab' else None))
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
               HTMLEventHandler=_Handler,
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
    def __init__(self, browser=True):
        self.items = []
        self.browser = browser

    def addBoolValueInput(self, id_, label, is_check, res, value):
        assert not is_check, 'menu rows are buttons, not check boxes'
        assert res == '' or os.path.isfile(os.path.join(res, '32x32.png')), res
        b = BoolInput(id_, label, res)
        self.items.append(b)
        return b

    def addBrowserCommandInput(self, id_, name, url, hmin, hmax):
        if not self.browser:
            raise RuntimeError('no browser input in this Fusion')
        assert os.path.isfile(url), url
        b = types.SimpleNamespace(id=id_, htmlFileURL=url)
        self.items.append(b)
        return b


def _menu(ui, kit, browser=True):
    cmd = types.SimpleNamespace(commandInputs=Inputs(browser), inputChanged=Event(),
                                incomingFromHTML=Event(), isOKButtonVisible=True,
                                cancelButtonText='', setDialogInitialSize=lambda w, h: True)
    ui.activeCommand = kit.MENU_ID
    ui.defs[kit.MENU_ID].commandCreated.fire(types.SimpleNamespace(command=cmd))
    return cmd


def _html(cmd, action, data=''):
    args = types.SimpleNamespace(action=action, data=data, returnData='')
    cmd.incomingFromHTML.fire(args)
    return args.returnData


def _ftc(ui):
    return ui.panels['FTCToolkitPanel']


def test_toolkit():
    kit_dir = os.path.join(BUILT, 'FTCToolkit')
    # Fusion must list only the toolkit: no other manifest inside it
    manifests = [f for b, ds, fs in os.walk(kit_dir) for f in fs if f.endswith('.manifest')]
    assert manifests == ['FTCToolkit.manifest'], manifests
    kit = importlib.import_module('FTCToolkit.FTCToolkit')
    kit.SETTINGS_FILE = os.path.join(tempfile.mkdtemp(), 'toolkit_settings.json')
    ui = APP.userInterface
    kit.run(None)
    ids = sorted(ui.defs)
    assert kit.MENU_ID in ids
    tools = [i for i in ids if i != kit.MENU_ID]
    assert len(tools) == 9 and all(i.startswith('FTCToolkit_') for i in tools), ids
    keys = [k for k, _l, _t, _f in kit.TOOLS]

    # the FTC panel: the menu button and every tool; the menu and the pinned
    # tool (Auto Pocket at first) as buttons, the rest in the panel's list
    assert not ui.panels['SolidCreatePanel'].ctrls
    ftc = _ftc(ui)
    assert ftc.name == 'FTC'
    assert [c.id for c in ftc.ctrls] == [kit.MENU_ID] + [kit._cmd_id(k) for k in keys]
    assert [c.id for c in ftc.ctrls if c.isPromoted] == [kit.MENU_ID, kit._cmd_id('autopocket')]
    assert os.path.isfile(ui.defs[kit.MENU_ID].toolClipFilename)
    for i in tools:
        assert os.path.isfile(os.path.join(ui.defs[i].resourceFolder, '32x32.png')), i
        assert os.path.isfile(ui.defs[i].toolClipFilename), i

    # the menu of cards: every tool, with its pictures there
    cmd = _menu(ui, kit)
    br = [i for i in cmd.commandInputs.items if getattr(i, 'htmlFileURL', None)]
    assert len(br) == 1 and not cmd.isOKButtonVisible
    html = open(br[0].htmlFileURL).read()
    cards = re.findall(r"\['(\w+)', '([^']+)', '[^']+', '(\w+)'\]", html)
    assert sorted(k for k, _l, _f in cards) == sorted(keys), cards
    for k, _l, folder in cards:
        assert folder == dict((t[0], t[3]) for t in kit.TOOLS)[k], k
        for f in ('64x64@2x.png', 'toolclip.png'):
            assert os.path.isfile(os.path.join(kit_dir, folder, 'resources', f)), (folder, f)
    assert os.path.isfile(os.path.join(kit_dir, 'resources', '32x32@2x.png'))
    assert json.loads(_html(cmd, 'state'))['pinned'] == ['autopocket']

    # pin Gears from the menu: a button of its own, and remembered
    st = json.loads(_html(cmd, 'pin', json.dumps({'key': 'gears', 'on': True})))
    assert st['pinned'] == ['autopocket', 'gears'], st
    assert ftc.controls.itemById(kit._cmd_id('gears')).isPromoted
    assert json.load(open(kit.SETTINGS_FILE))['pinned'] == ['autopocket', 'gears']
    st = json.loads(_html(cmd, 'pin', json.dumps({'key': 'autopocket', 'on': False})))
    assert st['pinned'] == ['gears'] and not ftc.controls.itemById(kit._cmd_id('autopocket')).isPromoted

    # pick each tool on the cards: the menu closes, the tool starts
    for key in keys:
        ui.activeCommand = kit.MENU_ID
        before = ui.terminated
        _html(cmd, 'pick', key)
        assert ui.executed == [] or ui.executed[-1] != kit._cmd_id(key)
        APP.pump()
        assert ui.terminated == before + 1
        assert ui.executed[-1] == kit._cmd_id(key)
    assert len(set(ui.executed)) == 9
    _html(cmd, 'pick', 'nonsense')
    assert not APP.queue

    # "Show as a list": the menu opens again as the plain list
    lst = [i for i in cmd.commandInputs.items if i.id == 'list']
    assert len(lst) == 1
    ui.activeCommand = kit.MENU_ID
    cmd.inputChanged.fire(types.SimpleNamespace(input=lst[0]))
    APP.pump()
    assert ui.executed[-1] == kit.MENU_ID
    for browser in (True, False):      # the list, chosen or where cards can't be shown
        cmd = _menu(ui, kit, browser)
        rows = [r for r in cmd.commandInputs.items if r.id.startswith('pick_')]
        assert [r.label for r in rows] == ['Auto Pocket', 'Gear Generator', 'Pulley Generator',
                                           'Belt Generator', 'Sprocket Generator', 'Chain Generator',
                                           'Spacer Generator', 'Standoff Generator', 'DXF Export']
        assert all(os.path.isfile(r.toolClipFilename) for r in rows)
        assert not [i for i in cmd.commandInputs.items if getattr(i, 'htmlFileURL', None)]
    for r, key in zip(rows, keys):
        ui.activeCommand = kit.MENU_ID
        cmd.inputChanged.fire(types.SimpleNamespace(input=r))
        APP.pump()
        assert ui.executed[-1] == kit._cmd_id(key)
    # and back to the cards
    back = [i for i in cmd.commandInputs.items if i.id == 'cards'][0]
    cmd.inputChanged.fire(types.SimpleNamespace(input=back))
    APP.pump()
    assert json.load(open(kit.SETTINGS_FILE))['menu'] == 'cards'

    # a tool pinned with Fusion's own menu is remembered as well
    ftc.controls.itemById(kit._cmd_id('chains')).isPromoted = True
    kit.stop(None)
    assert ui.defs == {}, sorted(ui.defs)
    assert 'FTCToolkitPanel' not in ui.panels
    assert not [c for p in ui.panels.values() for c in p.ctrls]
    assert kit.PICK_EVENT not in APP.events
    assert json.load(open(kit.SETTINGS_FILE))['pinned'] == ['gears', 'chains']

    # started again: the same tools pinned
    kit.run(None)
    ftc = _ftc(ui)
    assert [c.id for c in ftc.ctrls if c.isPromoted] == [kit.MENU_ID, kit._cmd_id('gears'),
                                                         kit._cmd_id('chains')]
    kit.stop(None)
    assert ui.defs == {} and 'FTCToolkitPanel' not in ui.panels


if __name__ == '__main__':
    test_toolkit()
    print('test_toolkit ok')
