"""Part Import's look-up and download (src/FTCPartImport/partfetch.py),
offline: the sites are stood in for by pages shaped like the real ones
(goBILDA, REV Robotics and AndyMark product, variant and search pages, as
they were in December 2026) and a fake network.

    python3 dev/tests/test_partfetch.py

With --live it also looks up and downloads a few real parts (needs the
internet).
"""

import io
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src', 'FTCPartImport'))
import partfetch as PF  # noqa: E402

STEP = b'ISO-10303-21;\nHEADER;\nFILE_NAME(\'part\');\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n'


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


# -- pages shaped like the real ones --------------------------------------------------
GOBILDA_PAGE = '''<html><head>
<meta property="og:title" content="1120 Series U-Channel (1 Hole, 48mm Length)" />
</head><body>
<div itemscope itemtype="http://schema.org/Product">
  <meta itemprop="sku" content="1120-0001-0048"/></div>
<h1 class="productView-title">1120 Series U-Channel (1 Hole, 48mm Length)</h1>
<span class="productView-sku" data-product-sku="1120-0001-0048">1120-0001-0048</span>
<ul><li class="product-downloadsList-listItem">
  <a class="product-downloadsList-listItem-link ext-zip" title="1120-0001-0048.zip"
     href="/content/step_files/1120-0001-0048.zip" target="_blank">
     STEP File
  </a></li></ul>
<script>window.data = "{\\"custom_fields\\":[{\\"name\\":\\"download_STEP File\\",\\"value\\":\\"/content/step_files/1120-0001-0048.zip\\"}],\\"sku\\":\\"1120-0001-0048\\",\\"related_products\\":[{\\"sku\\":\\"rd-1\\",\\"custom_fields\\":[{\\"value\\":\\"/content/step_files/1201-0043-0002.zip\\"}]}]}";</script>
</body></html>'''

REV_PAGE = '''<html><head><meta property="og:title" content="Core Hex Motor" /></head><body>
<h1 class="productView-title">Core Hex Motor</h1>
<dl class="productView-info"><dt class="sku-label">SKU:</dt>
<dd class="productView-info-value productView-info-value--sku" data-product-sku>REV-41-1300</dd></dl>
<h2>CAD &amp; Drawings</h2>
<ul>
<li><a href="https://www.revrobotics.com/content/cad/REV-41-1300.STEP" target="_blank" rel="noopener">REV-41-1300 STEP File</a></li>
<li><a href="https://cad.onshape.com/documents/fff85ef6a0fe1bbe8773c1b2" target="_blank">REV-41-1300 Onshape</a></li>
<li><a href="https://www.revrobotics.com/content/docs/REV-41-1300-DRW.pdf">REV-41-1300 Drawing</a></li>
</ul></body></html>'''

AM = 'https://documents.andymark.com/8ec6c31b/'
AM_PAGE = '''<html><head><meta property="og:title" content="1 x 1 in. Clamp Slider Block" /></head><body>
<h1>1 x 1 in. Clamp Slider Block</h1>
<script>var meta = {"product":{"variants":[{"id":44493476200620,"sku":"am-4630"}]}};</script>
<ul><li>
<h4>CAD Files</h4><a href='%sam-4630 1x1 Clamp Slider Block.STEP'>am-4630 1x1 Clamp Slider Block.STEP</a><br>
<h4>Layout Prints</h4><a href='%sam-4630 print.PDF'>am-4630 print.PDF</a>
</li></ul></body></html>''' % (AM, AM)

AM_GEARS = '''<html><head><meta property="og:title" content="Standard 20 DP Gears" /></head><body>
<h1>Standard 20 DP Gears</h1>
<script>var meta = {"product":{"variants":[{"id":111,"price":400,"sku":"am-3484"},
{"id":"44493358039212","image":{"src":"x.jpg"},"sku":"am-5139","title":"3\\/8 in Hex \\/ 43"}]}};</script>
<h4>CAD Files</h4>
<a href='%sam-3484 14T 20dp 375hex 375 FW.STEP'>am-3484 14T 20dp 375hex 375 FW.STEP</a><br>
<a href='%sam-5139 43T 20DP 375hex 375 FW.STEP'>am-5139 43T 20DP 375hex 375 FW.STEP</a><br>
<a href='%sam-5140 45T 20DP 375hex 375 FW.STEP'>am-5140 45T 20DP 375hex 375 FW.STEP</a><br>
</body></html>''' % (AM, AM, AM)

