"""FTC Toolkit (Fusion 360 add-in): every FTC tool behind one button.

The button opens a small menu with one row per tool (its icon and name; hover
a row for a picture of what it makes). Clicking a row closes the menu and
opens that tool's own dialog, exactly as the separate add-ins do:

    Auto Pocket, the Gear, Pulley, Belt, Sprocket, Chain and Spacer generators,
    and DXF Export.

The tools live in the sub-folders next to this file (copies of the separate
add-ins, put there by dev/tools/build.py); here they register their commands
without toolbar buttons of their own, under ids of their own so the toolkit
and the separate add-ins never clash.
"""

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
PANEL_ID = 'SolidCreatePanel'
WORKSPACE_ID = 'FusionSolidEnvironment'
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
        except Exception:
            _ui.messageBox('FTC Toolkit:\n' + traceback.format_exc())


class MenuCreated(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = args.command
            cmd.isOKButtonVisible = False
            cmd.cancelButtonText = 'Close'
            try:
                cmd.setDialogInitialSize(260, 420)
            except Exception:
                pass
            inputs = cmd.commandInputs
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
        ws = _ui.workspaces.itemById(WORKSPACE_ID)
        panel = ws.toolbarPanels.itemById(PANEL_ID) if ws else None
        if panel and not panel.controls.itemById(MENU_ID):
            ctrl = panel.controls.addCommand(cmd_def)
            try:
                ctrl.isPromoted = True
                ctrl.isPromotedByDefault = True
            except Exception:
                pass
    except Exception:
        if _ui:
            _ui.messageBox('FTC Toolkit failed to load:\n' + traceback.format_exc())


def stop(context):
    try:
        ws = _ui.workspaces.itemById(WORKSPACE_ID)
        panel = ws.toolbarPanels.itemById(PANEL_ID) if ws else None
        ctrl = panel.controls.itemById(MENU_ID) if panel else None
        if ctrl:
            ctrl.deleteMe()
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
