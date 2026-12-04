"""Campus details, written to data/details.json:

monument   Las Torres, from OpenStreetMap (historic=monument).
marks      the green "punto de reunion" squares painted on the plazas. In the photo they
           are bright squares of about 2.5 m with four dark dots (the green between the
           white arrows), so they are found as bright blobs with holes, plus the assembly
           point mapped in OpenStreetMap.
planters   the raised square planters of the plazas (blue sides, yellow edge): compact
           patches of soil or plants, 2 to 7 m across, enclosed by plaza pavers.
lamps      street lamps every 26 m along the campus walkways.
benches    along the walkways, under the windows of the A blocks and next to planters.
bins       a recycling station (five coloured bins) at every A block and building door.
tables     concrete chess tables with four stools in the wider plazas.
signs      direction signs at walkway junctions.

Only the monument, the marks and the planters come from the data; lamps, benches, bins,
tables and signs follow the photos of the campus but their exact places are estimated.
Every item is [x, y, heading, z]: heading = direction of the model's +X axis, z = the
ground under it (0, or 0.12 m on a raised walkway). blocks repeats common.a_blocks()
for Blender, which has no shapely.

python pipeline/03d_details.py [--debug]   (--debug writes data/details_debug.jpg)
"""
import json
import math
import random
import sys

import cv2
import numpy as np
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union
from shapely.strtree import STRtree

from common import DATA, TEX, XMIN, YMAX, a_blocks, to_xy

SAT_RES = 0.28
DEBUG = "--debug" in sys.argv
rng = random.Random(7)

raw = json.load(open(DATA / "osm_raw.json"))["elements"]
d = json.load(open(DATA / "campus.json"))
g3 = json.load(open(DATA / "ground3d.json"))
pk = json.load(open(DATA / "parking.json"))
trees = json.load(open(DATA / "trees.json"))["trees"]
campus = Polygon(d["campus"])
buildings = unary_union([Polygon(b["outer"]).buffer(0) for b in d["buildings"]])
lots = unary_union([Polygon(l["outer"]).buffer(0) for l in pk["lots"]])
pitches = unary_union([Polygon(p["outer"]).buffer(0) for p in d["pitches"]])
asphalt = shape(d["ground"]["asphalt"])
ring_poly = lambda r: Polygon(r[0], r[1:]).buffer(0)
walk = unary_union([ring_poly(r) for r in g3["walk"]])
plazas = unary_union([ring_poly(r) for r in g3["plazas"]])
paved = unary_union([walk, plazas])
blocks = a_blocks(d["buildings"])
tree_pts = STRtree([Point(t[0], t[1]).buffer(max(0.25, 0.07 * t[3]) + 0.3) for t in trees])

img = cv2.imread(str(TEX / "satellite.jpg"))
lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
Lc = lab[..., 0]


def world(c, r):
    return XMIN + (c + 0.5) * SAT_RES, YMAX - (r + 0.5) * SAT_RES


def osm_pts(e):
    return [to_xy(q["lat"], q["lon"]) for q in (e.get("geometry") or []) if q]


# ------------------------------------------------------------------ monument
monument = None
for e in raw:
    t = e.get("tags", {})
    if t.get("historic") == "monument" and t.get("name") == "Las Torres":
        p = Polygon(osm_pts(e)).buffer(0)
        c = p.centroid
        monument = dict(x=round(c.x, 2), y=round(c.y, 2), r=round(math.sqrt(p.area / math.pi), 2))
print("monument", monument)