AM_SEARCH = '''<html><body>
<a href="/products/andymark-gift-card">Gift card</a>
<a href="/collections/ftc">FTC</a>
<a href="/products/robits-core-kit">Robits</a>
<a href="/products/climber-in-a-box-bearing-kits?_pos=2&_sid=ee&_ss=r">Bearings</a>
<a href="/products/1-x-1-in-clamp-slider-block?_pos=1&_sid=ee&_ss=r">1 x 1 in. Clamp Slider Block</a>
</body></html>'''

AM_EMPTY_SEARCH = '''<html><body><a href="/products/andymark-gift-card">Gift card</a>
<a href="/products/robits-core-kit">Robits</a></body></html>'''

# Offset Robotics: an app; the product and its tabs are JSON in the page (with
# its slashes escaped, as the site sends it); its files want a sign-in
OFF = 'https://offsetrobotics.com'
OFF_MEDIA = '/media/Imported Products/Box Tubes/Box Tube Slide Kit/description/'


def offset_page(name, variants, sections):
    data = {'component': 'store/product', 'url': '/product/x', 'props': {
        'storeNav': [{'url': '/product/other-thing', 'sku': 'OTHR-THG-000-01'}],
        'product': {'id': 1, 'name': name, 'description_sections': [
            {'id': i, 'title': t, 'content': c} for i, (t, c) in enumerate(sections)]},
        'variants': [{'id': 40 + i, 'sku': v} for i, v in enumerate(variants)],
        'defaultVariantId': 40}}
    return ('<html><head><title>Offset Robotics</title></head><body>'
            '<script data-page="app" type="application/json">%s</script></body></html>'
            % json.dumps(data).replace('/', '\\/'))


OFF_KIT = offset_page('Box Tube Slide Kit', ['BTSK-STR-300-PO', 'BTSK-STR-330-PO'], [
    ('Description', '<p>Two stages. <a href="https://offsetrobotics.com/product/nanolift">NanoLift'
                    '</a></p>'),
    ('Downloads', '<p><strong>STEP File (300mm):</strong></p><p><a href="%sBox Tube 2 Stage '
                  '300mm.stp">Box Tube 2 Stage 300mm.stp</a></p><p><a href="%s330mm-Pocketed-'
                  'Box-Tube.stp">330mm-Pocketed-Box-Tube.stp</a></p><p><a href="https://cad.'
                  'onshape.com/documents/1/w/2/e/3">Kit in Onshape</a></p><p><a href="%sGuide.pdf">'
                  'Guide.pdf</a></p>' % (OFF_MEDIA, OFF_MEDIA, OFF_MEDIA))])
OFF_SCREW = offset_page('Low-Profile 10mm M4 Screw', ['TSAR-SCW-010-M4'], [
    ('Description', '<p>Head 6mm. <a href="/media/Fasteners/Low-Profile-screw-10mm.stp">'
                    '<strong>CAD (.STP)</strong></a></p>')])
OFF_LOGIN = '<!DOCTYPE html><html><body>Log in</body></html>'

# Plex Robotics (Shopify) resells parts: its pages link the makers' files,
# Google Drive files and folders; Studica lets only browsers in
PLEX = 'https://plexrobotics.com'
DRIVE_ID = '1QVav8PpFxU6WqPlk6Qi61JbAk9-5NXcG'
DRIVE_DL = 'https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t' % DRIVE_ID
PLEX_SLIDE = """<html><head><meta property="og:title" content="Telescopic Slide Rail" /></head><body>
<h1>Telescopic Slide Rail (Two-Track, 300mm Slide)</h1>
<script>var meta = {"product":{"variants":[{"id":4711,"sku":"PLX-07-0002-0300"}]}};</script>
<p><a href="https://drive.google.com/file/d/%s/view?usp=sharing"><strong>CAD File (.STEP)</strong></a></p>
<p><a href="https://drive.google.com/file/d/1AAAAAAAAAAAAAAAAA/view">Photos</a></p>
<a href="/products/other-thing">Other</a></body></html>""" % DRIVE_ID
PLEX_WHEEL = """<html><body><h1>FlatTop Hogback Wheel (72mm)</h1>
<p><a href="/content/step_files/3635-0014-0072.zip">STEP File</a>
<a href="https://cad.onshape.com/documents/1/w/2/e/3">Onshape</a></p></body></html>"""
PLEX_SWYFT = """<html><body><h1>Swyft Sense</h1>
<script>var meta = {"product":{"variants":[{"id":1,"sku":"SR-SENSE-02"}]}};</script>
<a href="https://cdn.shopify.com/s/files/1/files/Swyft_Sense_SR-82.step?v=1">V1 CAD</a>
<a href="https://cdn.shopify.com/s/files/1/files/SR-SENSE-02.step?v=2">V1.1 CAD</a>
<a href="https://drive.google.com/drive/folders/1MrIx6xbyijS6k9dmS2x1HnU_Dt6uM4lc?usp=sharing">CAD</a>
</body></html>"""
PLEX_SEARCH = """<html><body><a href="/collections/all">All</a>
<a href="/products/plex-telescopic-slide-rails?_pos=1&_sid=95ba36fc7&_ss=r">Slide</a></body></html>"""
PLEX_BEAM = """<html><body><h1>1145 Series Threaded Square Beam</h1>
<p>Made by goBILDA. <a href="https://cad.onshape.com/documents/1">Onshape</a></p></body></html>"""
PLEX_BEAM_JSON = json.dumps({'product': {'variants': [
    {'id': 1, 'title': '2 Hole/16mm Length', 'sku': '1145-0002-0016'},
    {'id': 2, 'title': '3 Hole/24mm Length', 'sku': '1145-0003-0024'}]}})
