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


def design(*nodes):
    """key -> Node, with 'root' the design's root component."""
    return dict((n.key, n) for n in nodes)


def robot():
    """A small robot: a drivetrain (used once) with two motors (whose STEP
    models have parts of their own), three channels, two AndyMark wheels
    and two plates; a REV hub, an Offset hub imported with Part Import, two
    McMaster screws, a printed roller and a Plex slide."""
    nodes = design(
        N('root', 'Robot', uses=[('drive', 1), ('hub', 1), ('ofs', 1), ('mc', 2), ('print', 1),
                                 ('plx', 1)], has_bodies=False),
        N('drive', 'Drivetrain', uses=[('motor', 2), ('chan', 3), ('wheel', 2), ('plate', 2)],
          has_bodies=False),
        N('motor', '5203-2402-0019 Yellow Jacket', uses=[('m-can', 1), ('m-shaft', 1)]),
        N('m-can', 'Can'), N('m-shaft', '2101-0008-0006 shaft'),
        N('chan', '1120-0001-0048'), N('wheel', 'am-4630_Wheel'), N('plate', 'Side plate'),
        N('hub', 'Control Hub', part_number='REV-31-1595'),
        N('ofs', 'Hex hub', attrs={'maker': 'offset', 'sku': 'HEXH-HEX-007-05',
                                   'page': 'https://offsetrobotics.com/p/hex-hub',
                                   'title': '7mm Hex Hub'}),
        N('mc', '91290A115_Socket Head Screw'),
        N('print', 'Intake roller (printed)'),
        N('plx', 'PLX-07-0002-0300 Slide'))
    return nodes


def collect(made=False):
    return BL.collect(robot(), 'root', made)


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
    items = collect()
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
    made = [i for i in collect(True) if i.maker == BL.MADE]
    assert sorted((i.name, i.qty) for i in made) == [('Intake roller (printed)', 1),
                                                     ('Side plate', 2)], made


def test_quantities_multiply_up_the_assembly():
    # a swerve module used 4 times, with 2 motors and 6 screws each; the
    # same screw also in the root, and a motor used inside a sub-module
    nodes = design(
        N('root', 'Robot', uses=[('swerve', 4), ('screw', 10)]),
        N('swerve', 'Swerve module', uses=[('motor', 2), ('screw', 6), ('sub', 1)]),
        N('sub', 'Gearbox', uses=[('motor', 1), ('gear', 3)]),
        N('motor', '5203-2402-0019', uses=[('screw', 4)]),       # inside: not counted
        N('screw', '2802-0004-0010'), N('gear', '2301-0008-0040 gear'))
    got = by_sku(BL.collect(nodes, 'root'))
    assert got['5203-2402-0019'].qty == 4 * (2 + 1)
    assert got['2802-0004-0010'].qty == 10 + 4 * 6
    assert got['2301-0008-0040'].qty == 4 * 3
    # two components with the same SKU are one part
    nodes = design(N('root', 'R', uses=[('a', 2), ('b', 3)]),
                   N('a', '1120-0001-0048'), N('b', '1120-0001-0048 (copy)'))
    assert by_sku(BL.collect(nodes, 'root'))['1120-0001-0048'].qty == 5


def test_a_big_robot_is_quick():
    # 40 sub-assemblies x 30 parts x 50 uses each: 60 000 occurrences,
    # but only 1 241 components to read
    import time
    nodes = {'root': N('root', 'Robot', uses=[('asm%d' % i, 3) for i in range(40)])}
    for i in range(40):
        uses = []
        for j in range(30):
            k = 'p%d_%d' % (i, j)
            nodes[k] = N(k, '%04d-%04d-%04d' % (1000 + j, i, 8))
            uses.append((k, 50))
        nodes['asm%d' % i] = N('asm%d' % i, 'Assembly %d' % i, uses=uses)
    t = time.time()
    items = BL.collect(nodes, 'root')
    assert len(items) == 1200 and all(i.qty == 150 for i in items)
    assert time.time() - t < 1.0, time.time() - t


def test_names_and_links_offline():
    items = collect()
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
    items = collect()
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
        again = collect()
        BL.look_up_pages(again, cache, opener)
        assert asked.count(rev) == n and by_sku(again)['REV-31-1595'].link == rev
        # offline (every page fails): nothing found, nothing remembered, no error
        BL.look_up_pages(collect(), os.path.join(tmp, 'off.json'), lambda u: None)
    finally:
        shutil.rmtree(tmp)


def test_files():
    items = collect(True)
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
