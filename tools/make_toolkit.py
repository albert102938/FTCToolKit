"""Assemble the FTC Toolkit add-in: copy Auto Pocket and the five FTC add-ins
into FTCToolkit/ as sub-packages (FTCToolkit.py imports them from there) and
draw the toolkit's own icons and tooltip picture. Run after changing any tool:

    python3 tools/make_toolkit.py          (make_zips.py runs it too)
    python3 tools/make_toolkit.py --check  (exit 1 if the copies are stale)
"""

import filecmp
import math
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


def _toolbox_scene():
    """A toolbox: blue box, grey lid with a carry handle and two latches on
    the front, drawn like the tools' own icons."""
    import make_toolclips as TC

    def rect(x0, x1, y0, y1):
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    B, G = (TC.BLUE_TOP, TC.BLUE_WALL), (TC.GREY_TOP, TC.GREY_WALL)
    body = TC.Solid(rect(-15, 15, -7, 7), [], 0, 13, *B)
    lid = TC.Solid(rect(-15.6, 15.6, -7.6, 7.6), [], 13, 16, *G)
    latches = [TC.Solid(rect(c - 1.7, c + 1.7, 7.6, 8.6), [], 9.5, 14.5, *G) for c in (-9.5, 9.5)]
    posts = [TC.Solid(rect(c - 1.0, c + 1.0, -0.9, 0.9), [], 16, 21, *G) for c in (-8, 8)]
    bar = TC.Solid(rect(-9, 9, -0.9, 0.9), [], 20, 22, *G)
    ang = math.radians(10)
    return [[TC.rot_solid(x, ang) for x in g] for g in ([body], [lid], latches, posts, [bar])]


def _icon(px):
    """The toolkit's toolbar icon: a toolbox."""
    import make_toolclips as TC
    ss = 16 if px <= 32 else 8
    lw = 0.75 if px <= 16 else (0.85 if px <= 32 else 0.9)
    return TC.render(_toolbox_scene(), px, px, (0.5, 0.5, px - 0.5, px - 0.5), ss=ss, lw=lw)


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
