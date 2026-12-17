"""FTC Part Import (Fusion 360 add-in).

Paste the link of a part's page on goBILDA, REV Robotics, AndyMark, Offset
Robotics, Plex Robotics or Studica (or type its SKU) and the part's STEP
model is found on the page, downloaded, unzipped and imported into the open
design, as a component of its own. Where only a browser can get the file
(Offset Robotics wants a sign-in, Studica lets only browsers in, a Google
Drive folder), it opens in the user's browser, and the file is imported
once it is in Downloads.

Every part downloaded is kept in a parts library (Documents/FTC Parts), so
the next time it imports at once, without the internet. The path of a STEP
or ZIP file on this computer can be pasted too.
"""

import json
import os
import re
import threading
import time
import traceback
import webbrowser

import adsk.core
import adsk.fusion

from .ftccad import addin
from . import partfetch as PF

HERE = os.path.dirname(os.path.abspath(__file__))

MAX_MODELS = 120          # rows in the model list
WAIT_BROWSER = 600        # s: how long a browser download is waited for


class ImportTool(addin.Tool):
    CMD_ID = 'FTCPartImportCmd'
    NAME = 'FTC Part Import'
    TIP = ('Paste the link of a goBILDA, REV, AndyMark, Offset Robotics, Plex or Studica part (or '
           'type its SKU): its STEP model is downloaded, unzipped and imported into this design.')
    OK_TEXT = 'Import'
    DEFAULTS = {'library': '', 'offset_email': ''}

    def __init__(self, here):
        addin.Tool.__init__(self, here)
        self.part = None          # what the link or SKU names (partfetch.Part)
        self.error = ''           # why it could not be looked up
        self.looked_up = None     # the text self.part / self.error is for
        self.waiting = 0          # the browser download being waited for (a number)

    # -- the dialog ----------------------------------------------------------------
    def build_inputs(self, inputs, d):
        self.part, self.error, self.looked_up = None, '', None
        src = inputs.addStringValueInput('source', 'Link or SKU', '')
        src.tooltip = ('Paste the address of the part\'s page, e.g.\n'
                       'https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/\n'
                       'or type its SKU: 1120-0001-0048, REV-41-1300, am-4630, HEXH-HEX-007-05,\n'
                       'PLX-07-0002-0300.')
        dd = inputs.addDropDownCommandInput('model', 'Model',
                                            adsk.core.DropDownStyles.TextListDropDownStyle)
        dd.tooltip = 'The page offers several models (sizes, or the parts of a kit): pick one.'
        dd.isVisible = False
        e = inputs.addStringValueInput('email', 'Offset e-mail', d.get('offset_email', ''))
        e.tooltip = ('Offset Robotics gives its CAD only to signed-in users: your Offset account\'s '
                     'e-mail. Needed once; the add-in then stays signed in.')
        e.isVisible = False
        pw = inputs.addStringValueInput('password', 'Offset password', '')
        try:
            pw.isPassword = True
        except Exception:
            pass
        pw.tooltip = ('Used once, to sign in; never saved. Leave it empty to get the file with '
                      'your browser instead.')
        pw.isVisible = False
        lib = inputs.addStringValueInput('library', 'Save parts in', d['library'] or
                                         PF.default_library())
        lib.tooltip = ('Where downloaded parts are kept, one folder per maker and SKU. A part '
                       'already there imports without the internet.')

    def read(self, inputs):
        src = inputs.itemById('source').value.strip().strip('"')
        local = src if src and os.path.isfile(src) else ''
        d = {'source': src, 'library': inputs.itemById('library').value.strip(),
             'offset_email': inputs.itemById('email').value.strip(),
             'password': inputs.itemById('password').value,
             'model': 0, 'local': local, 'part': self.part,
             'preview': False}            # nothing to preview: OK imports
        dd = inputs.itemById('model')
        for i in range(dd.listItems.count):
            if dd.listItems.item(i).isSelected:
                d['model'] = i
        return d

    def save(self, d):
        d = dict(d)
        d.pop('password', None)           # never kept
        if d.get('library') == PF.default_library():
            d['library'] = ''             # follow the default if it moves
        addin.Tool.save(self, d)

    def on_input(self, inputs, changed_id):
        if changed_id == 'model':
            dd = inputs.itemById('model')
            sel = [i for i in range(dd.listItems.count) if dd.listItems.item(i).isSelected]
            ask = self.needs_sign_in(sel[0] if sel else None)
            inputs.itemById('email').isVisible = ask
            inputs.itemById('password').isVisible = ask
            return
        if changed_id != 'source':
            return
        text = inputs.itemById('source').value.strip()
        if text and complete(text) and self.looked_up != text and not os.path.isfile(text):
            self.lookup(text, inputs.itemById('library').value.strip())
            self._fill_models(inputs)
        elif self.looked_up and self.looked_up != text:
            self.part, self.error, self.looked_up = None, '', None
            self._fill_models(inputs)

    def lookup(self, text, library=''):
        self.looked_up = text
        self.part, self.error = None, ''
        try:
            self.part = PF.lookup(text, 'auto', library or None)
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
        ask = self.needs_sign_in()
        inputs.itemById('email').isVisible = ask
        inputs.itemById('password').isVisible = ask

    def needs_sign_in(self, model=None):
        """The part's file wants an Offset sign-in the add-in doesn't have."""
        p = self.part
        if not p or not p.models or p.cached:
            return False
        m = p.models[min(p.chosen if model is None else model, len(p.models) - 1)]
        return bool(PF.needs_account(m.url)) and not PF.Account('offset').signed_in()

    def validate(self, d):
        if d['local']:
            return ''
        if not d['source']:
            return 'Paste the link of a part\'s page, or type its SKU.'
        if self.error and self.looked_up == d['source']:
            return self.error
        return ''                         # not looked up yet (a SKU of another shape): on Import

    def info(self, d):
        if d['local']:
            return 'Imports <b>%s</b>.' % os.path.basename(d['local'])
        p = self.part
        if not p or self.looked_up != d['source']:
            return ('goBILDA, REV Robotics, AndyMark, Offset Robotics and Plex pages and SKUs work, '
                    'Studica pages too; other sites if the page links its STEP file.')
        lines = ['<b>%s</b>' % (p.title or p.sku or 'Part'),
                 '%s%s' % (p.vendor.name, (' &middot; SKU ' + p.sku) if p.sku else '')]
        if p.cached:
            lines.append('In your parts library: imports at once.')
        elif p.models:
            n = len(p.models)
            m = p.models[min(d['model'], n - 1)]
            if n > 1:
                lines.append('%d models on the page; importing: %s' % (n, m.label))
            if p.browser or PF.browser_only(m.url):
                lines.append('Only a browser can get this file: Import opens the page in yours; '
                             'click its STEP (CAD) download there, then it is imported.')
            elif PF.needs_account(m.url):
                if self.needs_sign_in(d['model']):
                    lines.append('Offset Robotics gives its CAD only to signed-in users: type your '
                                 'Offset e-mail and password once (the add-in stays signed in; '
                                 'the password is not saved). Or leave the password empty: the '
                                 'file then opens in your browser.')
                else:
                    lines.append('Signed in to Offset Robotics: downloaded when you press '
                                 'Import, then kept in the library.')
            else:
                lines.append('Downloaded when you press Import, then kept in the library.')
        return '<br>'.join(lines)

    # -- import ----------------------------------------------------------------------
    def make(self, design, d):
        library = d['library'] or None
        if d['local']:
            step = PF.unpack_local(d['local'], library)
            name = os.path.splitext(os.path.basename(d['local']))[0]
        else:
            part = d['part'] if self.looked_up == d['source'] and d['part'] else \
                PF.lookup(d['source'], 'auto', library)
            idx = min(d['model'], len(part.models) - 1) if part.models else None
            m = part.models[idx] if idx is not None else None
            name = component_name(part, m)
            sign_in = (d.get('offset_email', ''), d.get('password', ''))
            try:
                step = PF.get(part, idx, library, sign_in=sign_in if sign_in[1] else None)
            except PF.NeedsBrowser as e:
                self.from_browser(part, m, e, library, name)
                return
            except PF.FetchError as e:         # e.g. the sign-in was refused
                self.ui.messageBox(str(e), self.NAME)
                return
        # Fusion can't import from inside a command's events: the import is
        # done just after the command has ended (see ImportNow)
        job = {'step': step, 'name': name}
        if not d['local']:
            job['info'] = part_info(part, m)
        self.app.fireCustomEvent(self.event_id, json.dumps(job))

    # -- sites that want a sign-in: the user's browser downloads the file -------------
    def from_browser(self, part, m, need, library, name):
        """Open the file in the user's browser (signed in there) and import
        it once it is in the Downloads folder; a copy already there is used
        at once."""
        self.waiting += 1
        ticket = self.waiting
        have = PF.find_download(need.name) if need.name else ''
        if have:
            self._take(ticket, part, m, have, library, name)
            return
        webbrowser.open(need.url)
        since = time.time() - 2
        tool = self

        def wait():
            end = time.time() + WAIT_BROWSER
            last = None
            while time.time() < end and tool.waiting == ticket:
                p = PF.find_download(need.name, since)
                try:
                    size = os.path.getsize(p) if p else None
                except OSError:                   # renamed by the browser meanwhile
                    size = None
                if size is not None:
                    if size == last:              # done writing
                        tool._take(ticket, part, m, p, library, name)
                        return
                    last = size
                time.sleep(1.0)
        threading.Thread(target=wait, daemon=True).start()
        if isinstance(need, PF.NeedsSignIn):
            then = ('Sign in there if it asks. The part is imported as soon as "%s" is in your '
                    'Downloads folder, and moved into your parts library.\n\nTo skip the browser '
                    'next time, type your Offset e-mail and password in Part Import once.'
                    % need.name)
        elif need.name:
            then = ('Sign in there if it asks. The part is imported as soon as "%s" is in your '
                    'Downloads folder.' % need.name)
        else:
            then = ('The part is imported as soon as the STEP (or ZIP) file is in your Downloads '
                    'folder, and moved into your parts library.')
        self.ui.messageBox('%s\n\n%s' % (need, then), self.NAME)

    def _take(self, ticket, part, m, path, library, name):
        if self.waiting != ticket:
            return
        try:
            job = {'step': PF.store(part, m, path, library), 'name': name,
                   'info': part_info(part, m)}
            try:
                os.remove(path)               # moved into the library, not left in Downloads
            except Exception:
                pass
        except Exception as e:
            job = {'error': '%s could not use %s:\n%s' % (self.NAME, path, e)}
        self.app.fireCustomEvent(self.event_id, json.dumps(job))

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
            if job.get('error'):
                self.ui.messageBox(job['error'], self.NAME)
                return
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
            if occ is not None and job.get('info'):
                remember(occ.component, job['info'])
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


