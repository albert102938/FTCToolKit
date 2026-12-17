"""Find, download and unpack a vendor part's STEP model (no Fusion here).

Given a product page link (goBILDA, REV, AndyMark, Offset Robotics, Plex
Robotics, Studica, ...) or a SKU, this finds the link to the part's STEP model on the product page,
downloads it (a .step/.stp file, or a .zip with one inside) into a local
parts library, and returns the path of the STEP file. A part downloaded once
is taken from the library the next time, so it imports offline, at once.

Everything here is plain Python, so it can be tested without Fusion.
"""

import html as _html
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import zipfile

try:                                   # Python 3
    from http.cookiejar import MozillaCookieJar
    from urllib.parse import urljoin, urlparse, quote, unquote, urlencode
    from urllib.request import Request, urlopen, build_opener, HTTPCookieProcessor
except ImportError:                    # pragma: no cover
    from cookielib import MozillaCookieJar  # noqa
    from urlparse import urljoin, urlparse  # noqa
    from urllib import quote, unquote, urlencode  # noqa
    from urllib2 import Request, urlopen, build_opener, HTTPCookieProcessor  # noqa

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/124.0 Safari/537.36')
STEP_EXT = ('.step', '.stp')
TIMEOUT = 30


class FetchError(Exception):
    """Something the user should read: what went wrong and what to do."""


class NeedsBrowser(FetchError):
    """The file has to be downloaded by the user's own browser: the site
    gives its CAD files only to signed-in users (Offset Robotics), or lets
    only browsers in (Studica), or the model is in a Google Drive folder.
    url is what to open; name the file's name, or '' when the user picks
    the file on the page (any STEP or ZIP that arrives is the one)."""

    def __init__(self, url, vendor_name='', any_file=False):
        self.url = url
        self.name = '' if any_file else os.path.basename(unquote(urlparse(url).path))
        who = vendor_name or urlparse(url).netloc
        if any_file:
            msg = ('%s can only be opened in a browser: the page opens in yours. Click its STEP '
                   '(CAD) download there.' % who)
        else:
            msg = ('%s gives its CAD files only to signed-in users: %s opens in your browser.'
                   % (who, self.name))
        FetchError.__init__(self, msg)


class NeedsSignIn(NeedsBrowser):
    """The file wants a signed-in user and the add-in isn't signed in to
    the site (or its sign-in has run out): sign in in the window, or let the
    browser get the file."""


class Blocked(FetchError):
    """The site doesn't let programs read its pages (a "checking your
    browser" page): only a browser can."""


# -- vendors ---------------------------------------------------------------------
class Vendor(object):
    """A parts maker: its sites, its search page, and where its STEP files
    are by SKU (tried before the search, as most SKUs are there)."""

    def __init__(self, key, name, hosts, search, direct=(), products=''):
        self.key, self.name, self.hosts, self.search = key, name, hosts, search
        self.direct = direct
        self.products = products     # the path every product page starts with (Shopify)

    def owns(self, host):
        host = host.lower()
        return any(host == h or host.endswith('.' + h) for h in self.hosts)


VENDORS = [
    Vendor('gobilda', 'goBILDA', ('gobilda.com',),
           'https://www.gobilda.com/search.php?search_query={q}',
           ('https://www.gobilda.com/content/step_files/{sku}.zip',)),
    Vendor('rev', 'REV Robotics', ('revrobotics.com',),
           'https://www.revrobotics.com/search.php?search_query={q}',
           ('https://www.revrobotics.com/content/cad/{SKU}.STEP',
            'https://www.revrobotics.com/content/cad/{SKU}.step',
            'https://www.revrobotics.com/content/cad/{SKU}.zip')),
    Vendor('andymark', 'AndyMark', ('andymark.com',),
           'https://www.andymark.com/search?q={q}', products='/products/'),
    # Offset's pages are an app: the product (and its Downloads tab) is JSON
    # in the page; its search answers JSON too
    Vendor('offset', 'Offset Robotics', ('offsetrobotics.com',),
           'https://offsetrobotics.com/api/store/products/search?q={q}&limit=20'),
    # Plex sells many makers' parts; its pages link their STEP files (or Google Drive)
    Vendor('plex', 'Plex Robotics', ('plexrobotics.com',),
           'https://plexrobotics.com/search?q={q}&type=product', products='/products/'),
    # Studica lets only browsers in: its pages open in the user's browser
    Vendor('studica', 'Studica', ('studica.co',), ''),
]
BY_KEY = dict((v.key, v) for v in VENDORS)


def vendor_of(url):
    """The vendor of a page; any other site is read the same way (its own
    name, from the host)."""
    host = urlparse(url).netloc.lower()
    for v in VENDORS:
        if v.owns(host):
            return v
    name = host[4:] if host.startswith('www.') else host
    return Vendor('other', name or 'Other', (name,), '')


def looks_like_url(text):
    t = text.strip().lower()
    return t.startswith('http://') or t.startswith('https://') or t.startswith('www.') or \
        bool(re.match(r'^[a-z0-9-]+(\.[a-z0-9-]+)+/', t))


def normalise_url(text):
    t = text.strip()
    if not re.match(r'^https?://', t, re.I):
        t = 'https://' + t
    return t


def clean_sku(text):
    return re.sub(r'\s+', '', text.strip())


# -- reading the product page ---------------------------------------------------
_URL_IN_TEXT = re.compile(r'''(?:href|src|data-[\w-]+|content)\s*=\s*["']([^"']+)["']''', re.I)
_URL_ANY = re.compile(r'''https?:(?:\\?/){2}[^\s"'<>()]+''', re.I)
_ANCHOR = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.I | re.S)
_HREF = re.compile(r'''href\s*=\s*["']([^"']+)["']''', re.I)


