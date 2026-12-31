"""Keep the description GitHub shows next to every folder right.

GitHub shows, next to a folder, the message of the last commit that changed
anything in it. After a change, this makes one small commit per folder
whose shown message isn't its description (deepest folders first, then
their parents): it updates a hidden line at the end of the folder's
README.md and commits it with the folder's description as the message.
The README.md files of folders inside the add-ins are not put in the ZIPs.
Each ZIP in downloads/ gets its own description the same way: its ZIP
comment (description and date) is written again and it is committed alone.

    python3 dev/tools/tidy_folders.py           # commit what needs it
    python3 dev/tools/tidy_folders.py --check   # only list what needs it
"""

import os
import re
import subprocess
import sys
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

TOOLS = {
    'AutoPocket': 'Auto Pocket',
    'FTCGears': 'Gear generator',
    'FTCPulleys': 'Pulley generator',
    'FTCBelts': 'Belt generator',
    'FTCSprockets': 'Sprocket generator',
    'FTCChains': 'Chain generator',
    'FTCSpacers': 'Spacer generator',
    'FTCStandoffs': 'Standoff generator',
    'FTCScrews': 'Screw Tool',
    'FTCExport': 'Export',
    'FTCPartImport': 'Part Import',
    'FTCBuyList': 'Buy List',
    'FTCToolkit': 'FTC Toolkit',
}

# folder -> the description shown next to it (also the commit message)
DESCRIPTIONS = {
    'dev': 'Development: tests, build script and picture tools',
    'dev/tests': 'Tests of every tool, run without Fusion',
    'dev/tools': 'Build script, icon and picture makers, debugging helpers',
    'dev/tools/assets': 'Pictures drawn once from makers\' STEP models, for the guides',
    'docs': 'User guide: a page for each tool, install, troubleshooting, what\'s new',
    'docs/img': 'Pictures and diagrams of the user guide',
    'downloads': 'Ready-to-install ZIPs: the FTC Toolkit with every tool',
    'downloads/single-tools': 'Each tool as its own add-in, if you want just one',
    'src': 'Source of the add-ins: one folder per tool, shared code in ftccad',
    'src/ftccad': 'Shared geometry (gears, pulleys, sprockets, bores) and Fusion helpers',
    'src/AutoPocket/pocketing': 'Auto Pocket engine: pockets, ribs and fillets in plain Python',
    'src/AutoPocket/resources/randomize': 'Auto Pocket: icon of the Randomize button',
    'src/FTCToolkit': 'FTC Toolkit: the FTC ToolKit panel with every tool',
}
_WHAT = {
    'AutoPocket': 'the add-in that pockets plates',
    'FTCGears': 'spur, helical and herringbone gears',
    'FTCPulleys': 'GT2, GT3 and HTD 5M timing pulleys',
    'FTCBelts': 'a timing belt around two pulleys',
    'FTCSprockets': 'sprockets for goBILDA, #25 and #35 chain',
    'FTCChains': 'a roller chain around two sprockets',
    'FTCSpacers': 'a spacer between two faces on a shaft',
    'FTCStandoffs': 'goBILDA standoffs on picked holes',
    'FTCScrews': 'screws in a plate\'s matching holes, countersinks and nuts',
    'FTCExport': 'plates to DXF files for the CNC, parts to STL or 3MF for the 3D printer',
    'FTCPartImport': 'makers\' parts from a link or SKU',
    'FTCBuyList': 'the parts to order, grouped by maker',
}
for _k, _what in _WHAT.items():
    DESCRIPTIONS.setdefault('src/%s' % _k, '%s: %s' % (TOOLS[_k], _what))
for _k, _name in TOOLS.items():
    DESCRIPTIONS['src/%s/resources' % _k] = '%s: toolbar icons and tooltip picture' % _name

# files at the top, shown on the main page: their description is kept the
# same way (a hidden line at their end)
ROOT_FILES = {
    '.gitignore': 'Files git leaves out: build output and what the add-ins write while running',
    'README.md': 'FTC Toolkit for Fusion 360: the tools, install, support and licence',
}

