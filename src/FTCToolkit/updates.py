"""New versions of the FTC Toolkit: found when Fusion starts, installed by
the toolkit itself.

Each time the toolkit loads, a background thread asks GitHub for the
latest published release (the public release page only: nothing about the
user or the design is sent). When it is newer than the version installed,
the user is asked, once Fusion is idle, whether to update now. On Yes the
release's ZIP is downloaded and checked, and the files of the toolkit's
folder are replaced by the new ones (a backup is put back if anything goes
wrong; the user's settings are not in the ZIP and stay as they are). Then
the user picks **Restart now** (the toolkit stops and starts again with the
new code, inside Fusion, open designs untouched) or **next session**. No
network, no answer, an error: nothing is shown, and Fusion is never held up.
"""

import importlib
import importlib.machinery
import importlib.util
import traceback
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import zipfile

import adsk.core

REPO = 'albert102938/FTCToolKit'
API = 'https://api.github.com/repos/%s/releases/latest' % REPO
RELEASES = 'https://github.com/%s/releases/latest' % REPO
# the toolkit ZIP kept in the repository at each release's tag (used when a
# release has no ZIP attached)
REPO_ZIP = 'https://raw.githubusercontent.com/%s/%s/downloads/FTCToolkit.zip'
FOUND_ID = 'FTCToolkit_UpdateFound'
DONE_ID = 'FTCToolkit_UpdateDone'
ROOT = 'FTCToolkit'           # the folder inside the ZIP
TITLE = 'FTC Toolkit'
UA = 'FTCToolkit-updater'
TIMEOUT = 10


# -- plain helpers ---------------------------------------------------------------

def version_tuple(text):
    """'v1.4', '1.4.0', 'v1.10 (important)' -> (1, 4, 0), (1, 4, 0), (1, 10, 0)."""
    nums = [int(n) for n in re.findall(r'\d+', (text or '').split('(')[0])[:3]]
    return tuple(nums + [0] * (3 - len(nums))) if nums else None


def is_newer(tag, current):
    a, b = version_tuple(tag), version_tuple(current)
    return bool(a and b and a > b)


def summary(body, max_lines=10, max_chars=900):
    """The start of release notes (Markdown) as plain text for a message:
    headings, short paragraphs, and only the bold title of a bullet."""
    out = []
    code = False
    for line in (body or '').replace('\r', '').split('\n'):
        t = line.strip()
        if t.startswith('```'):
            code = not code
            continue
        if not t or code:
            continue
        t = re.sub(r'^#+\s*', '', t)
        m = re.match(r'^[*-]\s+\*\*(.+?)\*\*', t)
        if m:
            t = u'\u2022 ' + m.group(1).rstrip(':').strip()
        t = re.sub(r'^[*-]\s+', u'\u2022 ', t)
        t = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', t)       # links: their text
        t = t.replace('**', '').replace('__', '').replace('`', '')
        if len(t) > 170:
            t = t[:167].rstrip() + '...'
        out.append(t)
        if len(out) >= max_lines:
            out.append('...')
            break
    text = '\n'.join(out)
    return text if len(text) <= max_chars else text[:max_chars - 3].rstrip() + '...'


def _curl():
    exe = shutil.which('curl')
    if not exe and sys.platform.startswith('win'):
        exe = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'curl.exe')
        exe = exe if os.path.isfile(exe) else None
    return exe


def _get(url, path=None):
    """GET url: its bytes, or into ``path``. Python's own HTTPS first, then
    the system's curl (Fusion's Python on some Macs has no certificates)."""
    try:
        from urllib.request import Request, urlopen
        r = urlopen(Request(url, headers={'User-Agent': UA}), timeout=TIMEOUT)
        if path is None:
            return r.read()
        with open(path, 'wb') as f:
            shutil.copyfileobj(r, f)
        return path
    except Exception:
        exe = _curl()
        if not exe:
            raise
        flags = 0x08000000 if sys.platform.startswith('win') else 0     # no console window
        args = [exe, '-sfL', '--max-time', '120', '-A', UA, url]
        if path is not None:
            args[1:1] = ['-o', path]
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        if r.returncode != 0:
            raise RuntimeError('could not download %s' % url)
        return r.stdout if path is None else path