# ------------------------------------------------------------------ meeting point marks
no_marks = unary_union([buildings.buffer(0.3), lots.buffer(1), pitches.buffer(2), asphalt])
bright = (Lc > 165).astype(np.uint8)
n, labels, st, _ = cv2.connectedComponentsWithStats(bright, 8)
marks = []
for i in range(1, n):
    x, y, w, h, a = st[i]
    if not (25 <= a <= 110 and 6 <= w <= 13 and 6 <= h <= 13):
        continue
    comp = (labels[y:y + h, x:x + w] == i).astype(np.uint8)
    cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    filled = comp.copy()
    cv2.drawContours(filled, cnts, -1, 1, -1)
    holes = int(filled.sum() - comp.sum())
    hull_area = cv2.contourArea(cv2.convexHull(cnts[0]))
    if holes < 4 or hull_area < 30 or filled.sum() / hull_area < 0.8:
        continue
    ring = Lc[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3].astype(np.float32)
    ring[3:-3, 3:-3] = np.nan
    if np.nanmean(ring) > 150:  # a white roof, not a mark on the pavers
        continue
    wx, wy = world(x + w / 2 - 0.5, y + h / 2 - 0.5)
    p = Point(wx, wy)
    if not campus.contains(p) or no_marks.contains(p):
        continue
    (_, _), (_, _), ang = cv2.minAreaRect(cnts[0])
    marks.append([round(wx, 2), round(wy, 2), round(-math.radians(ang), 3)])
for e in raw:
    if e.get("tags", {}).get("emergency") == "assembly_point" and e.get("geometry"):
        c = Polygon(osm_pts(e)).buffer(0).centroid
        if all(math.dist((c.x, c.y), m[:2]) > 4 for m in marks):
            marks.append([round(c.x, 2), round(c.y, 2), 0.0])
mark_pts = [Point(m[0], m[1]) for m in marks]
print("meeting point marks:", len(marks))

# ------------------------------------------------------------------ planters
# Compact non-paver patches inside the plazas: soil, plants or a dry shrub, 2-7 m across.
pl_mask = np.zeros(Lc.shape, np.uint8)
for p in getattr(plazas, "geoms", [plazas]):
    pts = np.array([[(x - XMIN) / SAT_RES, (YMAX - y) / SAT_RES] for x, y in p.exterior.coords], np.int32)
    cv2.fillPoly(pl_mask, [pts], 1)
blur = cv2.GaussianBlur(lab, (0, 0), 1.0).astype(np.int16)
around = [cv2.medianBlur(lab[..., i], 31).astype(np.int16) for i in (0, 2)]  # the pavers 4 m around
earthy = (((blur[..., 2] - around[1] > 5) & (blur[..., 2] - 128 > 10)) |          # soil or plants: yellower
          ((blur[..., 0] - around[0] > 22) & (blur[..., 2] - 128 > 8))).astype(np.uint8)  # or a lighter box
earthy &= (blur[..., 0] > 70).astype(np.uint8)  # lit, not a tree crown
near_plaza = cv2.dilate(pl_mask, np.ones((25, 25), np.uint8))
cand = cv2.morphologyEx(earthy * near_plaza, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
n, labels, st, _ = cv2.connectedComponentsWithStats(cand, 8)
planters = []
for i in range(1, n):
    x, y, w, h, a = st[i]
    area_m = a * SAT_RES ** 2
    if not 3.5 <= area_m <= 45:
        continue
    cnts, _ = cv2.findContours((labels == i).astype(np.uint8)[y:y + h, x:x + w], cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    (cx, cy), (rw, rh), ang = cv2.minAreaRect(cnts[0])
    rw, rh = rw * SAT_RES, rh * SAT_RES
    if min(rw, rh) < 1.6 or max(rw, rh) > 8 or max(rw, rh) / min(rw, rh) > 2.6 or area_m / (rw * rh) < 0.6:
        continue
    # enclosed by pavers: most of a 1 m ring around it is plaza
    if y < 4 or x < 4:
        continue
    blob = np.pad((labels[y:y + h, x:x + w] == i).astype(np.uint8), 4)
    ring_area = cv2.dilate(blob, np.ones((9, 9), np.uint8)) - blob
    sub = pl_mask[y - 4:y + h + 4, x - 4:x + w + 4]
    if sub.shape != ring_area.shape or (sub * ring_area).sum() < 0.6 * ring_area.sum():
        continue
    wx, wy = world(x + cx - 0.5, y + cy - 0.5)
    if buildings.buffer(1.0).contains(Point(wx, wy)) or walk.contains(Point(wx, wy)):
        continue
    planters.append(dict(x=round(wx, 2), y=round(wy, 2), w=round(rw + 0.3, 2), d=round(rh + 0.3, 2),
                         h=round(-math.radians(ang), 3)))
print("planters:", len(planters))


def planter_poly(p, grow=0.0):
    c, s = math.cos(p["h"]), math.sin(p["h"])
    hw, hd = p["w"] / 2 + grow, p["d"] / 2 + grow
    return Polygon([(p["x"] + c * a * hw - s * b * hd, p["y"] + s * a * hw + c * b * hd)
                    for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))])


