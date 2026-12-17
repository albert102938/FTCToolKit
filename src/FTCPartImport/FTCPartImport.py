"""FTC Part Import (Fusion 360 add-in).

Paste the link of a part's page on goBILDA, REV Robotics or AndyMark (or
type its SKU) and the part's STEP model is found on the page, downloaded,
unzipped and imported into the open design, as a component of its own.

Every part downloaded is kept in a parts library (Documents/FTC Parts), so
the next time it imports at once, without the internet. A STEP or ZIP file
downloaded by hand (from any site) can be imported the same way.
"""

import json
import os
import re
import traceback
import webbrowser

import adsk.core
import adsk.fusion

from .ftccad import addin
from . import partfetch as PF

HERE = os.path.dirname(os.path.abspath(__file__))

MAKERS = [('auto', 'From the link or SKU'), ('gobilda', 'goBILDA'), ('rev', 'REV Robotics'),
          ('andymark', 'AndyMark')]
MAX_MODELS = 120          # rows in the model list


class ImportTool(addin.Tool):
    CMD_ID = 'FTCPartImportCmd'
    NAME = 'FTC Part Import'
    TIP = ('Paste the link of a goBILDA, REV or AndyMark part (or type its SKU): its STEP model is '
           'downloaded, unzipped and imported into this design.')
    OK_TEXT = 'Import'
    DEFAULTS = {'maker': 'auto', 'library': ''}

    def __init__(self, here):
        addin.Tool.__init__(self, here)
        self.part = None          # what the link or SKU names (partfetch.Part)
        self.error = ''           # why it could not be looked up
        self.looked_up = None     # (text, maker) of self.part / self.error
        self.local = ''           # a file picked with "Import a file..."

    # -- the dialog ----------------------------------------------------------------
    def build_inputs(self, inputs, d):
        self.part, self.error, self.looked_up, self.local = None, '', None, ''
        src = inputs.addStringValueInput('source', 'Link or SKU', '')
        src.tooltip = ('Paste the address of the part\'s page, e.g.\n'
                       'https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/\n'
                       'or type its SKU: 1120-0001-0048, REV-41-1300, am-4630.')
        self.choice(inputs, 'maker', 'Maker', MAKERS, d['maker'],
                    'Whose part the SKU is. A link says it itself; goBILDA, REV and AndyMark '
                    'SKUs are recognised too.')
        b = inputs.addBoolValueInput('find', 'Find the part', False, '', False)
        b.tooltip = 'Look the part up (also done by itself when a link or a whole SKU is pasted).'
        dd = inputs.addDropDownCommandInput('model', 'Model',
                                            adsk.core.DropDownStyles.TextListDropDownStyle)
        dd.tooltip = 'The page offers several models (sizes, or the parts of a kit): pick one.'
        dd.isVisible = False
        b = inputs.addBoolValueInput('page', 'Open the part\'s page', False, '', False)
        b.isVisible = False
        b = inputs.addBoolValueInput('file', 'Import a file...', False, '', False)
        b.tooltip = ('A STEP file or a ZIP you downloaded yourself (from any site): it is '
                     'unzipped and imported.')
        lib = inputs.addStringValueInput('library', 'Parts library', d['library'] or
                                         PF.default_library())
        lib.tooltip = ('Where downloaded parts are kept, one folder per maker and SKU. A part '
                       'already there imports without the internet.')

    def read(self, inputs):
        d = {'source': inputs.itemById('source').value.strip(),
             'maker': self.key_of(inputs.itemById('maker'), MAKERS),
             'library': inputs.itemById('library').value.strip(),
             'model': 0, 'local': self.local, 'part': self.part,
             'preview': False}            # nothing to preview: OK imports
        dd = inputs.itemById('model')
        for i in range(dd.listItems.count):
            if dd.listItems.item(i).isSelected:
                d['model'] = i
        return d

    def save(self, d):
        if d.get('library') == PF.default_library():
            d = dict(d, library='')       # follow the default if it moves
        addin.Tool.save(self, d)

    def on_input(self, inputs, changed_id):
        if changed_id in ('find', 'page', 'file'):
            inputs.itemById(changed_id).value = False
        if changed_id == 'file':
            path = self._pick_file()
            if path:
                self.local = path
                self.part, self.error, self.looked_up = None, '', None
                inputs.itemById('source').value = ''
                self._fill_models(inputs)
            return
        if changed_id == 'page':
            if self.part and self.part.page:
                webbrowser.open(self.part.page)
            return
        text = inputs.itemById('source').value.strip()
        maker = self.key_of(inputs.itemById('maker'), MAKERS)
        if changed_id == 'source' and text:
            self.local = ''
        auto = changed_id in ('source', 'maker') and complete(text)
        if (changed_id == 'find' or auto) and text and self.looked_up != (text, maker):
            self.lookup(text, maker, inputs.itemById('library').value.strip())
            self._fill_models(inputs)
        elif changed_id == 'source' and self.looked_up and self.looked_up[0] != text:
            self.part, self.error, self.looked_up = None, '', None
            self._fill_models(inputs)

    def lookup(self, text, maker, library=''):
        self.looked_up = (text, maker)
        self.part, self.error = None, ''
        try:
            self.part = PF.lookup(text, maker, library or None)
        except PF.FetchError as e:
            self.error = str(e)
        except Exception as e:
            self.error = 'Could not look the part up: %s' % e

    def _fill_models(self, inputs):
        dd = inputs.itemById('model')
        dd.listItems.clear()
        models = self.part.models if self.part else []
        for i, m in enumerate(models[:MAX_MODELS]):
            dd.listItems.add(m.label, i == self.part.chosen, '')
        dd.isVisible = len(models) > 1
        inputs.itemById('page').isVisible = bool(self.part and self.part.page)

    def _pick_file(self):
        dlg = self.ui.createFileDialog()
        dlg.title = 'A STEP model, or a ZIP with one'
        dlg.filter = 'STEP or ZIP (*.step;*.stp;*.zip);;All files (*.*)'
        dlg.isMultiSelectEnabled = False
        if dlg.showOpen() == adsk.core.DialogResults.DialogOK:
            return dlg.filename
        return ''

    def validate(self, d):
        if d['local']:
            return ''
        if not d['source']:
            return 'Paste the link of a part\'s page, or type its SKU.'
        if self.error and self.looked_up and self.looked_up[0] == d['source']:
            return self.error
        if not self.part or not self.looked_up or self.looked_up[0] != d['source']:
            return 'Click "Find the part".'
        return ''

    def info(self, d):
        if d['local']:
            return 'Imports <b>%s</b>.' % os.path.basename(d['local'])
        p = self.part
        if not p or not self.looked_up or self.looked_up[0] != d['source']:
            return ('goBILDA, REV Robotics and AndyMark pages and SKUs work; other sites if the '
                    'page links its STEP file.')
        lines = ['<b>%s</b>' % (p.title or p.sku or 'Part'),
                 '%s%s' % (p.vendor.name, (' &middot; SKU ' + p.sku) if p.sku else '')]
        if p.cached:
            lines.append('In your parts library: imports at once.')
        elif p.models:
            n = len(p.models)
            m = p.models[min(d['model'], n - 1)]
            if n > 1:
                lines.append('%d models on the page; importing: %s' % (n, m.label))
            lines.append('Downloaded when you press Import, then kept in the library.')
        return '<br>'.join(lines)

    # -- import ----------------------------------------------------------------------
    def make(self, design, d):
        library = d['library'] or None
        if d['local']:
            step = PF.unpack_local(d['local'], library)
            name = os.path.splitext(os.path.basename(d['local']))[0]
        else:
            part = d['part'] or PF.lookup(d['source'], d['maker'], library)
            step = PF.get(part, d['model'] if part.models else None, library)
            m = part.models[d['model']] if part.models and d['model'] < len(part.models) else None
            name = component_name(part, m)
        # Fusion can't import from inside a command's events: the import is
        # done just after the command has ended (see ImportNow)
        self.app.fireCustomEvent(self.event_id, json.dumps({'step': step, 'name': name}))

    # -- the import itself, after the command ------------------------------------------
    @property
    def event_id(self):
        return self.CMD_ID + '_DoImport'

    def run(self, context):
        addin.Tool.run(self, context)
        tool = self

        class ImportNow(adsk.core.CustomEventHandler):
            def notify(self, args):
                tool.import_now(args.additionalInfo)
        try:
            try:
                self.app.unregisterCustomEvent(self.event_id)
            except Exception:
                pass
            ev = self.app.registerCustomEvent(self.event_id)
            h = ImportNow()
            ev.add(h)
            self.handlers.append(h)
        except Exception:
            self.ui.messageBox('%s failed to load:\n%s' % (self.NAME, traceback.format_exc()))

    def stop(self, context):
        try:
            self.app.unregisterCustomEvent(self.event_id)
        except Exception:
            pass
        addin.Tool.stop(self, context)

    def import_now(self, info):
        try:
            job = json.loads(info)
            design = adsk.fusion.Design.cast(self.app.activeProduct)
            if design is None:
                self.ui.messageBox('Open a design first: the part goes into the active one.',
                                   self.NAME)
                return
            occ = import_step(self.app, design, job['step'])
            if occ is not None and job.get('name'):
                try:
                    occ.component.name = job['name']
                except Exception:
                    pass
            try:
                self.app.activeViewport.fit()
            except Exception:
                pass
        except Exception:
            self._log()
            self.ui.messageBox('%s could not import the part:\n%s\nThe STEP file is %s; it can '
                               'also be opened with File > Open.'
                               % (self.NAME, traceback.format_exc(),
                                  json.loads(info).get('step', '') if info else ''))


