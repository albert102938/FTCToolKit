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
sys.dont_write_bytecode = True    # files rewritten in the same second must not hit a stale .pyc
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
                                                           YesNoButtonType='yn',
                                                           OKButtonType='ok'),
               MessageBoxIconTypes=types.SimpleNamespace(InformationIconType='i',
                                                         QuestionIconType='q',
                                                         WarningIconType='w'),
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
    # the update check at start: in the background, never in the way
    checks, spawned = [], []
    real = kit.updates.fetch_latest, kit.updates._spawn
    kit.updates.fetch_latest = lambda: checks.append(1) or {'tag': 'v' + kit.VERSION, 'url': 'u',
                                                            'body': '', 'zip': 'z'}
    kit.updates._spawn = lambda fn: spawned.append(fn)
    ui = APP.userInterface
    kit.run(None)
    assert len(spawned) == 1 and not checks      # started, not waited for
    spawned.pop()()
    assert checks and not APP.queue              # same version: nothing to say
    tools = sorted(ui.defs)
    assert len(tools) == 12 and all(i.startswith('FTCToolkit_') for i in tools), tools
    keys = [k for k, _f in kit.TOOLS]
    names = [ui.defs[kit._cmd_id(k)].name for k in keys]
    assert names == ['Auto Pocket', 'Export', 'Part Import', 'Buy List', 'Gear Generator',
                     'Pulley Generator', 'Belt Generator', 'Sprocket Generator', 'Chain Generator',
                     'Spacer Generator', 'Standoff Generator', 'Screw Tool'], names
    for i in tools:
        assert os.path.isfile(os.path.join(ui.defs[i].resourceFolder, '32x32.png')), i
        assert os.path.isfile(ui.defs[i].toolClipFilename), i

    # the FTC ToolKit panel: every tool, the most used ones pinned as buttons
    assert not ui.panels['SolidCreatePanel'].ctrls
    assert not ui.panels['SolidModifyPanel'].ctrls
    ftc = _ftc(ui)
    assert ftc.name == 'FTC ToolKit'
    assert [c.id for c in ftc.ctrls] == [kit._cmd_id(k) for k in keys]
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

    assert not APP.events                        # the update events too
    # started again: the same tools pinned; checked again (each start)
    kit.run(None)
    assert len(spawned) == 1
    del spawned[:]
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
    # settings saved by v1.4 (DXF Export and 3D Print Export apart): the one
    # Export tool starts pinned, the rest as the user left them
    v14 = ['autopocket', 'exportdxf', 'export3d', 'partimport', 'buylist', 'gears', 'pulleys',
           'belts', 'sprockets', 'chains', 'spacers', 'standoffs']
    json.dump({'pins': [k for k in v14 if k != 'gears'], 'known': v14},
              open(kit.SETTINGS_FILE, 'w'))
    kit._settings.clear()
    kit._settings.update(kit._load_settings())
    kit.run(None)
    pinned = [c.id for c in _ftc(ui).ctrls if c.isPromoted]
    assert kit._cmd_id('export') in pinned and kit._cmd_id('gears') not in pinned
    assert kit._cmd_id('belts') in pinned
    kit.stop(None)

    # a Fusion that can't add a panel: every tool in the Create drop-down
    tab = ui.workspaces.itemById('x').toolbarTabs.itemById('SolidTab')
    add = tab.toolbarPanels.add
    tab.toolbarPanels.add = lambda *a: (_ for _ in ()).throw(RuntimeError('no'))
    kit.run(None)
    create = ui.panels['SolidCreatePanel']
    assert [c.id for c in create.ctrls] == [kit._cmd_id(k) for k in keys]
    assert not [c for c in create.ctrls if c.isPromoted]
    kit.stop(None)
    assert ui.defs == {} and not create.ctrls
    tab.toolbarPanels.add = add
    kit.updates.fetch_latest, kit.updates._spawn = real

    # after an update: the toolkit starts again with the new files, in Fusion
    os.environ['FTCTOOLKIT_NO_UPDATES'] = '1'      # (no real check from the new code)
    main = os.path.join(kit_dir, 'FTCToolkit.py')
    code = open(main).read()
    try:
        kit.run(None)
        with open(main, 'w') as f:
            f.write(code.replace("VERSION = '%s'" % kit.VERSION, "VERSION = '9.9'"))
        assert kit._restart() is True
        new = sys.modules['FTCToolkit.FTCToolkit']
        assert new is not kit and new.VERSION == '9.9'
        assert new.AP is not kit.AP                  # the tools' new code too
        ftc = _ftc(ui)
        assert [c.id for c in ftc.ctrls] == [kit._cmd_id(k) for k in keys]
        assert len(ui.defs) == 12
        # Fusion stops the module it started: that stops the new one
        kit.stop(None)
        assert ui.defs == {} and 'FTCToolkitPanel' not in ui.panels
        # new code that can't load: nothing is stopped, the old code stays
        sys.modules['FTCToolkit.FTCToolkit'] = kit
        kit._successor = None
        kit.run(None)
        with open(main, 'w') as f:
            f.write(code + '\nraise ImportError("broken update")\n')
        try:
            kit._restart()
            raise AssertionError('restarted')
        except ImportError:
            pass
        assert sys.modules['FTCToolkit.FTCToolkit'] is kit and len(ui.defs) == 12
        kit.stop(None)
        assert ui.defs == {}
    finally:
        with open(main, 'w') as f:
            f.write(code)
        del os.environ['FTCTOOLKIT_NO_UPDATES']


