"""Pictures and diagrams for the user guide (docs/*.md), drawn from the same
geometry the tools use (needs matplotlib and Pillow):

    python3 dev/tools/make_docs_images.py            (all, into docs/img)
    python3 dev/tools/make_docs_images.py gears ...  (only those)
"""

import math
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'src'))
sys.path.insert(0, os.path.join(ROOT, 'src', 'AutoPocket'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib  # noqa: E402
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from ftccad import bores as BO, drive as DR, gears as GR, shapes as S  # noqa: E402
from ftccad import sprockets as SP, timing as TM  # noqa: E402
from pocketing import engine  # noqa: E402
import make_toolclips as TC  # noqa: E402
import sample_plates as SPL  # noqa: E402

OUT = os.path.join(ROOT, 'docs', 'img')
BLUE, BLUE2, GREY, DARK = '#89cbfa', '#cfe9fb', '#dcd6cb', '#3b4453'
ACCENT, ORANGE, GREEN = '#d9480f', '#f08c00', '#2f9e44'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 12})


# ------------------------------------------------------------------ helpers
def save(fig, name, dpi=100):
    fig.savefig(os.path.join(OUT, name), dpi=dpi, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    print('wrote docs/img/' + name)


def axes(w, h, n=1, m=1):
    fig, axs = plt.subplots(m, n, figsize=(w, h))
    for ax in (axs.flat if hasattr(axs, 'flat') else [axs]):
        ax.set_aspect('equal')
        ax.axis('off')
    return fig, axs


def xy(loop, tol=0.01, dx=0.0, dy=0.0, rot=0.0):
    pts = [S.rot(p, rot) for p in S.loop_points(loop, tol)]
    return [(p[0] + dx, p[1] + dy) for p in pts]


def fill(ax, pts, color=BLUE, holes=(), lw=0.8, z=2, ec='k'):
    ax.add_patch(Polygon(pts, closed=True, fc=color, ec=ec, lw=lw, zorder=z))
    for h in holes:
        ax.add_patch(Polygon(h, closed=True, fc='white', ec=ec, lw=lw, zorder=z + 0.1))


def dim(ax, p, q, text, off=0.0, side=1, fs=12, color=ACCENT, tpos=0.5, rot=None):
    """Dimension arrow from p to q, label beside its middle (offset ``off``
    along the normal, on ``side``)."""
    ax.annotate('', q, p, arrowprops=dict(arrowstyle='<|-|>', color=color, lw=1.4,
                                           shrinkA=0, shrinkB=0, mutation_scale=12), zorder=20)
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L * side, dx / L * side
    m = (p[0] + dx * tpos + nx * off, p[1] + dy * tpos + ny * off)
    ang = math.degrees(math.atan2(dy, dx)) if rot is None else rot
    if ang > 90:
        ang -= 180
    if ang < -90:
        ang += 180
    ax.text(m[0], m[1], text, color=color, fontsize=fs, ha='center', va='center', rotation=ang,
            zorder=21, bbox=dict(fc='white', ec='none', alpha=0.85, pad=1.5))


def note(ax, p, t, text, fs=12, color=DARK, ha='left'):
    """Callout: a line from point p to the text at t."""
    ax.annotate(text, p, t, fontsize=fs, color=color, ha=ha, va='center', zorder=22,
                arrowprops=dict(arrowstyle='-|>', color=color, lw=1.1, mutation_scale=11,
                                shrinkA=2, shrinkB=1),
                bbox=dict(fc='white', ec='none', alpha=0.85, pad=1.5))


def circle_line(ax, c, r, color=DARK, ls='--', lw=1.0):
    t = [2 * math.pi * k / 180 for k in range(181)]
    ax.plot([c[0] + r * math.cos(a) for a in t], [c[1] + r * math.sin(a) for a in t],
            color=color, ls=ls, lw=lw, zorder=15)


def closest(A, B):
    best = None
    for a in A:
        for b in B:
            d = (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
            if best is None or d < best[0]:
                best = (d, a, b)
    return best[1], best[2]


def font(size, bold=False):
    names = ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',)
    for d in ('/usr/share/fonts/truetype/dejavu/', ''):
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def icon(name, px=64):
    return Image.open(os.path.join(ROOT, 'src', name, 'resources', '%dx%d@2x.png' % (px // 2, px // 2)
                                   if px in (64, 128) else '%dx%d.png' % (px, px))).convert('RGBA')


def iso(groups, w, h, pad=10):
    return TC.render(groups, w, h, (pad, pad, w - pad, h - pad), ss=4, lw=1.0)


# ------------------------------------------------------------ 3D part pictures
def pocketed_gearbox(style='truss'):
    outer, holes = SPL.gearbox_plate()
    s = engine.Settings(style=style, size=2.6, rib=0.32, border=0.45, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5)
    res = engine.generate(outer, holes, s)
    return outer, holes, res


def plate_solids(outer, holes, res=None, t=0.32, ang=-0.45):
    o = engine.loop_points(outer)
    hs = [engine.loop_points(h) for h in holes]
    pk = [list(p) for p in res.polys] if res else []
    sol = TC.Solid(o, hs + pk, 0, t, TC.GREY_TOP, TC.GREY_WALL,
                   hole_walls=[None] * len(hs) + [TC.BLUE_WALL] * len(pk))
    return [[TC.rot_solid(sol, ang)]]


def heroes():
    """One big 3D picture per tool (docs/img/hero_*.png) and all of them on
    one sheet (docs/img/tools.png)."""
    outer, holes, res = pocketed_gearbox()
    scenes = [('autopocket', 'Auto Pocket', plate_solids(outer, holes, res)),
              ('gears', 'Gears', TC.gear_scene(False)),
              ('pulleys', 'Pulleys', TC.pulley_scene(False)),
              ('belts', 'Belts', TC.belt_scene(False)),
              ('sprockets', 'Sprockets', TC.sprocket_scene(False)),
              ('chains', 'Chains', TC.chain_scene(False)),
              ('spacers', 'Spacers', TC.spacer_scene(False)),
              ('standoffs', 'Standoffs', TC.standoff_scene(False)),
              ('exportdxf', 'DXF Export',
               [[TC.rot_solid(x, -0.5) for x in g] for g in TC.export_scene(False)]),
              ('partimport', 'Part Import', None),
              ('buylist', 'Buy List', None)]
    tiles = []
    for key, label, groups in scenes:
        if groups:
            im = iso(groups, 720, 420)
        else:
            im = new_tool_picture(key)
        bg = Image.new('RGBA', im.size, (255, 255, 255, 255))
        bg.paste(im, (0, 0), im)
        if key != 'autopocket':        # its guide uses the before / after picture
            bg.convert('RGB').save(os.path.join(OUT, 'hero_%s.png' % key))
            print('wrote docs/img/hero_%s.png' % key)
        tiles.append((label, bg))
    # sheet: 6 to a row, label under each
    tw, th = 400, 250
    sheet = Image.new('RGB', (6 * tw, 2 * (th + 40)), 'white')
    d = ImageDraw.Draw(sheet)
    f = font(26, True)
    for i, (label, im) in enumerate(tiles):
        row, col = divmod(i, 6)
        x, y = col * tw, row * (th + 40)
        im = im.resize((tw, int(im.height * tw / im.width)), Image.LANCZOS)
        sheet.paste(im, (x, y + (th - im.height) // 2))
        w = d.textlength(label, font=f)
        d.text((x + (tw - w) / 2, y + th + 2), label, fill=DARK, font=f)
    sheet.save(os.path.join(OUT, 'tools.png'))
    print('wrote docs/img/tools.png')


# ------------------------------------------------------------- installation
def _card(d, box, num, title, lines, f_num, f_title, f_text):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 18, fill=(245, 248, 252), outline=(200, 210, 222), width=2)
    d.ellipse([x0 + 16, y0 + 16, x0 + 60, y0 + 60], fill=(31, 111, 235))
    w = d.textlength(str(num), font=f_num)
    d.text((x0 + 38 - w / 2, y0 + 19), str(num), fill='white', font=f_num)
    d.text((x0 + 74, y0 + 22), title, fill=DARK, font=f_title)
    for k, ln in enumerate(lines):
        d.text((x0 + 20, y1 - 26 - 26 * (len(lines) - k)), ln, fill=(70, 76, 88), font=f_text)


def install():
    """The install steps as five cards with a little picture each."""
    W, H, n = 1500, 420, 5
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    fn, ft, fx = font(26, True), font(21, True), font(17)
    cw, gap = (W - 40 - (n - 1) * 24) // n, 24
    steps = [('Download', ['FTCToolkit.zip', 'from GitHub']),
             ('Unzip', ['You get a folder', 'named FTCToolkit']),
             ('Shift + S', ['Fusion: Scripts and', 'Add-Ins, Add-Ins tab']),
             ('Add it', ['Green + next to', 'My Add-Ins, pick', 'the FTCToolkit folder']),
             ('Run', ['Click Run, tick', 'Run on Startup'])]
    for i, (title, lines) in enumerate(steps):
        x0 = 20 + i * (cw + gap)
        box = (x0, 20, x0 + cw, H - 20)
        _card(d, box, i + 1, title, lines, fn, ft, fx)
        cx, cy = x0 + cw // 2, 165
        if i == 0:            # a zip file
            d.rounded_rectangle([cx - 45, cy - 60, cx + 45, cy + 55], 8, fill=(255, 212, 59),
                                outline=DARK, width=3)
            for k in range(6):
                d.rectangle([cx - 6, cy - 55 + k * 14, cx + 6, cy - 48 + k * 14], fill=DARK)
            d.text((cx - 22, cy + 22), 'ZIP', fill=DARK, font=ft)
        elif i == 1:          # a folder
            d.polygon([(cx - 70, cy - 40), (cx - 25, cy - 40), (cx - 12, cy - 25), (cx + 70, cy - 25),
                       (cx + 70, cy + 50), (cx - 70, cy + 50)], fill=(116, 192, 252), outline=DARK)
            d.line([(cx - 70, cy - 40), (cx - 25, cy - 40), (cx - 12, cy - 25), (cx + 70, cy - 25),
                    (cx + 70, cy + 50), (cx - 70, cy + 50), (cx - 70, cy - 40)], fill=DARK, width=3)
            w = d.textlength('FTCToolkit', font=fx)
            d.text((cx - w / 2, cy + 58), 'FTCToolkit', fill=DARK, font=fx)
        elif i == 2:          # keys
            for k, (lab, kw) in enumerate((('Shift', 92), ('S', 56))):
                kx = cx - 90 + k * 122
                d.rounded_rectangle([kx, cy - 35, kx + kw, cy + 30], 10, fill='white', outline=DARK,
                                    width=3)
                w = d.textlength(lab, font=ft)
                d.text((kx + kw / 2 - w / 2, cy - 15), lab, fill=DARK, font=ft)
            d.text((cx + 10, cy - 18), '+', fill=DARK, font=ft)
        elif i == 3:          # green plus
            d.text((cx - 100, cy - 14), 'My Add-Ins', fill=DARK, font=ft)
            d.ellipse([cx + 48, cy - 22, cx + 88, cy + 18], fill=(47, 158, 68))
            d.rectangle([cx + 66, cy - 13, cx + 70, cy + 9], fill='white')
            d.rectangle([cx + 57, cy - 4, cx + 79, cy], fill='white')
        else:                 # run + the FTC ToolKit panel
            d.rounded_rectangle([cx - 85, cy - 55, cx - 5, cy - 15], 6, fill=(31, 111, 235))
            d.text((cx - 66, cy - 49), 'Run', fill='white', font=ft)
            tb = icon('AutoPocket', 64).resize((44, 44), Image.LANCZOS)
            img.paste(tb, (cx + 30, cy - 74), tb)
            fp = font(13, True)
            w = d.textlength('FTC TOOLKIT ▾', font=fp)
            d.text((cx + 52 - w / 2, cy - 28), 'FTC TOOLKIT ▾', fill=(31, 111, 235), font=fp)
            d.rectangle([cx - 85, cy + 8, cx - 67, cy + 26], outline=DARK, width=2)
            d.line([(cx - 82, cy + 17), (cx - 77, cy + 23), (cx - 69, cy + 10)], fill=(47, 158, 68),
                   width=3)
            d.text((cx - 60, cy + 6), 'Run on Startup', fill=DARK, font=fx)
        if i < n - 1:         # arrow to the next card
            ax = x0 + cw + 2
            d.polygon([(ax, 150), (ax + 20, 165), (ax, 180)], fill=(31, 111, 235))
    img.save(os.path.join(OUT, 'install_steps.png'))
    print('wrote docs/img/install_steps.png')


def menu():
    """FTC ToolKit panel and its list of tools -> the tool's dialog."""
    W, H = 1660, 850
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    fb, fr, fs = font(22, True), font(20), font(17)
    GREY, LINE, BLUE = (90, 96, 110), (190, 196, 205), (31, 111, 235)
    # the panel at the end of the Solid toolbar
    px, py, pw = 20, 30, 1080
    d.rounded_rectangle([px, py, px + pw, py + 150], 10, fill=(240, 242, 245), outline=LINE, width=2)
    d.text((px + 16, py + 10), 'SOLID   …   CONSTRUCT ▾   INSPECT ▾   INSERT ▾', fill=(150, 156, 168),
           font=fs)
    d.line([(px + 8, py + 40), (px + pw - 8, py + 40)], fill=(205, 210, 218), width=2)
    pins = ['AutoPocket', 'FTCExportDXF', 'FTCPartImport', 'FTCBuyList', 'FTCGears', 'FTCPulleys',
            'FTCBelts', 'FTCSprockets', 'FTCChains', 'FTCSpacers', 'FTCStandoffs']
    for k, nm in enumerate(pins):
        im = icon(nm, 64)
        img.paste(im, (px + 150 + k * 82, py + 50), im)
    lab = 'FTC TOOLKIT ▾'
    w = d.textlength(lab, font=fb)
    cx = px + 150 + 4 * 82 + 32
    d.rounded_rectangle([cx - w / 2 - 10, py + 116, cx + w / 2 + 10, py + 144], 4, fill=(221, 236, 255))
    d.text((cx - w / 2, py + 118), lab, fill=BLUE, font=fb)
    d.line([(px + 135, py + 46), (px + 135, py + 144)], fill=(205, 210, 218), width=2)
    d.text((px + 16, py + 70), '… other', fill=(170, 176, 188), font=fs)
    d.text((px + 16, py + 92), 'panels', fill=(170, 176, 188), font=fs)
    # its drop-down: every tool
    rows = [('AutoPocket', 'Auto Pocket'), ('FTCExportDXF', 'DXF Export'),
            ('FTCPartImport', 'Part Import'), ('FTCBuyList', 'Buy List'),
            ('FTCGears', 'Gear Generator'), ('FTCPulleys', 'Pulley Generator'),
            ('FTCBelts', 'Belt Generator'), ('FTCSprockets', 'Sprocket Generator'),
            ('FTCChains', 'Chain Generator'), ('FTCSpacers', 'Spacer Generator'),
            ('FTCStandoffs', 'Standoff Generator')]
    lx, ly, lw, rh = cx - 150, py + 150, 330, 50
    d.rectangle([lx, ly, lx + lw, ly + 12 + rh * len(rows)], fill='white', outline=(160, 168, 180),
                width=2)
    hot = 4
    for k, (nm, lab) in enumerate(rows):
        y = ly + 6 + k * rh
        if k == hot:
            d.rectangle([lx + 4, y, lx + lw - 4, y + rh - 2], fill=(221, 236, 255))
            d.text((lx + lw - 30, y + 10), '⋮', fill=DARK, font=fb)
        im = icon(nm, 64).resize((36, 36), Image.LANCZOS)
        img.paste(im, (lx + 14, y + 6), im)
        d.text((lx + 62, y + 13), lab, fill=DARK, font=fr)
    # Fusion's own menu on the hovered row
    mx, my = lx + lw + 6, ly + 6 + hot * rh
    items = ['Unpin from Toolbar', 'Pin to Shortcuts', 'Change Keyboard Shortcut']
    d.rectangle([mx, my, mx + 310, my + 14 + 40 * len(items)], fill='white', outline=(160, 168, 180),
                width=2)
    for k, t in enumerate(items):
        d.text((mx + 18, my + 12 + k * 40), t, fill=DARK, font=fr)
    ty = ly + 12 + rh * len(rows) + 20
    d.text((px, ty), '1. Click a tool on the FTC ToolKit panel, or FTC TOOLKIT ▾ for all of them.',
           fill=DARK, font=fr)
    d.text((px, ty + 28), '   ⋮ next to a tool: unpin it from the panel or give it a keyboard shortcut.',
           fill=GREY, font=fs)
    # the tool's dialog
    x0, y0 = 1170, 200
    d.polygon([(x0 - 45, y0 + 215), (x0 - 10, y0 + 235), (x0 - 45, y0 + 255)], fill=BLUE)
    d.rounded_rectangle([x0, y0, x0 + 470, y0 + 470], 10, fill='white', outline=(160, 168, 180), width=2)
    d.rectangle([x0 + 2, y0 + 2, x0 + 468, y0 + 50], fill=(236, 239, 243))
    d.text((x0 + 16, y0 + 13), 'Gear Generator', fill=DARK, font=fb)
    lines = [('Gear type', 'Spur'), ('▾ Gear', None), ('Teeth', '20'), ('Module', '1 mm'),
             ('Face width', '8 mm'), ('▾ Mating gear', None), ('Teeth (0 = none)', '40'),
             ('▾ Shaft bore and mounting', None), ('Shaft', '8 mm REX')]
    for k, (a, b) in enumerate(lines):
        y = y0 + 66 + k * 36
        if b is None:
            d.text((x0 + 16, y), a, fill=DARK, font=fb)
        else:
            d.text((x0 + 34, y), a, fill=(70, 76, 88), font=fs)
            d.rounded_rectangle([x0 + 250, y - 3, x0 + 450, y + 25], 4, outline=LINE, width=2)
            d.text((x0 + 260, y), b, fill=DARK, font=fs)
    d.rounded_rectangle([x0 + 240, y0 + 430, x0 + 350, y0 + 462], 6, fill=BLUE)
    d.text((x0 + 260, y0 + 434), 'Create', fill='white', font=fs)
    d.rounded_rectangle([x0 + 360, y0 + 430, x0 + 455, y0 + 462], 6, outline=(160, 168, 180), width=2)
    d.text((x0 + 376, y0 + 434), 'Cancel', fill=DARK, font=fs)
    d.text((x0, y0 + 482), '2. Set it up, watch the preview,', fill=DARK, font=fr)
    d.text((x0, y0 + 508), '   press Create', fill=DARK, font=fr)
    img.save(os.path.join(OUT, 'toolkit_menu.png'))
    print('wrote docs/img/toolkit_menu.png')


def ap_steps():
    """Select the face -> preview -> sketch -> cut, on the gearbox plate."""
    outer, holes, res = pocketed_gearbox()
    o = [(p[0] * 10, p[1] * 10) for p in engine.loop_points(outer)]
    hs = [[(p[0] * 10, p[1] * 10) for p in engine.loop_points(h)] for h in holes]
    pk = [[(p[0] * 10, p[1] * 10) for p in poly] for poly in res.polys]
    fig, axs = axes(20, 5.6, 4, 1)
    titles = ['1. Select the plate face', '2. Pick a pattern and sizes:\norange live preview',
              '3. Press Pocket: a sketch\nof every pocket', '4. Extrude (E), window-select\n'
              'the pockets, Cut, All']
    for k, ax in enumerate(axs):
        fill(ax, o, BLUE if k == 0 else GREY, hs, lw=1.2)
        if k == 1:
            for p in pk:
                ax.add_patch(Polygon(p, closed=True, fc='none', ec=ORANGE, lw=1.6, zorder=5))
        if k == 2:
            for p in pk:
                ax.add_patch(Polygon(p, closed=True, fc='#eef6fd', ec=DARK, lw=1.0, zorder=5))
        if k == 3:
            for p in pk:
                ax.add_patch(Polygon(p, closed=True, fc=BLUE, ec=DARK, lw=1.0, zorder=5))
            ax.add_patch(Rectangle((3.0, 3.0), 94, 94, fc='none', ec=GREEN, lw=2.2, ls='--', zorder=8))
            ax.text(50, -6, 'selection window just inside the edge', color=GREEN, ha='center',
                    fontsize=12)
        if k == 0:
            ax.text(50, -6, 'click the flat face (or the body)', color=DARK, ha='center', fontsize=12)
        ax.set_title(titles[k], fontsize=15, loc='left')
        ax.set_xlim(-3, 103)
        ax.set_ylim(-11, 103)
    save(fig, 'ap_steps.png', 80)
    # before / after in 3D
    before = iso(plate_solids(outer, holes), 620, 380)
    after = iso(plate_solids(outer, holes, res), 620, 380)
    img = Image.new('RGB', (620 * 2 + 120, 400), 'white')
    img.paste(before, (0, 10), before)
    img.paste(after, (620 + 120, 10), after)
    d = ImageDraw.Draw(img)
    d.polygon([(640, 180), (700, 210), (640, 240)], fill=(31, 111, 235))
    f = font(22, True)
    d.text((20, 360), 'Before', fill=DARK, font=f)
    d.text((760, 360), 'After: %d pockets, %.0f %% lighter'
           % (len(res.polys), 100 * res.removed_fraction), fill=DARK, font=f)
    img.save(os.path.join(OUT, 'ap_before_after.png'))
    print('wrote docs/img/ap_before_after.png')


def ap_settings():
    """What each size setting means, measured on a real result."""
    a = 9.0
    outer = SPL.rounded_rect(0, 0, a, 6.0, 0.6)
    holes = [SPL.circle((3.0, 3.0), 0.7), SPL.circle((7.6, 1.0), 0.22), SPL.circle((7.6, 5.0), 0.22)]
    s = engine.Settings(style='triangles', size=2.4, rib=0.3, border=0.5, boss=0.3,
                        corner_radius=0.16, min_pocket=0.5, hub_min_r=0.3)
    res = engine.generate(outer, holes, s)
    k = 10.0
    o = [(p[0] * k, p[1] * k) for p in engine.loop_points(outer)]
    hs = [[(p[0] * k, p[1] * k) for p in engine.loop_points(h)] for h in holes]
    pk = [[(p[0] * k, p[1] * k) for p in poly] for poly in res.polys]
    fig, ax = axes(15, 10.5)
    fill(ax, o, GREY, hs, lw=1.4)
    for p in pk:
        ax.add_patch(Polygon(p, closed=True, fc='white', ec=DARK, lw=1.2, zorder=5))
    # edge frame: from the middle of the bottom edge up to the nearest pocket
    bottom = [p for p in o if abs(p[1]) < 1e-6 and 30 < p[0] < 60] or [(45.0, 0.0)]
    near = [q for p in pk for q in p]
    p0 = min(bottom, key=lambda p: abs(p[0] - 45))
    q0 = min((q for q in near if abs(q[0] - p0[0]) < 6), key=lambda q: q[1], default=None)
    if q0:
        dim(ax, (q0[0], 0.0), (q0[0], q0[1]), 'Edge frame width', off=3.5, side=-1, fs=13, rot=0)
    # rib: the closest points of two pockets, on a rib clear of holes and edge
    best = None
    hub = (30.0, 30.0)
    for i in range(len(pk)):
        for j in range(i + 1, len(pk)):
            a_, b_ = closest(pk[i], pk[j])
            m = ((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2)
            dd = S.dist(a_, b_)
            if not 2.6 < dd < 3.6 or S.dist(m, hub) < 14 or m[0] > 66 or not 12 < m[1] < 48:
                continue
            score = S.dist(m, (50.0, 22.0))
            if best is None or score < best[0]:
                best = (score, a_, b_, m)
    if best:
        _sc, a_, b_, m = best
        note(ax, m, (96, 40), 'Rib width', fs=13, color=ACCENT)
    # ring round a bolt hole
    hc = (76.0, 50.0)
    ring = [q for q in near if S.dist(q, hc) < 9]
    if ring:
        q = min(ring, key=lambda q: S.dist(q, hc))
        r = 2.2
        u = ((q[0] - hc[0]) / S.dist(q, hc), (q[1] - hc[1]) / S.dist(q, hc))
        dim(ax, (hc[0] + u[0] * r, hc[1] + u[1] * r), q, '', fs=11)
        note(ax, ((hc[0] + u[0] * r + q[0]) / 2, (hc[1] + u[1] * r + q[1]) / 2), (96, 62),
             'Material around holes', fs=13, color=ACCENT)
    # the big hole: ribs meet in its centre
    note(ax, (30.0, 30.0), (-4, 66), 'Ribs meet in the centre of big holes\n'
         '(for holes from Ø 6 mm, e.g. a 14 mm bearing)', fs=12, color=DARK)
    circle_line(ax, (30.0, 30.0), 7.0 + 3.0, color='#868e96', ls=':')
    # corner radius on a pocket corner
    pc = max(pk, key=lambda p: max(q[1] for q in p))
    top = max(pc, key=lambda q: q[1] - 0.05 * q[0])
    note(ax, top, (60, 72), 'Corner radius (≥ end mill radius)', fs=13, color=ACCENT)
    # pocket size: the spacing of the pattern
    dim(ax, (6, -6), (6 + s.size * k, -6), 'Pocket size (pattern spacing)', off=-2.8, fs=13)
    ax.set_xlim(-8, 128)
    ax.set_ylim(-12, 75)
    ax.set_title('Auto Pocket sizes (Triangles, %d pockets)' % len(pk), fontsize=16, loc='left')
    save(fig, 'ap_settings.png', 80)


def ap_patterns():
    """The five patterns on one plate."""
    outer, holes = SPL.gearbox_plate()
    styles = [('triangles', 'Triangles'), ('truss', 'Truss'), ('voronoi', 'Voronoi'),
              ('hexagons', 'Hexagons'), ('pentagons', 'Pentagons')]
    fig, axs = axes(22, 5.2, 5, 1)
    o = engine.loop_points(outer)
    hs = [engine.loop_points(h) for h in holes]
    for ax, (st, label) in zip(axs, styles):
        s = engine.Settings(style=st, size=2.4, rib=0.3, border=0.45, boss=0.3,
                            corner_radius=0.16, min_pocket=0.5)
        res = engine.generate(outer, holes, s)
        fill(ax, o, GREY, hs, lw=1.0)
        for p in res.polys:
            ax.add_patch(Polygon(list(p), closed=True, fc='white', ec=DARK, lw=0.8, zorder=5))
        ax.set_xlim(-0.3, 10.3)
        ax.set_ylim(-0.3, 10.3)
        ax.set_title('%s\n%.0f %% removed' % (label, 100 * res.removed_fraction), fontsize=15)
    save(fig, 'ap_patterns.png', 70)


# --------------------------------------------------------------------- gears
def gears():
    g1, g2 = GR.Gear(14, 2.0, backlash=0.1), GR.Gear(28, 2.0, backlash=0.1)
    a = GR.center_distance(g1, g2)
    fig, ax = axes(15, 8.5)
    fill(ax, xy(g1.profile()), BLUE, [xy(BO.shaft_loop('rex8', clearance=0.1))])
    fill(ax, xy(g2.profile(), dx=a, rot=GR.mate_phase(g2)), BLUE2,
         [xy(BO.shaft_loop('round', 14.0), dx=a)] + [xy(lp, dx=a) for lp in BO.pattern_loops('gb16')])
    for g, c in ((g1, 0.0), (g2, a)):
        circle_line(ax, (c, 0), g.rp)
    dim(ax, (0, -g2.ra - 6), (a, -g2.ra - 6), 'Centre distance %.1f mm' % a, off=2.5, fs=13)
    dim(ax, (-g1.rp, g1.ra + 5), (g1.rp, g1.ra + 5), 'Pitch Ø = teeth × module',
        off=2.8, fs=12)
    dim(ax, (a - g2.ra, g2.ra + 4), (a + g2.ra, g2.ra + 4),
        'Outside Ø = pitch Ø + 2 module', off=2.8, fs=12)
    note(ax, (0, 0), (-g1.ra - 30, 8), '8 mm REX bore', fs=12)
    note(ax, (a + 8, 8), (a + g2.ra + 6, 26), 'goBILDA 16 mm\nmounting holes', fs=12)
    note(ax, (a, 0), (a + g2.ra + 6, -18), '14 mm round hole\n(bearing or hub)', fs=12)
    note(ax, (g1.rp * 0.7, -g1.rp * 0.7), (-g1.ra - 30, -18), 'dashed: pitch circles\n(they touch)',
         fs=12)
    ax.text(0, -g1.ra - 2, '14 teeth', ha='center', va='top', fontsize=13)
    ax.text(a, g2.ra + 12, '28 teeth (mating gear)', ha='center', fontsize=13)
    ax.set_xlim(-g1.ra - 34, a + g2.ra + 30)
    ax.set_ylim(-g2.ra - 14, g2.ra + 16)
    ax.set_title('Module 2: a 14T gear and its 28T mating gear (ratio 2:1)', fontsize=16, loc='left')
    save(fig, 'gears_diagram.png', 80)
    # the three types, as their tooth traces on the face
    fig, axs = axes(13, 3.6, 3, 1)
    for ax, (label, kind) in zip(axs, (('Spur', 0), ('Helical', 1), ('Double helical\n(herringbone)', 2))):
        w, h = 30.0, 40.0
        face = Rectangle((0, 0), w, h, fc=BLUE2, ec=DARK, lw=1.5)
        ax.add_patch(face)
        for k in range(-4, 9):
            x = k * 4.0 + 2.0
            if kind == 0:
                ln, = ax.plot([x, x], [0, h], color=DARK, lw=1.4)
            elif kind == 1:
                ln, = ax.plot([x, x + 12], [0, h], color=DARK, lw=1.4)
            else:
                ln, = ax.plot([x, x + 6, x], [0, h / 2, h], color=DARK, lw=1.4)
            ln.set_clip_path(face)
        ax.set_xlim(0, w)
        ax.set_ylim(-4, h + 1)
        ax.set_title(label, fontsize=14)
    save(fig, 'gear_types.png', 80)


# ------------------------------------------------------------- pulleys, belts
def pulleys():
    prof = TM.BY_KEY['gt2']
    n = 36
    r = TM.outer_radius(prof, n)
    fig, axs = axes(15, 6.5, 2, 1)
    ax = axs[0]
    rf = r + 1.5
    fill(ax, xy([S.Circle((0, 0), rf)]), '#e9ecef', lw=0.8)
    fill(ax, xy(TM.pulley_profile(prof, n)), BLUE, [xy(BO.shaft_loop('rex8', clearance=0.1))], z=3)
    circle_line(ax, (0, 0), TM.pitch_radius(prof, n))
    dim(ax, (-r, -rf - 2.5), (r, -rf - 2.5), 'Outside Ø %.2f mm' % (2 * r), off=-1.6, fs=12)
    note(ax, (TM.pitch_radius(prof, n) * 0.71, TM.pitch_radius(prof, n) * 0.71), (rf + 2, rf),
         'pitch circle\n(the belt\'s cords)', fs=11)
    note(ax, (rf * 0.98, -rf * 0.2), (rf + 2, -rf * 0.55), 'flange', fs=11)
    ax.set_xlim(-rf - 2, rf + 14)
    ax.set_ylim(-rf - 6, rf + 3)
    ax.set_title('GT2, 36 teeth, 8 mm REX bore', fontsize=15, loc='left')
    # section through the pulley
    ax = axs[1]
    bw, ex, fh, ft, hd, hl, bore = 6.0, 1.0, 1.5, 1.0, 16.0, 6.0, 4.0
    tw = bw + ex
    xs = [0, ft, ft + tw, 2 * ft + tw, 2 * ft + tw + hl]
    for x0, x1, y1, col in ((xs[0], xs[1], r + fh, '#e9ecef'), (xs[1], xs[2], r, BLUE),
                            (xs[2], xs[3], r + fh, '#e9ecef'), (xs[3], xs[4], hd / 2, GREY)):
        for sgn in (1, -1):
            lo, hi = sorted((bore * sgn, y1 * sgn))
            ax.add_patch(Rectangle((x0, lo), x1 - x0, hi - lo, fc=col, ec=DARK, lw=1.2))
    ax.plot([-3, xs[4] + 3], [0, 0], color='#868e96', ls='-.', lw=1)
    dim(ax, (xs[1], -r - fh - 2.5), (xs[2], -r - fh - 2.5), 'Belt width + Extra width', off=-1.6, fs=11,
        rot=0)
    dim(ax, (xs[2] - 1.6, r), (xs[2] - 1.6, r + fh), '', fs=10)
    note(ax, (xs[2] - 1.6, r + fh * 0.6), (xs[2] - 9, r + fh + 4.5), 'Flange height', fs=11,
         color=ACCENT)
    note(ax, (xs[0] + ft / 2, r + fh), (xs[0] - 8, r + fh + 2.0), 'Flange thickness', fs=11,
         color=ACCENT, ha='right')
    note(ax, (xs[4], hd / 2 * 0.7), (xs[4] + 3, hd / 2 + 1.5), 'Hub: Ø and length\n(optional, 0 = none)',
         fs=11, color=ACCENT)
    note(ax, (xs[3] + hl / 2, bore), (xs[4] + 3, -3), 'Shaft bore', fs=11)
    ax.text((xs[1] + xs[2]) / 2, 0.8, 'teeth', ha='center', fontsize=10, color='#495057')
    ax.set_xlim(-22, xs[4] + 22)
    ax.set_ylim(-r - fh - 6, r + fh + 7)
    ax.set_title('Cut through the middle', fontsize=15, loc='left')
    save(fig, 'pulley_diagram.png', 80)


def belts():
    prof = TM.BY_KEY['gt2']
    n1, n2, bt = 24, 40, 110
    outer, inner, C, ph1, ph2 = DR.belt_loops(prof, n1, n2, bt)
    fig, ax = axes(15, 6.6)
    for n, ph, cx in ((n1, ph1, 0.0), (n2, ph2, C)):
        fill(ax, xy(TM.pulley_profile(prof, n, 0.0, ph), dx=cx), BLUE,
             [xy(BO.shaft_loop('hex5', clearance=0.1), dx=cx)], z=3, lw=0.5)
    po, pi = xy(outer), xy(inner)
    ax.add_patch(Polygon(po, closed=True, fc=DARK, ec=DARK, lw=0.5, zorder=4))
    ax.add_patch(Polygon(pi, closed=True, fc='white', ec=DARK, lw=0.5, zorder=4))
    for n, ph, cx in ((n1, ph1, 0.0), (n2, ph2, C)):
        fill(ax, xy(TM.pulley_profile(prof, n, 0.0, ph), dx=cx), BLUE,
             [xy(BO.shaft_loop('hex5', clearance=0.1), dx=cx)], z=5, lw=0.5)
    R2 = TM.outer_radius(prof, n2)
    dim(ax, (0, -R2 - 12), (C, -R2 - 12), 'Centre distance %.2f mm (worked out exactly)' % C,
        off=2.6, fs=13)
    R1 = TM.outer_radius(prof, n1)
    ax.text(0, -R1 - 3, 'Pulley 1: %d teeth' % n1, ha='center', va='top', fontsize=12, zorder=9)
    ax.text(C, -R2 - 3, 'Pulley 2: %d teeth' % n2, ha='center', va='top', fontsize=12, zorder=9)
    note(ax, (C / 2, TM.pitch_radius(prof, n1) + 3.2), (C / 2 - 10, R2 + 8),
         'Belt: %d teeth = %d mm long (GT2: 2 mm pitch)' % (bt, bt * 2), fs=13)
    ax.set_xlim(-25, C + 25)
    ax.set_ylim(-R2 - 18, R2 + 12)
    ax.set_title('Belt drive: GT2, 24T and 40T pulleys, a 110-tooth belt (ratio 5:3)',
                 fontsize=16, loc='left')
    save(fig, 'belt_diagram.png', 80)


# --------------------------------------------------------- sprockets, chain
def sprockets():
    ch = SP.BY_KEY['05b']
    n = 18
    Rp, Ro = SP.pitch_radius(ch, n), SP.outer_radius(ch, n)
    fig, axs = axes(16, 7.4, 2, 1)
    ax = axs[0]
    holes = [xy(BO.shaft_loop('round', 14.0))] + [xy(lp) for lp in BO.pattern_loops('gb16')]
    fill(ax, xy(SP.sprocket_profile(ch, n, 0.05)), BLUE, holes)
    for k in range(4, 9):
        a = 2 * math.pi * k / n
        c = (Rp * math.cos(a), Rp * math.sin(a))
        ax.add_patch(plt.Circle(c, ch.roller / 2, fc='#adb5bd', ec=DARK, lw=1, zorder=6))
    circle_line(ax, (0, 0), Rp)
    dim(ax, (-Ro, -Ro - 4), (Ro, -Ro - 4), 'Outside Ø %.1f mm' % (2 * Ro), off=-2, fs=12)
    note(ax, (Rp * math.cos(-0.6), Rp * math.sin(-0.6)), (Ro + 4, -Ro * 0.55),
         'pitch circle Ø %.2f mm\n(through the roller centres)' % (2 * Rp), fs=11)
    note(ax, (Rp * math.cos(2 * math.pi * 6 / n), Rp * math.sin(2 * math.pi * 6 / n)),
         (-Ro - 6, Ro + 2), 'rollers sit in the seats', fs=11, ha='right')
    note(ax, (8, 8), (Ro + 4, Ro * 0.6), 'goBILDA 16 mm\nmounting holes', fs=11)
    note(ax, (0, -7), (Ro + 4, 2), '14 mm round hole', fs=11)
    ax.set_xlim(-Ro - 30, Ro + 32)
    ax.set_ylim(-Ro - 9, Ro + 6)
    ax.set_title('goBILDA 8 mm chain, 18 teeth', fontsize=15, loc='left')
    # the tooth side profile
    ax = axs[1]
    t = ch.width
    r0, Ro_, g, Rc = SP.tooth_chamfer(ch, n, t)

    def arc_pts(z_from_top):
        out = []
        for k in range(41):
            r = r0 + (Ro_ - r0) * k / 40.0
            dz = Rc - math.sqrt(max(0.0, Rc * Rc - (r - r0) ** 2))
            out.append((r, t - dz if z_from_top else dz))
        return out
    top, bot = arc_pts(True), arc_pts(False)
    sec = [(r0 - 4, 0.0)] + bot + top[::-1] + [(r0 - 4, t)]
    fill(ax, sec, BLUE, lw=1.4)
    ax.plot([r0 - 4, r0 - 4], [0, t], color='white', lw=3, zorder=4)
    ax.plot([r0, Ro_ + 0.6], [t, t], color='#868e96', ls=':', lw=1)
    ax.plot([r0, Ro_ + 0.6], [0, 0], color='#868e96', ls=':', lw=1)
    dim(ax, (r0 - 2.5, 0), (r0 - 2.5, t), 'Thickness', off=-1.0, fs=11, rot=90)
    note(ax, (r0 + (Ro_ - r0) * 0.7, t - g * 0.45), (r0 - 3, t + 1.6),
         'Tooth side profile: the tooth narrows towards\nits tip, so the chain finds its way on', fs=11)
    ax.text(Ro_ + 0.3, t / 2, 'tip', va='center', fontsize=11)
    ax.text(r0 - 3.6, -0.7, 'towards the centre', fontsize=11, color='#495057')
    ax.set_xlim(r0 - 7, Ro_ + 2.5)
    ax.set_ylim(-1.3, t + 2.6)
    ax.set_title('Section through a tooth', fontsize=15, loc='left')
    save(fig, 'sprocket_diagram.png', 80)


def chains():
    ch = SP.BY_KEY['05b']
    n1, n2, links = 12, 24, 40
    C, a1, a2, rollers = SP.chain_layout(ch, n1, n2, links)
    fig, ax = axes(15, 6.8)
    fill(ax, xy(SP.sprocket_profile(ch, n1, 0.05), rot=a1), BLUE,
         [xy(BO.shaft_loop('rex8', clearance=0.1))])
    fill(ax, xy(SP.sprocket_profile(ch, n2, 0.05), dx=C, rot=a2), BLUE,
         [xy(BO.shaft_loop('round', 14.0), dx=C)] + [xy(lp, dx=C) for lp in BO.pattern_loops('gb16')])
    for i in range(links):
        pl = xy(SP.link_plate(ch, rollers[i], rollers[(i + 1) % links]))
        ax.add_patch(Polygon(pl, closed=True, fc='#8a96a8' if i % 2 else '#b7c0cc', ec=DARK, lw=0.6,
                             zorder=6 + (i % 2)))
    for c in rollers:
        ax.add_patch(plt.Circle(c, ch.pin / 2, color=DARK, zorder=9))
    R2 = SP.outer_radius(ch, n2)
    dim(ax, (0, -R2 - 14), (C, -R2 - 14), 'Centre distance %.2f mm' % C, off=2.6, fs=13)
    note(ax, rollers[links // 4], (C * 0.25, R2 + 10), '%d links = %d mm of chain (8 mm pitch)'
         % (links, links * 8), fs=13)
    ax.text(0, -SP.outer_radius(ch, n1) - 8, 'Sprocket 1: %d teeth' % n1, ha='center', va='top',
            fontsize=12)
    ax.text(C, -R2 - 4.5, 'Sprocket 2: %d teeth' % n2, ha='center', va='top', fontsize=12)
    ax.set_xlim(-30, C + 34)
    ax.set_ylim(-R2 - 20, R2 + 15)
    ax.set_title('Chain drive: goBILDA 8 mm steel chain, 12T and 24T, 40 links (ratio 2:1)',
                 fontsize=16, loc='left')
    save(fig, 'chain_diagram.png', 80)
    # the goBILDA plastic link, as in goBILDA's drawing
    pc = SP.BY_KEY['05bp']
    lay = SP.plastic_layers(pc)
    nar, jog, wid = SP.plastic_link(pc, (0, 0), (8, 0))
    fig, axs = axes(15, 5.6, 2, 1)
    ax = axs[0]
    union = xy(nar) + []
    del union
    for lp in (nar, wid):
        fill(ax, xy(lp), BLUE2, lw=0.0, ec=BLUE2)
    fill(ax, xy(jog), BLUE2, lw=0.0, ec=BLUE2)
    h = pc.plate_h / 2
    out = [(0, -h), (8, -h)] + [(8 + h * math.cos(a), h * math.sin(a))
                                for a in [-math.pi / 2 + math.pi * k / 40 for k in range(41)]] + \
          [(8, h), (0, h)] + [(h * math.cos(a), h * math.sin(a))
                              for a in [math.pi / 2 + math.pi * k / 40 for k in range(41)]]
    ax.add_patch(Polygon(out, closed=True, fc='none', ec=DARK, lw=1.5, zorder=4))
    xo = h + SP.PLASTIC_GAP
    ax.plot([xo, xo], [-h, h], color=DARK, lw=1.2, zorder=4)
    ax.add_patch(plt.Circle((0, 0), SP.plastic_pin(pc) / 2, fc=BLUE, ec=DARK, lw=1.4, zorder=5))
    ax.add_patch(plt.Circle((8, 0), pc.pin / 2, fc='white', ec=DARK, lw=1.4, zorder=5))
    dim(ax, (0, h + 1.2), (8, h + 1.2), '8 mm pitch', off=0.7, fs=12)
    dim(ax, (8 + h + 1.4, -h), (8 + h + 1.4, h), '6.5 mm', off=-1.5, fs=12, rot=90)
    ax.text(0, -h - 1.0, 'pin', ha='center', fontsize=11)
    ax.text(8, -h - 1.0, 'Ø 3 mm hole', ha='center', fontsize=11)
    ax.set_xlim(-4.5, 15)
    ax.set_ylim(-5, 6)
    ax.set_title('Plastic link from above', fontsize=15, loc='left')
    ax = axs[1]
    zi, zn = lay['narrow']
    zw, zo = lay['wide']
    xi = 8 - h - SP.PLASTIC_GAP
    for sgn in (1, -1):
        zpts = [(-h, zi), (xi, zi), (xi, zw), (8 + h, zw), (8 + h, zo), (xo, zo), (xo, zn), (-h, zn)]
        fill(ax, [(x, sgn * z) for x, z in zpts], BLUE2, lw=1.3)
    z0, z1 = lay['roller']
    ax.add_patch(Rectangle((-2.5, z0), 5, z1 - z0, fc=GREY, ec=DARK, lw=1.2))
    for sgn in (1, -1):
        a_, b_ = lay['narrow'][1], lay['pin'][1]
        pr = SP.plastic_pin(pc) / 2
        ax.add_patch(Rectangle((-pr, a_ if sgn > 0 else -b_), 2 * pr, b_ - a_, fc=BLUE, ec=DARK, lw=1.2))
    dim(ax, (8 + h + 1.4, -4.5), (8 + h + 1.4, 4.5), '9 mm', off=-1.2, fs=12, rot=90)
    note(ax, (0, 0), (-4.5, -5.6), 'roller Ø 5', fs=11)
    note(ax, (4.0, 3.8), (2.0, 6.2), 'Z-shaped joggle', fs=11)
    note(ax, (9.5, 3.8), (10.5, 6.2), 'wide end: takes the\nnext link\'s pins', fs=11)
    ax.set_xlim(-5.5, 15)
    ax.set_ylim(-6.5, 7.3)
    ax.set_title('Plastic link from the side', fontsize=15, loc='left')
    save(fig, 'plastic_link.png', 80)


def chain_3d():
    """Steel and plastic chain on the same sprockets, close up."""
    pics = []
    for key in ('05b', '05bp'):
        ch = SP.BY_KEY[key]
        n1, n2, L = 10, 14, 21 if ch.plastic else 22
        C, a, b, R = SP.chain_layout(ch, n1, n2, L)
        t = 2.6
        zc = t / 2
        s1 = TC.sprocket_solid(ch, n1, 0.0, a, t, TC.GREY_TOP, TC.GREY_WALL, [TC.shaft('rex8')])
        s2 = TC.sprocket_solid(ch, n2, C, b, t, TC.GREY_TOP, TC.GREY_WALL, [TC.shaft('rex8', (C, 0))])
        rollers = [TC.Solid(TC.circle(c, ch.roller / 2, 0.02), [], zc - ch.inner / 2, zc + ch.inner / 2,
                            TC.GREY_TOP, TC.GREY_WALL) for c in R]
        if ch.plastic:
            lay = SP.plastic_layers(ch)
            links = [SP.plastic_link(ch, R[i], R[(i + 1) % L]) for i in range(L)]

            def layer(k, part, low=False):
                z0, z1 = lay[part]
                if low:
                    z0, z1 = -z1, -z0
                return [TC.Solid(TC.pts(lk[k], 0.02),
                                 [TC.circle(R[(i + 1) % L], ch.pin / 2, 0.02)] if k == 2 else [],
                                 zc + z0, zc + z1, TC.BLUE_TOP, TC.BLUE_WALL)
                        for i, lk in enumerate(links)]
            pins = [TC.Solid(TC.circle(c, SP.plastic_pin(ch) / 2, 0.02), [], zc + lay['narrow'][1],
                             zc + lay['pin'][1], TC.BLUE_TOP, TC.BLUE_WALL) for c in R]
            groups = [layer(1, 'joggle', True) + layer(2, 'wide', True), layer(0, 'narrow', True),
                      [s1, s2] + rollers, layer(0, 'narrow'), layer(1, 'joggle') + layer(2, 'wide'),
                      pins]
        else:
            pt = ch.plate_t
            zr = zc - ch.inner / 2
            top = zr + ch.inner

            def plates(first, z0):
                return [TC.Solid(TC.pts(SP.link_plate(ch, R[i], R[(i + 1) % L]), 0.02), [], z0, z0 + pt,
                                 TC.BLUE_TOP, TC.BLUE_WALL) for i in range(first, L, 2)]
            pins = [TC.Solid(TC.circle(c, ch.pin / 2, 0.02), [], top + 2 * pt, top + 2 * pt + 0.3,
                             TC.GREY_TOP, TC.GREY_WALL) for c in R]
            groups = [plates(1, zr - 2 * pt), plates(0, zr - pt), [s1, s2] + rollers,
                      plates(0, top), plates(1, top + pt), pins]
        groups = [[TC.rot_solid(x, -0.55) for x in g] for g in groups]
        pics.append(iso(groups, 640, 380))
    img = Image.new('RGB', (1320, 430), 'white')
    d = ImageDraw.Draw(img)
    f = font(22, True)
    for k, (im, lab) in enumerate(zip(pics, ('Steel (3308 series, ISO 05B)', 'Plastic (3309 series)'))):
        img.paste(im, (k * 680, 0), im)
        d.text((k * 680 + 20, 392), lab, fill=DARK, font=f)
    img.save(os.path.join(OUT, 'chain_types.png'))
    print('wrote docs/img/chain_types.png')


# ---------------------------------------------------------------- shaft bores
def bores():
    fig, axs = axes(18, 5.0, 5, 1)
    items = [('rex8', '8 mm REX (default)\ngoBILDA shaft', 'rex8'),
             ('hex5', '5 mm hex', 'hex5'), ('d6', '6 mm D', 'd6'),
             ('round', 'Round hole, 14 mm\n(goBILDA bearing)', 'round')]
    for ax, (key, label, _k) in zip(axs, items):
        lim = 9.5
        ax.add_patch(Rectangle((-lim, -lim), 2 * lim, 2 * lim, fc=BLUE2, ec='none'))
        fill(ax, xy(BO.shaft_loop(key, 14.0)), 'white', lw=1.6, z=3)
        if key == 'rex8':
            dim(ax, (-3.5, -6.5), (3.5, -6.5), '7 mm across flats', off=-1.2, fs=11)
            circle_line(ax, (0, 0), 4.0, color=ACCENT, ls=':')
            ax.text(0, 5.7, 'corners on Ø 8', ha='center', fontsize=11, color=ACCENT)
        elif key == 'hex5':
            dim(ax, (-2.5, -6.5), (2.5, -6.5), '5 mm across flats', off=-1.2, fs=11)
        elif key == 'd6':
            dim(ax, (-3, -6.5), (3, -6.5), 'Ø 6', off=-1.2, fs=11)
            ax.text(0, 5.7, 'flat at 5.5 mm', ha='center', fontsize=11, color=ACCENT)
        else:
            dim(ax, (-7, -8.3), (7, -8.3), 'Ø 14 (any size)', off=-0.9, fs=11)
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim - 1.5, lim)
        ax.set_title(label, fontsize=13)
    ax = axs[4]
    lim = 13.0
    ax.add_patch(Rectangle((-lim, -lim), 2 * lim, 2 * lim, fc=BLUE2, ec='none'))
    fill(ax, xy(BO.shaft_loop('round', 14.0)), 'white', lw=1.6, z=3)
    for lp in BO.pattern_loops('gb16'):
        fill(ax, xy(lp), 'white', lw=1.6, z=3)
    dim(ax, (-8, -11.4), (8, -11.4), '16 mm', off=-1.2, fs=11)
    dim(ax, (11.4, -8), (11.4, 8), '16 mm', off=-1.6, fs=11, rot=90)
    ax.text(0, 10.4, '4 × Ø 4.3 (M4)', ha='center', fontsize=11, color=ACCENT)
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim - 1.5, lim)
    ax.set_title('Mounting holes:\ngoBILDA 16 mm square', fontsize=13)
    save(fig, 'bores.png', 80)


# -------------------------------------------------- Part Import and Buy List
def new_tool_picture(key, w=720, h=420):
    """Part Import: a goBILDA channel coming down into the design. Buy
    List: the channel with the clipboard of parts to order."""
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    part = iso(channel_scene(), 430, 360)
    if key == 'partimport':
        im.paste(part, (250, 50), part)
        sym = TC.import_symbol(220, 220, size=220)
        im.paste(sym, (40, 40), sym)
    else:
        im.paste(part, (60, 50), part)
        sym = TC.buylist_symbol(250, 250, size=250)
        im.paste(sym, (440, 110), sym)
    return im


def channel_scene():
    """A goBILDA-style U-channel lying open side up: its web with the 8 mm
    REX bore and the 16 mm pattern, and its two side walls."""
    rect = lambda x0, x1, y0, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # noqa: E731
    L, W, H, t = 48.0, 48.0, 24.0, 2.5
    holes = [TC.shaft('rex8', (x, 0.0)) for x in (-12.0, 12.0)]
    holes += [h for x in (-12.0, 12.0) for h in TC.mount_holes((x, 0.0))]
    web = TC.Solid(rect(-L / 2, L / 2, -W / 2, W / 2), holes, 0, t, TC.GREY_TOP, TC.GREY_WALL)
    walls = [TC.Solid(rect(-L / 2, L / 2, y0, y0 + t), [], t, H, TC.GREY_TOP, TC.GREY_WALL)
             for y0 in (-W / 2, W / 2 - t)]
    ang = math.radians(60)
    return [[TC.rot_solid(walls[1], ang)], [TC.rot_solid(web, ang)], [TC.rot_solid(walls[0], ang)]]


def _window(d, box, title, fb, fill=(236, 239, 243)):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 10, fill='white', outline=(160, 168, 180), width=2)
    d.rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 44], fill=fill)
    d.text((x0 + 14, y0 + 11), title, fill=DARK, font=fb)


def _field(d, x, y, w, text, f, h=30):
    d.rounded_rectangle([x, y, x + w, y + h], 4, fill='white', outline=(190, 196, 205), width=2)
    d.text((x + 8, y + (h - 20) // 2), text, fill=DARK, font=f)


def _button(d, x, y, text, f, primary=True):
    w = d.textlength(text, font=f) + 36
    if primary:
        d.rounded_rectangle([x, y, x + w, y + 34], 6, fill=(31, 111, 235))
        d.text((x + 18, y + 6), text, fill='white', font=f)
    else:
        d.rounded_rectangle([x, y, x + w, y + 34], 6, outline=(160, 168, 180), width=2)
        d.text((x + 18, y + 6), text, fill=DARK, font=f)
    return w


def _steps(panels, name, H=520):
    """Numbered panels side by side with blue arrows between them; each
    panel is (title, draw(img, d, box))."""
    pw, gap = 470, 60
    W = len(panels) * pw + (len(panels) - 1) * gap + 40
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    fn, ft = font(26, True), font(23, True)
    for k, (title, draw) in enumerate(panels):
        x0 = 20 + k * (pw + gap)
        d.ellipse([x0, 14, x0 + 44, 58], fill=(31, 111, 235))
        w = d.textlength(str(k + 1), font=fn)
        d.text((x0 + 22 - w / 2, 17), str(k + 1), fill='white', font=fn)
        d.text((x0 + 58, 21), title, fill=DARK, font=ft)
        draw(img, d, (x0, 76, x0 + pw, H - 14))
        if k < len(panels) - 1:
            ax = x0 + pw + 12
            d.polygon([(ax, H / 2 - 22), (ax + 36, H / 2 + 8), (ax, H / 2 + 38)],
                      fill=(31, 111, 235))
    img.save(os.path.join(OUT, name))
    print('wrote docs/img/%s' % name)


def part_import_steps():
    """Copy the link -> paste it in Part Import -> the part in the design."""
    fb, fr, fs = font(20, True), font(18), font(16)
    GREY_T = (110, 116, 128)

    def browser(img, d, box):
        x0, y0, x1, y1 = box
        _window(d, (x0, y0, x1, y1 - 30), '', fb, fill=(226, 230, 236))
        _field(d, x0 + 14, y0 + 8, x1 - x0 - 28, 'gobilda.com/1120-series-u-channel...', fs, 28)
        d.rectangle([x0 + 16, y0 + 10, x1 - 16, y0 + 34], outline=(31, 111, 235), width=3)
        part = iso(channel_scene(), 200, 170)
        img.paste(part, (x0 + 14, y0 + 70), part)
        d.text((x0 + 230, y0 + 70), 'goBILDA', fill=GREY_T, font=fs)
        d.text((x0 + 230, y0 + 94), '1120 Series', fill=DARK, font=fb)
        d.text((x0 + 230, y0 + 120), 'U-Channel', fill=DARK, font=fb)
        d.text((x0 + 230, y0 + 152), 'SKU: 1120-0001-0048', fill=GREY_T, font=fs)
        d.rounded_rectangle([x0 + 230, y0 + 186, x0 + 380, y0 + 220], 6, fill=(255, 212, 59))
        d.text((x0 + 250, y0 + 192), 'Add to cart', fill=DARK, font=fs)
        d.text((x0 + 14, y1 - 22), 'Copy the address of the part\'s page (or its SKU)',
               fill=GREY_T, font=fs)

    def dialog(img, d, box):
        x0, y0, x1, y1 = box
        _window(d, (x0, y0, x1, y1 - 30), 'Part Import', fb)
        d.text((x0 + 18, y0 + 66), 'Link or SKU', fill=GREY_T, font=fs)
        _field(d, x0 + 160, y0 + 60, x1 - x0 - 178, 'gobilda.com/1120-ser...', fs)
        d.text((x0 + 18, y0 + 112), 'Save parts in', fill=GREY_T, font=fs)
        _field(d, x0 + 160, y0 + 106, x1 - x0 - 178, 'Documents/FTC Parts', fs)
        d.rounded_rectangle([x0 + 18, y0 + 156, x1 - 18, y0 + 250], 6, fill=(245, 248, 252))
        for k, t in enumerate(['goBILDA  1120-0001-0048', '1120 Series U-Channel',
                               'STEP model found']):
            d.text((x0 + 30, y0 + 166 + 26 * k), t, fill=DARK if k else (31, 111, 235),
                   font=fb if k == 0 else fs)
        bx = x1 - 250
        bx += _button(d, bx, y1 - 82, 'Import', fr) + 10
        _button(d, bx, y1 - 82, 'Cancel', fr, False)
        d.text((x0 + 14, y1 - 22), 'Paste it, press Import', fill=GREY_T, font=fs)

    def result(img, d, box):
        x0, y0, x1, y1 = box
        part = iso(channel_scene(), 300, 250)
        img.paste(part, (x0 + 150, y0 + 40), part)
        d.rounded_rectangle([x0, y0 + 10, x0 + 190, y0 + 130], 6, fill=(245, 248, 252),
                            outline=(200, 206, 214), width=2)
        d.text((x0 + 10, y0 + 20), '▾ Robot', fill=DARK, font=fs)
        d.text((x0 + 26, y0 + 48), '▸ Drivetrain:1', fill=DARK, font=fs)
        d.text((x0 + 26, y0 + 76), '▸ 1120-0001-', fill=(31, 111, 235), font=fs)
        d.text((x0 + 44, y0 + 98), '0048 U-Chan...', fill=(31, 111, 235), font=fs)
        d.text((x0 + 14, y1 - 22), 'In your design, named with its SKU', fill=GREY_T, font=fs)

    _steps([('Copy the link', browser), ('Paste it in Part Import', dialog),
            ('The part is in your design', result)], 'partimport_steps.png', H=420)


def buy_list_steps():
    """The robot's parts -> Buy List -> the list in Excel."""
    fb, fr, fs = font(20, True), font(18), font(16)
    GREY_T = (110, 116, 128)

    def tree(img, d, box):
        x0, y0, x1, y1 = box
        _window(d, (x0, y0, x1, y1 - 30), 'Browser', fb)
        rows = [(0, '▾ Robot', DARK, True), (1, '▾ Drivetrain:1', DARK, True),
                (2, '▸ 5203-2402-0019 Motor:1', DARK, True),
                (2, '▸ 5203-2402-0019 Motor:2', DARK, True),
                (2, '  1120-0001-0048:1 ... :6', DARK, True),
                (2, '  Side plate:1', DARK, True),
                (1, '▸ REV-31-1595 Control Hub:1', DARK, True),
                (1, '▸ Spare intake:1', (170, 176, 188), False),
                (1, '  91290A115_Screw:1 ... :16', DARK, True)]
        for k, (lvl, t, c, on) in enumerate(rows):
            y = y0 + 58 + k * 32
            bx = x0 + 16 + lvl * 22
            d.ellipse([bx, y + 3, bx + 14, y + 17], fill=(255, 200, 40) if on else None,
                      outline=(150, 150, 150), width=2)
            d.text((bx + 22, y), t, fill=c, font=fs)
        d.text((x0 + 14, y1 - 22), 'SKUs in the names; hidden parts are left out',
               fill=GREY_T, font=fs)

    def dialog(img, d, box):
        x0, y0, x1, y1 = box
        _window(d, (x0, y0, x1, y1 - 30), 'Buy List', fb)
        for k, (a, b) in enumerate([('Folder', 'Desktop'), ('File name', 'Robot - Buy list'),
                                    ('Format', 'Excel workbook (.xlsx)')]):
            d.text((x0 + 18, y0 + 64 + 44 * k), a, fill=GREY_T, font=fs)
            _field(d, x0 + 140, y0 + 58 + 44 * k, x1 - x0 - 158, b, fs)
        for k, (t, on) in enumerate([('Find product pages online', True),
                                     ('List made parts too', False)]):
            y = y0 + 196 + 30 * k
            d.rectangle([x0 + 20, y, x0 + 38, y + 18], outline=GREY_T, width=2,
                        fill=(31, 111, 235) if on else 'white')
            d.text((x0 + 48, y - 1), t, fill=DARK, font=fs)
        d.rounded_rectangle([x0 + 18, y0 + 260, x1 - 18, y0 + 352], 6, fill=(245, 248, 252))
        for k, t in enumerate(['4 parts to buy (25 pieces)', 'goBILDA: 2 parts, 8 pieces',
                               'REV Robotics: 1 part, 1 piece']):
            d.text((x0 + 30, y0 + 268 + 26 * k), t, fill=DARK, font=fb if k == 0 else fs)
        bx = x1 - 280
        bx += _button(d, bx, y1 - 80, 'Save list', fr) + 10
        _button(d, bx, y1 - 80, 'Cancel', fr, False)
        d.text((x0 + 14, y1 - 22), 'Press Save list', fill=GREY_T, font=fs)

    def sheet(img, d, box):
        """The same robot's list, as Excel shows it."""
        x0, y0, x1, y1 = box
        _window(d, (x0, y0, x1, y1 - 30), 'Robot - Buy list.xlsx', fb, fill=(33, 115, 70))
        d.text((x0 + 14, y0 + 11), 'Robot - Buy list.xlsx', fill='white', font=fb)
        HEAD, LINK = (47, 117, 181), (5, 99, 193)
        cols = [x0 + 16, x0 + 160, x0 + 330, x0 + 384]
        y = y0 + 58
        groups = [('goBILDA', [('5203-2402-0019', 'Yellow Jacket Motor', 2),
                               ('1120-0001-0048', 'U-Channel, 48 mm', 6)]),
                  ('REV Robotics', [('REV-31-1595', 'Control Hub', 1)]),
                  ('McMaster-Carr', [('91290A115', 'Socket Head Screw', 16)])]
        for maker, rows in groups:
            d.text((cols[0], y), maker, fill=(31, 78, 121), font=fb)
            y += 28
            d.rectangle([x0 + 12, y, x1 - 12, y + 24], fill=HEAD)
            for c, t in zip(cols, ('SKU', 'Name', 'Qty', 'Link')):
                d.text((c, y + 2), t, fill='white', font=fs)
            y += 28
            for sku, name, q in rows:
                d.text((cols[0], y), sku, fill=DARK, font=fs)
                d.text((cols[1], y), name, fill=DARK, font=fs)
                d.text((cols[2] + 8, y), str(q), fill=DARK, font=fs)
                d.text((cols[3], y), 'link', fill=LINK, font=fs)
                d.line([(cols[3], y + 19), (cols[3] + 30, y + 19)], fill=LINK, width=1)
                y += 25
            y += 8
        d.text((x0 + 14, y1 - 22), 'Grouped by maker, with links', fill=GREY_T, font=fs)

    _steps([('Your robot', tree), ('Buy List', dialog), ('The list to order', sheet)],
           'buylist_steps.png', H=520)


JOBS = {'heroes': heroes, 'install': install, 'menu': menu, 'ap_steps': ap_steps,
        'ap_settings': ap_settings, 'ap_patterns': ap_patterns, 'gears': gears,
        'pulleys': pulleys, 'belts': belts, 'sprockets': sprockets, 'chains': chains,
        'chain_3d': chain_3d, 'bores': bores, 'part_import_steps': part_import_steps,
        'buy_list_steps': buy_list_steps}


def main(names=None):
    os.makedirs(OUT, exist_ok=True)
    for name, fn in JOBS.items():
        if not names or name in names:
            fn()


if __name__ == '__main__':
    main(sys.argv[1:])