PLEX_PINION = """<html><body><h1>40:1 Hex Gearbox &amp; Pinion</h1>
<script>var meta = {"product":{"variants":[{"id":7,"sku":"REV-41-1300"}]}};</script></body></html>"""
PLEX_CABLE = """<html><body><h1>900mm PWM Cable</h1>
<script>var meta = {"product":{"variants":[{"id":8,"sku":"PLX-01-0020-0900"}]}};</script></body></html>"""
CHALLENGE = ('<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>'
             '<script>window._cf_chl_opt = {cType: "managed"};</script>challenge</body></html>')


def network(extra=None):
    """url -> bytes (None: 404), and the list of urls asked for."""
    asked = []
    site = {
        'https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/': GOBILDA_PAGE,
        'https://www.gobilda.com/content/step_files/1120-0001-0048.zip':
            zipped({'1120-0001-0048.STEP': STEP}),
        'https://www.revrobotics.com/rev-41-1300/': REV_PAGE,
        'https://www.revrobotics.com/content/cad/REV-41-1300.STEP': STEP,
        'https://andymark.com/products/1-x-1-in-clamp-slider-block': AM_PAGE,
        'https://www.andymark.com/products/1-x-1-in-clamp-slider-block': AM_PAGE,
        AM + 'am-4630 1x1 Clamp Slider Block.STEP': STEP,
        'https://www.andymark.com/products/standard-20-dp-gears': AM_GEARS,
        'https://www.andymark.com/products/standard-20-dp-gears?variant=44493358039212': AM_GEARS,
        AM + 'am-3484 14T 20dp 375hex 375 FW.STEP': STEP + b'3484',
        AM + 'am-5139 43T 20DP 375hex 375 FW.STEP': STEP + b'5139',
        'https://www.andymark.com/search?q=am-4630': AM_SEARCH,
        'https://www.andymark.com/search?q=am-99999': AM_EMPTY_SEARCH,
        'https://www.gobilda.com/search.php?search_query=9999-9999-9999': '<html></html>',
        OFF + '/product/box-tube-slide-kit-string': OFF_KIT,
        OFF + '/product/low-profile-screw': OFF_SCREW,
        OFF + '/api/store/products/search?q=BTSK-STR-330-PO&limit=20': json.dumps({'data': {
            'products': [{'sku': 'BTSK-STR-300-PO', 'url': '/product/box-tube-slide-kit-string'}],
            'query': 'BTSK-STR-330-PO'}}),
        OFF + '/api/store/products/search?q=XXXX-YYY-000-00&limit=20':
            '{"data":{"products":[],"query":"XXXX-YYY-000-00"}}',
        OFF + OFF_MEDIA + 'Box Tube 2 Stage 300mm.stp': OFF_LOGIN,
        OFF + OFF_MEDIA + '330mm-Pocketed-Box-Tube.stp': OFF_LOGIN,
        PLEX + '/products/plex-telescopic-slide-rails': PLEX_SLIDE,
        PLEX + '/products/flattop-hogback-wheel': PLEX_WHEEL,
        PLEX + '/products/swyft-sense': PLEX_SWYFT,
        PLEX + '/search?q=PLX-07-0002-0300&type=product': PLEX_SEARCH,
        DRIVE_DL: STEP + b'slide',
        'https://cdn.shopify.com/s/files/1/files/SR-SENSE-02.step?v=2': STEP + b'v11',
        'https://www.gobilda.com/content/step_files/3635-0014-0072.zip':
            zipped({'3635-0014-0072.STEP': STEP + b'wheel'}),
        'https://www.studica.co/servo-motor-bracket': CHALLENGE,
        PLEX + '/products/1145-series-threaded-square-beam': PLEX_BEAM,
        PLEX + '/products/1145-series-threaded-square-beam.json': PLEX_BEAM_JSON,
        PLEX + '/products/hex-pinion': PLEX_PINION,
        PLEX + '/products/pwm-cable': PLEX_CABLE,
    }
    site.update(extra or {})

    def opener(url):
        asked.append(url)
        v = site.get(url)
        if isinstance(v, str):
            v = v.encode('utf-8')
        return v
    return opener, asked


