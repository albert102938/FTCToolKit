"""Load the FTC Toolkit add-in against a fake Fusion user interface.

Checks the wiring that tests of the separate tools can't: the toolkit
registers a command for every tool under the toolkit's ids, with names
without "FTC ", and puts them all on its own FTC ToolKit panel (the most
used ones pinned as buttons, every tool in the panel's drop-down); pins made
with Fusion's own menu are remembered; stopping removes everything.
"""

import importlib
import json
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
                                                    LabeledIconDropDownStyle=1),
               MessageBoxButtonTypes=types.SimpleNamespace(YesNoCancelButtonType='ync',
                                                           YesNoButtonType='yn'),
               MessageBoxIconTypes=types.SimpleNamespace(InformationIconType='i',
                                                         QuestionIconType='q'),
               DialogResults=types.SimpleNamespace(DialogYes='yes', DialogNo='no',
                                                   DialogCancel='cancel'))
fusion = _module('adsk.fusion')
adsk = _module('adsk', core=core, fusion=fusion)
sys.modules.update({'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion})


def _ftc(ui):
    return ui.panels['FTCToolkitPanel']


def test_toolkit():
    kit_dir = os.path.join(BUILT, 'FTCToolkit')
    # Fusion must list only the toolkit: no other manifest inside it
    manifests = [f for b, ds, fs in os.walk(kit_dir) for f in fs if f.endswith('.manifest')]
    assert manifests == ['FTCToolkit.manifest'], manifests
    kit = importlib.import_module('FTCToolkit.FTCToolkit')
    kit.SETTINGS_FILE = os.path.join(tempfile.mkdtemp(), 'toolkit_settings.json')
    kit.UPDATE_FILE = os.path.join(tempfile.mkdtemp(), 'update_check.json')
    # the update check at start: in the background, never in the way
    checks, spawned = [], []
    kit.updates.fetch_latest = lambda: checks.append(1) or {'tag': 'v1.4', 'url': 'u', 'body': ''}
    kit.updates._spawn = lambda fn: spawned.append(fn)
    ui = APP.userInterface
    kit.run(None)
    assert len(spawned) == 1 and not checks      # started, not waited for
    spawned.pop()()
    assert checks and not APP.queue              # same version: nothing to say
    upd = kit.updates.CMD_ID
    tools = sorted(i for i in ui.defs if i != upd)
    assert len(tools) == 11 and all(i.startswith('FTCToolkit_') for i in tools), tools
    keys = [k for k, _f in kit.TOOLS]
    names = [ui.defs[kit._cmd_id(k)].name for k in keys]
    assert names == ['Auto Pocket', 'DXF Export', 'Part Import', 'Buy List', 'Gear Generator',
                     'Pulley Generator', 'Belt Generator', 'Sprocket Generator', 'Chain Generator',
                     'Spacer Generator', 'Standoff Generator'], names
    for i in tools:
        assert os.path.isfile(os.path.join(ui.defs[i].resourceFolder, '32x32.png')), i
        assert os.path.isfile(ui.defs[i].toolClipFilename), i

    # the FTC ToolKit panel: every tool, the most used ones pinned as buttons
    assert not ui.panels['SolidCreatePanel'].ctrls
    assert not ui.panels['SolidModifyPanel'].ctrls
    ftc = _ftc(ui)
    assert ftc.name == 'FTC ToolKit'
    # (and Check for Updates, last, only in the drop-down)
    assert [c.id for c in ftc.ctrls] == [kit._cmd_id(k) for k in keys] + [upd]
    assert ui.defs[upd].name == 'Check for Updates'
    assert [c.id for c in ftc.ctrls if c.isPromoted] == [kit._cmd_id(k) for k in kit.DEFAULT_PINNED]
    assert [c.id for c in ftc.ctrls if c.isPromotedByDefault] == \
        [kit._cmd_id(k) for k in kit.DEFAULT_PINNED]

    # pins changed with Fusion's own menu are remembered
    ftc.controls.itemById(kit._cmd_id('belts')).isPromoted = False
    kit.stop(None)
    assert ui.defs == {}, sorted(ui.defs)
    assert 'FTCToolkitPanel' not in ui.panels
    assert not [c for p in ui.panels.values() for c in p.ctrls]
    want = [k for k in keys if k != 'belts']
    assert json.load(open(kit.SETTINGS_FILE))['pins'] == want

    # started again: the same tools pinned (no second check the same day)
    kit.run(None)
    assert not spawned
    ftc = _ftc(ui)
    assert [c.id for c in ftc.ctrls if c.isPromoted] == [kit._cmd_id(k) for k in want]
    kit.stop(None)
    assert ui.defs == {} and 'FTCToolkitPanel' not in ui.panels
    assert json.load(open(kit.SETTINGS_FILE))['known'] == keys

    # settings saved by v1.2 (no list of known tools): the tools added since
    # start pinned, the ones the user unpinned stay unpinned
    old = [k for k in keys if k not in ('belts', 'buylist')]
    json.dump({'pins': old}, open(kit.SETTINGS_FILE, 'w'))
    kit._settings.clear()
    kit._settings.update(kit._load_settings())
    kit.run(None)
    pinned = [c.id for c in _ftc(ui).ctrls if c.isPromoted]
    assert kit._cmd_id('buylist') in pinned and kit._cmd_id('belts') not in pinned
    kit.stop(None)

    # a Fusion that can't add a panel: every tool in the Create drop-down
    tab = ui.workspaces.itemById('x').toolbarTabs.itemById('SolidTab')
    add = tab.toolbarPanels.add
    tab.toolbarPanels.add = lambda *a: (_ for _ in ()).throw(RuntimeError('no'))
    kit.run(None)
    create = ui.panels['SolidCreatePanel']
    assert [c.id for c in create.ctrls] == [kit._cmd_id(k) for k in keys] + [upd]
    assert not [c for c in create.ctrls if c.isPromoted]
    kit.stop(None)
    assert ui.defs == {} and not create.ctrls
    tab.toolbarPanels.add = add


def test_updates():
    U = importlib.import_module('FTCToolkit.updates')
    assert U.version_tuple('v1.4') == (1, 4, 0) == U.version_tuple('1.4.0')
    assert U.version_tuple('v1.10 (important update)') == (1, 10, 0)
    assert U.is_newer('v1.5', '1.4') and U.is_newer('v1.4.1', '1.4') and U.is_newer('v1.10', '1.9')
    assert not U.is_newer('v1.4', '1.4') and not U.is_newer('v1.3', '1.4')
    assert not U.is_newer('nightly', '1.4')
    notes = ('## \u26a0\ufe0f Important update\n\nThis fixes **open** pockets.\n\n'
             '## Auto Pocket\n* **Faster:** see [the guide](https://x/y).\n* More [here](https://x).\n'
             '```\ncode\n```\n')
    text = U.summary(notes)
    assert 'Important update' in text and 'This fixes open pockets.' in text
    assert u'\u2022 Faster\n' in text and 'see the guide' not in text      # bullet titles only
    assert '#' not in text and '**' not in text
    assert u'\u2022 More here' in text and 'code' not in text

    class Ui(object):
        def __init__(self):
            self.shown, self.answers = [], []

        def messageBox(self, text, title, buttons, icon):
            self.shown.append((text, buttons))
            return self.answers.pop(0)
    app = App()
    clock = [1000000.0]
    rel = {'tag': 'v1.5', 'url': 'https://github.com/x/releases/tag/v1.5', 'body': notes}
    calls, opened, spawned = [], [], []

    def fetch():
        calls.append(1)
        if isinstance(rel, Exception):
            raise rel
        return dict(rel)
    state = os.path.join(tempfile.mkdtemp(), 'update_check.json')

    def checker():
        ui = Ui()
        c = U.Checker(app, ui, '1.4', state, fetch=fetch, open_url=opened.append,
                      spawn=spawned.append, now=lambda: clock[0])
        return c, ui

    def start(c):
        c.start()
        for fn in spawned:
            fn()
        del spawned[:]
        app.pump()
    # a newer version: told once Fusion is idle; Yes opens the page
    c, ui = checker()
    c.start()
    assert len(spawned) == 1 and not calls and not ui.shown
    spawned.pop()()
    assert not ui.shown            # not from the background thread
    ui.answers = ['yes']
    app.pump()
    assert len(ui.shown) == 1 and 'v1.5 is out (you have v1.4)' in ui.shown[0][0]
    assert 'This fixes open pockets.' in ui.shown[0][0] and ui.shown[0][1] == 'ync'
    assert opened == ['https://github.com/x/releases/tag/v1.5']
    c.stop()
    assert U.EVENT_ID not in app.events
    # the same day: no second check
    c, ui = checker()
    start(c)
    assert len(calls) == 1 and not ui.shown
    c.stop()
    # the next day: No (remind me later), then Cancel (skip v1.5)
    for answer in ('no', 'cancel'):
        clock[0] += 21 * 3600
        c, ui = checker()
        ui.answers = [answer]
        start(c)
        assert len(ui.shown) == 1, answer
        c.stop()
    clock[0] += 21 * 3600
    c, ui = checker()
    start(c)
    assert not ui.shown and len(calls) == 4         # checked, v1.5 skipped
    c.stop()
    # v1.6 is told again; no network: nothing at all
    rel = dict(rel, tag='v1.6')
    clock[0] += 21 * 3600
    c, ui = checker()
    ui.answers = ['no']
    start(c)
    assert 'v1.6 is out' in ui.shown[0][0]
    c.stop()
    saved = rel
    rel = RuntimeError('offline')
    clock[0] += 21 * 3600
    c, ui = checker()
    start(c)
    assert not ui.shown
    c.stop()
    # Check for Updates: up to date -> turn the check at start off
    rel = dict(saved, tag='v1.4')
    c, ui = checker()
    ui.answers = ['no']
    c.check_now()
    assert 'You have the latest version of the FTC Toolkit (v1.4)' in ui.shown[0][0]
    assert 'It is on now' in ui.shown[0][0]
    clock[0] += 21 * 3600
    c, ui = checker()
    n = len(calls)
    start(c)
    assert len(calls) == n and not ui.shown            # off: no check at start
    # ... and a newer version, even one skipped before, is offered when asked
    rel = dict(saved, tag='v1.5')
    ui.answers = ['yes']
    c.check_now()
    assert 'v1.5 is out' in ui.shown[0][0] and opened[-1] == saved['url']
    rel = RuntimeError('offline')
    ui.answers = ['yes']
    c.check_now()
    assert 'could not be reached' in ui.shown[-1][0] and 'It is off now' in ui.shown[-1][0]
    c.stop()
    assert json.load(open(state))['auto'] is True       # turned back on


if __name__ == '__main__':
    test_toolkit()
    print('test_toolkit ok')
    test_updates()
    print('test_updates ok')
