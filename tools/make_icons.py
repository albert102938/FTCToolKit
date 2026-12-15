"""Generate the add-in toolbar icons and tool clip with the pocket engine itself (needs Pillow)."""

import os

from PIL import Image, ImageDraw

from sample_plates import rounded_rect, circle
from pocketing import engine

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'AutoPocket', 'resources')


def render(px, outer, holes, settings, pad=0.06, fill=(150, 160, 172, 255), edge=(60, 66, 76, 255)):
    res = engine.generate(outer, holes, settings)
    big = px * 8
    img = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    mask = Image.new('L', (big, big), 0)
    d = ImageDraw.Draw(mask)
    pts = engine.loop_points(outer)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    s = big * (1 - 2 * pad) / max(x1 - x0, y1 - y0)

    def tr(poly):
        return [((p[0] - x0) * s + big * pad, big - ((p[1] - y0) * s + big * pad)) for p in poly]

    d.polygon(tr(pts), fill=255)
    for h in holes:
        d.polygon(tr(engine.loop_points(h)), fill=0)
    for poly in res.polys:
        d.polygon(tr(poly), fill=0)
    body = Image.new('RGBA', (big, big), fill)
    img.paste(body, (0, 0), mask)
    # outline: dilate the mask edge
    from PIL import ImageFilter
    edge_mask = mask.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(max(3, (big // 64) | 1)))
    img.paste(Image.new('RGBA', (big, big), edge), (0, 0), edge_mask)
    return img.resize((px, px), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    outer = rounded_rect(0, 0, 10, 10, 1.4)
    holes = [circle((5, 5), 1.3)]
    st = engine.Settings(style='triangles', size=3.2, rib=0.55, border=0.75, boss=0.45,
                         corner_radius=0.3, min_pocket=0.8, fill=False)
    for size in (16, 32, 64):
        render(size, outer, holes, st).save(os.path.join(OUT, '%dx%d.png' % (size, size)))
        render(size * 2, outer, holes, st).save(os.path.join(OUT, '%dx%d@2x.png' % (size, size)))
    print('icons written to', os.path.abspath(OUT))


def dice(px):
    """Five-pip die for the Randomize button."""
    big = px * 8
    img = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = big * 0.08
    d.rounded_rectangle([m, m, big - m, big - m], radius=big * 0.2, fill=(240, 242, 245, 255),
                        outline=(60, 66, 76, 255), width=max(2, big // 12))
    r = big * 0.11
    for cx, cy in ((0.3, 0.3), (0.7, 0.7), (0.5, 0.5), (0.7, 0.3), (0.3, 0.7)):
        d.ellipse([cx * big - r, cy * big - r, cx * big + r, cy * big + r], fill=(60, 66, 76, 255))
    return img.resize((px, px), Image.LANCZOS)


def make_dice():
    folder = os.path.join(OUT, 'randomize')
    os.makedirs(folder, exist_ok=True)
    for size in (16, 32, 64):
        dice(size).save(os.path.join(folder, '%dx%d.png' % (size, size)))
        dice(size * 2).save(os.path.join(folder, '%dx%d@2x.png' % (size, size)))


if __name__ == '__main__':
    main()
    make_dice()
