"""Assemble the FTC Toolkit add-in: copy Auto Pocket and the five FTC add-ins
into FTCToolkit/ as sub-packages (FTCToolkit.py imports them from there) and
draw the toolkit's own icons and tooltip picture. Run after changing any tool:

    python3 tools/make_toolkit.py          (make_zips.py runs it too)
    python3 tools/make_toolkit.py --check  (exit 1 if the copies are stale)
"""

import filecmp
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
KIT = os.path.join(ROOT, 'FTCToolkit')
PARTS = ['AutoPocket', 'FTCGears', 'FTCPulleys', 'FTCBelts', 'FTCSprockets', 'FTCChains']
LABELS = ['Auto Pocket', 'Gears', 'Pulleys', 'Belts', 'Sprockets', 'Chains']
SKIP_FILES = {'settings.json', 'last_run.log', 'last_plate.json'}


def _wanted(name, f):
    return not (f in SKIP_FILES or f.endswith('.pyc') or f == name + '.manifest')


def _files(name):
    src = os.path.join(ROOT, name)
    out = []
    for base, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d != '__pycache__')
        for f in sorted(files):
            if _wanted(name, f):
                out.append(os.path.relpath(os.path.join(base, f), src))
    return out


def in_sync():
    for name in PARTS:
        dst = os.path.join(KIT, name)
        if not os.path.isfile(os.path.join(dst, '__init__.py')):
            return False
        have = sorted(os.path.relpath(os.path.join(b, f), dst)
                      for b, ds, fs in os.walk(dst) for f in fs
                      if '__pycache__' not in b and not f.endswith('.pyc') and f not in SKIP_FILES)
        want = sorted(_files(name) + ['__init__.py'])
        if have != want:
            return False
        for rel in _files(name):
            if not filecmp.cmp(os.path.join(ROOT, name, rel), os.path.join(dst, rel), shallow=False):
                return False
    return True


def copy_parts():
    for name in PARTS:
        dst = os.path.join(KIT, name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        for rel in _files(name):
            os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, name, rel), os.path.join(dst, rel))
        with open(os.path.join(dst, '__init__.py'), 'w') as f:
            f.write('# %s inside the FTC Toolkit add-in (copied by tools/make_toolkit.py)\n' % name)


def _icon(px):
    """Four of the tools' own icons in a 2 x 2 grid (one icon at 16 px)."""
    res = os.path.join(KIT, 'resources')
    if px <= 16:
        return Image.open(os.path.join(ROOT, 'FTCGears', 'resources', '16x16.png')).convert('RGBA')
    half = px // 2
    src = '%dx%d.png' % (half, half) if half in (16, 32) else '32x32.png'
    img = Image.new('RGBA', (px, px), (0, 0, 0, 0))
    for i, name in enumerate(['AutoPocket', 'FTCGears', 'FTCPulleys', 'FTCChains']):
        im = Image.open(os.path.join(ROOT, name, 'resources', src)).convert('RGBA')
        im = im.resize((half, half), Image.LANCZOS)
        img.paste(im, ((i % 2) * half, (i // 2) * half), im)
    del res
    return img


def _font(size):
    for path in ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                 '/Library/Fonts/Arial.ttf', 'C:/Windows/Fonts/arial.ttf'):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _toolclip():
    """The menu's tooltip picture: every tool's icon with its name."""
    W, H = 300, 170
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = _font(12)
    for i, (name, label) in enumerate(zip(PARTS, LABELS)):
        cx = 50 + (i % 3) * 100
        cy = 8 + (i // 3) * 82
        im = Image.open(os.path.join(ROOT, name, 'resources', '64x64.png')).convert('RGBA')
        img.paste(im, (cx - 32, cy), im)
        w = d.textlength(label, font=f)
        d.text((cx - w / 2, cy + 64), label, fill=(40, 44, 52, 255), font=f)
    return img


def draw_resources():
    res = os.path.join(KIT, 'resources')
    os.makedirs(res, exist_ok=True)
    for size in (16, 32, 64):
        _icon(size).save(os.path.join(res, '%dx%d.png' % (size, size)))
        _icon(size * 2).save(os.path.join(res, '%dx%d@2x.png' % (size, size)))
    _toolclip().save(os.path.join(res, 'toolclip.png'))


def main(argv):
    if '--check' in argv:
        ok = in_sync()
        print('in sync' if ok else 'FTCToolkit copies are stale: run tools/make_toolkit.py')
        sys.exit(0 if ok else 1)
    copy_parts()
    draw_resources()
    print('FTCToolkit assembled')


if __name__ == '__main__':
    main(sys.argv[1:])
