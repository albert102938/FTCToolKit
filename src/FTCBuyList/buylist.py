"""The buy list of a design (no Fusion here).

Every part in the design that has a maker's SKU (goBILDA 1120-0001-0048,
REV-41-1300, am-4630, Offset HEXH-HEX-007-05, Plex PLX-07-0002-0300,
McMaster-Carr 91290A115) is counted, a part inside a bought part (the
pieces of a motor's STEP model) not again. The list is grouped by maker,
with each part's name, SKU, quantity and a link to buy it, and written as
an Excel workbook (.xlsx: one sheet with every maker, one sheet per maker)
or a CSV file.

The design is handed in as its components (see ``Node``), each read once
however often it is used, so all of this runs and is tested without Fusion.
"""

import csv
import io
import json
import os
import re
import zipfile
from xml.sax.saxutils import escape

try:
    from . import partfetch as PF
except ImportError:                    # tests, from src/
    import partfetch as PF

try:
    from urllib.parse import quote
except ImportError:                    # pragma: no cover
    from urllib import quote  # noqa


# -- what a part is ----------------------------------------------------------------
class Node(object):
    """One component of the design: its name, part number, description and
    Part Import attributes, and ``uses``: [(component key, how many times it
    is used directly in this one)]. Each component is read once, however
    many times it is used, so a big robot is read quickly."""

    def __init__(self, key, name, part_number='', description='', attrs=None, uses=(),
                 has_bodies=True):
        self.key, self.name = key, name
        self.part_number, self.description = part_number or '', description or ''
        self.attrs = attrs or {}
        self.uses = list(uses)
        self.has_bodies = has_bodies


MCMASTER = PF.Vendor('mcmaster', 'McMaster-Carr', ('mcmaster.com',), '')
MISUMI = PF.Vendor('misumi', 'MISUMI', ('misumi-ec.com',), '')
MAKER_ORDER = ['gobilda', 'rev', 'andymark', 'offset', 'plex', 'studica', 'misumi', 'mcmaster']
OTHER, MADE = 'other', 'made'

# a SKU anywhere in a name ("1120-0001-0048 U-Channel", "REV-41-1300:1")
_SKU_PATTERNS = [
    (r'(?<![\w-])(\d{4}-\d{4}-\d{4})(?![\w-])', 'gobilda'),
    (r'(?<![\w-])(rev-\d{2}-\d{4}(?:-[a-z0-9]{1,4})?)(?![\w-])', 'rev'),
    (r'(?<![\w-])(am-\d{3,5}[a-z]?)(?![\w-]*\d{3})', 'andymark'),
    (r'(?<![\w-])(PLE?X-\d{2}-[A-Z0-9]{4}-[A-Z0-9]{3,4})(?![\w-])', 'plex'),
    (r'(?<![\w-])([A-Z0-9]{4}-[A-Z0-9]{3}-[A-Z0-9]{2,3}-[A-Z0-9]{2})(?![\w-])', 'offset'),
    # MISUMI's low countersunk screws, steel and stainless: TSARA4-10, TSARAS4-10
    (r'(?<![\w-])(TSARAS?\d-\d{1,2})(?![\w-])', 'misumi'),
    # McMaster-Carr: Fusion's McMaster parts are named "91290A115_Alloy Steel ..."
    (r'^\s*(\d{4,5}[A-Z]\d{2,4})(?![A-Za-z0-9-])', 'mcmaster'),
]


def vendor(key):
    if key == 'mcmaster':
        return MCMASTER
    if key == 'misumi':
        return MISUMI
    return PF.BY_KEY.get(key)


def find_sku(text):
    """(SKU, maker key) of the first maker's part number in a text, or
    ('', '')."""
    text = text or ''
    best = None
    for pat, key in _SKU_PATTERNS:
        flags = 0 if key in ('offset', 'plex', 'misumi', 'mcmaster') else re.I
        m = re.search(pat, text, flags)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), m.group(1), key)
    if best is None:
        return '', ''
    return PF.norm_sku(best[1]), best[2]


def identify(node):
    """(SKU, maker key) of a node's part: Part Import's attributes first,
    then its part number, its name, its description."""
    a = node.attrs
    if a.get('sku'):
        key = a.get('maker') or find_sku(a['sku'])[1] or OTHER
        return PF.norm_sku(a['sku']), key
    for text in (node.part_number, node.name, node.description):
        sku, key = find_sku(text)
        if sku:
            return sku, key
    return '', ''


def clean_name(name, sku):
    """A component's name without its SKU and occurrence number."""
    n = re.sub(r':\d+$', '', name or '').strip()
    if sku:
        n = re.sub(re.escape(sku), '', n, flags=re.I)
    n = re.sub(r'^[\s\-_:,.()]+|[\s\-_:,(]+$', '', n)
    n = re.sub(r'\s{2,}', ' ', n).strip()
    return n