# ------------------------------------------------------------------ placement helpers
taken = []  # (polygon) of everything placed so far, for spacing


def free(geom, extra=None):
    if not campus.contains(geom) or buildings.buffer(0.4).intersects(geom) or lots.intersects(geom):
        return False
    if tree_pts.query(geom, predicate="intersects").size:
        return False
    if any(m.distance(geom) < 1.8 for m in mark_pts):
        return False
    if any(t.intersects(geom) for t in taken):
        return False
    return True


def footprint(x, y, h, L, W):
    c, s = math.cos(h), math.sin(h)
    return Polygon([(x + c * a * L / 2 - s * b * W / 2, y + s * a * L / 2 + c * b * W / 2)
                    for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))])


def stair_poly(k):
    """Footprint of the switchback stair of an A block (05_blender_build.py): two lanes
    0.15-2.65 m out from the end wall, from the corridor edge to the half landing."""
    (x0, y0), (ux, uy), (nx, ny), L = k["p0"], k["u"], k["n"], k["L"]
    s0, s1 = (-2.65, -0.15) if k["stair"] == 0 else (L + 0.15, L + 2.65)
    P = lambda s, t: (x0 + ux * s - nx * t, y0 + uy * s - ny * t)
    return Polygon([P(s0, 0.3), P(s1, 0.3), P(s1, 7.5), P(s0, 7.5)])


def trim_planter(p, obstacle, gap=0.2):
    """Shorten a planter from the side facing obstacle until they are gap apart."""
    c, s = math.cos(p["h"]), math.sin(p["h"])
    o = obstacle.centroid
    dx, dy = o.x - p["x"], o.y - p["y"]
    a, b = (dx * c + dy * s) / p["w"], (-dx * s + dy * c) / p["d"]
    key, (ax, ay), sgn = ("w", (c, s), math.copysign(1, a)) if abs(a) >= abs(b) else ("d", (-s, c), math.copysign(1, b))
    while planter_poly(p, gap).intersects(obstacle) and p[key] > 1.2:
        p[key] = round(p[key] - 0.1, 2)
        p["x"], p["y"] = round(p["x"] - sgn * ax * 0.05, 3), round(p["y"] - sgn * ay * 0.05, 3)


# the stairs are an estimate and the planters come from the photo: a planter that runs
# into a stair is cut back on that side, and dropped if that leaves too little of it
stairs = [stair_poly(k) for k in blocks.values()]
for p in planters:
    for st in stairs:
        if planter_poly(p, 0.2).intersects(st):
            trim_planter(p, st)
            print("planter trimmed for a stair:", p)
planters = [p for p in planters if not any(planter_poly(p).intersects(st) for st in stairs)]
for p in planters:
    taken.append(planter_poly(p, 0.3))
if monument:
    taken.append(Point(monument["x"], monument["y"]).buffer(monument["r"] + 2.5))

# the blue steel stairs and the corridors of the A blocks stay clear
for k in blocks.values():
    (x0, y0), (ux, uy), (nx, ny), L, Wd = k["p0"], k["u"], k["n"], k["L"], k["W"]
    P = lambda s, t: (x0 + ux * s + nx * t, y0 + uy * s + ny * t)
    s0 = -3.0 if k["stair"] == 0 else L
    taken.append(Polygon([P(s0, 1.0), P(s0 + 3.0, 1.0), P(s0 + 3.0, -Wd), P(s0, -Wd)]))
    taken.append(Polygon([P(0, 0), P(L, 0), P(L, 2.6), P(0, 2.6)]))

paths = [r for r in d["roads"] if r["on_campus"] and r["mat"] == "paving"]