def test_links_and_skus():
    links = PF.cad_links(GOBILDA_PAGE, 'https://www.gobilda.com/x/')
    # the part's own ZIP; the related part's (in the page's data) is not a link
    assert [u for u, t in links] == ['https://www.gobilda.com/content/step_files/1120-0001-0048.zip']
    assert PF.page_sku(GOBILDA_PAGE) == '1120-0001-0048'
    assert PF.page_title(GOBILDA_PAGE) == '1120 Series U-Channel (1 Hole, 48mm Length)'
    links = PF.cad_links(REV_PAGE, 'https://www.revrobotics.com/rev-41-1300/')
    assert [u for u, t in links] == ['https://www.revrobotics.com/content/cad/REV-41-1300.STEP']
    assert PF._label(*links[0]) == 'REV-41-1300'
    assert PF.page_sku(REV_PAGE) == 'REV-41-1300'
    links = PF.cad_links(AM_PAGE, 'https://andymark.com/products/x')
    assert len(links) == 1 and links[0][0].endswith('Slider Block.STEP')   # not the PDF
    assert PF.page_sku(AM_PAGE) == 'am-4630'
    assert PF._variant_sku(AM_GEARS, 'https://x/?variant=44493358039212') == 'am-5139'
    assert PF._variant_sku(AM_GEARS, 'https://x/') == ''
    assert PF.guess_vendor('1120-0001-0048').key == 'gobilda'
    assert PF.guess_vendor('rev-41-1300').key == 'rev'
    assert PF.guess_vendor('am-4630').key == 'andymark'
    assert PF.guess_vendor('12345') is None
    assert PF.norm_sku(' rev-41-1300 ') == 'REV-41-1300' and PF.norm_sku('AM-4630') == 'am-4630'
    assert PF.vendor_of('https://www.offsetrobotics.com/p/x').name == 'Offset Robotics'
    assert PF.vendor_of('https://www.example-parts.com/p/x').name == 'example-parts.com'
    links = PF.product_links(AM_SEARCH, 'https://www.andymark.com/search?q=am-4630',
                             PF.BY_KEY['andymark'], 'am-4630')
    assert links[:2] == ['https://www.andymark.com/products/1-x-1-in-clamp-slider-block',
                         'https://www.andymark.com/products/climber-in-a-box-bearing-kits'], links


def test_links():
    lib = tempfile.mkdtemp(prefix='parts_')
    try:
        for url, vendor, sku, title in (
                ('https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/', 'goBILDA',
                 '1120-0001-0048', '1120 Series U-Channel (1 Hole, 48mm Length)'),
                ('www.revrobotics.com/rev-41-1300/', 'REV Robotics', 'REV-41-1300',
                 'Core Hex Motor'),
                ('https://andymark.com/products/1-x-1-in-clamp-slider-block', 'AndyMark',
                 'am-4630', '1 x 1 in. Clamp Slider Block')):
            opener, asked = network()
            p = PF.lookup(url, library=lib, opener=opener)
            assert (p.vendor.name, p.sku, p.title) == (vendor, sku, title), (p.sku, p.title)
            assert len(p.models) == 1 and not p.cached
            step = PF.get(p, library=lib, opener=opener)
            assert open(step, 'rb').read().startswith(b'ISO-10303-21'), step
            assert os.path.dirname(step) == os.path.join(lib, vendor, sku), step
            # the second time: from the library, nothing downloaded
            opener, asked = network()
            p = PF.lookup(url, library=lib, opener=opener)
            assert PF.get(p, library=lib, opener=opener) == step
            assert len(asked) == 1, asked          # just the page
            # by SKU from the library: nothing at all
            opener, asked = network()
            p = PF.lookup(sku, library=lib, opener=opener)
            assert p.cached and p.step == step and not asked
    finally:
        shutil.rmtree(lib)


