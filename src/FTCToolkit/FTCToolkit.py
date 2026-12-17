"""FTC Toolkit (Fusion 360 add-in): every FTC tool behind one button.

The button, on the toolkit's own **FTC** panel of the toolbar, opens a menu
of cards (menu.html in the dialog: big icons in groups, a search box, a
picture of what the tool makes on hover). Clicking a card closes the menu and
opens that tool's own dialog, exactly as the separate add-ins do:

    Auto Pocket, the Gear, Pulley, Belt, Sprocket, Chain, Spacer and Standoff
    generators, and DXF Export.

A pinned tool gets its own button on the FTC panel. Every tool is in the
panel's list, so Fusion lets the user give it a keyboard shortcut or put it
in the S box. Where the cards can't be shown, the menu is a plain list.

The tools live in the sub-folders next to this file (copies of the separate
add-ins, put there by dev/tools/build.py); here they register their commands
without toolbar buttons of their own, under ids of their own so the toolkit
and the separate add-ins never clash.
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
from .FTCExportDXF import FTCExportDXF as EXPORT

HERE = os.path.dirname(os.path.abspath(__file__))
RESOURCES = os.path.join(HERE, 'resources')
MENU_ID = 'FTCToolkitMenuCmd'
VERSION = '1.1'
MENU_NAME = 'FTC Toolkit'
MENU_TIP = ('FTC tools in one place: Auto Pocket, the gear, pulley, belt, sprocket, chain, '
            'spacer and standoff generators, and DXF Export. Pick one from the menu to open it. (v%s)'
            % VERSION)
PANEL_ID = 'SolidCreatePanel'          # where the button goes if no panel of its own can be made
TAB_ID = 'SolidTab'
FTC_PANEL_ID = 'FTCToolkitPanel'
FTC_PANEL_NAME = 'FTC'
WORKSPACE_ID = 'FusionSolidEnvironment'
MENU_HTML = os.path.join(HERE, 'menu.html')
SETTINGS_FILE = os.path.join(HERE, 'toolkit_settings.json')
DEFAULT_PINNED = ['autopocket']
PICK_EVENT = 'FTCToolkitPickTool'
PREFIX = 'FTCToolkit_'

# (key, menu label, what it does, folder with its icons)
TOOLS = [
    ('autopocket', 'Auto Pocket', 'Lighten a flat plate with pockets and ribs.', 'AutoPocket'),
    ('gears', 'Gear Generator', 'Spur, helical and double-helical gears.', 'FTCGears'),
    ('pulleys', 'Pulley Generator', 'GT2, GT3 and HTD 5M timing pulleys.', 'FTCPulleys'),
    ('belts', 'Belt Generator', 'A timing belt around two pulleys.', 'FTCBelts'),
    ('sprockets', 'Sprocket Generator', 'Sprockets for goBILDA 8 mm, #25 and #35 chain.',
     'FTCSprockets'),
    ('chains', 'Chain Generator', 'A roller chain around two sprockets.', 'FTCChains'),
    ('spacers', 'Spacer Generator', 'A spacer between two faces, on a shaft or hole.',
     'FTCSpacers'),
    ('standoffs', 'Standoff Generator', 'goBILDA standoffs standing on the holes you pick.',
     'FTCStandoffs'),
    ('exportdxf', 'DXF Export', 'Many plates to DXF files in one folder, for CNC.', 'FTCExportDXF'),
]
CLASS_TOOLS = {'gears': GEARS, 'pulleys': PULLEYS, 'belts': BELTS, 'sprockets': SPROCKETS,
               'chains': CHAINS, 'spacers': SPACERS, 'standoffs': STANDOFFS,
               'exportdxf': EXPORT}

_app = None
_ui = None
_handlers = []
_panel = None          # the toolbar panel the toolkit's buttons are on
_own_panel = False     # True if it is the FTC panel made here
_controls = {}         # tool key -> its control on the FTC panel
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
    """Tools with a button of their own on the panel, as the panel shows
    them now (a tool can also be pinned with Fusion's own menu)."""
    if not _controls:
        return [k for k in _settings.get('pinned', DEFAULT_PINNED)]
    out = []
    for key, _l, _t, _f in TOOLS:
        c = _controls.get(key)
        try:
            if c is not None and getattr(c, 'isValid', True) and c.isPromoted:
                out.append(key)
        except Exception:
            pass
    return out


def _set_pinned(key, on):
    c = _controls.get(key)
    if c is not None:
        try:
            c.isPromoted = bool(on)
        except Exception:
            pass
    pins = [k for k in _pinned() if k != key]
    if on:
        pins.append(key)
    _settings['pinned'] = [k for k, _l, _t, _f in TOOLS if k in pins]
    _save_settings()


def _state():
    return {'pinned': _pinned(), 'version': VERSION}


def _cmd_id(key):
    if key == 'autopocket':
        return AP.CMD_ID
    return CLASS_TOOLS[key].tool.CMD_ID


def _prepare_tools():
    """Sub-tools: no toolbar buttons, command ids of the toolkit's own."""
    if not AP.CMD_ID.startswith(PREFIX):
        AP.CMD_ID = PREFIX + AP.CMD_ID
    AP.PANEL_IDS = []
    for mod in CLASS_TOOLS.values():
        t = mod.tool
        if not t.CMD_ID.startswith(PREFIX):
            t.CMD_ID = PREFIX + t.CMD_ID
        t.PANEL = None


class PickHandler(adsk.core.CustomEventHandler):
    """Runs after the menu's own event has returned: close the menu, open the
    chosen tool."""

    def notify(self, args):
        try:
            key = args.additionalInfo
            if key == '__menu__':
                # the menu again, in the other view
                try:
                    if _ui.activeCommand == MENU_ID:
                        _ui.terminateActiveCommand()
                except Exception:
                    pass
                _ui.commandDefinitions.itemById(MENU_ID).execute()
                return
            cmd_def = _ui.commandDefinitions.itemById(_cmd_id(key))
            if cmd_def is None:
                return
            try:
                if _ui.activeCommand == MENU_ID:
                    _ui.terminateActiveCommand()
            except Exception:
                pass
            cmd_def.execute()
        except Exception:
            _ui.messageBox('FTC Toolkit could not open the tool:\n' + traceback.format_exc())


class MenuChanged(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            inp = args.input
            if inp.id.startswith('pick_'):
                _app.fireCustomEvent(PICK_EVENT, inp.id[len('pick_'):])
            elif inp.id in ('cards', 'list'):
                _settings['menu'] = inp.id
                _save_settings()
                _app.fireCustomEvent(PICK_EVENT, '__menu__')
        except Exception:
            _ui.messageBox('FTC Toolkit:\n' + traceback.format_exc())


class MenuHTML(adsk.core.HTMLEventHandler):
    """Messages from the cards (menu.html)."""

    def notify(self, args):
        try:
            action, data = args.action, args.data
            if action == 'state':
                args.returnData = json.dumps(_state())
            elif action == 'pick':
                if data in [k for k, _l, _t, _f in TOOLS]:
                    _app.fireCustomEvent(PICK_EVENT, data)
            elif action == 'pin':
                d = json.loads(data)
                if d.get('key') in _controls or d.get('key') in [k for k, _l, _t, _f in TOOLS]:
                    _set_pinned(d['key'], d.get('on'))
                args.returnData = json.dumps(_state())
            elif action == 'list':
                _settings['menu'] = 'list'
                _save_settings()
                _app.fireCustomEvent(PICK_EVENT, '__menu__')
        except Exception:
            _ui.messageBox('FTC Toolkit:\n' + traceback.format_exc())


def _list_menu(cmd, inputs):
    """One row per tool: the plain menu, where the cards can't be shown."""
    for key, label, tip, folder in TOOLS:
        res = os.path.join(HERE, folder, 'resources')
        b = inputs.addBoolValueInput('pick_' + key, label, False, res, False)
        b.tooltip = label
        b.tooltipDescription = tip
        clip = os.path.join(res, 'toolclip.png')
        if os.path.exists(clip):
            try:
                b.toolClipFilename = clip
            except Exception:
                pass


def _card_menu(cmd, inputs):
    """The cards (menu.html); False if this Fusion can't show them."""
    if not os.path.exists(MENU_HTML):
        return False
    try:
        br = inputs.addBrowserCommandInput('menu', '', MENU_HTML, 640, 900)
    except Exception:
        return False
    if br is None:
        return False
    h = MenuHTML()
    cmd.incomingFromHTML.add(h)
    _handlers.append(h)
    # a way to the plain list that works even if the page stays blank
    try:
        b = inputs.addBoolValueInput('list', 'Show as a list', False, '', False)
        b.tooltip = 'The tools as a plain list (if the cards above don\'t show).'
    except Exception:
        pass
    return True


class MenuCreated(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = args.command
            cmd.isOKButtonVisible = False
            cmd.cancelButtonText = 'Close'
            inputs = cmd.commandInputs
            cards = _settings.get('menu', 'cards') != 'list' and _card_menu(cmd, inputs)
            if not cards:
                _list_menu(cmd, inputs)
                try:
                    b = inputs.addBoolValueInput('cards', 'Show as cards', False, '', False)
                    b.tooltip = 'The menu with big icons, groups and a search box.'
                except Exception:
                    pass
            try:
                if cards:
                    cmd.setDialogInitialSize(360, 730)
                else:
                    cmd.setDialogInitialSize(260, 440)
            except Exception:
                pass
            h = MenuChanged()
            cmd.inputChanged.add(h)
            _handlers.append(h)
        except Exception:
            _ui.messageBox('FTC Toolkit failed:\n' + traceback.format_exc())


def run(context):
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface
        _prepare_tools()
        AP.run(context)
        for mod in CLASS_TOOLS.values():
            mod.run(context)

        try:
            _app.unregisterCustomEvent(PICK_EVENT)
        except Exception:
            pass
        ev = _app.registerCustomEvent(PICK_EVENT)
        ph = PickHandler()
        ev.add(ph)
        _handlers.append(ph)

        cmd_def = _ui.commandDefinitions.itemById(MENU_ID)
        if cmd_def:
            cmd_def.deleteMe()
        cmd_def = _ui.commandDefinitions.addButtonDefinition(MENU_ID, MENU_NAME, MENU_TIP, RESOURCES)
        clip = os.path.join(RESOURCES, 'toolclip.png')
        if os.path.exists(clip):
            try:
                cmd_def.toolClipFilename = clip
            except Exception:
                pass
        h = MenuCreated()
        cmd_def.commandCreated.add(h)
        _handlers.append(h)
        _settings.clear()
        _settings.update(_load_settings())
        _add_buttons(cmd_def)
    except Exception:
        if _ui:
            _ui.messageBox('FTC Toolkit failed to load:\n' + traceback.format_exc())


def _make_panel():
    """The FTC panel on the Solid tab (None if this Fusion can't add one)."""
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


def _add_buttons(cmd_def):
    """The menu button, and every tool (pinned ones as buttons, the rest in
    the panel's list), on the FTC panel; just the menu button on the Create
    panel if no panel of its own can be made."""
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
    ctrl = panel.controls.itemById(MENU_ID) or panel.controls.addCommand(cmd_def)
    try:
        ctrl.isPromoted = True
        ctrl.isPromotedByDefault = True
    except Exception:
        pass
    if not _own_panel:
        return
    pins = _settings.get('pinned', DEFAULT_PINNED)
    for key, _l, _t, _f in TOOLS:
        d = _ui.commandDefinitions.itemById(_cmd_id(key))
        if d is None:
            continue
        c = panel.controls.itemById(d.id) or panel.controls.addCommand(d)
        try:
            c.isPromoted = key in pins
            c.isPromotedByDefault = False
        except Exception:
            pass
        _controls[key] = c


def _remove_buttons():
    global _panel
    panel = _panel
    if panel is None:
        return
    if _controls:
        # remember what is pinned now, Fusion's own pins included
        _settings['pinned'] = _pinned()
        _save_settings()
    for key, c in list(_controls.items()):
        try:
            c.deleteMe()
        except Exception:
            pass
    _controls.clear()
    try:
        ctrl = panel.controls.itemById(MENU_ID)
        if ctrl:
            ctrl.deleteMe()
    except Exception:
        pass
    if _own_panel:
        try:
            panel.deleteMe()
        except Exception:
            pass
    _panel = None


def stop(context):
    try:
        _remove_buttons()
        cmd_def = _ui.commandDefinitions.itemById(MENU_ID)
        if cmd_def:
            cmd_def.deleteMe()
        try:
            _app.unregisterCustomEvent(PICK_EVENT)
        except Exception:
            pass
        AP.stop(context)
        for mod in CLASS_TOOLS.values():
            mod.stop(context)
        _handlers[:] = []
    except Exception:
        if _ui:
            _ui.messageBox('FTC Toolkit failed to unload:\n' + traceback.format_exc())