def _unescape(u):
    u = _html.unescape(u).replace('\\/', '/').replace('\\u0026', '&')
    return u.strip()


def _ext(url):
    path = unquote(urlparse(url).path).lower()
    for e in ('.step', '.stp', '.zip'):
        if path.endswith(e):
            return e
    return ''


def _text(s):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


_DRIVE_FILE = re.compile(r'https?://(?:drive|docs)\.google\.com/(?:file/d/|open\?id=|uc\?(?:[^"\']*&)?id=)'
                         r'([\w-]{10,})', re.I)
_DRIVE_FOLDER = re.compile(r'https?://drive\.google\.com/drive/(?:u/\d+/)?folders/([\w-]{10,})', re.I)


def drive_download(url):
    """A Google Drive file link as the link that downloads it, or ''."""
    m = _DRIVE_FILE.match(url)
    return ('https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t'
            % m.group(1)) if m else ''


def browser_only(url):
    """A model that only a browser can fetch (a Google Drive folder, a
    Studica page): the user clicks the file there."""
    return bool(_DRIVE_FOLDER.match(url)) or vendor_of(url).key == 'studica'


def cad_links(page, base_url):
    """Every link on the page that looks like a CAD download, as
    (url, link text), best first: STEP files, then ZIPs that say STEP or CAD
    (or whose name holds the part's number), then other ZIPs."""
    found = {}

    def add(url, text):
        url = _unescape(url)
        if url.startswith('/content/step_files/') and not vendor_of(base_url).key == 'gobilda':
            url = 'https://www.gobilda.com' + url    # a goBILDA link copied by a reseller
        url = urljoin(base_url, url)
        if not url.lower().startswith('http'):
            return
        says = re.search(r'\b(step|stp|cad|3d)\b', text.lower())
        if drive_download(url):
            if says or _ext(text):
                url = drive_download(url)
                found.setdefault(url, (90, text))
            return
        if _DRIVE_FOLDER.match(url):
            if says:
                found.setdefault(url, (20, text))  # opened in the browser
            return
        e = _ext(url)
        low = (url + ' ' + text).lower()
        if not e and not re.search(r'\b(step|stp)\b', text.lower()):
            return
        if not e and re.search(r'\.(pdf|png|jpe?g|gif|webp|svg|dxf|dwg|stl|sldprt|sldasm|f3d|ipt|igs|iges|x_t)\b',
                               url.lower()):
            return
        score = 0
        if e in STEP_EXT:
            score = 100
        elif e == '.zip':
            score = 60 if re.search(r'step|stp|cad|3d|model', low) else 30
        else:                          # a link that says STEP (a download script)
            score = 50
        if url not in found or found[url][0] < score:
            found[url] = (score, text)

    for attrs, inner in _ANCHOR.findall(page):
        m = _HREF.search(attrs)
        if m:
            add(m.group(1), _text(inner) or _text(attrs))

    for u in _URL_IN_TEXT.findall(page):
        if _ext(_unescape(u)):
            add(u, '')
    for u in _URL_ANY.findall(page):
        u = _unescape(u)
        if _ext(u):
            add(u, '')
    return [(u, t) for u, (s, t) in sorted(found.items(), key=lambda kv: -kv[1][0])]


_APP_JSON = re.compile(r'<script[^>]*\bdata-page=["\']app["\'][^>]*>(.*?)</script>', re.S | re.I)


def app_product(page):
    """The product of a page built as an app (Offset Robotics: Laravel +
    Inertia), from the JSON the page carries: {'name', 'sections': [(title,
    html)], 'skus': [...], 'sku'}; None for an ordinary page."""
    m = _APP_JSON.search(page)
    if not m:
        return None
    try:
        props = json.loads(_html.unescape(m.group(1)) if '&quot;' in m.group(1)[:200]
                           else m.group(1)).get('props') or {}
    except Exception:
        return None
    prod = props.get('product')
    if not isinstance(prod, dict):
        return None
    variants = [v for v in props.get('variants') or [] if isinstance(v, dict)]
    skus = [v.get('sku') for v in variants if v.get('sku')]
    default = [v.get('sku') for v in variants
               if v.get('id') == props.get('defaultVariantId') and v.get('sku')]
    secs = [(x.get('title') or '', x.get('content') or '')
            for x in prod.get('description_sections') or [] if isinstance(x, dict)]
    if prod.get('description') and not secs:
        secs = [('Description', prod['description'])]
    # the Downloads tab first: its STEP files are the part's
    secs.sort(key=lambda t: 0 if 'download' in t[0].lower() else 1)
    return {'name': prod.get('name') or '', 'sections': secs, 'skus': skus,
            'sku': (default or skus or [''])[0]}


def expand_page(page):
    """An app page (see app_product) as ordinary HTML, put before the page:
    the product's name as <h1>, its SKU, and the HTML of its tabs, where the
    STEP links are. Any other page as it is."""
    prod = app_product(page)
    if not prod:
        return page
    head = ['<h1>%s</h1>' % _html.escape(prod['name'])]
    if prod['sku']:
        head.append('<meta itemprop="sku" content="%s">' % _html.escape(prod['sku']))
    for title, body in prod['sections']:
        head.append('<section><h2>%s</h2>%s</section>' % (_html.escape(title), body))
    return '\n'.join(head) + '\n' + page


