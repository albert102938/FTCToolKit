"""FTC Buy List (Fusion 360 add-in).

Reads every part in the design and writes the list of what to buy: each
part's name, SKU, quantity and a link to its page, grouped by maker
(goBILDA, REV Robotics, AndyMark, Offset Robotics, Plex, McMaster-Carr,
...), as an Excel workbook or a CSV file. A part is recognised by its maker's
SKU in its name or part number (STEP models from the makers are named after
it) or by what Part Import recorded on it.
"""

import os
import re
import subprocess
import sys
import traceback

import adsk.core
import adsk.fusion

from .ftccad import addin
from . import buylist as BL
from . import partfetch as PF

HERE = os.path.dirname(os.path.abspath(__file__))
ATTR_GROUP = 'FTCToolkit'           # the attributes Part Import puts on a part
FORMATS = [('xlsx', 'Excel workbook (.xlsx)'), ('csv', 'CSV file (.csv)')]


def _desktop():
    home = os.path.expanduser('~')
    d = os.path.join(home, 'Desktop')
    return d if os.path.isdir(d) else home


class BuyListTool(addin.Tool):
    CMD_ID = 'FTCBuyListCmd'
    NAME = 'FTC Buy List'
    TIP = ('List every part in the design to buy: name, SKU, quantity and link, grouped by maker '
           '(goBILDA, REV, AndyMark, ...), saved as an Excel or CSV file.')
    OK_TEXT = 'Save list'
    DEFAULTS = {'folder': '', 'format': 'xlsx', 'made': False, 'online': True, 'open': True}

    def __init__(self, here):
        addin.Tool.__init__(self, here)
        self.nodes, self.root_key, self.design_name = {}, None, 'Robot'

    # -- the dialog ----------------------------------------------------------------
    def build_inputs(self, inputs, d):
        design = adsk.fusion.Design.cast(self.app.activeProduct)
        self.nodes, self.root_key = design_nodes(design) if design else ({}, None)
        self.design_name = design_name(self.app, design)
        folder = inputs.addStringValueInput('folder', 'Folder', d['folder'] or _desktop())
        folder.tooltip = 'Where the list is saved. Made if it does not exist.'
        inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
        name = inputs.addStringValueInput('name', 'File name', '%s - Buy list' % self.design_name)
        name.tooltip = 'The name of the file (its extension is added).'
        self.choice(inputs, 'format', 'Format', FORMATS, d['format'],
                    'Excel: a sheet with every maker, and a sheet per maker, with links. '
                    'CSV: one plain table, opens in any spreadsheet.')
        self.check(inputs, 'online', 'Find product pages online', d['online'],
                   'Looks each part up on its maker\'s site, for its page and its full name. '
                   'Remembered, so the next list needs no internet. Off: a search link instead.')
        self.check(inputs, 'made', 'List made parts too', d['made'],
                   'Also lists the parts with no SKU (plates, printed and cut parts), one line '
                   'each, so you see what to make as well.')
        self.check(inputs, 'open', 'Open the list when done', d['open'])

    def read(self, inputs):
        return {'folder': inputs.itemById('folder').value.strip(),
                'name': inputs.itemById('name').value.strip(),
                'format': self.key_of(inputs.itemById('format'), FORMATS),
                'online': inputs.itemById('online').value,
                'made': inputs.itemById('made').value,
                'open': inputs.itemById('open').value,
                'preview': False}            # nothing to preview: OK saves the list

    def on_input(self, inputs, changed_id):
        if changed_id != 'browse':
            return
        inputs.itemById('browse').value = False
        dlg = self.ui.createFolderDialog()
        dlg.title = 'Folder for the buy list'
        start = inputs.itemById('folder').value
        if os.path.isdir(start):
            dlg.initialDirectory = start
        if dlg.showDialog() == adsk.core.DialogResults.DialogOK:
            inputs.itemById('folder').value = dlg.folder

    def validate(self, d):
        root = self.nodes.get(self.root_key)
        if root is None or not root.uses:
            return 'The design has no components: nothing to list.'
        if not d['folder']:
            return 'Choose a folder for the list.'
        if not d['name']:
            return 'Type a file name.'
        return ''

    def items(self, d):
        return BL.collect(self.nodes, self.root_key, d['made'])

    def info(self, d):
        items = self.items(d)
        if not items:
            return ('No part with a maker\'s SKU was found. Parts are recognised by their SKU in '
                    'the component\'s name or part number (e.g. 1120-0001-0048, REV-41-1300).')
        lines = ['<b>%s</b>' % BL.summary(items)]
        for _k, name, its in BL.grouped(items):
            lines.append('%s: %d part%s, %d piece%s' % (
                name, len(its), '' if len(its) == 1 else 's', sum(i.qty for i in its),
                '' if sum(i.qty for i in its) == 1 else 's'))
        lines.append('Saved as %s' % self.path(d))
        return '<br>'.join(lines)

    def path(self, d):
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', d['name']).strip(' .') or 'Buy list'
        return os.path.join(d['folder'], '%s.%s' % (name, d['format']))

    # -- the list ------------------------------------------------------------------
    def make(self, design, d):
        items = self.items(d)
        if not items:
            self.ui.messageBox('No part with a maker\'s SKU was found in this design.', self.NAME)
            return
        BL.from_library(items, PF.default_library())
        if d['online']:
            bar = Progress(self.ui, len([i for i in items if i.sku]))
            try:
                BL.look_up_pages(items, os.path.join(PF.user_data_dir(), 'buy_list_pages.json'),
                                 log=bar.step)
            finally:
                bar.close()
        BL.finish(items)
        path = self.path(d)
        os.makedirs(d['folder'], exist_ok=True)
        try:
            if d['format'] == 'csv':
                BL.write_csv(items, path)
            else:
                BL.write_xlsx(items, path, '%s - Buy list' % self.design_name)
        except (IOError, OSError) as e:
            self.ui.messageBox('Could not save %s:\n%s\n\nIs it open in Excel? Close it and try '
                               'again.' % (path, e), self.NAME)
            return
        self.ui.messageBox('%s.\n\nSaved as\n%s' % (BL.summary(items), path), self.NAME)
        if d['open']:
            open_file(path)