# ------------------------------------------------------------------ lamps along the walkways
lamps = []
lamp_cells = set()
for r in paths:
    acc = 12.0
    pts = r["pts"]
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        L = math.dist(pts[i], pts[i + 1])
        if L < 0.01:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        while acc < L:
            x, y = x0 + ux * acc, y0 + uy * acc
            side = 1 if len(lamps) % 2 else -1
            off = r["width"] / 2 + 0.6
            lx, ly = x + uy * off * side, y - ux * off * side
            key = (round(lx / 9), round(ly / 9))
            g = Point(lx, ly).buffer(0.5)
            if key not in lamp_cells and free(g):
                lamp_cells.add(key)
                lamps.append([round(lx, 2), round(ly, 2), round(math.atan2(y - ly, x - lx), 3)])
                taken.append(Point(lx, ly).buffer(0.8))
            acc += 26.0
        acc -= L
print("lamps:", len(lamps))

# ------------------------------------------------------------------ recycling stations
bins = []


def put(lst, x, y, h, L, W, pad=0.4):
    g = footprint(x, y, h, L + pad, W + pad)
    if free(g):
        lst.append([round(x, 2), round(y, 2), round(h, 3)])
        taken.append(g)
        return True
    return False


for k in blocks.values():  # in front of the corridor, next to the stair end
    (x0, y0), (ux, uy), (nx, ny), L, Wd = k["p0"], k["u"], k["n"], k["L"], k["W"]
    h = math.atan2(-uy, -ux) if k["stair"] == 0 else math.atan2(uy, ux)
    for s in ((3.5, 6.5, 9.5) if k["stair"] == 0 else (L - 3.5, L - 6.5, L - 9.5)):
        bx, by = x0 + ux * s + nx * 3.4, y0 + uy * s + ny * 3.4
        if put(bins, bx, by, h, 3.0, 0.7):
            break
for b in d["buildings"]:  # next to the door of the other campus buildings (05 puts it mid long side)
    if b["style"] != "campus" or b["id"] in blocks or b["windows"] not in ("bands", "clerestory"):
        continue
    ext = b["outer"]
    lens = [math.dist(ext[i], ext[(i + 1) % len(ext)]) for i in range(len(ext))]
    i = max(range(len(ext)), key=lambda j: lens[j])
    if lens[i] < 8:
        continue
    (x0, y0), (x1, y1) = ext[i], ext[(i + 1) % len(ext)]
    ux, uy = (x1 - x0) / lens[i], (y1 - y0) / lens[i]
    nx, ny = uy, -ux
    if Polygon(ext).contains(Point((x0 + x1) / 2 + nx, (y0 + y1) / 2 + ny)):
        nx, ny = -nx, -ny
    for s in (lens[i] / 2 + 6.5, lens[i] / 2 - 6.5):
        if put(bins, x0 + ux * s + nx * 1.4, y0 + uy * s + ny * 1.4, math.atan2(uy, ux), 3.0, 0.7):
            break
print("recycling stations:", len(bins))

# ------------------------------------------------------------------ benches
benches = []
for k in blocks.values():  # under the windows on the back of every block (photo of A3)
    (x0, y0), (ux, uy), (nx, ny), L, Wd = k["p0"], k["u"], k["n"], k["L"], k["W"]
    s = 5.0
    while s < L - 4:  # a bench faces its local +Y: here -n, away from the wall
        bx, by = x0 + ux * s - nx * (Wd + 1.3), y0 + uy * s - ny * (Wd + 1.3)
        put(benches, bx, by, math.atan2(uy, ux), 1.8, 0.65)
        s += 10.8
for p in planters:  # one bench by each planter, with its back to it
    for side in (1, -1):
        c, sn = math.cos(p["h"]), math.sin(p["h"])
        off = p["d"] / 2 + 1.0
        bx, by = p["x"] - sn * off * side, p["y"] + c * off * side
        if put(benches, bx, by, p["h"] + (0 if side > 0 else math.pi), 1.8, 0.65):
            break
for r in paths:  # along the walkways, alternating sides, facing the path
    acc = 18.0
    pts = r["pts"]
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        L = math.dist(pts[i], pts[i + 1])
        if L < 0.01:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        while acc < L:
            x, y = x0 + ux * acc, y0 + uy * acc
            side = rng.choice((1, -1))
            off = r["width"] / 2 + 0.75
            bx, by = x + uy * off * side, y - ux * off * side
            put(benches, bx, by, math.atan2(uy, ux) + (0.0 if side > 0 else math.pi), 1.8, 0.65)
            acc += rng.uniform(20, 30)
        acc -= L