def for_sku(links, sku):
    """The links whose file is named after the part, if any (a page also
    links the STEP files of related parts); else all of them."""
    s = re.sub(r'[^a-z0-9]', '', sku.lower())
    if not s:
        return links
    mine = [(u, t) for u, t in links
            if s in re.sub(r'[^a-z0-9]', '', unquote(urlparse(u).path).lower() + ' ' + t.lower())]
    return mine or links


def page_title(page):
    for pat in (r'<h1[^>]*>(.*?)</h1>',
                r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)',
                r'<title[^>]*>(.*?)</title>'):
        m = re.search(pat, page, re.I | re.S)
        if m and _text(m.group(1)):
            return _text(m.group(1))
    return ''


def page_sku(page):
    """The SKU the page shows (goBILDA 1120-0001-0048, REV REV-41-1300,
    AndyMark am-1234), or ''."""
    pats = [r'itemprop=["\']sku["\'][^>]*content=["\']([^"\']+)',
            r'itemprop=["\']sku["\'][^>]*>\s*([^<\s][^<]*?)\s*<',
            r'"sku"\s*:\s*"([^"]+)"',
            r'data-product-sku[^>]*>\s*([^<\s][^<]*?)\s*<',
            r'\bSKU\s*:?\s*</[^>]+>\s*<[^>]+>\s*([A-Za-z0-9][\w.-]+)',
            r'\bSKU\s*[:#]?\s*([A-Za-z0-9][\w.-]*\d[\w.-]*)']
    for p in pats:
        m = re.search(p, page, re.I)
        if m:
            return _text(m.group(1))
    return ''


def product_links(page, base_url, vendor, sku):
    """Product pages a search results page links to: the ones that mention
    the SKU first, then the search's own hits in order."""
    if page.lstrip().startswith('{'):          # a JSON search (Offset Robotics)
        try:
            hits = json.loads(page).get('data', {}).get('products') or []
        except Exception:
            hits = []
        hits = [h for h in hits if isinstance(h, dict) and h.get('url')]
        hits.sort(key=lambda h: 0 if norm_sku(h.get('sku') or '').lower() == sku.lower() else 1)
        return [urljoin(base_url, h['url']) for h in hits]
    out = {}
    host = urlparse(base_url).netloc
    for n, (attrs, inner) in enumerate(_ANCHOR.findall(page)):
        m = _HREF.search(attrs)
        if not m:
            continue
        u = urljoin(base_url, _unescape(m.group(1)))
        p = urlparse(u)
        if p.netloc != host or not p.path.strip('/'):
            continue
        path = p.path.lower()
        if vendor.products and not path.startswith(vendor.products):
            continue
        if re.search(r'/(cart|account|login|search|content|blog|brands|categories|collections|'
                     r'pages|policies|gift)', path) or 'gift-card' in path:
            continue
        clean = '%s://%s%s' % (p.scheme, p.netloc, p.path)
        low = (u + ' ' + _text(inner) + ' ' + attrs).lower()
        pos = re.search(r'[?&]_pos=(\d+)', u)
        score = (2 if sku.lower() in low else 0) + (1 if pos else 0)
        key = (-score, int(pos.group(1)) if pos else 999, n)
        if clean not in out or key < out[clean]:
            out[clean] = key
    ranked = sorted(out, key=lambda u: out[u])
    hits = [u for u in ranked if out[u][0] < 0]
    return hits or ranked


# -- the network ----------------------------------------------------------------
def _curl():
    exe = shutil.which('curl') if hasattr(shutil, 'which') else None
    if exe:
        return exe
    if sys.platform.startswith('win'):
        p = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'curl.exe')
        if os.path.exists(p):
            return p
    return None


def _with_curl(url, path):
    exe = _curl()
    if not exe:
        raise FetchError('No way to download over HTTPS on this computer.')
    flags = 0x08000000 if sys.platform.startswith('win') else 0      # no console window
    r = subprocess.run([exe, '-sSL', '--fail', '-A', UA, '--max-time', str(TIMEOUT * 4),
                        '-o', path, url], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       creationflags=flags)
    if r.returncode != 0:
        raise FetchError('Download failed (%s): %s' % (url, r.stderr.decode('utf-8', 'replace').strip()))


def download(url, path=None, opener=None):
    """GET url into path (a temporary file if None); returns the path. Uses
    Python's own HTTPS and falls back to the system's curl (Fusion's Python
    on some Macs has no certificates)."""
    if path is None:
        fd, path = tempfile.mkstemp(prefix='ftcpart_')
        os.close(fd)
    if opener is not None:            # tests
        data = opener(url)
        if data is None:
            raise FetchError('The page was not found (404): %s' % url)
        with open(path, 'wb') as f:
            f.write(data)
        return path
    url = quote(url, safe=":/?&=%#@+,;~!$'()*[]")      # e.g. spaces in AndyMark file names
    req = Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        r = urlopen(req, timeout=TIMEOUT)
        with open(path, 'wb') as f:
            shutil.copyfileobj(r, f)
        return path
    except Exception as e:
        reason = str(getattr(e, 'reason', e))
        code = getattr(e, 'code', None)
        if code in (404, 410):
            raise FetchError('The page was not found (%s): %s' % (code, url))
        if isinstance(getattr(e, 'reason', None), ssl.SSLError) or 'CERTIFICATE' in reason.upper() \
                or code in (403, 429, 503):
            try:
                _with_curl(url, path)
            except FetchError:
                if code in (403, 429, 503):
                    raise Blocked('%s doesn\'t let programs read %s (%s).'
                                  % (urlparse(url).netloc, url, code))
                raise
            return path
        raise FetchError('Could not reach %s: %s' % (urlparse(url).netloc, reason))


