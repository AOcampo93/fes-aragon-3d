"""Shared settings for the FES Aragón 3D pipeline.

World coordinates are metres on a local plane centred on the campus:
x = east, y = north (Blender, Z up). three.js uses x = east, y = up, z = -north.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TEX = ROOT / "textures"
MODELS = ROOT / "models"

# Campus centre (centre of the OSM campus outline, way 83589558)
LAT0 = 19.4748027
LON0 = -99.0432446
CAMPUS_WAY = 83589558

KX = 111320.0 * math.cos(math.radians(LAT0))  # metres per degree of longitude
KY = 110574.0                                  # metres per degree of latitude

# Extent of the modelled area (campus plus a ring of the surrounding blocks)
XMIN, XMAX = -560.0, 560.0
YMIN, YMAX = -420.0, 420.0


def to_xy(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def to_latlon(x, y):
    return (LAT0 + y / KY, LON0 + x / KX)


def bounds_latlon(margin=0.0):
    s, w = to_latlon(XMIN - margin, YMIN - margin)
    n, e = to_latlon(XMAX + margin, YMAX + margin)
    return s, w, n, e


def a_blocks(buildings):
    """The classroom blocks A1..A12, all built to the same design (Google Maps photos):
    a two-storey bar with an open corridor along one long side, columns on its edge,
    blank end walls of diagonal board-marked concrete with the block's name, and a blue
    steel stair against one end. The corridor faces the block's neighbours (the shared
    courtyard); the stair is at the end nearer to them.

    Returns {osm id: dict(label, p0, u, n, L, W, stair)}: p0 is the corner where the
    corridor edge starts, u runs along it (length L), n points out of the corridor side,
    W is the depth of the block and stair is 0 (at p0) or 1 (at the far end)."""
    import re

    from shapely.geometry import Polygon

    blocks = []
    for b in buildings:
        m = re.match(r"^(A\d+)\b", b.get("name") or "")
        if b.get("style") == "campus" and m:
            blocks.append((b, m.group(1), Polygon(b["outer"])))
    out = {}
    for b, label, poly in blocks:
        c = poly.centroid
        near = [q.centroid for _, _, q in blocks if q is not poly and q.centroid.distance(c) < 95]
        hx = sum(p.x for p in near) / len(near) if near else c.x
        hy = sum(p.y for p in near) / len(near) if near else c.y - 1
        r = list(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        # the two long edges, each walked so that the block lies on its left
        if r[0] == r[-1]:
            r = r[:-1]
        area = sum(r[i][0] * r[(i + 1) % 4][1] - r[(i + 1) % 4][0] * r[i][1] for i in range(4))
        if area < 0:
            r = r[::-1]
        edges = [(r[i], r[(i + 1) % 4]) for i in range(4)]
        lens = [math.dist(a, b_) for a, b_ in edges]
        long_i = 0 if lens[0] >= lens[1] else 1
        best = None
        for i in (long_i, long_i + 2):
            a, e = edges[i]
            L = lens[i]
            u = ((e[0] - a[0]) / L, (e[1] - a[1]) / L)
            n = (u[1], -u[0])  # outward: the block is on the left of the walk
            mx, my = (a[0] + e[0]) / 2, (a[1] + e[1]) / 2
            score = (hx - mx) * n[0] + (hy - my) * n[1]
            if best is None or score > best[0]:
                best = (score, a, u, n, L)
        _, p0, u, n, L = best
        W = lens[(long_i + 1) % 4]
        along = (hx - p0[0]) * u[0] + (hy - p0[1]) * u[1]
        out[b["id"]] = dict(label=label, p0=[round(p0[0], 3), round(p0[1], 3)], u=[round(u[0], 5), round(u[1], 5)],
                            n=[round(n[0], 5), round(n[1], 5)], L=round(L, 3), W=round(W, 3),
                            stair=1 if along > L / 2 else 0)
    return out