class Progress(object):
    """Fusion's progress window while parts are looked up online (not on a
    Mac, where letting Fusion draw it mid-command can upset the command)."""

    def __init__(self, ui, total):
        self.dlg, self.n = None, 0
        if sys.platform == 'darwin' or total < 3:
            return
        try:
            self.dlg = ui.createProgressDialog()
            self.dlg.isCancelButtonShown = False
            self.dlg.show('FTC Buy List', 'Looking up parts online...', 0, max(total, 1), 0)
        except Exception:
            self.dlg = None

    def step(self, msg):
        self.n += 1
        if self.dlg is not None:
            try:
                self.dlg.message = msg
                self.dlg.progressValue = self.n
                adsk.doEvents()
            except Exception:
                pass

    def close(self):
        if self.dlg is not None:
            try:
                self.dlg.hide()
            except Exception:
                pass


# -- reading the design ----------------------------------------------------------------
# Each component is read once, however many times it is used: its direct
# occurrences say which components it holds and how many of each, and the
# buy list multiplies that up the assembly. A bought part (one with a SKU)
# is not looked into, so a motor's hundreds of pieces are never read.
def _comp_key(comp):
    for prop in ('id', 'entityToken'):
        try:
            v = getattr(comp, prop)
            if v:
                return v
        except Exception:
            pass
    return comp.name


def part_import_attrs(design):
    """{component key: {maker, sku, page, title}} of the parts Part Import
    brought in, found with one search of the design per attribute."""
    out = {}
    for key in ('maker', 'sku', 'page', 'title'):
        try:
            found = design.findAttributes(ATTR_GROUP, key)
        except Exception:
            continue
        for a in found:
            try:
                comp = adsk.fusion.Component.cast(a.parent)
                if comp is not None and a.value:
                    out.setdefault(_comp_key(comp), {})[key] = a.value
            except Exception:
                pass
    return out


def _text(comp, prop):
    try:
        return getattr(comp, prop) or ''
    except Exception:
        return ''


def design_nodes(design):
    """The design's components as buylist.Node (key -> Node), and the root
    component's key."""
    attrs = part_import_attrs(design)
    root = design.rootComponent
    root_key = _comp_key(root)
    nodes = {}
    todo = [(root, root_key)]
    while todo:
        comp, key = todo.pop()
        if key in nodes:
            continue
        node = nodes[key] = BL.Node(key, _text(comp, 'name'), _text(comp, 'partNumber'),
                                    _text(comp, 'description'), attrs.get(key, {}))
        if key != root_key and BL.identify(node)[0]:
            continue                          # bought: its insides are part of it
        counts = {}
        try:
            occs = comp.occurrences
            for i in range(occs.count):
                child = occs.item(i).component
                ck = _comp_key(child)
                counts[ck] = counts.get(ck, 0) + 1
                if counts[ck] == 1 and ck not in nodes:
                    todo.append((child, ck))
        except Exception:
            pass
        node.uses = list(counts.items())
        try:
            node.has_bodies = comp.bRepBodies.count > 0
        except Exception:
            node.has_bodies = True
    return nodes, root_key


def design_name(app, design):
    try:
        doc = app.activeDocument
        if doc and doc.name:
            return re.sub(r'\s+v\d+$', '', doc.name)
    except Exception:
        pass
    try:
        return design.rootComponent.name
    except Exception:
        return 'Robot'


def open_file(path):
    try:
        if sys.platform.startswith('win'):
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
    except Exception:
        traceback.print_exc()


tool = BuyListTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