def test_sku_search_prefers_the_parts_own_page():
    # the search lists a related part first; its page mentions am-4630 too
    related = """<html><body><h1>Climber in a Box Bearings</h1><p>Use with am-4630.</p>
<script>var meta = {"product":{"variants":[{"id":5,"sku":"am-4662"}]}};</script>
<a href='%sam-4662 Bearing.STEP'>am-4662 Bearing.STEP</a></body></html>""" % AM
    search = """<html><body>
<a href="/products/climber-in-a-box-bearing-kits?_pos=1&_sid=ee&_ss=r">Bearings am-4630</a>
<a href="/products/1-x-1-in-clamp-slider-block?_pos=2&_sid=ee&_ss=r">Clamp am-4630</a></body></html>"""
    opener, _ = network({'https://www.andymark.com/search?q=am-4630': search,
                         'https://www.andymark.com/products/climber-in-a-box-bearing-kits': related})
    p = PF.lookup('am-4630', library=tempfile.mkdtemp(), opener=opener)
    assert p.page.endswith('/1-x-1-in-clamp-slider-block') and p.models[p.chosen].sku == 'am-4630'


def test_skus():
    lib = tempfile.mkdtemp(prefix='parts_')
    try:
        # goBILDA and REV: straight from where they keep their STEP files
        opener, asked = network()
        p = PF.fetch('1120-0001-0048', library=lib, opener=opener)
        assert p.step.endswith('1120-0001-0048.STEP')
        assert not [u for u in asked if 'search' in u or u.endswith('/')]
        opener, asked = network()
        p = PF.fetch('rev-41-1300', library=lib, opener=opener)
        assert p.sku == 'REV-41-1300' and p.step.endswith('REV-41-1300.STEP')
        # AndyMark: its search, then the product page
        opener, asked = network()
        p = PF.fetch('am-4630', library=lib, opener=opener)
        assert p.title == '1 x 1 in. Clamp Slider Block' and p.step.endswith('Slider Block.STEP')
        assert asked[0] == 'https://www.andymark.com/search?q=am-4630'
        # a SKU that isn't there: said so, nothing else picked
        for sku in ('am-99999', '9999-9999-9999'):
            opener, asked = network()
            try:
                PF.lookup(sku, library=lib, opener=opener)
                raise AssertionError(sku)
            except PF.FetchError as e:
                assert 'has no part' in str(e), e
        try:
            PF.lookup('12345', library=lib, opener=network()[0])
            raise AssertionError
        except PF.FetchError as e:
            assert 'is not a goBILDA, REV, AndyMark, Offset Robotics or Plex SKU' in str(e)
    finally:
        shutil.rmtree(lib)


def test_page_with_many_models():
    lib = tempfile.mkdtemp(prefix='parts_')
    try:
        gears = 'https://www.andymark.com/products/standard-20-dp-gears'
        # the page's first model first; all of them to choose from
        p = PF.lookup(gears, library=lib, opener=network()[0])
        assert len(p.models) == 3 and p.chosen == 0 and p.sku == 'am-3484'
        # the variant the link names
        p = PF.lookup(gears + '?variant=44493358039212', library=lib, opener=network()[0])
        assert p.models[p.chosen].sku == 'am-5139' and p.sku == 'am-5139'
        step = PF.get(p, library=lib, opener=network()[0])
        assert open(step, 'rb').read().endswith(b'5139')
        assert os.path.basename(os.path.dirname(step)) == 'am-5139'
        # another one, picked in the list: its own library folder
        step = PF.get(p, 0, library=lib, opener=network()[0])
        assert open(step, 'rb').read().endswith(b'3484')
        assert os.path.basename(os.path.dirname(step)) == 'am-3484'
    finally:
        shutil.rmtree(lib)


class FakeOffset(object):
    """offsetrobotics.com's sign-in, as Account.http sees it."""
    PASSWORD = 'right horse battery'

    def __init__(self):
        self.acc, self.posts = None, []

    def __call__(self, url, data=None, headers=None):
        import http.cookiejar as cj
        jar = self.acc.jar

        def cookie(name, value, days):
            jar.set_cookie(cj.Cookie(0, name, value, None, False, 'offsetrobotics.com', True, False,
                                     '/', True, True, int(time.time() + days * 86400), False,
                                     None, None, {}))
        if url.endswith('/login') and data is None:
            cookie('XSRF-TOKEN', 'abc%3D', 1)
            cookie('offset-robotics-session', 'guest', 1)
            return url, b'<meta name="csrf-token" content="tok123"><script data-page="app">' \
                b'{"props":{"securityCheck":false}}</script>'
        if url.endswith('/login'):
            self.posts.append((data.decode(), headers))
            if 'password=right+horse+battery' in data.decode():
                cookie('remember_web_59ba36', 'me', 400)
                return OFF + '/', b'<html>home</html>'
            return url, b'<html>login again</html>'
        if '/media/' in url:
            signed = any(c.name.startswith('remember_web') for c in jar)
            return url, (STEP + b'offset') if signed else OFF_LOGIN.encode()
        raise AssertionError(url)