# -- counting --------------------------------------------------------------------
class Item(object):
    def __init__(self, maker, sku, name):
        self.maker, self.sku, self.name = maker, sku, name
        self.qty = 0
        self.link = ''
        self.official = False     # the name is the maker's (not the component's)
        self.names = set()        # the component names it was found under


def collect(nodes, root_key, include_made=False):
    """The items of a design, from its components (``nodes``: key -> Node):
    bought parts by SKU, each as many times as it is used in the whole
    design (what is inside a bought part is not looked into), and, with
    include_made, the parts with no SKU (plates, printed parts: one line per
    component)."""
    ident = {}

    def sku_of(k):
        if k not in ident:
            ident[k] = identify(nodes[k]) if k in nodes else ('', '')
        return ident[k]

    # the components in an order where each comes after all that use it
    order, seen = [], set([root_key])
    stack = [(root_key, iter(nodes[root_key].uses if root_key in nodes else ()))]
    while stack:
        k, it = stack[-1]
        nxt = next(it, None)
        if nxt is None:
            stack.pop()
            order.append(k)
            continue
        ck = nxt[0]
        if ck in seen or ck not in nodes:
            continue
        seen.add(ck)
        bought = bool(sku_of(ck)[0])
        stack.append((ck, iter(() if bought else nodes[ck].uses)))
    order.reverse()

    total = {root_key: 1}
    for k in order:
        n = total.get(k, 0)
        if not n or (k != root_key and sku_of(k)[0]):
            continue
        for ck, times in nodes[k].uses:
            if ck in nodes:
                total[ck] = total.get(ck, 0) + n * times

    items = {}
    for k in order:
        if k == root_key or not total.get(k):
            continue
        node = nodes[k]
        sku, maker = sku_of(k)
        if sku:
            key = ('sku', sku.lower())
        elif include_made and node.has_bodies:
            key, maker = ('made', k), MADE
        else:
            continue
        it = items.get(key)
        if it is None:
            title = node.attrs.get('title', '')
            it = items[key] = Item(maker or OTHER, sku, title or clean_name(node.name, sku))
            it.official = bool(title)
        it.qty += total[k]
        it.names.add(clean_name(node.name, ''))
        if not it.name:
            it.name = clean_name(node.name, sku) or clean_name(node.name, '')
        if not it.link and node.attrs.get('page'):
            it.link = node.attrs['page']
    return list(items.values())


# -- names and links ------------------------------------------------------------
def search_link(maker, sku):
    """A link that finds the part on its maker's site, with no internet."""
    q = quote(sku)
    return {
        'gobilda': 'https://www.gobilda.com/search.php?search_query=%s' % q,
        'rev': 'https://www.revrobotics.com/%s/' % sku.lower(),
        'andymark': 'https://www.andymark.com/search?q=%s' % q,
        'offset': 'https://offsetrobotics.com/',          # its search is no page
        'plex': 'https://plexrobotics.com/search?q=%s&type=product' % q,
        'misumi': 'https://us.misumi-ec.com/vona2/detail/110302281240/?HissuCode=%s' % q,
        'mcmaster': 'https://www.mcmaster.com/%s/' % q,
    }.get(maker, '')


def from_library(items, library):
    """Names and pages of parts in the parts library (Part Import keeps the
    page and title of every part it downloaded)."""
    if not library or not os.path.isdir(library):
        return
    index = {}
    for maker_dir in os.listdir(library):
        full = os.path.join(library, maker_dir)
        if not os.path.isdir(full):
            continue
        for sku_dir in os.listdir(full):
            meta = os.path.join(full, sku_dir, 'part.json')
            if os.path.isfile(meta):
                try:
                    with open(meta) as f:
                        m = json.load(f)
                except Exception:
                    continue
                if m.get('sku'):
                    index.setdefault(m['sku'].lower(), m)
    for it in items:
        m = index.get(it.sku.lower()) if it.sku else None
        if not m:
            continue
        if m.get('page') and not it.link:
            it.link = m['page']
        title = m.get('title', '')
        if title and not it.official:
            it.name, it.official = title, True


def _product_page(maker, sku, opener=None):
    """{'page', 'title'} of a part on its maker's site, or {}."""
    v = vendor(maker)
    if maker == 'offset':
        url = v.search.format(q=quote(sku))
        data = json.loads(PF.get_text(url, opener))
        for p in data.get('data', {}).get('products') or []:
            if (p.get('sku') or '').lower() == sku.lower() and p.get('url'):
                return {'page': PF.urljoin(url, p['url']), 'title': p.get('name', '')}
        return {}
    if maker == 'rev':
        cands = [search_link('rev', sku)]
    else:
        url = v.search.format(q=quote(sku))
        cands = PF.product_links(PF.get_text(url, opener), url, v, sku)[:3]
    for cand in cands:
        try:
            page = PF.expand_page(PF.get_text(cand, opener))
        except PF.FetchError:
            continue
        if sku.lower() in page.lower() and PF._owns(page, cand, sku):
            return {'page': cand, 'title': PF.page_title(page)}
    return {}


