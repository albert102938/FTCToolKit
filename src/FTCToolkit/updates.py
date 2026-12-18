"""New versions of the FTC Toolkit: a quiet check when Fusion starts.

Once a day at most, right after the toolkit has loaded, a background thread
asks GitHub for the latest published release of the toolkit (the public
release page only: nothing about the user or the design is sent). When it
is newer than the version installed, the user is told once Fusion is idle,
with what is new and the download page; they can open it, be reminded the
next day, or skip that version. No network, no answer, an error: nothing
happens, and Fusion is never held up.

The **Check for Updates** command (in the FTC ToolKit panel's drop-down)
checks right away and turns the check at start on or off.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

import adsk.core

REPO = 'albert102938/FTCToolKit'
API = 'https://api.github.com/repos/%s/releases/latest' % REPO
RELEASES = 'https://github.com/%s/releases/latest' % REPO
EVENT_ID = 'FTCToolkit_UpdateFound'
CMD_ID = 'FTCToolkit_CheckUpdates'
CMD_NAME = 'Check for Updates'
TITLE = 'FTC Toolkit'
UA = 'FTCToolkit-update-check'
EVERY = 20 * 3600         # s: at most one check a day (a little less, so a
#                           Fusion started each morning checks each morning)
TIMEOUT = 8


# -- plain helpers ---------------------------------------------------------------

def state_path():
    """Where the check keeps its state: in the user's own FTC Toolkit folder
    (as Part Import does), so that it survives an update of the toolkit."""
    if sys.platform.startswith('win'):
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
    elif sys.platform == 'darwin':
        base = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'FTC Toolkit', 'update_check.json')


def version_tuple(text):
    """'v1.4', '1.4.0', 'v1.10 (important)' -> (1, 4, 0), (1, 4, 0), (1, 10, 0)."""
    nums = [int(n) for n in re.findall(r'\d+', (text or '').split('(')[0])[:3]]
    return tuple(nums + [0] * (3 - len(nums))) if nums else None


def is_newer(tag, current):
    a, b = version_tuple(tag), version_tuple(current)
    return bool(a and b and a > b)


def summary(body, max_lines=10, max_chars=900):
    """The start of release notes (Markdown) as plain text for a message."""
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
        # a bullet that starts with a bold title: just the title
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


def fetch_latest():
    """The latest release: {'tag', 'url', 'body'}. Raises on any failure.
    Python's own HTTPS first, then the system's curl (Fusion's Python on
    some Macs has no certificates)."""
    text = None
    try:
        from urllib.request import Request, urlopen
        req = Request(API, headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
        text = urlopen(req, timeout=TIMEOUT).read().decode('utf-8', 'replace')
    except Exception:
        exe = _curl()
        if not exe:
            raise
        flags = 0x08000000 if sys.platform.startswith('win') else 0     # no console window
        r = subprocess.run([exe, '-sfL', '--max-time', str(TIMEOUT), '-A', UA,
                            '-H', 'Accept: application/vnd.github+json', API],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        if r.returncode != 0:
            raise RuntimeError('GitHub could not be reached')
        text = r.stdout.decode('utf-8', 'replace')
    d = json.loads(text)
    if not d.get('tag_name') or d.get('draft') or d.get('prerelease'):
        raise RuntimeError('no release')
    return {'tag': d['tag_name'], 'url': d.get('html_url') or RELEASES,
            'body': d.get('body') or ''}


# -- the check --------------------------------------------------------------------

class _Found(adsk.core.CustomEventHandler):
    def __init__(self, checker):
        super(_Found, self).__init__()
        self.checker = checker

    def notify(self, args):
        try:
            self.checker.offer(json.loads(args.additionalInfo))
        except Exception:
            pass


class _Created(adsk.core.CommandCreatedEventHandler):
    def __init__(self, checker):
        super(_Created, self).__init__()
        self.checker = checker

    def notify(self, args):
        try:
            cmd = args.command
            h = _Execute(self.checker)
            cmd.execute.add(h)
            self.checker.handlers.append(h)
        except Exception:
            pass


class _Execute(adsk.core.CommandEventHandler):
    def __init__(self, checker):
        super(_Execute, self).__init__()
        self.checker = checker

    def notify(self, args):
        try:
            self.checker.check_now()
        except Exception:
            pass


def _spawn(fn):
    t = threading.Thread(target=fn, name='FTCToolkitUpdateCheck')
    t.daemon = True
    t.start()


class Checker(object):
    """The update check of one running toolkit. ``fetch``, ``open_url``,
    ``spawn`` and ``now`` are there for tests."""

    def __init__(self, app, ui, version, state_file, fetch=None, open_url=None, spawn=None,
                 now=None):
        self.app, self.ui, self.version, self.state_file = app, ui, version, state_file
        self.fetch = fetch or (lambda: fetch_latest())
        self.open_url = open_url or (lambda url: webbrowser.open(url))
        self.spawn = spawn or (lambda fn: _spawn(fn))
        self.now = now or (lambda: time.time())
        self.handlers = []
        self.event = None
        self.state = self._load()

    # state: {'auto': bool, 'checked': seconds, 'skip': tag}
    def _load(self):
        d = {'auto': True, 'checked': 0.0, 'skip': ''}
        try:
            with open(self.state_file) as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                d.update(saved)
        except Exception:
            pass
        return d

    def _save(self):
        try:
            folder = os.path.dirname(self.state_file)
            if folder and not os.path.isdir(folder):
                os.makedirs(folder)
            with open(self.state_file, 'w') as f:
                json.dump(self.state, f, indent=1)
        except Exception:
            pass

    def start(self):
        """Register the event, and check in the background if it is time."""
        try:
            self.event = self.app.registerCustomEvent(EVENT_ID)
            h = _Found(self)
            self.event.add(h)
            self.handlers.append(h)
        except Exception:
            self.event = None
            return
        if self.state.get('auto', True) and \
                self.now() - float(self.state.get('checked') or 0) >= EVERY:
            self.spawn(self._background)

    def _background(self):
        # no Fusion API here but fireCustomEvent: the message is shown by the
        # event handler, in Fusion's own thread, once Fusion is idle
        try:
            rel = self.fetch()
        except Exception:
            return
        self.state['checked'] = self.now()
        self._save()
        if is_newer(rel['tag'], self.version) and rel['tag'] != self.state.get('skip'):
            try:
                self.app.fireCustomEvent(EVENT_ID, json.dumps(rel))
            except Exception:
                pass

    def offer(self, rel, asked=False):
        """Tell the user about a new version; True if they opened the page."""
        T = adsk.core
        tag = rel['tag']
        text = ('FTC Toolkit %s is out (you have v%s).\n\n%s\n\n'
                'Yes: open the download page\nNo: remind me %s\nCancel: skip %s'
                % (tag, self.version, summary(rel.get('body')),
                   'later' if asked else 'tomorrow', tag))
        if not asked:
            text += '\n\n(To turn these reminders off: FTC ToolKit > Check for Updates.)'
        r = self.ui.messageBox(text, TITLE + ' update', T.MessageBoxButtonTypes.YesNoCancelButtonType,
                               T.MessageBoxIconTypes.InformationIconType)
        if r == T.DialogResults.DialogYes:
            try:
                self.open_url(rel.get('url') or RELEASES)
            except Exception:
                pass
            return True
        if r == T.DialogResults.DialogCancel:
            self.state['skip'] = tag
            self._save()
        return False

    def check_now(self):
        """The Check for Updates command: check now, whatever was skipped, and
        let the user turn the check at start on or off."""
        T = adsk.core
        try:
            rel = self.fetch()
        except Exception:
            rel = None
        if rel is not None:
            self.state['checked'] = self.now()
            self._save()
            if is_newer(rel['tag'], self.version):
                self.offer(rel, asked=True)
                return
        auto = self.state.get('auto', True)
        head = ('You have the latest version of the FTC Toolkit (v%s).' % self.version if rel
                else 'GitHub could not be reached, so the FTC Toolkit could not look for a new '
                     'version (you have v%s). Check your internet connection.' % self.version)
        r = self.ui.messageBox(
            '%s\n\nLook for new versions when Fusion starts (at most once a day)?\n'
            'It is %s now.' % (head, 'on' if auto else 'off'),
            TITLE, T.MessageBoxButtonTypes.YesNoButtonType, T.MessageBoxIconTypes.QuestionIconType)
        self.state['auto'] = r == T.DialogResults.DialogYes
        self._save()

    def add_command(self, panel, resources):
        """The Check for Updates command, in the panel's drop-down only.
        Returns its control (or None)."""
        defs = self.ui.commandDefinitions
        d = defs.itemById(CMD_ID) or defs.addButtonDefinition(
            CMD_ID, CMD_NAME, 'Look for a new version of the FTC Toolkit now, and turn the '
            'check when Fusion starts on or off.', resources)
        h = _Created(self)
        d.commandCreated.add(h)
        self.handlers.append(h)
        if panel is None:
            return None
        c = panel.controls.itemById(CMD_ID) or panel.controls.addCommand(d)
        try:
            c.isPromoted = False
            c.isPromotedByDefault = False
        except Exception:
            pass
        return c

    def stop(self):
        try:
            if self.event is not None:
                self.app.unregisterCustomEvent(EVENT_ID)
        except Exception:
            pass
        self.event = None
        try:
            d = self.ui.commandDefinitions.itemById(CMD_ID)
            if d:
                d.deleteMe()
        except Exception:
            pass
        self.handlers = []
