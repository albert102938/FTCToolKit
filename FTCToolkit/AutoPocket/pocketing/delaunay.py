"""Delaunay triangulation (Bowyer-Watson) and Voronoi cells (half-plane clipping)."""

import math

from . import geom as G


def _circumcircle(a, b, c):
    ax, ay = a
    bx, by = b
    cx, cy = c
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-300:
        return (0.0, 0.0, float('inf'))
    a2 = ax * ax + ay * ay
    b2 = bx * bx + by * by
    c2 = cx * cx + cy * cy
    ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    return (ux, uy, (ax - ux) ** 2 + (ay - uy) ** 2)


def triangulate(points):
    """Return a list of index triples (CCW) of the Delaunay triangulation."""
    n = len(points)
    if n < 3:
        return []
    bb = G.bbox(points)
    w = max(bb[2] - bb[0], bb[3] - bb[1], 1e-9)
    cx = (bb[0] + bb[2]) * 0.5
    cy = (bb[1] + bb[3]) * 0.5
    big = w * 50.0
    pts = list(points) + [(cx - big, cy - big), (cx + big, cy - big), (cx, cy + big)]
    s0, s1, s2 = n, n + 1, n + 2
    tris = {}  # id -> (i, j, k, cx, cy, r2)
    next_id = [0]

    def add_tri(i, j, k):
        if G.cross(G.sub(pts[j], pts[i]), G.sub(pts[k], pts[i])) < 0:
            j, k = k, j
        ccx, ccy, r2 = _circumcircle(pts[i], pts[j], pts[k])
        tris[next_id[0]] = (i, j, k, ccx, ccy, r2)
        next_id[0] += 1

    add_tri(s0, s1, s2)
    for pi in range(n):
        px, py = pts[pi]
        bad = []
        for tid, (i, j, k, ccx, ccy, r2) in tris.items():
            if (px - ccx) ** 2 + (py - ccy) ** 2 < r2 * (1.0 - 1e-12):
                bad.append(tid)
        edges = {}
        for tid in bad:
            i, j, k = tris[tid][:3]
            for e in ((i, j), (j, k), (k, i)):
                key = (min(e), max(e))
                edges[key] = edges.get(key, 0) + 1
        for tid in bad:
            del tris[tid]
        for (i, j), cnt in edges.items():
            if cnt == 1:
                add_tri(i, j, pi)
    out = []
    for (i, j, k, _, _, _) in tris.values():
        if i < n and j < n and k < n:
            out.append((i, j, k))
    return out


class _Grid(object):
    def __init__(self, pts, cell):
        self.cell = cell
        self.map = {}
        for idx, p in enumerate(pts):
            key = (int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell)))
            self.map.setdefault(key, []).append(idx)

    def near(self, p, radius):
        c = self.cell
        r = int(math.ceil(radius / c))
        kx = int(math.floor(p[0] / c))
        ky = int(math.floor(p[1] / c))
        out = []
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                out.extend(self.map.get((kx + dx, ky + dy), ()))
        return out


def voronoi_cells(seeds, box, spacing):
    """Voronoi cell polygon for each seed, clipped to ``box`` (x0,y0,x1,y1)."""
    grid = _Grid(seeds, spacing)
    box_poly = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
    cells = []
    for si, s in enumerate(seeds):
        poly = box_poly
        radius = spacing * 2.5
        done = False
        tried = set()
        while not done:
            # only seeds inside the search circle: the grid returns a square,
            # and a corner seed would end the sorted scan before a nearer seed
            # just outside the circle was seen
            r2 = radius * radius
            cand = []
            for j in grid.near(s, radius):
                if j == si or j in tried:
                    continue
                d2 = (seeds[j][0] - s[0]) ** 2 + (seeds[j][1] - s[1]) ** 2
                if d2 <= r2:
                    cand.append((d2, j))
            cand = [j for _, j in sorted(cand)]
            for j in cand:
                tried.add(j)
                q = seeds[j]
                dq = G.dist(s, q)
                if dq < 1e-12:
                    continue
                far = max(G.dist(s, v) for v in poly) if poly else 0.0
                if dq * 0.5 > far:
                    done = True
                    break
                m = ((s[0] + q[0]) * 0.5, (s[1] + q[1]) * 0.5)
                nrm = (s[0] - q[0], s[1] - q[1])
                poly = G.clip_halfplane(poly, m, nrm)
                if len(poly) < 3:
                    poly = []
                    done = True
                    break
            if done or not poly:
                break
            far = max(G.dist(s, v) for v in poly)
            if far * 2.0 <= radius or radius > spacing * 40:
                break
            radius *= 2.0
        cells.append(poly if len(poly) >= 3 else [])
    return cells