def get_text(url, opener=None):
    p = download(url, None, opener)
    try:
        with open(p, 'rb') as f:
            text = f.read().decode('utf-8', 'replace')
        if '_cf_chl_opt' in text or ('Just a moment' in text[:3000] and 'challenge' in text):
            raise Blocked('%s doesn\'t let programs read its pages.' % urlparse(url).netloc)
        return text
    finally:
        try:
            os.remove(p)
        except Exception:
            pass


# -- signing in to a site (Offset Robotics) -----------------------------------------
def user_data_dir():
    """This user's own folder for the add-in (not the parts library, which a
    team may share)."""
    if sys.platform.startswith('win'):
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
    elif sys.platform == 'darwin':
        base = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'FTC Toolkit')


OFFSET = 'https://offsetrobotics.com'


class Account(object):
    """A signed-in session on a site, kept on this computer as the site's
    cookies (as a browser keeps them). The password is used once, to sign
    in, and never stored."""

    def __init__(self, key='offset', folder=None, http=None):
        self.key = key
        self.path = os.path.join(folder or user_data_dir(), '%s_sign_in.txt' % key)
        self.jar = MozillaCookieJar(self.path)
        try:
            if os.path.isfile(self.path):
                self.jar.load(ignore_discard=True)
        except Exception:
            self.jar.clear()
        self.http = http or self._http       # (url, data, headers) -> (final url, bytes)

    def _http(self, url, data=None, headers=None):
        h = {'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml,*/*'}
        h.update(headers or {})
        url = quote(url, safe=":/?&=%#@+,;~!$'()*[]")
        r = build_opener(HTTPCookieProcessor(self.jar)).open(Request(url, data=data, headers=h),
                                                             timeout=TIMEOUT * 4)
        return r.geturl(), r.read()

    def signed_in(self):
        import time
        now = time.time()
        # a guest has a session cookie too: only "remember me" says signed in
        return any(c.name.startswith('remember_web') and (c.expires is None or c.expires > now)
                   for c in self.jar)

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.jar.save(ignore_discard=True)
        try:
            os.chmod(self.path, 0o600)
        except Exception:
            pass

    def forget(self):
        self.jar.clear()
        try:
            os.remove(self.path)
        except Exception:
            pass

    def sign_in(self, email, password):
        """Sign in with the site's own form, as a browser does; raises
        FetchError with what to do if the site says no."""
        login = OFFSET + '/login'
        self.jar.clear()
        try:
            _u, page = self.http(login)
        except Exception as e:
            raise FetchError('Could not reach offsetrobotics.com: %s' % e)
        page = page.decode('utf-8', 'replace')
        prod = re.search(r'name="csrf-token"\s+content="([^"]+)"', page)
        if re.search(r'"securityCheck"\s*:\s*true', page):
            raise FetchError('Offset Robotics wants a security check before it signs you in: '
                             'leave the password empty, the file then opens in your browser.')
        xsrf = [c.value for c in self.jar if c.name == 'XSRF-TOKEN']
        data = urlencode({'_token': prod.group(1) if prod else '', 'email': email,
                          'password': password, 'remember': 'on'}).encode('utf-8')
        heads = {'Content-Type': 'application/x-www-form-urlencoded', 'Referer': login,
                 'Origin': OFFSET}
        if xsrf:
            heads['X-XSRF-TOKEN'] = unquote(xsrf[0])
        try:
            final, _body = self.http(login, data, heads)
        except Exception as e:
            code = getattr(e, 'code', None)
            if code in (419, 422, 429):
                raise FetchError('Offset Robotics did not sign you in (%s): check the e-mail and '
                                 'password, or try again in a minute.' % code)
            raise FetchError('Could not sign in to offsetrobotics.com: %s' % e)
        path = urlparse(final).path.rstrip('/')
        if path.endswith('/login'):
            raise FetchError('Offset Robotics did not sign you in: check the e-mail and password. '
                             '(Signed up with Google or Microsoft? Set a password on the site '
                             'first, with "Forgot password".)')
        if 'two-factor' in path or 'passkey' in path or 'verify' in path:
            raise FetchError('Your Offset account asks for a second step to sign in: leave the '
                             'password empty, the file then opens in your browser.')
        if not self.signed_in():
            raise FetchError('Offset Robotics did not sign you in.')
        self.save()

    def download(self, url, path):
        try:
            _u, data = self.http(url)
        except Exception as e:
            reason = str(getattr(e, 'reason', e))
            if isinstance(getattr(e, 'reason', None), ssl.SSLError) or \
                    'CERTIFICATE' in reason.upper():
                return self._curl(url, path)
            raise FetchError('Could not download %s: %s' % (url, reason))
        with open(path, 'wb') as f:
            f.write(data)
        return path

    def _curl(self, url, path):                # no certificates in this Python
        exe = _curl()
        if not exe:
            raise FetchError('No way to download over HTTPS on this computer.')
        self.save()
        flags = 0x08000000 if sys.platform.startswith('win') else 0
        r = subprocess.run([exe, '-sSL', '--fail', '-A', UA, '-b', self.path, '-c', self.path,
                            '--max-time', str(TIMEOUT * 4), '-o', path,
                            quote(url, safe=":/?&=%#@+,;~!$'()*[]")],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        if r.returncode != 0:
            raise FetchError('Download failed (%s): %s' % (url, r.stderr.decode('utf-8', 'replace')))
        try:
            self.jar.load(ignore_discard=True)
        except Exception:
            pass
        return path


def needs_account(url):
    """The site that gives this file only to signed-in users, or ''."""
    return 'offset' if vendor_of(url).key == 'offset' and '/media/' in urlparse(url).path else ''


# -- the parts library ------------------------------------------------------------
def default_library():
    home = os.path.expanduser('~')
    docs = os.path.join(home, 'Documents')
    return os.path.join(docs if os.path.isdir(docs) else home, 'FTC Parts')


def safe_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    return name[:120] or 'part'


def step_files(folder):
    out = []
    for base, _d, files in os.walk(folder):
        for f in files:
            if f.lower().endswith(STEP_EXT) and not f.startswith('._'):
                out.append(os.path.join(base, f))
    return sorted(out)


def unpack(path, dest):
    """The STEP files of a download: the file itself, or those in the ZIP
    (ZIPs inside it too), put into dest."""
    os.makedirs(dest, exist_ok=True)
    with open(path, 'rb') as f:
        head = f.read(512)
    if head[:2] == b'PK':
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                n = info.filename
                if info.is_dir() or '__MACOSX' in n or os.path.basename(n).startswith('._'):
                    continue
                low = n.lower()
                if low.endswith(STEP_EXT) or low.endswith('.zip'):
                    target = os.path.join(dest, safe_name(os.path.basename(n)))
                    with z.open(info) as src, open(target, 'wb') as out:
                        shutil.copyfileobj(src, out)
                    if low.endswith('.zip'):
                        unpack(target, os.path.join(dest, os.path.splitext(os.path.basename(target))[0]))
                        os.remove(target)
        found = step_files(dest)
        if not found:
            raise FetchError('The download has no STEP model in it.')
        return found
    if b'ISO-10303-21' in head:
        return [path]
    if b'<html' in head.lower() or b'<!doctype' in head.lower():
        raise FetchError('The link gave a web page, not a STEP model (the site may want you to '
                         'sign in or accept something first).')
    raise FetchError('The download is not a STEP model or a ZIP.')


def pick_step(files, sku=''):
    """The STEP file to import from several: the one named after the part,
    else the biggest (the assembly, not one of its pieces)."""
    if not files:
        return None
    s = re.sub(r'[^a-z0-9]', '', sku.lower())
    if s:
        named = [f for f in files if s in re.sub(r'[^a-z0-9]', '', os.path.basename(f).lower())]
        if named:
            files = named
    return max(files, key=lambda f: os.path.getsize(f))


# -- the whole thing ---------------------------------------------------------------
PLEX_SKU = re.compile(r'^ple?x-\d{2}-[a-z0-9]{4}-[a-z0-9]{3,4}$', re.I)       # PLX-07-0002-0300
OFFSET_SKU = re.compile(r'^[a-z]{4}-[a-z0-9]{3}-[a-z0-9]{2,3}-[a-z0-9]{2}$', re.I)  # HEXH-HEX-007-05
SKU_RE = re.compile(r'(rev-\d{2}-\d{4}(?:-[a-z0-9]+)?|am-\d{3,5}[a-z]?(?:_[a-z0-9]+)?|'
                    r'\d{4}-\d{4}-\d{4})', re.I)


def norm_sku(sku):
    s = clean_sku(sku)
    if s.lower().startswith('rev-'):
        return s.upper()
    if s.lower().startswith('am-'):
        return s.lower()
    if OFFSET_SKU.match(s) or PLEX_SKU.match(s):
        return s.upper()
    return s


def sku_in(text):
    """A goBILDA / REV / AndyMark part number in a text (a file name), or ''."""
    m = SKU_RE.search(text or '')
    return norm_sku(m.group(1)) if m else ''


class Model(object):
    """One STEP model a page offers (a page can offer several: the sizes of
    a gear, the parts of a kit)."""

    def __init__(self, url, label, sku):
        self.url, self.label, self.sku = url, label, sku


class Part(object):
    def __init__(self):
        self.vendor = None
        self.sku = ''
        self.title = ''
        self.page = ''
        self.models = []          # Model, the one to import first
        self.chosen = 0
        self.cad_url = ''
        self.step = ''            # the STEP file to import, once there
        self.cached = False
        self.browser = False      # only a browser can open the page (Studica)


def library_entry(library, vendor, sku):
    if not (vendor and sku):
        return None
    folder = os.path.join(library, safe_name(vendor.name), safe_name(sku))
    meta = os.path.join(folder, 'part.json')
    if os.path.isfile(meta):
        try:
            with open(meta) as f:
                m = json.load(f)
            step = os.path.join(folder, m.get('step', ''))
            if os.path.isfile(step):
                return m, step
        except Exception:
            pass
    return None


def exists(url, opener=None):
    """True if url answers (a HEAD request; a GET in tests)."""
    if opener is not None:
        return opener(url) is not None
    url = quote(url, safe=":/?&=%#@+,;~!$'()*[]")
    try:
        r = urlopen(Request(url, method='HEAD', headers={'User-Agent': UA}), timeout=TIMEOUT)
        ctype = r.headers.get('Content-Type', '')
        return r.status == 200 and 'text/html' not in ctype
    except Exception as e:
        if getattr(e, 'code', None):
            return False
    exe = _curl()                       # no certificates in this Python: ask curl
    if not exe:
        return False
    flags = 0x08000000 if sys.platform.startswith('win') else 0
    r = subprocess.run([exe, '-sIL', '-A', UA, '--max-time', str(TIMEOUT), '-o', os.devnull,
                        '-w', '%{http_code} %{content_type}', url], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, creationflags=flags)
    out = r.stdout.decode('utf-8', 'replace')
    return out.startswith('200') and 'text/html' not in out


def _variant_sku(page, url):
    """The SKU of the variant a Shopify link names (?variant=<id>), or ''."""
    m = re.search(r'[?&]variant=(\d+)', url)
    if not m:
        return ''
    vid = m.group(1)
    page = page.replace('\\"', '"')
    # the variant's own record: its id, then its sku before the next id
    pat = r'"id"\s*:\s*"?%s"?(?:(?!"id"\s*:).){0,800}?"sku"\s*:\s*"([^"]+)"' % vid
    mm = re.search(pat, page, re.S)
    return norm_sku(mm.group(1)) if mm else ''


_GENERIC = re.compile(r'^[\W_]*(cad|step|stp|download|3d|model|file|fișier|[\W_])*$', re.I)


def _label(url, text):
    name = os.path.basename(unquote(urlparse(url).path))
    t = re.sub(r'\.(step|stp|zip)$', '', text.strip(), flags=re.I)
    t = re.sub(r'\s*\b(step|stp)(\s+(file|model|files))?\s*$', '', t, flags=re.I)
    if not t or t.lower() in ('download', 'cad', '3d model') or _GENERIC.match(t):
        t = name
    return re.sub(r'\.(step|stp|zip)$', '', t, flags=re.I).strip() or name


def lookup(text, vendor_key='auto', library=None, opener=None, log=None, want_maker=False):
    """What a link (or a vendor + SKU) names: the part, the STEP models it
    offers and which one is meant. Nothing big is downloaded yet. Raises
    FetchError with a message for the user."""
    say = log or (lambda m: None)
    library = library or default_library()
    part = Part()
    text = text.strip()
    if not text:
        raise FetchError('Paste the link of the part\'s page (or type its SKU).')
    want, page = '', None
    if looks_like_url(text):
        part.page = normalise_url(text)
        part.vendor = vendor_of(part.page)
    else:
        want = part.sku = norm_sku(text)
        part.vendor = BY_KEY.get(vendor_key) or guess_vendor(part.sku)
        if part.vendor is None:
            raise FetchError('"%s" is not a goBILDA, REV, AndyMark, Offset Robotics or Plex SKU: '
                         'paste the link of the part\'s page instead.' % part.sku)
        if _from_library(part, library):
            return part
        # most parts: straight from where the maker keeps its STEP files
        for pat in part.vendor.direct:
            url = pat.format(sku=part.sku, SKU=part.sku.upper())
            say('Looking for %s' % url)
            if exists(url, opener):
                part.models = [Model(url, part.sku, part.sku)]
                return part
        if not part.vendor.search:
            raise FetchError('Paste the link of the part\'s page.')
        say('Searching %s for %s' % (part.vendor.name, part.sku))
        url = part.vendor.search.format(q=quote(part.sku))
        page = get_text(url, opener)
        cands = product_links(page, url, part.vendor, part.sku)
        if not page.lstrip().startswith('{') and page_sku(page).lower() == part.sku.lower() \
                and cad_links(page, url):
            cands = [url] + cands       # the search went straight to the product
        weak = None                     # a page that only mentions the SKU (a related part)
        for cand in cands[:4]:
            say('Reading %s' % cand)
            try:
                pg = get_text(cand, opener)
            except FetchError:
                continue
            if part.sku.lower() not in pg.lower():
                continue
            pg = expand_page(pg)
            if _owns(pg, cand, part.sku):
                part.page, page = cand, pg
                break
            weak = weak or (cand, pg)
        else:
            if weak is None:
                raise FetchError('%s has no part "%s". Check the SKU, or paste the link of the '
                                 'part\'s page.' % (part.vendor.name, part.sku))
            part.page, page = weak
    if page is None:
        say('Reading %s' % part.page)
        try:
            page = expand_page(get_text(part.page, opener))
        except Blocked:
            if want:
                raise
            return _browser_part(part)
    part.title = page_title(page)
    page_own = norm_sku(page_sku(page))
    want = want or _variant_sku(page, part.page)
    # every model the page offers (a gear in all its sizes): the user can
    # choose; the one the link or SKU names is chosen first
    links = cad_links(page, part.page)
    part.models = []
    for u, t in links:
        label = _label(u, t)
        if urlparse(u).netloc.startswith('drive.') or browser_only(u):
            label = t if t and not _GENERIC.match(t) else (part.title or 'CAD') + \
                (' (Google Drive)' if _DRIVE_FOLDER.match(u) else '')
        part.models.append(Model(u, label, sku_in(label) or sku_in(u)))
    if not part.models and not want_maker:
        other = _by_makers_sku(part, page, library, opener, log)
        if other is not None:
            return other
    if not part.models:
        raise FetchError('No STEP model was found on the page of %s. Download it from the page '
                         'yourself and paste the path of the file instead.' % (part.title or part.page))
    for m in part.models:
        if not m.sku and len(part.models) == 1:
            m.sku = want or page_own or _sku_from_url(part.page)
    part.sku = want or (part.models[0].sku if len(part.models) == 1 else page_own) or page_own
    key = re.sub(r'[^a-z0-9]', '', part.sku.lower())
    for i, m in enumerate(part.models):
        if key and key == re.sub(r'[^a-z0-9]', '', m.sku.lower()):
            part.chosen = i
            break
    else:
        # the model whose file is named after the SKU (Swyft's SR-SENSE-02.step)
        named = [i for i, m in enumerate(part.models)
                 if key and key in re.sub(r'[^a-z0-9]', '', unquote(urlparse(m.url).path).lower())]
        part.chosen = named[0] if len(named) == 1 else _by_size(part.models, part.sku)
    return part


def _by_size(models, sku):
    """The model whose name holds the size in the SKU (Offset's
    BTSK-STR-330-PO is the "330mm" box tube), or the first."""
    if len(models) < 2 or not OFFSET_SKU.match(sku or ''):
        return 0
    for num in re.findall(r'\d{3,}', sku):
        n = str(int(num))
        hits = [i for i, m in enumerate(models)
                if re.search(r'(?<!\d)%s(?!\d)' % n, m.label)]
        if len(hits) == 1:
            return hits[0]
    return 0


def shop_variants(part, page, opener=None):
    """[(sku, title)] of a shop page's variants: Shopify's product JSON, else
    the SKUs the page carries."""
    out = []
    if part.vendor.products == '/products/':
        p = urlparse(part.page)
        try:
            prod = json.loads(get_text('%s://%s%s.json' % (p.scheme, p.netloc, p.path.rstrip('/')),
                                       opener)).get('product') or {}
            out = [(v.get('sku') or '', v.get('title') or '') for v in prod.get('variants') or []
                   if isinstance(v, dict)]
        except Exception:
            out = []
    if not out:
        out = [(m, '') for m in re.findall(r'"sku"\s*:\s*"([^"]+)"', page.replace('\\"', '"'))]
    seen, res = set(), []
    for sku, title in out:
        sku = norm_sku(sku)
        if sku and sku.lower() not in seen:
            seen.add(sku.lower())
            res.append((sku, '' if title.lower() == 'default title' else title))
    return res


def _by_makers_sku(part, page, library, opener, log):
    """A reseller's page with no STEP link (Plex): the maker's SKU it shows
    is looked up on the maker's own site. goBILDA parts in several sizes
    become a model list; None if no SKU is a maker's."""
    say = log or (lambda m: None)
    skus = shop_variants(part, page, opener)
    own = norm_sku(page_sku(page))
    if own and own.lower() not in [k.lower() for k, _t in skus]:
        skus.append((own, ''))
    makers = [(k, t, guess_vendor(k)) for k, t in skus]
    makers = [(k, t, v) for k, t, v in makers if v is not None and v.key != part.vendor.key]
    if not makers:
        return None
    pick = _variant_sku(page, part.page)
    keys = [k.lower() for k, _t, _v in makers]
    first = keys.index(pick.lower()) if pick and pick.lower() in keys else 0
    if len(makers) > 1 and all(v.key == 'gobilda' for _k, _t, v in makers):
        part.models = [Model(BY_KEY['gobilda'].direct[0].format(sku=k, SKU=k.upper()),
                             ('%s %s' % (k, t)).strip(), k) for k, t, _v in makers]
        part.chosen, part.sku = first, makers[first][0]
        return part
    sku = makers[first][0]
    say('%s has no STEP link: looking %s up at %s' % (part.vendor.name, sku, makers[first][2].name))
    try:
        found = lookup(sku, 'auto', library, opener, log, want_maker=True)
    except NeedsBrowser:
        raise
    except FetchError:
        raise FetchError('No STEP model was found on the page of %s, nor at %s for its SKU %s. '
                         'Download it yourself and paste the path of the file instead.'
                         % (part.title or part.page, makers[first][2].name, sku))
    found.title = found.title or part.title
    return found


def _browser_part(part):
    """A page only a browser can open (Studica): the page itself is the
    model; the user clicks its STEP download there."""
    slug = urlparse(part.page).path.strip('/').split('/')[-1]
    part.title = re.sub(r'[-_]+', ' ', re.sub(r'\.html?$', '', slug)).strip().title() or \
        part.vendor.name
    part.sku = _sku_from_url(part.page) or ''
    part.models = [Model(part.page, part.title, part.sku)]
    part.browser = True
    return part


def _owns(page, url, sku):
    """The page is the part's own (not a page that links it as a related
    part): its SKU, a variant's SKU or a STEP file of its is the SKU."""
    key = re.sub(r'[^a-z0-9]', '', sku.lower())
    if re.sub(r'[^a-z0-9]', '', page_sku(page).lower()) == key:
        return True
    if re.search(r'"sku"\s*:\s*"%s"' % re.escape(sku), page.replace('\\"', '"'), re.I):
        return True
    return any(key in re.sub(r'[^a-z0-9]', '', unquote(urlparse(u).path).lower())
               for u, _t in cad_links(page, url))


def _from_library(part, library):
    hit = library_entry(library, part.vendor, part.sku)
    if not hit:
        return False
    m, part.step = hit
    part.title = part.title or m.get('title', '')
    part.page = part.page or m.get('page', '')
    part.cad_url, part.cached = m.get('cad_url', ''), True
    return True


def get(part, index=None, library=None, opener=None, log=None, account=None, sign_in=None):
    """The STEP file of one of the part's models (the chosen one if index is
    None): from the library, or downloaded (and unpacked) into it."""
    say = log or (lambda m: None)
    library = library or default_library()
    if part.cached and part.step:
        return part.step
    m = part.models[part.chosen if index is None else index]
    hit = library_entry(library, file_vendor(part, m), model_sku(part, m))
    if hit:
        return hit[1]
    if part.browser or browser_only(m.url):
        raise NeedsBrowser(m.url, 'Google Drive' if _DRIVE_FOLDER.match(m.url)
                           else part.vendor.name, any_file=True)
    say('Downloading %s' % m.url)
    site = needs_account(m.url)
    acc = None
    if site:                          # signed-in users only: the add-in's own sign-in
        acc = account or Account(site)
        if sign_in and sign_in[0] and sign_in[1]:
            say('Signing in to %s' % file_vendor(part, m).name)
            acc.sign_in(*sign_in)
        if not acc.signed_in():
            raise NeedsSignIn(m.url, file_vendor(part, m).name)
        fd, tmp = tempfile.mkstemp(prefix='ftcpart_')
        os.close(fd)
        acc.download(m.url, tmp)
        acc.save()                    # the site renews its cookies
    else:
        tmp = download(m.url, None, opener)
    try:
        if _is_web_page(tmp):         # sent to a sign-in page
            if acc is not None:
                acc.forget()          # the sign-in has run out
                raise NeedsSignIn(m.url, file_vendor(part, m).name)
            raise NeedsBrowser(m.url, file_vendor(part, m).name)
        return store(part, m, tmp, library)
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


def _is_web_page(path):
    with open(path, 'rb') as f:
        head = f.read(512).lower()
    return b'<html' in head or b'<!doctype' in head


def file_vendor(part, m):
    """Whose library folder a model goes in: the maker whose site the file
    is on (a goBILDA file linked from Plex is goBILDA's), else the page's."""
    v = vendor_of(m.url)
    return v if v.key in BY_KEY else part.vendor


def model_sku(part, m):
    """The library folder name of one of the part's models."""
    sku = m.sku or part.sku or safe_name(m.label)
    if not m.sku and len(part.models) > 1 and sku != safe_name(m.label):
        sku = '%s %s' % (sku, safe_name(m.label))    # each model of a kit in its own folder
    return sku


def store(part, m, path, library=None):
    """Put a downloaded file (STEP or ZIP) of model m into the library,
    unpacked; the STEP file to import."""
    library = library or default_library()
    sku = model_sku(part, m)
    folder = os.path.join(library, safe_name(file_vendor(part, m).name), safe_name(sku))
    if os.path.isdir(folder):
        shutil.rmtree(folder, ignore_errors=True)
    files = unpack(path, folder)
    if files == [path]:             # a STEP file itself: keep it in the library
        name = os.path.basename(unquote(urlparse(m.url).path))
        if not name.lower().endswith(STEP_EXT):     # a Drive link, a browser download
            own = os.path.basename(path)
            name = own if own.lower().endswith(STEP_EXT) and not own.startswith('ftcpart_') \
                else sku + '.step'
        name = safe_name(name or 'part.step')
        if not name.lower().endswith(STEP_EXT):
            name += '.step'
        os.makedirs(folder, exist_ok=True)
        shutil.copyfile(path, os.path.join(folder, name))
        files = [os.path.join(folder, name)]
    step = pick_step(files, sku)
    with open(os.path.join(folder, 'part.json'), 'w') as f:
        json.dump({'vendor': file_vendor(part, m).name, 'sku': sku, 'title': part.title,
                   'label': m.label, 'page': part.page, 'cad_url': m.url,
                   'step': os.path.relpath(step, folder)}, f, indent=1)
    return step


# -- files the user's browser downloads (sites that want a sign-in) ---------------
def downloads_folder():
    return os.path.join(os.path.expanduser('~'), 'Downloads')


def _key(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def find_download(name, since=0.0, folder=None):
    """The newest finished file in the Downloads folder named like name
    (browsers add " (1)" to a name already there), changed after since; or
    ''."""
    folder = folder or downloads_folder()
    stem, ext = os.path.splitext(name)
    want, ext = _key(stem), ext.lower()
    if not name:                    # any STEP or ZIP that arrives
        return _newest(folder, since)
    best, when = '', since
    try:
        names = os.listdir(folder)
    except Exception:
        return ''
    for f in names:
        st, e = os.path.splitext(f)
        if e.lower() != ext:
            continue                # .crdownload, .part, .download: not finished
        st = re.sub(r'\s*[\(\[]\d+[\)\]]$|-\d+$', '', st) if _key(st) != want else st
        if _key(st) != want:
            continue
        p = os.path.join(folder, f)
        try:
            t = _arrived(p)
            if os.path.getsize(p) > 0 and t >= when:
                best, when = p, t
        except Exception:
            pass
    return best


def _arrived(path):
    """When a file arrived: a browser may date it as the server did, but its
    creation (Windows) or status change time is when it was saved."""
    return max(os.path.getmtime(path), os.path.getctime(path))


def _newest(folder, since):
    best, when = '', since
    try:
        names = os.listdir(folder)
    except Exception:
        return ''
    for f in names:
        if not f.lower().endswith(STEP_EXT + ('.zip',)) or f.startswith('.'):
            continue
        p = os.path.join(folder, f)
        try:
            t = _arrived(p)
            if os.path.getsize(p) > 0 and t >= when:
                best, when = p, t
        except Exception:
            pass
    return best


def fetch(text, vendor_key='auto', library=None, opener=None, log=None):
    """lookup + get: the part and its STEP file."""
    part = lookup(text, vendor_key, library, opener, log)
    part.step = get(part, None, library, opener, log)
    return part


def guess_vendor(sku):
    s = sku.lower()
    if s.startswith('rev-'):
        return BY_KEY['rev']
    if s.startswith('am-'):
        return BY_KEY['andymark']
    if re.match(r'^\d{4}-\d{4}-\d{4}$', s):
        return BY_KEY['gobilda']
    if OFFSET_SKU.match(s):
        return BY_KEY['offset']
    if PLEX_SKU.match(s):
        return BY_KEY['plex']
    return None


def _sku_from_url(url):
    return sku_in(urlparse(url).path.strip('/').split('/')[-1])


def unpack_local(path, library=None):
    """A file the user downloaded (STEP or ZIP): the STEP file to import."""
    library = library or default_library()
    if path.lower().endswith(STEP_EXT):
        return path
    dest = os.path.join(library, 'Imported', safe_name(os.path.splitext(os.path.basename(path))[0]))
    if os.path.isdir(dest):
        shutil.rmtree(dest, ignore_errors=True)
    return pick_step(unpack(path, dest), os.path.basename(path))