def fetch_latest():
    """The latest release: {'tag', 'url', 'body', 'zip'}. Raises on any
    failure. ``zip`` is the toolkit ZIP attached to the release, or the one
    kept in the repository at the release's tag."""
    d = json.loads(_get(API).decode('utf-8', 'replace'))
    if not d.get('tag_name') or d.get('draft') or d.get('prerelease'):
        raise RuntimeError('no release')
    tag = d['tag_name']
    zips = [a.get('browser_download_url') for a in d.get('assets') or ()
            if (a.get('name') or '').lower().endswith('.zip')
            and (a.get('name') or '').lower().startswith('ftctoolkit')]
    return {'tag': tag, 'url': d.get('html_url') or RELEASES, 'body': d.get('body') or '',
            'zip': zips[0] if zips else REPO_ZIP % (REPO, tag)}


LOG = 'update.log'


def log(folder, text):
    """One line in update.log in the toolkit folder: what the update did, step
    by step, to see what happened on a computer we can't look at."""
    try:
        path = os.path.join(folder, LOG)
        if os.path.isfile(path) and os.path.getsize(path) > 200000:
            os.remove(path)
        with open(path, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S  ') + text.rstrip() + '\n')
    except Exception:
        pass


def disk_version(folder):
    """The VERSION line of the toolkit's main file as it is on disk now."""
    try:
        with open(os.path.join(folder, ROOT + '.py'), encoding='utf-8') as f:
            for line in f:
                if line.startswith('VERSION'):
                    return line.split('#')[0].strip()
    except Exception as e:
        return 'unreadable (%s)' % e
    return 'no VERSION line'


def zip_version(path):
    """The version in the toolkit ZIP's manifest; raises if it isn't one."""
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise RuntimeError('the download is damaged')
        names = z.namelist()
        if any(n.startswith('/') or '..' in n.split('/') or not n.startswith(ROOT + '/')
               for n in names):
            raise RuntimeError('this is not an FTC Toolkit ZIP')
        man = json.loads(z.read(ROOT + '/' + ROOT + '.manifest').decode('utf-8-sig'))
        if ROOT + '/' + ROOT + '.py' not in names:
            raise RuntimeError('this is not an FTC Toolkit ZIP')
    return man.get('version', '')


def _files(folder):
    out = []
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for f in files:
            out.append(os.path.relpath(os.path.join(base, f), folder))
    return out


def install(zip_path, target, want):
    """Put the toolkit of ``zip_path`` (version ``want``) in ``target`` (the
    running toolkit's folder): its files replace the old ones, files the ZIP
    doesn't have (the user's settings, logs) stay. If anything goes wrong
    the old files are put back and the error is raised."""
    got = zip_version(zip_path)
    if version_tuple(got) != version_tuple(want):
        raise RuntimeError('the download is v%s, not %s' % (got, want))
    work = tempfile.mkdtemp(prefix='ftctoolkit_update_')
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(work)
        new = os.path.join(work, ROOT)
        backup = os.path.join(work, 'backup')
        old_files = _files(target)
        for rel in old_files:
            dst = os.path.join(backup, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(target, rel), dst)
        written = 0
        try:
            for rel in _files(new):
                dst = os.path.join(target, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.join(new, rel), dst)
                written += 1
        except Exception:
            for rel in old_files:          # put the old version back
                try:
                    shutil.copyfile(os.path.join(backup, rel), os.path.join(target, rel))
                except Exception:
                    pass
            raise
        # compiled copies of the old code: Python makes new ones
        for base, dirs, _f in os.walk(target):
            if '__pycache__' in dirs:
                shutil.rmtree(os.path.join(base, '__pycache__'), ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return written


def _inside(path, folder):
    try:
        return bool(path) and os.path.normcase(os.path.abspath(path)).startswith(
            os.path.normcase(os.path.abspath(folder)) + os.sep)
    except Exception:
        return False


def reload_main(name, package, path, folder):
    """The toolkit's main file (``path``) loaded again, with every module of
    the toolkit: the new version's code. Nothing is started.

    Fusion loads an add-in under names of its own (they differ between
    versions and computers), so nothing here relies on them: the toolkit's
    modules are the ones named under its package or whose file is in its
    folder, and the new main module is loaded straight from its file, under
    the package. If loading fails, the modules in use are put back and the
    error is raised."""
    if not package:
        package = name.rpartition('.')[0]
    if not package:
        raise RuntimeError('the toolkit is not loaded as a package')

    def ours(m, mod):
        if m in (package, '__main__'):
            return False
        return m == name or m.startswith(package + '.') or \
            _inside(getattr(mod, '__file__', None), folder)

    saved = dict((m, mod) for m, mod in list(sys.modules.items()) if ours(m, mod))
    saved_pkg = sys.modules.get(package)
    for m in saved:
        del sys.modules[m]
    importlib.invalidate_caches()
    new_name = package + '.' + os.path.splitext(os.path.basename(path))[0]
    try:
        pkg = sys.modules.get(package)
        if pkg is None or not hasattr(pkg, '__path__'):
            # the package Fusion made is gone: one of our own for the folder
            spec = importlib.machinery.ModuleSpec(package, None, is_package=True)
            spec.submodule_search_locations = [os.path.dirname(path)]
            pkg = importlib.util.module_from_spec(spec)
            pkg.__path__ = [os.path.dirname(path)]
            sys.modules[package] = pkg
        spec = importlib.util.spec_from_file_location(new_name, path)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = package
        sys.modules[new_name] = mod
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        for m in list(sys.modules):
            if ours(m, sys.modules[m]):
                del sys.modules[m]
        if saved_pkg is None:
            sys.modules.pop(package, None)
        else:
            sys.modules[package] = saved_pkg
        sys.modules.update(saved)
        raise


def load_all(package, folder):
    """Import every module of the toolkit now: once the files are replaced,
    code that imports a module only when it is needed must still get the
    running version, not the new one."""
    for rel in _files(folder):
        if not rel.endswith('.py'):
            continue
        parts = rel[:-3].split(os.sep)
        if parts[-1] == '__init__':
            parts = parts[:-1]
        if not parts:
            continue
        try:
            importlib.import_module(package + '.' + '.'.join(parts))
        except Exception:
            pass


# -- the check --------------------------------------------------------------------

class _Event(adsk.core.CustomEventHandler):
    def __init__(self, fn):
        super(_Event, self).__init__()
        self.fn = fn

    def notify(self, args):
        try:
            self.fn(json.loads(args.additionalInfo))
        except Exception:
            pass


def _spawn(fn):
    t = threading.Thread(target=fn, name='FTCToolkitUpdate')
    t.daemon = True
    t.start()


class Updater(object):
    """The update of one running toolkit (installed in ``folder``, Python
    package ``package``). ``fetch``, ``download``, ``open_url`` and
    ``spawn`` are there for tests."""

    def __init__(self, app, ui, version, folder, package, fetch=None, download=None,
                 open_url=None, spawn=None, restart=None):
        self.app, self.ui, self.version = app, ui, version
        self.folder, self.package = folder, package
        self.fetch = fetch or (lambda: fetch_latest())
        self.download = download or (lambda url, path: _get(url, path))
        self.open_url = open_url or (lambda url: webbrowser.open(url))
        self.spawn = spawn or (lambda fn: _spawn(fn))
        self.restart = restart          # () -> True once the new version runs
        self.handlers = []
        self.events = []
        self.busy = False

    def start(self):
        """Register the events and look for a new version in the background
        (not if the environment variable FTCTOOLKIT_NO_UPDATES is set: for a
        school lab that installs versions itself)."""
        if os.environ.get('FTCTOOLKIT_NO_UPDATES'):
            return
        log(self.folder, 'start: running v%s from %s (package %r, on disk %s)'
            % (self.version, self.folder, self.package, disk_version(self.folder)))
        try:
            for eid, fn in ((FOUND_ID, self.offer), (DONE_ID, self.done)):
                ev = self.app.registerCustomEvent(eid)
                self.events.append(eid)
                h = _Event(fn)
                ev.add(h)
                self.handlers.append(h)
        except Exception:
            return
        self.spawn(self._look)

    def _look(self):
        # background thread: no Fusion API here but fireCustomEvent
        try:
            rel = self.fetch()
        except Exception as e:
            log(self.folder, 'check: no answer from GitHub (%s)' % e)
            return
        log(self.folder, 'check: latest release %s, zip %s' % (rel.get('tag'), rel.get('zip')))
        if is_newer(rel['tag'], self.version):
            try:
                self.app.fireCustomEvent(FOUND_ID, json.dumps(rel))
            except Exception:
                pass

    def offer(self, rel):
        """Ask the user (Fusion's thread, Fusion idle); on Yes, update."""
        if self.busy:
            return
        T = adsk.core
        text = ('A new version of the FTC Toolkit is available: %s (you have v%s).\n\n'
                "What's new:\n%s\n\n"
                'Update now? It takes a few seconds; the new version is used from the next '
                'time Fusion starts.' % (rel['tag'], self.version, summary(rel.get('body'))))
        r = self.ui.messageBox(text, TITLE + ' update', T.MessageBoxButtonTypes.YesNoButtonType,
                               T.MessageBoxIconTypes.InformationIconType)
        if r != T.DialogResults.DialogYes:
            log(self.folder, 'offer %s: No' % rel['tag'])
            return              # asked again the next time Fusion starts
        log(self.folder, 'offer %s: Yes' % rel['tag'])
        self.busy = True
        load_all(self.package, self.folder)
        self.spawn(lambda: self._update(rel))

    def _update(self, rel):
        # background thread: download, check, replace the files
        result = {'tag': rel['tag'], 'url': rel.get('url') or RELEASES}
        fd, path = tempfile.mkstemp(prefix='ftctoolkit_', suffix='.zip')
        os.close(fd)
        try:
            try:
                self.download(rel['zip'], path)
            except Exception:
                # the release's file may have been replaced since the check
                # (GitHub also answers with a copy up to a minute old): ask again
                try:
                    fresh = self.fetch()
                except Exception:
                    fresh = {}
                if fresh.get('tag') != rel['tag'] or not fresh.get('zip') or \
                        fresh['zip'] == rel['zip']:
                    raise
                log(self.folder, 'download: %s is gone, the release now has %s'
                    % (rel['zip'], fresh['zip']))
                rel = dict(rel, zip=fresh['zip'])
                self.download(rel['zip'], path)
            log(self.folder, 'download: %d bytes from %s' % (os.path.getsize(path), rel['zip']))
            n = install(path, self.folder, rel['tag'])
            log(self.folder, 'install: %s files written to %s; on disk now %s'
                % (n, self.folder, disk_version(self.folder)))
            result['ok'] = True
        except Exception as e:
            result['ok'] = False
            result['error'] = str(e) or e.__class__.__name__
            log(self.folder, 'update failed:\n' + traceback.format_exc())
        finally:
            try:
                os.remove(path)
            except Exception:
                pass
        try:
            self.app.fireCustomEvent(DONE_ID, json.dumps(result))
        except Exception:
            pass

    def done(self, result):
        T = adsk.core
        self.busy = False
        if result.get('ok'):
            tag = result['tag']
            r = self.ui.messageBox(
                'The FTC Toolkit was updated to %s.\n\nRestart the toolkit now to use it? It takes '
                'a second, and your open designs stay as they are.\n\n'
                'Yes: restart now\nNo: use %s from the next time Fusion starts' % (tag, tag),
                TITLE + ' update', T.MessageBoxButtonTypes.YesNoButtonType,
                T.MessageBoxIconTypes.QuestionIconType)
            if r != T.DialogResults.DialogYes:
                log(self.folder, 'restart: next time Fusion starts')
                return
            ok, why = False, 'no way to restart'
            if self.restart is not None:
                try:
                    ok = bool(self.restart())
                except Exception as e:
                    why = '%s: %s' % (type(e).__name__, e)
                    log(self.folder, 'restart failed:\n' + traceback.format_exc())
            if not ok:
                self.ui.messageBox('The toolkit could not restart by itself (%s). %s is installed: '
                                   'restart Fusion to start using it.\n\nThe details are in '
                                   'update.log in the toolkit folder.' % (why, tag),
                                   TITLE + ' update',
                                   T.MessageBoxButtonTypes.OKButtonType,
                                   T.MessageBoxIconTypes.InformationIconType)
            return
        r = self.ui.messageBox('The FTC Toolkit could not update itself (%s). Nothing was '
                               'changed.\n\nOpen the download page to update by hand?'
                               % result.get('error', 'unknown error'), TITLE + ' update',
                               T.MessageBoxButtonTypes.YesNoButtonType,
                               T.MessageBoxIconTypes.WarningIconType)
        if r == T.DialogResults.DialogYes:
            try:
                self.open_url(result.get('url') or RELEASES)
            except Exception:
                pass

    def stop(self):
        for eid in self.events:
            try:
                self.app.unregisterCustomEvent(eid)
            except Exception:
                pass
        self.events = []
        self.handlers = []