ATTR_GROUP = 'FTCToolkit'


def part_info(part, model=None):
    """What the Buy List needs to know of an imported part."""
    sku = (model.sku if model and model.sku else '') or part.sku
    maker = PF.file_vendor(part, model).key if model is not None else part.vendor.key
    if maker not in PF.BY_KEY:
        maker = part.vendor.key
    title = part.title
    if model is not None and len(part.models) > 1 and model.label != title:
        title = '%s (%s)' % (title, model.label) if title else model.label
    return {'maker': maker, 'sku': sku or '', 'page': part.page or '', 'title': title or ''}


def remember(comp, info):
    """Record maker, SKU, page and title on the component (Fusion keeps them
    in the design), for the Buy List."""
    for key, value in info.items():
        if not value:
            continue
        try:
            a = comp.attributes.itemByName(ATTR_GROUP, key)
            if a is not None:
                a.value = value
            else:
                comp.attributes.add(ATTR_GROUP, key, value)
        except Exception:
            pass


def complete(text):
    """A link or a whole SKU: worth looking up while typing."""
    t = text.strip()
    if PF.looks_like_url(t):
        return '.' in t.split('/')[0] or t.lower().startswith('http')
    return bool(re.match(r'^(\d{4}-\d{4}-\d{4}|rev-\d{2}-\d{4}|am-\d{4,5}[a-z]?)$', t, re.I)) \
        or bool(PF.OFFSET_SKU.match(t)) or bool(PF.PLEX_SKU.match(t))


def component_name(part, model=None):
    sku = (model.sku if model and model.sku else '') or part.sku
    title = part.title
    if model and len(part.models) > 1:
        label = model.label
        # the SKU in the name: the Buy List knows the part by it
        if sku and sku.lower() not in label.lower():
            label = '%s %s' % (sku, label)
        return label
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
