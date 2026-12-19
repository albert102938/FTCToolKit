"""Draw the FTC Toolkit's own icons and its tooltip picture (the six tool
icons with their names) into src/FTCToolkit/resources:

    python3 dev/tools/make_toolkit.py

Run it after changing any tool's icon. Putting the tools inside the toolkit
is done by dev/tools/build.py.
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'src')
KIT = os.path.join(SRC, 'FTCToolkit')
PARTS = ['AutoPocket', 'FTCGears', 'FTCPulleys', 'FTCBelts', 'FTCSprockets', 'FTCChains',
         'FTCSpacers', 'FTCStandoffs', 'FTCExportDXF', 'FTCExport3D', 'FTCPartImport', 'FTCBuyList']
LABELS = ['Auto Pocket', 'Gears', 'Pulleys', 'Belts', 'Sprockets', 'Chains', 'Spacers',
          'Standoffs', 'DXF Export', '3D Print', 'Part Import', 'Buy List']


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
    W, H = 600, 170
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = _font(12)
    for i, (name, label) in enumerate(zip(PARTS, LABELS)):
        row, col = divmod(i, 6)
        cx = 50 + col * 100      # 6 to a row
        cy = 8 + row * 82
        im = Image.open(os.path.join(SRC, name, 'resources', '64x64.png')).convert('RGBA')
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
    draw_resources()
    print('FTCToolkit icons drawn')


if __name__ == '__main__':
    main(sys.argv[1:])
