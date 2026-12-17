"""The Buy List's logic, without Fusion: which parts are bought, how many,
from whom, their names and links, and the files it writes.

    python3 dev/tests/test_buylist.py
"""

import csv
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'FTCPartImport'))
sys.path.insert(0, os.path.join(SRC, 'FTCBuyList'))
import buylist as BL  # noqa: E402
import partfetch as PF  # noqa: E402

N = BL.Node


def robot():
    """A small robot: drivetrain with motors (whose STEP models have parts of
    their own), channels, screws, a REV hub, an AndyMark wheel, an Offset
    hub imported with Part Import, a McMaster screw and two plates."""
    motor = lambda i: N('motor', '5203-2402-0019 Yellow Jacket:%d' % i, children=[  # noqa: E731
        N('m-can', 'Can', children=[]), N('m-shaft', '2101-0008-0006 shaft')])
    channel = lambda i: N('chan', '1120-0001-0048:%d' % i)  # noqa: E731
    drive = N('drive', 'Drivetrain', children=[
        motor(1), motor(2), channel(1), channel(2), channel(3),
        N('wheel', 'am-4630_Wheel:1'), N('wheel', 'am-4630_Wheel:2'),
        N('plate', 'Side plate:1'), N('plate', 'Side plate:2'),
    ], has_bodies=False)
    return [
        drive,
        N('hub', 'Control Hub:1', part_number='REV-31-1595'),
        N('ofs', 'Hex hub:1', attrs={'maker': 'offset', 'sku': 'HEXH-HEX-007-05',
                                     'page': 'https://offsetrobotics.com/p/hex-hub',
                                     'title': '7mm Hex Hub'}),
        N('mc', '91290A115_Socket Head Screw:1'),
        N('mc', '91290A115_Socket Head Screw:2'),
        N('print', 'Intake roller (printed):1'),
        N('plx', 'PLX-07-0002-0300 Slide:1'),
    ]


def by_sku(items):
    return dict((i.sku or i.name, i) for i in items)


def test_identify():
    cases = [('1120-0001-0048 U-Channel:3', '1120-0001-0048', 'gobilda'),
             ('REV-41-1300:1', 'REV-41-1300', 'rev'),
             ('am-4630_Wheel', 'am-4630', 'andymark'),
             ('PLX-07-0002-0300', 'PLX-07-0002-0300', 'plex'),
             ('HEXH-HEX-007-05 hub', 'HEXH-HEX-007-05', 'offset'),
             ('91290A115_Screw', '91290A115', 'mcmaster'),
             ('Side plate:1', '', None), ('Body12', '', None)]
    for name, sku, maker in cases:
        got_sku, got_maker = BL.identify(N('k', name))
        assert (got_sku or '').lower() == sku.lower(), (name, got_sku)
        if sku:
            assert got_maker == maker, (name, got_maker)
    # the part number, then the description, when the name has no SKU
    assert BL.identify(N('k', 'Hub', part_number='REV-31-1595'))[0].upper() == 'REV-31-1595'
    assert BL.identify(N('k', 'x', description='goBILDA 2101-0008-0006'))[0] == '2101-0008-0006'
    # what Part Import recorded comes first
    sku, maker = BL.identify(N('k', '1120-0001-0048', attrs={'maker': 'plex',
                                                             'sku': 'PLX-07-0002-0300'}))
    assert (sku, maker) == ('PLX-07-0002-0300', 'plex')


def test_collect_counts_bought_parts_once():
    items = BL.collect(robot())
    got = by_sku(items)
    assert got['5203-2402-0019'].qty == 2
    assert '2101-0008-0006' not in got           # inside the motor: part of it
    assert got['1120-0001-0048'].qty == 3
    assert got['am-4630'].qty == 2 and got['am-4630'].maker == 'andymark'
    assert got['REV-31-1595'].maker == 'rev'
    hub = got['HEXH-HEX-007-05']
    assert hub.maker == 'offset' and hub.official and hub.name == '7mm Hex Hub'
    assert hub.link == 'https://offsetrobotics.com/p/hex-hub'
    assert got['91290A115'].qty == 2 and got['91290A115'].maker == 'mcmaster'
    assert not any(i.maker == BL.MADE for i in items)
    # made parts too: one line per component
    made = [i for i in BL.collect(robot(), include_made=True) if i.maker == BL.MADE]
    assert sorted((i.name, i.qty) for i in made) == [('Intake roller (printed)', 1),
                                                     ('Side plate', 2)], made