def test_offset_sign_in():
    lib = tempfile.mkdtemp(prefix='parts_')
    home = tempfile.mkdtemp(prefix='home_')
    try:
        p = PF.lookup(OFF + '/product/box-tube-slide-kit-string', library=lib, opener=network()[0])
        fake = FakeOffset()
        acc = fake.acc = PF.Account('offset', folder=home, http=fake)
        assert not acc.signed_in()
        # a wrong password: said, and nothing kept
        try:
            PF.get(p, library=lib, account=acc, sign_in=('me@team.org', 'wrong'))
            raise AssertionError
        except PF.FetchError as e:
            assert 'check the e-mail and password' in str(e) and not isinstance(e, PF.NeedsBrowser)
        assert not acc.signed_in() and not os.path.exists(acc.path)
        # signed in with the site's own form (its token, "remember me"), then downloaded
        step = PF.get(p, library=lib, account=acc, sign_in=('me@team.org', FakeOffset.PASSWORD))
        form, heads = fake.posts[-1]
        assert '_token=tok123' in form and 'remember=on' in form and 'email=me%40team.org' in form
        assert heads['X-XSRF-TOKEN'] == 'abc=' and heads['Origin'] == OFF
        assert open(step, 'rb').read().endswith(b'offset')
        assert os.path.relpath(step, lib).startswith(os.path.join('Offset Robotics', 'BTSK-STR-300-PO'))
        # kept as cookies, never the password; the next time, no sign-in at all
        kept = open(acc.path).read()
        assert 'remember_web' in kept and FakeOffset.PASSWORD not in kept and 'right' not in kept
        again = PF.Account('offset', folder=home, http=fake)
        fake.acc = again
        assert again.signed_in()
        n = len(fake.posts)
        step2 = PF.get(p, 1, library=lib, account=again)
        assert open(step2, 'rb').read().endswith(b'offset') and len(fake.posts) == n
        # the sign-in ran out: forgotten, asked for again
        again.jar.clear()
        again.jar.set_cookie(next(c for c in PF.Account('offset', folder=home).jar
                                  if c.name.startswith('remember_web')))
        fake2 = FakeOffset()
        fake2.acc = again
        again.http = lambda url, data=None, headers=None: (url, OFF_LOGIN.encode())
        shutil.rmtree(os.path.join(lib, 'Offset Robotics'))
        try:
            PF.get(p, 1, library=lib, account=again)
            raise AssertionError
        except PF.NeedsSignIn:
            pass
        assert not again.signed_in() and not os.path.exists(again.path)
    finally:
        shutil.rmtree(lib)
        shutil.rmtree(home)


def test_offset_robotics():
    lib = tempfile.mkdtemp(prefix='parts_')
    dl = tempfile.mkdtemp(prefix='downloads_')
    try:
        kit = OFF + '/product/box-tube-slide-kit-string'
        p = PF.lookup(kit, library=lib, opener=network()[0])
        assert p.vendor.key == 'offset' and p.title == 'Box Tube Slide Kit'
        # the STEP files of the Downloads tab, by their names; no Onshape, no PDF
        assert [m.label for m in p.models] == ['Box Tube 2 Stage 300mm', '330mm-Pocketed-Box-Tube']
        assert p.models[0].url == OFF + OFF_MEDIA + 'Box Tube 2 Stage 300mm.stp'
        assert p.sku == 'BTSK-STR-300-PO' and p.chosen == 0
        # by SKU: the site's search, then the model of that size
        assert PF.guess_vendor('btsk-str-330-po').key == 'offset'
        p = PF.lookup('btsk-str-330-po', library=lib, opener=network()[0])
        assert p.sku == 'BTSK-STR-330-PO' and p.page == kit and p.chosen == 1
        try:
            PF.lookup('XXXX-YYY-000-00', library=lib, opener=network()[0])
            raise AssertionError
        except PF.FetchError as e:
            assert 'has no part' in str(e)
        # a link that just says CAD (.STP): named after the file
        s = PF.lookup(OFF + '/product/low-profile-screw', library=lib, opener=network()[0])
        assert [m.label for m in s.models] == ['Low-Profile-screw-10mm']
        assert s.models[0].sku == 'TSAR-SCW-010-M4'
        # the file wants a sign-in, and the add-in has none: sign in, or the browser
        acc = PF.Account('offset', folder=dl, http=FakeOffset())
        try:
            PF.get(p, library=lib, opener=network()[0], account=acc)
            raise AssertionError
        except PF.NeedsSignIn as e:
            assert e.url == OFF + OFF_MEDIA + '330mm-Pocketed-Box-Tube.stp'
            assert e.name == '330mm-Pocketed-Box-Tube.stp' and 'signed-in' in str(e)
        # ... and it is found in Downloads: unfinished and older ones are not
        name = '330mm-Pocketed-Box-Tube.stp'
        assert PF.find_download(name, 0, dl) == ''
        for f, data in (('330mm-Pocketed-Box-Tube.stp.crdownload', STEP),
                        ('Box Tube 2 Stage 300mm.stp', STEP)):
            open(os.path.join(dl, f), 'wb').write(data)
        assert PF.find_download(name, 0, dl) == ''
        got = os.path.join(dl, '330mm-Pocketed-Box-Tube (1).stp')
        open(got, 'wb').write(STEP + b'330')
        assert PF.find_download(name, 0, dl) == got
        assert PF.find_download(name, time.time() + 60, dl) == ''
        step = PF.store(p, p.models[1], got, lib)
        assert open(step, 'rb').read().endswith(b'330')
        assert os.path.basename(os.path.dirname(step)) == 'BTSK-STR-330-PO 330mm-Pocketed-Box-Tube'
        # kept in the library: the next time, at once
        assert PF.get(p, 1, library=lib, opener=lambda u: None) == step
    finally:
        shutil.rmtree(lib)
        shutil.rmtree(dl)