def complete(text):
    """A link or a whole SKU: worth looking up while typing."""
    t = text.strip()
    if PF.looks_like_url(t):
        return '.' in t.split('/')[0] or t.lower().startswith('http')
    return bool(re.match(r'^(\d{4}-\d{4}-\d{4}|rev-\d{2}-\d{4}|am-\d{4,5}[a-z]?)$', t, re.I))


def component_name(part, model=None):
    sku = (model.sku if model and model.sku else '') or part.sku
    title = part.title
    if model and len(part.models) > 1:
        return model.label
    if sku and title and sku.lower() not in title.lower():
        return '%s %s' % (sku, title)
    return title or sku or (model.label if model else '')


def import_step(app, design, path):
    """Import a STEP file into the active component; the new occurrence (or
    None if this Fusion doesn't say)."""
    im = app.importManager
    opts = im.createSTEPImportOptions(path)
    target = design.activeComponent or design.rootComponent
    before = target.occurrences.count
    try:
        made = im.importToTarget2(opts, target)
        if made is not None and made.count:
            return made.item(made.count - 1)
    except AttributeError:
        if not im.importToTarget(opts, target):
            raise RuntimeError('Fusion could not import %s' % path)
    if target.occurrences.count > before:
        return target.occurrences.item(target.occurrences.count - 1)
    return None


tool = ImportTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