def _toolkit_zip(path, version, files):
    """A toolkit ZIP: FTCToolkit/ with a manifest of ``version`` and files."""
    import zipfile
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('FTCToolkit/FTCToolkit.manifest', json.dumps({'version': version}))
        z.writestr('FTCToolkit/FTCToolkit.py', "VERSION = '%s'\n" % version)
        for name, text in files.items():
            z.writestr('FTCToolkit/' + name, text)
    return path


def _installed(version):
    """A toolkit folder as installed, with the user's own files in it."""
    d = os.path.join(tempfile.mkdtemp(), 'FTCToolkit')
    for name, text in {'FTCToolkit.manifest': json.dumps({'version': version}),
                       'FTCToolkit.py': "VERSION = '%s'\n" % version,
                       'AutoPocket/AutoPocket.py': 'old', 'AutoPocket/settings.json': 'mine',
                       'toolkit_settings.json': 'pins', 'AutoPocket/__pycache__/x.pyc': 'c'}.items():
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w') as f:
            f.write(text)
    return d


def _read(d, name):
    with open(os.path.join(d, name)) as f:
        return f.read()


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

    # the latest release: its ZIP, or the one in the repository at its tag
    real_get = U._get
    rel = {'tag_name': 'v1.5', 'html_url': 'https://github.com/r/releases/tag/v1.5', 'body': 'b',
           'assets': [{'name': 'notes.pdf', 'browser_download_url': 'p'},
                      {'name': 'FTCToolkit-v1.5.zip', 'browser_download_url': 'https://a/z.zip'}]}
    U._get = lambda url, path=None: json.dumps(rel).encode()
    try:
        assert U.fetch_latest()['zip'] == 'https://a/z.zip'
        rel['assets'] = []
        assert U.fetch_latest()['zip'] == U.REPO_ZIP % (U.REPO, 'v1.5')
        assert U.fetch_latest()['zip'].endswith('/v1.5/downloads/FTCToolkit.zip')
        rel['prerelease'] = True
        try:
            U.fetch_latest()
            raise AssertionError('a pre-release was taken')
        except RuntimeError:
            pass
    finally:
        U._get = real_get

    # installing: new files in, the user's files kept, old compiled code gone
    work = tempfile.mkdtemp()
    new_zip = _toolkit_zip(os.path.join(work, 'new.zip'), '1.5.0',
                           {'AutoPocket/AutoPocket.py': 'new', 'FTCNew/FTCNew.py': 'added'})
    d = _installed('1.4.0')
    U.install(new_zip, d, 'v1.5')
    assert _read(d, 'FTCToolkit.py') == "VERSION = '1.5.0'\n"
    assert _read(d, 'AutoPocket/AutoPocket.py') == 'new' and _read(d, 'FTCNew/FTCNew.py') == 'added'
    assert _read(d, 'AutoPocket/settings.json') == 'mine' and _read(d, 'toolkit_settings.json') == 'pins'
    assert not os.path.exists(os.path.join(d, 'AutoPocket', '__pycache__'))
    # refused, nothing changed: another version, a ZIP that isn't the toolkit
    # (or writes outside its folder), a damaged download
    d = _installed('1.4.0')
    bad = [new_zip.replace('new.zip', 'b%d.zip' % i) for i in range(3)]
    _toolkit_zip(bad[0], '1.6.0', {})
    import zipfile
    with zipfile.ZipFile(bad[1], 'w') as z:
        z.writestr('FTCToolkit/FTCToolkit.manifest', '{"version": "1.5.0"}')
        z.writestr('FTCToolkit/FTCToolkit.py', 'x')
        z.writestr('FTCToolkit/../../evil.py', 'x')
    with open(bad[2], 'wb') as f:
        f.write(b'<html>not found</html>')
    for path in bad:
        try:
            U.install(path, d, 'v1.5')
            raise AssertionError('installed ' + path)
        except AssertionError:
            raise
        except Exception:
            pass
        assert _read(d, 'FTCToolkit.py') == "VERSION = '1.4.0'\n", path
    # a copy that fails half way: the old version is put back
    real_copy = U.shutil.copyfile
    n = [0]

    def flaky(a, b, **kw):
        if str(b).startswith(d):                # the second file into the toolkit
            n[0] += 1
            if n[0] == 2:
                raise IOError('disk full')
        return real_copy(a, b, **kw)
    U.shutil.copyfile = flaky
    try:
        U.install(new_zip, d, 'v1.5')
        raise AssertionError('no error')
    except IOError:
        pass
    finally:
        U.shutil.copyfile = real_copy
    assert n[0] >= 3                            # one copied, one failed, then put back
    assert _read(d, 'FTCToolkit.py') == "VERSION = '1.4.0'\n"
    assert _read(d, 'AutoPocket/AutoPocket.py') == 'old'
    assert _read(d, 'FTCToolkit.manifest') == json.dumps({'version': '1.4.0'})

    # the whole thing, as in Fusion
    class Ui(object):
        def __init__(self):
            self.shown, self.answers = [], []

        def messageBox(self, text, title, buttons, icon):
            self.shown.append((text, buttons))
            return self.answers.pop(0) if self.answers else 'ok'
    latest = {'tag': 'v1.5', 'url': 'https://github.com/x/releases/tag/v1.5', 'body': notes,
              'zip': 'https://a/z.zip'}
    opened, spawned, got = [], [], []

    def download(url, path):
        got.append(url)
        if url == 'broken':
            raise IOError('no connection')
        real_copy(new_zip, path)

    restarts = []

    def updater(version='1.4', rel=latest, works=True):
        app, ui = App(), Ui()
        d = _installed(version + '.0')
        up = U.Updater(app, ui, version, d, 'no_such_package', fetch=lambda: dict(rel),
                       download=download, open_url=opened.append, spawn=spawned.append,
                       restart=lambda: restarts.append(works) or works)
        return up, app, ui, d

    def run_all(app):
        while spawned or app.queue:
            while spawned:
                spawned.pop(0)()
            app.pump()
    # a newer version: asked once Fusion is idle; Yes updates the files
    up, app, ui, d = updater()
    up.start()
    assert len(spawned) == 1 and not ui.shown
    spawned.pop()()
    assert not ui.shown                         # not from the background thread
    ui.answers = ['yes']
    run_all(app)
    assert 'new version of the FTC Toolkit is available: v1.5 (you have v1.4)' in ui.shown[0][0]
    assert 'This fixes open pockets.' in ui.shown[0][0] and ui.shown[0][1] == 'yn'
    assert got == ['https://a/z.zip'] and _read(d, 'FTCToolkit.py') == "VERSION = '1.5.0'\n"
    # then the toolkit restarts by itself, nothing more asked
    assert 'restarts by itself' in ui.shown[0][0]
    assert restarts == [True] and len(ui.shown) == 1 and not opened
    up.stop()
    # it can't restart: the user is told to restart Fusion
    up, app, ui, d = updater(works=False)
    ui.answers = ['yes']
    up.start()
    run_all(app)
    assert restarts == [True, False] and len(ui.shown) == 2 and 'restart Fusion' in ui.shown[1][0]
    # a lab can turn the check off for everyone
    os.environ['FTCTOOLKIT_NO_UPDATES'] = '1'
    try:
        up, app, ui, d = updater()
        up.start()
        assert not spawned and not app.events
    finally:
        del os.environ['FTCTOOLKIT_NO_UPDATES']
    assert not app.events
    # No: nothing changes (asked again at the next start)
    up, app, ui, d = updater()
    ui.answers = ['no']
    up.start()
    run_all(app)
    assert len(ui.shown) == 1 and _read(d, 'FTCToolkit.py') == "VERSION = '1.4.0'\n"
    # the download fails: nothing changed, the page offered
    up, app, ui, d = updater(rel=dict(latest, zip='broken'))
    ui.answers = ['yes', 'yes']
    up.start()
    run_all(app)
    assert 'could not update itself (no connection)' in ui.shown[1][0]
    assert opened == [latest['url']] and _read(d, 'FTCToolkit.py') == "VERSION = '1.4.0'\n"
    # the release's file was replaced after the check: the new one is used
    up, app, ui, d = updater(rel=dict(latest, zip='broken'))
    answers = [dict(latest, zip='broken'), dict(latest)]
    up.fetch = lambda: answers.pop(0)
    ui.answers = ['yes']
    del got[:], restarts[:]
    up.start()
    run_all(app)
    assert got == ['broken', latest['zip']], got
    assert restarts == [True] and len(ui.shown) == 1
    assert _read(d, 'FTCToolkit.py') != "VERSION = '1.4.0'\n"
    # up to date, or no network: nothing shown at all
    for up, app, ui, d in (updater('1.5'), updater()):
        if up.version == '1.4':
            up.fetch = lambda: (_ for _ in ()).throw(IOError('offline'))
        up.start()
        run_all(app)
        assert not ui.shown