def test_plex_and_studica():
    lib = tempfile.mkdtemp(prefix='parts_')
    dl = tempfile.mkdtemp(prefix='downloads_')
    try:
        net = network()[0]
        # a Google Drive file: downloaded straight; only the link that says CAD/STEP
        p = PF.lookup(PLEX + '/products/plex-telescopic-slide-rails', library=lib, opener=net)
        assert p.vendor.key == 'plex' and [m.url for m in p.models] == [DRIVE_DL]
        assert p.models[0].label == 'Telescopic Slide Rail (Two-Track, 300mm Slide)'
        assert p.sku == 'PLX-07-0002-0300'
        step = PF.get(p, library=lib, opener=net)
        assert open(step, 'rb').read().endswith(b'slide')
        assert os.path.relpath(step, lib) == os.path.join('Plex Robotics', 'PLX-07-0002-0300',
                                                         'PLX-07-0002-0300.step')
        # by SKU: Plex's search
        assert PF.guess_vendor('plx-07-0002-0300').key == 'plex'
        p = PF.lookup('plx-07-0002-0300', library=tempfile.mkdtemp(), opener=net)
        assert p.page == PLEX + '/products/plex-telescopic-slide-rails'
        # a goBILDA file on a Plex page (its link copied without the host): goBILDA's
        p = PF.lookup(PLEX + '/products/flattop-hogback-wheel', library=lib, opener=net)
        assert [m.url for m in p.models] == [
            'https://www.gobilda.com/content/step_files/3635-0014-0072.zip']
        step = PF.get(p, library=lib, opener=net)
        assert os.path.relpath(step, lib).startswith(os.path.join('goBILDA', '3635-0014-0072'))
        # several files: the one named after the SKU; a Drive folder is for the browser
        p = PF.lookup(PLEX + '/products/swyft-sense', library=lib, opener=net)
        assert [m.label for m in p.models] == ['V1 CAD', 'V1.1 CAD', 'Swyft Sense (Google Drive)']
        assert p.chosen == 1
        assert open(PF.get(p, library=lib, opener=net), 'rb').read().endswith(b'v11')
        try:
            PF.get(p, 2, library=lib, opener=net)
            raise AssertionError
        except PF.NeedsBrowser as e:
            assert e.name == '' and 'Google Drive' in str(e) and 'folders/' in e.url
        # no STEP link, but the maker's SKUs: goBILDA's sizes as models, REV's part found at REV
        b = PF.lookup(PLEX + '/products/1145-series-threaded-square-beam', library=lib, opener=net)
        assert [m.label for m in b.models] == ['1145-0002-0016 2 Hole/16mm Length',
                                               '1145-0003-0024 3 Hole/24mm Length']
        assert b.models[1].url == 'https://www.gobilda.com/content/step_files/1145-0003-0024.zip'
        r = PF.lookup(PLEX + '/products/hex-pinion', library=lib, opener=net)
        assert r.vendor.key == 'rev' and r.sku == 'REV-41-1300'
        assert [m.url for m in r.models] == ['https://www.revrobotics.com/content/cad/REV-41-1300.STEP']
        assert r.title == '40:1 Hex Gearbox & Pinion' 
        try:
            PF.lookup(PLEX + '/products/pwm-cable', library=lib, opener=net)
            raise AssertionError
        except PF.FetchError as e:
            assert 'No STEP model was found' in str(e)
        # Studica: only browsers get in; the page opens there, any STEP that arrives
        s = PF.lookup('https://www.studica.co/servo-motor-bracket', library=lib, opener=net)
        assert s.browser and s.vendor.key == 'studica' and s.title == 'Servo Motor Bracket'
        try:
            PF.get(s, library=lib, opener=net)
            raise AssertionError
        except PF.NeedsBrowser as e:
            assert e.name == '' and e.url.endswith('/servo-motor-bracket') and 'Studica' in str(e)
        start = time.time() - 1
        assert PF.find_download('', start, dl) == ''
        open(os.path.join(dl, 'notes.pdf'), 'wb').write(b'%PDF')
        got = os.path.join(dl, 'bracket.STEP')
        open(got, 'wb').write(STEP)
        assert PF.find_download('', start, dl) == got
        step = PF.store(s, s.models[0], got, lib)
        assert os.path.basename(step) == 'bracket.STEP'
    finally:
        shutil.rmtree(lib)
        shutil.rmtree(dl)