def look_up_pages(items, cache_file=None, opener=None, log=None, workers=8):
    """The product page and name of each bought part, from the makers'
    sites, several parts at once; remembered in cache_file, so the next list
    needs no internet. A part not found keeps its search link."""
    say = log or (lambda m: None)
    cache = {}
    if cache_file and os.path.isfile(cache_file):
        try:
            with open(cache_file) as f:
                cache = json.load(f)
        except Exception:
            cache = {}
    todo = [it for it in items
            if it.sku and not (it.link and it.official) and
            it.maker in ('gobilda', 'rev', 'andymark', 'offset', 'plex')]
    ask, asked = [], set()
    for it in todo:
        k = it.sku.lower()
        if k not in cache and k not in asked:
            asked.add(k)
            ask.append(it)
    changed = False
    if ask:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(ask)))) as pool:
            jobs = dict((pool.submit(_product_page, it.maker, it.sku, opener), it) for it in ask)
            for job in as_completed(jobs):
                it = jobs[job]
                say('Looked up %s' % it.sku)
                try:
                    cache[it.sku.lower()] = job.result()
                    changed = True
                except Exception:
                    pass                # offline: try again next time
    for it in todo:
        hit = cache.get(it.sku.lower()) or {}
        if hit.get('page') and not it.link:
            it.link = hit['page']
        if hit.get('title') and not it.official:
            it.name, it.official = hit['title'], True
    if changed and cache_file:
        try:
            os.makedirs(os.path.dirname(cache_file), exist_ok=True)
            with open(cache_file, 'w') as f:
                json.dump(cache, f, indent=1)
        except Exception:
            pass
    return len(ask)


def finish(items):
    """Search links for parts with no page, names for parts with none."""
    for it in items:
        if it.sku and not it.link:
            it.link = search_link(it.maker, it.sku)
        if not it.name:
            it.name = it.sku or (sorted(it.names)[0] if it.names else '')


# -- the list ---------------------------------------------------------------------
def maker_name(key):
    if key == OTHER:
        return 'Other makers'
    if key == MADE:
        return 'Made parts (no SKU: cut, printed, ...)'
    v = vendor(key)
    return v.name if v is not None else key


def grouped(items):
    """[(maker key, maker name, [items])], makers in a fixed order, parts by
    SKU (made parts by name)."""
    order = MAKER_ORDER + [OTHER, MADE]
    groups = {}
    for it in items:
        groups.setdefault(it.maker, []).append(it)
    out = []
    for key in sorted(groups, key=lambda k: (order.index(k) if k in order else len(order), k)):
        its = sorted(groups[key], key=lambda i: (i.sku.lower() if i.sku else '', i.name.lower()))
        out.append((key, maker_name(key), its))
    return out


COLUMNS = ['SKU', 'Name', 'Quantity', 'Link']


def write_csv(items, path):
    with io.open(path, 'w', newline='', encoding='utf-8-sig') as f:   # Excel reads the BOM
        w = csv.writer(f)
        w.writerow(['Maker'] + COLUMNS)
        for _k, name, its in grouped(items):
            for it in its:
                w.writerow([name, it.sku, it.name, it.qty, it.link])
    return path


def write_xlsx(items, path, title='Buy list'):
    """An Excel workbook: "All parts" (a section per maker) and a sheet per
    maker. Written by hand (Fusion's Python has no Excel library)."""
    groups = grouped(items)
    sheets = [('All parts', _all_rows(groups, title))]
    used = {'all parts'}
    for key, name, its in groups:
        sname = _sheet_name(name.split(' (')[0], used)
        rows = [('title', [name]), ('head', COLUMNS)]
        rows += [('item', [it.sku, it.name, it.qty, it.link]) for it in its]
        rows.append(('total', ['', 'Parts: %d' % len(its), sum(i.qty for i in its), '']))
        sheets.append((sname, rows))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', _content_types(len(sheets)))
        z.writestr('_rels/.rels', _RELS)
        z.writestr('xl/workbook.xml', _workbook(sheets))
        z.writestr('xl/_rels/workbook.xml.rels', _workbook_rels(len(sheets)))
        z.writestr('xl/styles.xml', _STYLES)
        for i, (_n, rows) in enumerate(sheets, 1):
            xml, links = _sheet(rows)
            z.writestr('xl/worksheets/sheet%d.xml' % i, xml)
            if links:
                z.writestr('xl/worksheets/_rels/sheet%d.xml.rels' % i, _sheet_rels(links))
    return path


