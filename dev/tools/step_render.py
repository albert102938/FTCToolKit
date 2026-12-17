"""Shaded render of a triangle mesh (.npz from mesh.py): orthographic view,
z-buffer, soft key + fill light, dark outline on silhouettes and creases.
    python3 render.py mesh.npz out.png size yaw pitch r,g,b"""
import math, sys
import numpy as np
from PIL import Image, ImageFilter

def rot(yaw, pitch):
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    return Rx @ Ry

def render(tris, size, yaw, pitch, base, ss=3, axis_up=None, pad=0.06):
    R = rot(math.radians(yaw), math.radians(pitch))
    if axis_up is not None:
        tris = tris @ axis_up.T
    P = tris @ R.T                       # x right, y up, z toward viewer
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(n, axis=1); keep = ln > 1e-12
    P, n = P[keep], n[keep] / ln[keep][:, None]
    front = n[:, 2] > 0
    P, n = P[front], n[front]
    W = size * ss
    lo, hi = P[..., :2].reshape(-1, 2).min(0), P[..., :2].reshape(-1, 2).max(0)
    span = (hi - lo).max() * (1 + 2 * pad)
    c = (lo + hi) / 2
    S = W / span
    X = (P[..., 0] - c[0]) * S + W / 2
    Y = (c[1] - P[..., 1]) * S + W / 2
    Z = P[..., 2]
    zbuf = np.full((W, W), -1e9); col = np.zeros((W, W, 3)); nb = np.zeros((W, W, 3))
    # lighting
    key = np.array([-0.45, 0.65, 0.62]); key /= np.linalg.norm(key)
    fill = np.array([0.7, -0.1, 0.7]); fill /= np.linalg.norm(fill)
    view = np.array([0, 0, 1.0])
    h = key + view; h /= np.linalg.norm(h)
    diff = np.clip(n @ key, 0, 1); dfill = np.clip(n @ fill, 0, 1)
    spec = np.clip(n @ h, 0, 1) ** 40
    base = np.array(base) / 255.0
    shade = base[None] * (0.5 + 0.45 * diff[:, None] + 0.15 * dfill[:, None]) + 0.16 * spec[:, None]
    shade = np.clip(shade, 0, 1)
    order = np.argsort(Z.mean(1))         # far first, then z-test anyway
    for i in order:
        x, y, z = X[i], Y[i], Z[i]
        x0, x1 = int(max(0, math.floor(x.min()))), int(min(W - 1, math.ceil(x.max())))
        y0, y1 = int(max(0, math.floor(y.min()))), int(min(W - 1, math.ceil(y.max())))
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(d) < 1e-12:
            continue
        a = ((y[1] - y[2]) * (xs - x[2]) + (x[2] - x[1]) * (ys - y[2])) / d
        b = ((y[2] - y[0]) * (xs - x[2]) + (x[0] - x[2]) * (ys - y[2])) / d
        cc = 1 - a - b
        m = (a >= -1e-6) & (b >= -1e-6) & (cc >= -1e-6)
        if not m.any():
            continue
        zz = a * z[0] + b * z[1] + cc * z[2]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        m &= zz > sub
        sub[m] = zz[m]
        col[y0:y1 + 1, x0:x1 + 1][m] = shade[i]
        nb[y0:y1 + 1, x0:x1 + 1][m] = n[i]
    mask = zbuf > -1e8
    # outline: depth jumps and sharp normal changes
    edge = np.zeros((W, W), bool)        # silhouettes: drawn thicker
    crease = np.zeros((W, W), bool)      # sharp edges inside: thin
    zf = np.where(mask, zbuf, zbuf[mask].min() - 10)
    tol = span / W * 6
    for dy, dx in ((0, 1), (1, 0)):
        dz = np.abs(zf - np.roll(np.roll(zf, dy, 0), dx, 1)) > tol
        dn = (nb * np.roll(np.roll(nb, dy, 0), dx, 1)).sum(2) < 0.2
        mm = mask | np.roll(np.roll(mask, dy, 0), dx, 1)
        edge |= dz & mm
        crease |= dn & mask & np.roll(np.roll(mask, dy, 0), dx, 1)
    edge = np.array(Image.fromarray((edge * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    rgb = (col * 255).astype(np.uint8)
    rgb[crease] = (rgb[crease] * 0.55).astype(np.uint8)
    rgb[edge] = (62, 64, 70)
    alpha = np.where(mask | edge, 255, 0).astype(np.uint8)
    img = Image.fromarray(np.dstack([rgb, alpha]), 'RGBA')
    return img.resize((size, size), Image.LANCZOS)

if __name__ == '__main__':
    d = np.load(sys.argv[1])
    tris = d['tris']
    size, yaw, pitch = int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
    base = tuple(int(v) for v in sys.argv[6].split(','))
    # the wheel's axis is Y in its STEP: turn it to Z (toward the viewer)
    up = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
    render(tris, size, yaw, pitch, base, axis_up=up).save(sys.argv[2])
