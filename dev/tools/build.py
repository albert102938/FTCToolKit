"""Build the add-ins from src/ and pack the install ZIPs into downloads/.

    python3 dev/tools/build.py

Fusion loads each add-in from one folder, so the build puts together what
each needs:

* build/AutoPocket, build/FTCGears, ...: one folder per add-in; the ones
  built on src/ftccad each get their own copy of it.
* build/FTCToolkit: the toolkit menu with every tool above inside it as a
  sub-package (without the tools' own manifests, so Fusion lists only the
  toolkit).
* downloads/FTCToolkit.zip: the toolkit, ready to install.
* downloads/single-tools/<name>.zip: each tool as its own add-in.

To try a change in Fusion without zipping, add a folder from build/ in the
Add-Ins dialog. build/ is not committed: run this script again after every
change in src/.
"""

import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'src')
BUILD = os.path.join(ROOT, 'build')
DOWNLOADS = os.path.join(ROOT, 'downloads')
SINGLE = os.path.join(DOWNLOADS, 'single-tools')    # the tools on their own

# the add-ins built on src/ftccad (each gets its own copy)
GENERATORS = ['FTCGears', 'FTCPulleys', 'FTCBelts', 'FTCSprockets', 'FTCChains', 'FTCSpacers',
              'FTCStandoffs', 'FTCExportDXF', 'FTCExport3D', 'FTCPartImport', 'FTCBuyList']
# files one add-in shares with another (copied in at build time)
SHARED = {'FTCBuyList': [('FTCPartImport/partfetch.py', 'partfetch.py')]}
TOOLS = ['AutoPocket'] + GENERATORS
ADDINS = ['FTCToolkit'] + TOOLS
# written next to the add-in while it runs in Fusion; never shipped
SKIP_FILES = {'settings.json', 'toolkit_settings.json', 'last_run.log', 'update.log', 'last_plate.json',
              'README.md'}       # the folders' notes for GitHub, not for Fusion


def _copy_tree(src, dst, skip=()):
    for base, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d != '__pycache__')
        for f in sorted(files):
            if f in SKIP_FILES or f in skip or f.endswith('.pyc'):
                continue
            rel = os.path.relpath(os.path.join(base, f), src)
            os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
            shutil.copy2(os.path.join(base, f), os.path.join(dst, rel))


LICENSE = os.path.join(SRC, '..', 'LICENSE')


def build(out=BUILD):
    """Assemble every add-in folder under `out` (emptied first)."""
    if os.path.isdir(out):
        shutil.rmtree(out)
    for name in TOOLS:
        _copy_tree(os.path.join(SRC, name), os.path.join(out, name))
        if name in GENERATORS:
            _copy_tree(os.path.join(SRC, 'ftccad'), os.path.join(out, name, 'ftccad'))
        for src_rel, dst_rel in SHARED.get(name, ()):
            shutil.copy2(os.path.join(SRC, src_rel), os.path.join(out, name, dst_rel))
        shutil.copy2(LICENSE, os.path.join(out, name, 'LICENSE'))    # MIT: with every copy
    kit = os.path.join(out, 'FTCToolkit')
    _copy_tree(os.path.join(SRC, 'FTCToolkit'), kit)
    shutil.copy2(LICENSE, os.path.join(kit, 'LICENSE'))
    for name in TOOLS:
        _copy_tree(os.path.join(out, name), os.path.join(kit, name),
                   skip={name + '.manifest', 'LICENSE'})
        with open(os.path.join(kit, name, '__init__.py'), 'w') as f:
            f.write('# %s inside the FTC Toolkit add-in (put here by dev/tools/build.py)\n' % name)
    return out


def pack(out=BUILD):
    os.makedirs(SINGLE, exist_ok=True)
    for name in ADDINS:
        path = os.path.join(DOWNLOADS if name == 'FTCToolkit' else SINGLE, name + '.zip')
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for base, dirs, files in os.walk(os.path.join(out, name)):
                dirs.sort()
                for f in sorted(files):
                    full = os.path.join(base, f)
                    z.write(full, os.path.relpath(full, out))
        print(os.path.relpath(path, ROOT))


if __name__ == '__main__':
    build()
    if '--no-zip' not in sys.argv:
        pack()