def test_restart_with_fusions_names():
    """Fusion loads an add-in under names of its own, and may not keep its
    main module or package in sys.modules: the restart after an update must
    work all the same."""
    import importlib.util
    kit_dir = os.path.join(BUILT, 'FTCToolkit')
    main = os.path.join(kit_dir, 'FTCToolkit.py')
    code = open(main).read()
    os.environ['FTCTOOLKIT_NO_UPDATES'] = '1'
    ui = APP.userInterface
    for pkg_name, main_name in [(kit_dir, os.path.join(kit_dir, 'FTCToolkit')),
                                ('AddIns_FTCToolkit', '__main__'),
                                (r'C:\Users/alber/AddIns/FTCToolkit',
                                 r'C:/Users/alber/AddIns/FTCToolkit/FTCToolkit')]:
        for m in [m for m in sys.modules if m.startswith('FTCToolkit')]:
            del sys.modules[m]
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [kit_dir]
        sys.modules[pkg_name] = pkg
        spec = importlib.util.spec_from_file_location(main_name, main)
        kit = importlib.util.module_from_spec(spec)
        kit.__package__ = pkg_name
        real_main = sys.modules.get('__main__')
        sys.modules[main_name] = kit
        spec.loader.exec_module(kit)
        # Fusion's main module has no package name of its own (seen on
        # Windows: __package__ empty), and Fusion holds it itself, not
        # through sys.modules
        kit.__package__ = None
        kit.__spec__ = None
        if main_name == '__main__':
            sys.modules['__main__'] = real_main
        else:
            del sys.modules[main_name]
        del sys.modules[pkg_name]
        kit.SETTINGS_FILE = os.path.join(tempfile.mkdtemp(), 'toolkit_settings.json')
        try:
            kit.run(None)
            assert len(ui.defs) == 12
            with open(main, 'w') as f:
                f.write(code.replace("VERSION = '%s'" % kit.VERSION, "VERSION = '9.9'"))
            assert kit._restart() is True
            new = kit._successor
            assert new is not kit and new.VERSION == '9.9' and new.AP is not kit.AP
            assert sys.modules['__main__'] is real_main
            assert len(ui.defs) == 12 and len(_ftc(ui).ctrls) == 12
            kit.stop(None)
            assert ui.defs == {} and 'FTCToolkitPanel' not in ui.panels
        finally:
            with open(main, 'w') as f:
                f.write(code)
    del os.environ['FTCTOOLKIT_NO_UPDATES']


if __name__ == '__main__':
    test_toolkit()
    print('test_toolkit ok')
    test_updates()
    print('test_updates ok')
    test_restart_with_fusions_names()
    print('test_restart_with_fusions_names ok')