print("benches:", len(benches))

# ------------------------------------------------------------------ chess tables in the wider plazas
tables = []
open_plaza = plazas.buffer(-2.6)
cands = []
for p in getattr(open_plaza, "geoms", [open_plaza]):
    if p.is_empty or p.area < 4:
        continue
    minx, miny, maxx, maxy = p.bounds
    for gx in np.arange(minx, maxx, 3.0):
        for gy in np.arange(miny, maxy, 3.0):
            if p.contains(Point(gx, gy)):
                cands.append((float(gx), float(gy)))
rng.shuffle(cands)
for gx, gy in cands:
    if len(tables) >= 36:
        break
    if any(math.dist((gx, gy), t[:2]) < 14 for t in tables):
        continue
    put(tables, gx, gy, rng.uniform(0, math.pi / 2), 2.6, 2.6, pad=0.6)
print("chess tables:", len(tables))

# ------------------------------------------------------------------ direction signs at junctions
# a junction is a node where three or more walkway branches meet: each way contributes
# one branch if the node is one of its ends and two if it passes through
deg = {}
for r in paths:
    for j, q in enumerate(r["pts"]):
        key = (round(q[0], 1), round(q[1], 1))
        deg[key] = deg.get(key, 0) + (1 if j in (0, len(r["pts"]) - 1) else 2)
signs = []
for (x, y), n_ in sorted(deg.items(), key=lambda kv: -kv[1]):
    if n_ < 3 or any(math.dist((x, y), s[:2]) < 40 for s in signs):
        continue
    for ang in np.linspace(0, 2 * math.pi, 8, endpoint=False):
        sx, sy = x + math.cos(ang) * 2.6, y + math.sin(ang) * 2.6
        g = Point(sx, sy).buffer(0.6)
        if free(g):
            signs.append([round(sx, 2), round(sy, 2), round(ang + math.pi / 2, 3)])
            taken.append(g)
            break
print("signs:", len(signs))

WALK_H = 0.12  # raised walkways (05_blender_build.py): what stands on them sits higher


def with_z(rows):
    return [r + [WALK_H if walk.contains(Point(r[0], r[1])) else 0.0] for r in rows]


for p in planters:
    p["z"] = WALK_H if walk.contains(Point(p["x"], p["y"])) else 0.0
out = dict(note="monument from OpenStreetMap, marks and planters from the photo; lamps, benches, "
                "bins, tables and signs placed by rule. Rows are [x, y, heading, base height].",
           blocks=blocks, monument=monument, marks=with_z(marks), planters=planters, lamps=with_z(lamps),
           benches=with_z(benches), bins=with_z(bins), tables=with_z(tables), signs=with_z(signs))
json.dump(out, open(DATA / "details.json", "w"), separators=(",", ":"))

if DEBUG:
    vis = img.copy()

    def P(x, y):
        return int((x - XMIN) / SAT_RES), int((YMAX - y) / SAT_RES)

    def draw(poly, col, th=1):
        cv2.polylines(vis, [np.array([P(*c) for c in poly.exterior.coords], np.int32)], True, col, th)

    for p in getattr(plazas, "geoms", [plazas]):
        draw(p, (255, 160, 0))
    for m in marks:
        draw(footprint(m[0], m[1], m[2], 2.5, 2.5), (0, 255, 0), 2)
    for p in planters:
        draw(planter_poly(p), (0, 220, 255), 2)
    for lst, size, col in ((benches, (1.8, 0.65), (255, 0, 0)), (bins, (3.0, 0.7), (255, 0, 255)),
                           (tables, (2.4, 2.4), (200, 200, 200)), (signs, (0.6, 0.6), (0, 0, 255)),
                           (lamps, (0.6, 0.6), (0, 255, 255))):
        for x, y, h in lst:
            draw(footprint(x, y, h, *size), col, 2)
    x0, y0, x1, y1 = -400, -170, -40, 80
    cv2.imwrite(str(DATA / "details_debug.jpg"), vis[P(x0, y1)[1]:P(x0, y0)[1], P(x0, y1)[0]:P(x1, y1)[0]])
