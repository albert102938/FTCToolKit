"""FTC Toolkit (Fusion 360 add-in): every FTC tool on one toolbar panel.

The toolkit adds an **FTC ToolKit** panel to the Solid tab. Every tool is in
the panel's drop-down and, at first, pinned to the panel as a button:

    Auto Pocket, Export (DXF or 3D print), Part Import, Buy List, and the Gear, Pulley, Belt,
    Sprocket, Chain, Spacer and Standoff generators, and the Screw Tool.

The user can pin or unpin any of them, or give it a keyboard shortcut, with
Fusion's own menu (the three dots next to a tool in the drop-down); the pins
are remembered when Fusion restarts. Each tool opens its own dialog, exactly
as the separate add-ins do.

The tools live in the sub-folders next to this file (copies of the separate
add-ins, put there by dev/tools/build.py); here they register their commands
without toolbar buttons of their own, under ids of their own so the toolkit
and the separate add-ins never clash, and with names without the "FTC "
prefix (they are on the FTC ToolKit panel already).

Each time Fusion starts, the toolkit looks for a newer release on GitHub
in the background and, if the user wants, updates itself; see updates.py.
"""

import json
import os
import traceback

import adsk.core

from .AutoPocket import AutoPocket as AP
from .FTCGears import FTCGears as GEARS
from .FTCPulleys import FTCPulleys as PULLEYS
from .FTCBelts import FTCBelts as BELTS
from .FTCSprockets import FTCSprockets as SPROCKETS
from .FTCChains import FTCChains as CHAINS
from .FTCSpacers import FTCSpacers as SPACERS
from .FTCStandoffs import FTCStandoffs as STANDOFFS
from .FTCScrews import FTCScrews as SCREWS
from .FTCExport import FTCExport as EXPORT
from .FTCPartImport import FTCPartImport as PARTIMPORT
from .FTCBuyList import FTCBuyList as BUYLIST
from . import updates

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = '1.5'
WORKSPACE_ID = 'FusionSolidEnvironment'
TAB_ID = 'SolidTab'
FTC_PANEL_ID = 'FTCToolkitPanel'
FTC_PANEL_NAME = 'FTC ToolKit'
PANEL_ID = 'SolidCreatePanel'          # where the tools go if no panel of their own can be made
SETTINGS_FILE = os.path.join(HERE, 'toolkit_settings.json')
PREFIX = 'FTCToolkit_'

# (key, folder with its icons), in the panel's order
TOOLS = [
    ('autopocket', 'AutoPocket'),
    ('export', 'FTCExport'),
    ('partimport', 'FTCPartImport'),
    ('buylist', 'FTCBuyList'),
    ('gears', 'FTCGears'),
    ('pulleys', 'FTCPulleys'),
    ('belts', 'FTCBelts'),
    ('sprockets', 'FTCSprockets'),
    ('chains', 'FTCChains'),
    ('spacers', 'FTCSpacers'),
    ('standoffs', 'FTCStandoffs'),
    ('screws', 'FTCScrews'),
]
KEYS = [k for k, _f in TOOLS]
DEFAULT_PINNED = list(KEYS)     # all of them fit on the panel
# the tools of v1.2, whose settings file doesn't list the tools it knew: a
# tool added since then starts pinned even if the user unpinned others
V12_KEYS = ['autopocket', 'exportdxf', 'partimport', 'gears', 'pulleys', 'belts', 'sprockets',
            'chains', 'spacers', 'standoffs']
CLASS_TOOLS = {'gears': GEARS, 'pulleys': PULLEYS, 'belts': BELTS, 'sprockets': SPROCKETS,
               'chains': CHAINS, 'spacers': SPACERS, 'standoffs': STANDOFFS, 'screws': SCREWS,
               'export': EXPORT, 'partimport': PARTIMPORT,
               'buylist': BUYLIST}

_app = None
_ui = None
_panel = None          # the toolbar panel the tools are on
_own_panel = False     # True if it is the FTC ToolKit panel made here
_controls = {}         # tool key -> its control on the panel
_updates = None        # the update check (updates.Updater)
_context = None
_successor = None      # this toolkit, loaded again after an update
_settings = {}


def _load_settings():
    try:
        with open(SETTINGS_FILE, 'r') as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}


def _save_settings():
    try:
        with open(SETTINGS_FILE, 'w') as f:
            json.dump(_settings, f, indent=1)
    except Exception:
        pass


def _pinned():
    """The tools with a button of their own on the panel, as the panel shows
    them now (the user pins and unpins them with Fusion's own menu)."""
    out = []
    for key in KEYS:
        c = _controls.get(key)
        try:
            if c is not None and getattr(c, 'isValid', True) and c.isPromoted:
                out.append(key)
        except Exception:
            pass
    return out


def _cmd_id(key):
    if key == 'autopocket':
        return AP.CMD_ID
    return CLASS_TOOLS[key].tool.CMD_ID