# the ZIPs in downloads/ and downloads/single-tools/: a ZIP made again differs (its files' dates), so
# each gets a commit of its own with its description
ZIPS = {'downloads/FTCToolkit.zip': 'FTC Toolkit: every tool on one FTC ToolKit panel (install this one)'}
for _k, _name in TOOLS.items():
    if _k != 'FTCToolkit':
        ZIPS.setdefault('downloads/single-tools/%s.zip' % _k, '%s on its own' % _name)

MARK = re.compile(r'\n?<!-- folder description: .*? -->\n?$', re.S)


def git(*args):
    return subprocess.check_output(('git',) + args, cwd=ROOT).decode('utf-8').strip()


def shown(folder):
    """The message GitHub shows next to the folder now."""
    return git('log', '-1', '--format=%s', '--', folder)


def folders():
    """Every folder with tracked files, deepest first."""
    tracked = set(os.path.dirname(f) for f in git('ls-files').splitlines())
    out = set()
    for d in tracked:
        while d:
            out.add(d)
            d = os.path.dirname(d)
    return sorted(out, key=lambda d: (-d.count('/'), d))


def readme_text(folder, desc, old):
    stamp = '<!-- folder description: %s; set %s -->\n' % (
        desc, time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()))
    if old is None:
        title = desc.split(':')[0]
        body = desc.split(':', 1)[1].strip() if ':' in desc else desc
        return '# %s\n\n%s.\n\n%s' % (title, body[0].upper() + body[1:], stamp)
    return MARK.sub('', old).rstrip('\n') + '\n\n' + stamp


def _stamp_file(name, desc):
    path = os.path.join(ROOT, name)
    text = open(path).read()
    stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())
    if name.endswith('.md'):
        return path, readme_text('', desc, text)
    text = re.sub(r'\n?# description set .*\n?$', '', text).rstrip('\n')
    return path, text + '\n# description set %s\n' % stamp


def tidy_zips(check=False):
    """Give each ZIP whose shown message isn't its description a commit of
    its own, with a new ZIP comment."""
    need = [z for z, desc in sorted(ZIPS.items()) if shown(z) != desc]
    if check or not need:
        for z in need:
            print('%-40s %s' % (z, shown(z)))
        return need
    import zipfile
    for z in need:
        # the ZIP's comment: its description and when it was set (the
        # add-in in it is not touched)
        with zipfile.ZipFile(os.path.join(ROOT, z), 'a') as f:
            f.comment = ('%s. Set %s.' % (ZIPS[z], time.strftime(
                '%Y-%m-%d %H:%M:%S', time.gmtime()))).encode('utf-8')
    for z in sorted(ZIPS):
        if z in need:
            git('add', z)
            git('commit', '-q', '-m', ZIPS[z], '--', z)
            print('%-40s %s' % (z, ZIPS[z]))
    return need


def tidy(check=False):
    todo = list(tidy_zips(check))
    for folder in folders():
        desc = DESCRIPTIONS.get(folder)
        if desc is None:
            print('no description for %s: add it to DESCRIPTIONS' % folder)
            continue
        if shown(folder) == desc:
            continue
        todo.append(folder)
        if check:
            print('%-40s %s' % (folder, shown(folder)))
            continue
        path = os.path.join(ROOT, folder, 'README.md')
        old = open(path).read() if os.path.isfile(path) else None
        with open(path, 'w') as f:
            f.write(readme_text(folder, desc, old))
        git('add', path)
        git('commit', '-q', '-m', desc, '--', path)
        print('%-40s %s' % (folder, desc))
    for name, desc in ROOT_FILES.items():
        if shown(name) == desc:
            continue
        todo.append(name)
        if check:
            print('%-40s %s' % (name, shown(name)))
            continue
        path, text = _stamp_file(name, desc)
        with open(path, 'w') as f:
            f.write(text)
        git('add', path)
        git('commit', '-q', '-m', desc, '--', path)
        print('%-40s %s' % (name, desc))
    return todo


if __name__ == '__main__':
    left = tidy('--check' in sys.argv)
    if not left:
        print('every folder shows its description')