def _all_rows(groups, title):
    rows = [('title', [title])]
    for _k, name, its in groups:
        rows.append(('blank', []))
        rows.append(('section', [name]))
        rows.append(('head', COLUMNS))
        rows += [('item', [it.sku, it.name, it.qty, it.link]) for it in its]
    return rows


def _sheet_name(name, used):
    n = re.sub(r'[\[\]:*?/\\]', ' ', name).strip()[:31] or 'Sheet'
    base, k = n, 2
    while n.lower() in used:
        n = '%s %d' % (base[:28], k)
        k += 1
    used.add(n.lower())
    return n


def _col(i):
    return 'ABCDEFGHIJ'[i]


# styles: 0 normal, 1 header, 2 link, 3 title, 4 section, 5 bold total
_STYLE = {'title': 3, 'section': 4, 'head': 1, 'total': 5}


def _sheet(rows):
    out, links = [], []
    for r, (kind, cells) in enumerate(rows, 1):
        cs = []
        for c, v in enumerate(cells):
            ref = '%s%d' % (_col(c), r)
            style = _STYLE.get(kind, 0)
            if c == 2:
                style = {0: 6, 1: 7, 5: 8}.get(style, style)     # Quantity: centred
            if kind == 'item' and c == 3 and v:
                style = 2
                links.append((ref, v))
            if isinstance(v, int):
                cs.append('<c r="%s" s="%d"><v>%d</v></c>' % (ref, style, v))
            elif v != '':
                cs.append('<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                          % (ref, style, escape(str(v))))
        out.append('<row r="%d">%s</row>' % (r, ''.join(cs)))
    cols = ('<cols><col min="1" max="1" width="20" customWidth="1"/>'
            '<col min="2" max="2" width="52" customWidth="1"/>'
            '<col min="3" max="3" width="10" customWidth="1"/>'
            '<col min="4" max="4" width="60" customWidth="1"/></cols>')
    hl = ''
    if links:
        hl = '<hyperlinks>%s</hyperlinks>' % ''.join(
            '<hyperlink ref="%s" r:id="rId%d"/>' % (ref, i) for i, (ref, _u) in enumerate(links, 1))
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
           '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
           '%s<sheetData>%s</sheetData>%s'
           # printed: landscape, as wide as the page, as many pages long as it takes
           '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
           '<pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
           '</worksheet>' % (cols, ''.join(out), hl))
    return xml, links


def _sheet_rels(links):
    rels = ''.join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/'
                   '2006/relationships/hyperlink" Target="%s" TargetMode="External"/>'
                   % (i, escape(u, {'"': '&quot;'})) for i, (_r, u) in enumerate(links, 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '%s</Relationships>' % rels)


def _content_types(n):
    sheets = ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/'
                     'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i
                     for i in range(1, n + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.styles+xml"/>%s</Types>' % sheets)


_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
         'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')


def _workbook(sheets):
    s = ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(n, {'"': '&quot;'}), i, i)
                for i, (n, _r) in enumerate(sheets, 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>%s</sheets></workbook>' % s)


def _workbook_rels(n):
    r = ''.join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i)
                for i in range(1, n + 1))
    r += ('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
          'relationships/styles" Target="styles.xml"/>' % (n + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '%s</Relationships>' % r)


_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="6">'
    '<font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
    '<font><u/><sz val="11"/><color rgb="FF0563C1"/><name val="Calibri"/></font>'
    '<font><b/><sz val="16"/><name val="Calibri"/></font>'
    '<font><b/><sz val="13"/><color rgb="FF1F4E79"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font>'
    '</fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF2F75B5"/><bgColor indexed="64"/>'
    '</patternFill></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="9">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
    '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="0" fontId="5" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    # the Quantity column, centred: plain, header, total (6, 7, 8 = 0, 1, 5 + centre)
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
    '<alignment horizontal="center"/></xf>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" '
    'applyAlignment="1"><alignment horizontal="center"/></xf>'
    '<xf numFmtId="0" fontId="5" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">'
    '<alignment horizontal="center"/></xf>'
    '</cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>')


def summary(items):
    """'12 parts to buy (31 pieces) from 3 makers' and the like."""
    bought = [i for i in items if i.maker != MADE]
    makers = set(i.maker for i in bought)
    made = [i for i in items if i.maker == MADE]
    s = '%d part%s to buy (%d piece%s) from %d maker%s' % (
        len(bought), '' if len(bought) == 1 else 's', sum(i.qty for i in bought),
        '' if sum(i.qty for i in bought) == 1 else 's', len(makers), '' if len(makers) == 1 else 's')
    if made:
        s += ', %d made part%s' % (len(made), '' if len(made) == 1 else 's')
    return s