def test_names_and_links_offline():
    items = BL.collect(robot())
    lib = tempfile.mkdtemp(prefix='parts_')
    try:
        os.makedirs(os.path.join(lib, 'goBILDA', '1120-0001-0048'))
        with open(os.path.join(lib, 'goBILDA', '1120-0001-0048', 'part.json'), 'w') as f:
            json.dump({'sku': '1120-0001-0048', 'title': '1120 Series U-Channel (1 Hole, 48mm)',
                       'page': 'https://www.gobilda.com/1120-series-u-channel-1-hole-48mm/'}, f)
        BL.from_library(items, lib)
    finally:
        shutil.rmtree(lib)
    BL.finish(items)
    got = by_sku(items)
    ch = got['1120-0001-0048']
    assert ch.official and ch.name.startswith('1120 Series U-Channel')
    assert ch.link.endswith('-48mm/')
    # no page known: a search on the maker's site
    assert got['am-4630'].link == 'https://www.andymark.com/search?q=am-4630'
    assert got['REV-31-1595'].link == 'https://www.revrobotics.com/rev-31-1595/'
    assert got['91290A115'].link == 'https://www.mcmaster.com/91290A115/'
    assert got['5203-2402-0019'].link.startswith('https://www.gobilda.com/search.php')
    # grouped by maker, in a fixed order
    assert [k for k, _n, _i in BL.grouped(items)] == ['gobilda', 'rev', 'andymark', 'offset',
                                                     'plex', 'mcmaster']
    assert BL.summary(items).startswith('7 parts')


def test_look_up_pages_and_cache():
    items = BL.collect(robot())
    offset = PF.BY_KEY['offset'].search.format(q='HEXH-HEX-007-05')
    rev = 'https://www.revrobotics.com/rev-31-1595/'
    asked = []
    site = {
        rev: '<html><head><title>REV Control Hub - REV Robotics</title></head><body>'
             '<h1>Control Hub</h1><span itemprop="sku">REV-31-1595</span></body></html>',
        offset: json.dumps({'data': {'products': []}}),
    }

    def opener(url):
        asked.append(url)
        v = site.get(url)
        return v.encode('utf-8') if v is not None else None
    tmp = tempfile.mkdtemp(prefix='bl_')
    cache = os.path.join(tmp, 'pages.json')
    try:
        BL.look_up_pages(items, cache, opener)
        got = by_sku(items)
        assert got['REV-31-1595'].link == rev and got['REV-31-1595'].official
        assert 'Control Hub' in got['REV-31-1595'].name
        # Part Import already gave the Offset hub its page: not looked up
        assert offset not in asked
        # the cache: the REV page is not asked for again
        saved = json.load(open(cache))
        assert saved['rev-31-1595']['page'] == rev
        n = asked.count(rev)
        again = BL.collect(robot())
        BL.look_up_pages(again, cache, opener)
        assert asked.count(rev) == n and by_sku(again)['REV-31-1595'].link == rev
        # offline (every page fails): nothing found, nothing remembered, no error
        BL.look_up_pages(BL.collect(robot()), os.path.join(tmp, 'off.json'), lambda u: None)
    finally:
        shutil.rmtree(tmp)


def test_files():
    items = BL.collect(robot(), include_made=True)
    BL.finish(items)
    tmp = tempfile.mkdtemp(prefix='bl_')
    try:
        path = os.path.join(tmp, 'Robot - Buy list.csv')
        BL.write_csv(items, path)
        with open(path, encoding='utf-8-sig') as f:
            rows = list(csv.reader(f))
        assert rows[0] == ['Maker'] + BL.COLUMNS
        assert rows[1][0] == 'goBILDA'
        assert any(r[1] == '5203-2402-0019' and r[3] == '2' for r in rows[1:])

        path = os.path.join(tmp, 'Robot - Buy list.xlsx')
        BL.write_xlsx(items, path, 'Robot - Buy list')
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            assert '[Content_Types].xml' in names and 'xl/workbook.xml' in names
            book = z.read('xl/workbook.xml').decode('utf-8')
            for sheet in ('All parts', 'goBILDA', 'REV Robotics', 'McMaster-Carr'):
                assert 'name="%s"' % sheet in book, sheet
        try:
            import openpyxl
        except ImportError:
            return
        wb = openpyxl.load_workbook(path)
        ws = wb['goBILDA']
        cells = [[c.value for c in r] for r in ws.iter_rows()]
        flat = [v for r in cells for v in r if v is not None]
        assert '1120-0001-0048' in flat and 'SKU' in flat
        link = [c for r in ws.iter_rows() for c in r if c.hyperlink is not None]
        assert link and link[0].hyperlink.target.startswith('https://www.gobilda.com/')
    finally:
        shutil.rmtree(tmp)


if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print(name, 'ok')