def _prepare_tools():
    """Sub-tools: no toolbar buttons, command ids of the toolkit's own, names
    without "FTC "."""
    if not AP.CMD_ID.startswith(PREFIX):
        AP.CMD_ID = PREFIX + AP.CMD_ID
    AP.PANEL_IDS = []
    for mod in CLASS_TOOLS.values():
        t = mod.tool
        if not t.CMD_ID.startswith(PREFIX):
            t.CMD_ID = PREFIX + t.CMD_ID
        if t.NAME.startswith('FTC '):
            t.NAME = t.NAME[len('FTC '):]
        t.PANEL = None


def run(context):
    global _app, _ui, _context
    _context = context
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface
        _prepare_tools()
        AP.run(context)
        for mod in CLASS_TOOLS.values():
            mod.run(context)
        _settings.clear()
        _settings.update(_load_settings())
        _add_buttons()
        _start_updates()
    except Exception:
        if _ui:
            _ui.messageBox('FTC Toolkit failed to load:\n' + traceback.format_exc())


def _start_updates():
    """Look for a new version (in the background, after everything else has
    loaded); the user is asked once Fusion is idle."""
    global _updates
    try:
        _updates = updates.Updater(_app, _ui, VERSION, HERE, _package(), restart=_restart)
        _updates.start()
    except Exception:
        pass        # never a reason for the tools not to load


def _package():
    """The toolkit's package name. Fusion runs this file without one of its
    own; the modules it imports (updates) carry the one their relative
    imports really use."""
    spec = globals().get('__spec__')
    return (getattr(updates, '__package__', None) or updates.__name__.rpartition('.')[0]
            or __package__ or (spec.parent if spec is not None else ''))


def _restart():
    """After an update: the toolkit stops and starts again with the new
    files, inside Fusion. True once the new version runs. If the new code
    can't even be loaded, nothing is stopped."""
    global _successor
    updates.log(HERE, 'restart: v%s running, on disk %s' % (VERSION, updates.disk_version(HERE)))
    new = updates.reload_main(__name__, _package(), os.path.abspath(__file__), HERE)
    stop(_context)
    new.run(_context)
    panel = getattr(new, '_panel', None)
    updates.log(HERE, 'restart: now running v%s from %s, panel %r' % (
        getattr(new, 'VERSION', '?'), getattr(new, '__file__', '?'),
        getattr(panel, 'name', None)))
    # Fusion still knows this module: its stop() now stops the new one
    _successor = new
    return True


def _make_panel():
    """The FTC ToolKit panel on the Solid tab (None if this Fusion can't add one)."""
    ws = _ui.workspaces.itemById(WORKSPACE_ID)
    if ws is None:
        return None
    try:
        tab = ws.toolbarTabs.itemById(TAB_ID)
        panels = tab.toolbarPanels if tab else ws.toolbarPanels
        panel = panels.itemById(FTC_PANEL_ID)
        if panel is None:
            panel = panels.add(FTC_PANEL_ID, FTC_PANEL_NAME, '', False)
        return panel
    except Exception:
        return None


def _add_buttons():
    """Every tool on the FTC ToolKit panel: the pinned ones as buttons, all of
    them in the panel's drop-down (in the Create drop-down if no panel of its
    own can be made)."""
    global _panel, _own_panel
    _controls.clear()
    panel = _make_panel()
    _own_panel = panel is not None
    if panel is None:
        ws = _ui.workspaces.itemById(WORKSPACE_ID)
        panel = ws.toolbarPanels.itemById(PANEL_ID) if ws else None
    _panel = panel
    if panel is None:
        return
    pins = list(_settings.get('pins', DEFAULT_PINNED)) if _own_panel else []
    if _own_panel and 'pins' in _settings:
        known = _settings.get('known', V12_KEYS)
        pins += [k for k in DEFAULT_PINNED if k not in known and k not in pins]
    for key in KEYS:
        d = _ui.commandDefinitions.itemById(_cmd_id(key))
        if d is None:
            continue
        c = panel.controls.itemById(d.id) or panel.controls.addCommand(d)
        try:
            c.isPromoted = key in pins
            c.isPromotedByDefault = key in DEFAULT_PINNED and _own_panel
        except Exception:
            pass
        _controls[key] = c


def _remove_buttons():
    global _panel
    panel = _panel
    if panel is None:
        return
    if _controls and _own_panel:
        # remember what is pinned now (pinned with Fusion's own menu)
        _settings['pins'] = _pinned()
        _settings['known'] = list(KEYS)
        _save_settings()
    for c in list(_controls.values()):
        try:
            c.deleteMe()
        except Exception:
            pass
    _controls.clear()
    if _own_panel:
        try:
            panel.deleteMe()
        except Exception:
            pass
    _panel = None


def stop(context):
    if _successor is not None:
        return _successor.stop(context)
    try:
        _remove_buttons()
        if _updates is not None:
            _updates.stop()
        AP.stop(context)
        for mod in CLASS_TOOLS.values():
            mod.stop(context)
    except Exception:
        if _ui:
            _ui.messageBox('FTC Toolkit failed to unload:\n' + traceback.format_exc())