def test_downloads():
    lib = tempfile.mkdtemp(prefix='parts_')
    try:
        def unpacked(data, name='x.zip'):
            p = os.path.join(lib, name)
            with open(p, 'wb') as f:
                f.write(data)
            return PF.unpack(p, os.path.join(lib, 'out_' + name))
        # a ZIP with folders, Mac junk and a ZIP inside it
        files = unpacked(zipped({'a/part.STEP': STEP, '__MACOSX/a/._part.STEP': b'x',
                                 'readme.txt': b'hi', 'more.zip': zipped({'inner.stp': STEP})}))
        assert sorted(os.path.basename(f) for f in files) == ['inner.stp', 'part.STEP'], files
        # the one named after the part, else the biggest
        big = os.path.join(lib, 'big.step')
        with open(big, 'wb') as f:
            f.write(STEP * 10)
        assert PF.pick_step(files + [big]) == big
        assert PF.pick_step(files + [big], 'inner') == [f for f in files if 'inner' in f][0]
        # what is not a model is said plainly
        for data, words in ((zipped({'a.pdf': b'%PDF'}), 'no STEP model'),
                            (b'<!DOCTYPE html><html>sign in</html>', 'web page'),
                            (b'%PDF-1.4', 'not a STEP model')):
            try:
                unpacked(data, 'bad.zip')
                raise AssertionError(words)
            except PF.FetchError as e:
                assert words in str(e), e
        # a file downloaded by hand
        z = os.path.join(lib, 'downloaded.zip')
        with open(z, 'wb') as f:
            f.write(zipped({'downloaded.step': STEP}))
        assert PF.unpack_local(z, lib).endswith('downloaded.step')
        assert PF.unpack_local(big, lib) == big
    finally:
        shutil.rmtree(lib)


def test_no_model_on_page():
    opener, _ = network({'https://www.gobilda.com/kit/': '<h1>A kit</h1><a href="/cart">x</a>'})
    try:
        PF.lookup('https://www.gobilda.com/kit/', library=tempfile.mkdtemp(), opener=opener)
        raise AssertionError
    except PF.FetchError as e:
        assert 'No STEP model was found' in str(e) and 'A kit' in str(e)
    try:
        PF.lookup('https://www.gobilda.com/gone/', library=tempfile.mkdtemp(), opener=opener)
        raise AssertionError
    except PF.FetchError as e:
        assert 'not found' in str(e)


def live():
    lib = tempfile.mkdtemp(prefix='parts_live_')
    for text in ('https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/',
                 'REV-41-1300', 'am-4630'):
        p = PF.fetch(text, library=lib)
        print('  live', text, '->', os.path.relpath(p.step, lib), os.path.getsize(p.step))
    for text in ('PLX-07-0002-0300',
                 'https://plexrobotics.com/products/flattop-hogback-wheel-72mm-diameter-15a-durometer'):
        p = PF.fetch(text, library=lib)
        print('  live', text, '->', os.path.relpath(p.step, lib), os.path.getsize(p.step))
    # Offset Robotics: found, but its files want a sign-in (the browser's job)
    p = PF.lookup('HEXH-HEX-007-05', library=lib)
    try:
        PF.get(p, library=lib)
        raise AssertionError('Offset gave its file without a sign-in')
    except PF.NeedsBrowser as e:
        print('  live HEXH-HEX-007-05 ->', p.title, '| browser:', e.name)
    shutil.rmtree(lib)


if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print(name, 'ok')
    if '--live' in sys.argv:
        live()
