"""Parking lots read from the satellite photo: islands (camellones), stalls (cajones)
and the cars that fill them, written to data/parking.json.

At 0.28 m per pixel a painted stall line is a single pixel, too thin to trace on its
own, but the lines are regular. So each lot is turned until its rows run left to right
(the row direction comes from the OpenStreetMap parking aisles, or from the lot's long
side), the image is sheared through a range of angles until the stall lines stand
upright, and a vertical opening keeps only the bright lines 1.6 m long or more.
Bands of those lines are rows of stalls, the peaks along a band are the dividers, and
a divider that a tree or a car hides is put back where the spacing says it should be.

Cars are not detected one by one (too few pixels to tell a white car from a curb):
every stall is a slot, and OCCUPANCY of them get a car of a random model and colour.

python pipeline/03b_parking.py [--debug]   (--debug writes data/parking_debug_*.jpg)
"""
import json
import math
import random
import sys

import cv2
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from common import DATA, TEX, XMIN, YMAX, to_xy

SAT_RES = 0.28   # metres per pixel of satellite.jpg (see 02_imagery.py)
R = 0.14         # working resolution: the photo is sampled at 2x
OCCUPANCY = 0.60
SEED = 11
DEBUG = "--debug" in sys.argv

raw = json.load(open(DATA / "osm_raw.json"))["elements"]
campus_d = json.load(open(DATA / "campus.json"))
campus = Polygon(campus_d["campus"])
buildings = unary_union([Polygon(b["outer"]).buffer(0) for b in campus_d["buildings"]])
trees = json.load(open(DATA / "trees.json"))["trees"]
img = cv2.imread(str(TEX / "satellite.jpg"))
lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)

lots, aisles = [], []
for e in raw:
    t, g = e.get("tags", {}), e.get("geometry")
    if e["type"] != "way" or not g:
        continue
    pts = [to_xy(q["lat"], q["lon"]) for q in g if q]
    if (t.get("amenity") == "parking" and t.get("parking", "surface") == "surface"
            and len(pts) > 3 and pts[0] == pts[-1]):
        poly = Polygon(pts).buffer(0)
        if campus.contains(poly.representative_point()) and poly.area > 400:
            lots.append(dict(id=e["id"], name=t.get("name", ""), poly=poly))
    if t.get("service") == "parking_aisle" and len(pts) > 1:
        aisles.append(LineString(pts))


def row_angle(poly):
    """Direction the stall rows run in, in radians within (-pi/2, pi/2]."""
    angs = []
    for a in aisles:
        if poly.buffer(6).contains(a):
            (x0, y0), (x1, y1) = a.coords[0], a.coords[-1]
            angs.append((math.atan2(y1 - y0, x1 - x0), a.length))
    if angs:  # length-weighted mean of axial angles (doubled to make 0 and 180 equal)
        s = sum(w * math.sin(2 * a) for a, w in angs)
        c = sum(w * math.cos(2 * a) for a, w in angs)
        th = math.atan2(s, c) / 2
    else:
        c = list(poly.minimum_rotated_rectangle.exterior.coords)
        e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
        e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
        e = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
        th = math.atan2(e[1], e[0])
    while th <= -math.pi / 2:
        th += math.pi
    while th > math.pi / 2:
        th -= math.pi
    return th


def shear_matrix(k, h):
    # x' = x + k (y - h/2): a line leaning by atan(k) becomes vertical
    return np.float32([[1, k, -k * h / 2], [0, 1, 0]])


def peaks(prof, min_val, min_gap):
    out = []
    for i in range(1, len(prof) - 1):
        if prof[i] < min_val or prof[i] < prof[i - 1] or prof[i] < prof[i + 1]:
            continue
        if out and i - out[-1] < min_gap:
            if prof[i] > prof[out[-1]]:
                out[-1] = i
            continue
        out.append(i)
    return out


SHEARS = list(range(-60, 61, 3))
TILE, STEP = 30.0, 20.0  # metres: the lean of the stalls is chosen per tile


def ridge(L, k, inside, H, W):
    """Pixels on a bright line that stands upright after shearing by k: the mean of a
    3 m vertical strip minus the strips 0.4 m to each side, kept where it peaks."""
    M = shear_matrix(k, H)
    s = cv2.warpAffine(L, M, (W, H), flags=cv2.INTER_LINEAR)
    ins = cv2.warpAffine(inside, M, (W, H), flags=cv2.INTER_NEAREST)
    col = cv2.blur(s, (1, int(3.0 / R)))
    side = 0.5 * (np.roll(col, 3, 1) + np.roll(col, -3, 1))
    resp = col - side
    peak = np.ones_like(resp, bool)
    for d in (1, 2, -1, -2):
        peak &= resp >= np.roll(resp, d, 1)
    m = ((resp > 10) & peak & (ins > 0)).astype(np.uint8)
    m = cv2.dilate(m, np.ones((1, 3), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((int(1.6 / R), 1), np.uint8))


def runs(flags):
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i))
            start = None
    return out


def split_band(prof, ra, rb):
    """A run deeper than one stall holds two rows: cut it at its weakest row (the island
    or the shared back line), again and again."""
    if (rb - ra) * R <= 7.5:
        return [(ra, rb)]
    lo, hi = ra + int(3.0 / R), rb - int(3.0 / R)
    if hi <= lo:
        return [(ra, rb)]
    cut = lo + int(np.argmin(prof[lo:hi]))
    return split_band(prof, ra, cut) + split_band(prof, cut + 1, rb)


def stall_poly(s, shrink=0.0):
    hx, hy = math.cos(s["h"]), math.sin(s["h"])
    px_, py_ = -hy, hx
    L, Wd = s["l"] / 2 - shrink, s["w"] / 2 - shrink
    return Polygon([(s["x"] + hx * L * i + px_ * Wd * j, s["y"] + hy * L * i + py_ * Wd * j)
                    for i, j in ((1, 1), (-1, 1), (-1, -1), (1, -1))])


stalls, lines, isl_parts = [], [], []

for lot in lots:
    poly, th = lot["poly"], row_angle(lot["poly"])
    cx, cy = poly.centroid.x, poly.centroid.y
    ca, sa = math.cos(th), math.sin(th)
    loc = affinity.rotate(poly, -th, origin=(cx, cy), use_radians=True)
    u0, v0, u1, v1 = loc.bounds
    u0, v0, u1, v1 = u0 - 2, v0 - 2, u1 + 2, v1 + 2
    W, H = int((u1 - u0) / R) + 1, int((v1 - v0) / R) + 1

    def to_world(col, row):
        du, dv = u0 + col * R - cx, v1 - row * R - cy
        return cx + du * ca - dv * sa, cy + du * sa + dv * ca

    cols, rws = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    wx, wy = to_world(cols, rws)
    mx, my = ((wx - XMIN) / SAT_RES).astype(np.float32), ((YMAX - wy) / SAT_RES).astype(np.float32)
    Lr = cv2.remap(lab[..., 0], mx, my, cv2.INTER_CUBIC).astype(np.float32)
    mask = np.zeros((H, W), np.uint8)
    cv2.fillPoly(mask, [np.array([((x - u0) / R, (v1 - y) / R) for x, y in loc.exterior.coords], np.int32)], 255)
    inside = cv2.erode(mask, np.ones((5, 5), np.uint8))
    ridges = {d: ridge(Lr, math.tan(math.radians(d)), inside, H, W) for d in SHEARS}
    asphalt_l = float(np.median(Lr[inside > 0]))

    tw, ts = int(TILE / R), int(STEP / R)
    n_lot = 0
    for t0 in range(-int(5 / R), W, ts):
        a_, b_ = max(0, t0), min(W, t0 + tw)
        keep0, keep1 = t0 + (tw - ts) // 2, t0 + (tw + ts) // 2  # stalls centred here belong to this tile
        if b_ - a_ < int(6 / R):
            continue
        score = {d: int(ridges[d][:, a_:b_].sum()) for d in SHEARS}
        if max(score.values()) < 400:
            continue
        cands = [d for d in SHEARS if score[d] >= 0.6 * max(score.values())]
        tile_best = max(SHEARS, key=lambda d: score[d] - 0.002 * abs(d))
        # rows of stalls: where any of the likely lean angles finds many upright lines
        prof = np.max([cv2.GaussianBlur(ridges[d][:, a_:b_].sum(1).astype(np.float32).reshape(-1, 1), (0, 0), 2).ravel()
                       for d in cands], 0)
        bands, tile_rows = [], []
        for ra, rb in runs(prof > max(3.0, 0.35 * float(prof.max()))):
            bands += split_band(prof, ra, rb)
        for r0, r1 in bands:
            if not 3.0 <= (r1 - r0) * R <= 7.5:
                continue
            # a row keeps the tile's lean unless another lean is clearly better for it
            band_score = {d: int(ridges[d][r0:r1, a_:b_].sum()) for d in cands}
            best = max(cands, key=lambda d: band_score[d] - 0.002 * abs(d))
            if band_score[best] < 1.25 * band_score[tile_best]:
                best = tile_best
            k = math.tan(math.radians(best))
            stretch = math.sqrt(1 + k * k)
            rm = ridges[best][:, a_:b_]
            # trim the row to where its lines are (drops half-islands and aisle margins)
            rp = cv2.GaussianBlur(rm[r0:r1].sum(1).astype(np.float32).reshape(-1, 1), (0, 0), 1).ravel()
            on = np.nonzero(rp >= 0.3 * rp.max())[0] if rp.max() > 0 else []
            if len(on) == 0:
                continue
            r0, r1 = r0 + int(on[0]), r0 + int(on[-1]) + 1
            if (r1 - r0) * R < 3.0:
                continue
            cp = cv2.GaussianBlur(rm[r0:r1].sum(0).astype(np.float32).reshape(1, -1), (0, 0), 1.2).ravel()
            pk = peaks(cp, 0.35 * (r1 - r0), int(1.6 / R))
            if len(pk) < 4:  # a real row shows at least four painted lines in 30 m
                continue
            gaps = np.diff(pk) * R
            good = gaps[(gaps > 2.1 * stretch * 0.9) & (gaps < 3.4 * stretch)]
            if len(good) == 0:
                continue
            p = float(np.median(good))
            yc = (r0 + r1) / 2

            def unshear(xs, ys_):
                return xs - k * (ys_ - H / 2), ys_

            # the aisle is on the darker side of the row
            def strip(ya, yb):
                ya, yb = max(0, ya), min(H, yb)
                vals = []
                for rr in range(ya, yb):
                    cc = (np.arange(a_ + pk[0], a_ + pk[-1]) - k * (rr - H / 2)).astype(int)
                    cc = cc[(cc >= 0) & (cc < W)]
                    vals.append(Lr[rr, cc][mask[rr, cc] > 0])
                vals = np.concatenate(vals) if vals else np.array([])
                return float(np.median(vals)) if len(vals) > 30 else 255.0

            span = int(1.6 / R)
            front_up = strip(r0 - span, r0 - 3) <= strip(r1 + 3, r1 + span)
            divs, regular = [float(pk[0])], 0
            for a, b in zip(pk[:-1], pk[1:]):
                m_ = round((b - a) * R / p)
                if 1 <= m_ <= 3 and abs((b - a) * R / m_ - p) < 0.45:
                    divs += [a + (b - a) * j / m_ for j in range(1, m_ + 1)]
                    regular += m_ == 1
                else:
                    divs += [None, float(b)]
            support = regular / max(1, len(pk) - 1)
            if support < 0.4:  # lines at random spacing are not a row of stalls
                continue
            back = r1 if front_up else r0
            tile_rows.append(dict(r0=r0, r1=r1, front_up=front_up,
                                  ua=pk[0] - k * (back - H / 2), ub=pk[-1] - k * (back - H / 2)))
            au, av = k / stretch, 1 / stretch  # stall axis in (u, v), towards +v
            if not front_up:
                au, av = -au, -av
            heading = math.atan2(au * sa + av * ca, au * ca - av * sa)
            for a, b in zip(divs[:-1], divs[1:]):
                if a is None or b is None:
                    continue
                xs = a_ + (a + b) / 2
                if not keep0 <= xs < keep1:
                    continue
                x_un, _ = unshear(xs, yc)
                sx, sy = to_world(x_un, yc)
                if not poly.buffer(0.6).contains(Point(sx, sy)) or buildings.contains(Point(sx, sy)):
                    continue
                s = dict(x=round(sx, 2), y=round(sy, 2), h=round(heading, 3),
                         w=round((b - a) * R / stretch, 2), l=round(min((r1 - r0) * R * stretch, 6.0), 2),
                         lot=lot["id"])
                s["_sup"] = support + 0.01 * len(pk)
                s["_div"] = [to_world(*unshear(a_ + a, r0)), to_world(*unshear(a_ + a, r1)),
                             to_world(*unshear(a_ + b, r0)), to_world(*unshear(a_ + b, r1))]
                stalls.append(s)
                n_lot += 1
        # islands: where two rows meet back to back, the bright (beige) strip between them
        for A in tile_rows:
            for B in tile_rows:
                if not (A["front_up"] and not B["front_up"]):
                    continue
                if not -0.4 <= (B["r0"] - A["r1"]) * R <= 3.6:
                    continue
                c0, c1 = a_ + max(A["ua"], B["ua"]), a_ + min(A["ub"], B["ub"])
                if (c1 - c0) * R < 4.0:
                    continue
                c0, c1 = max(0, int(c0)), min(W, int(c1))
                jr = (A["r1"] + B["r0"]) / 2
                lo, hi = max(0, int(jr - 2.0 / R)), min(H, int(jr + 2.0 / R))
                level = np.array([np.percentile(Lr[rr, c0:c1], 70) for rr in range(lo, hi)])
                bright = level > asphalt_l + 25
                mid = int(jr) - lo
                if not 0 <= mid < len(bright):
                    continue
                if not bright[mid]:  # nearest bright row within 0.6 m of the junction
                    near = [i for i in range(len(bright)) if bright[i] and abs(i - mid) <= int(0.6 / R)]
                    if not near:
                        continue
                    mid = min(near, key=lambda i: abs(i - mid))
                t, b_r = mid, mid
                while t > 0 and bright[t - 1]:
                    t -= 1
                while b_r < len(bright) - 1 and bright[b_r + 1]:
                    b_r += 1
                if not 0.6 <= (b_r - t + 1) * R <= 3.2:
                    continue
                isl_parts.append(Polygon([to_world(c0, lo + t), to_world(c1, lo + t),
                                          to_world(c1, lo + b_r + 1), to_world(c0, lo + b_r + 1)]).buffer(0.3))
    print(f"{lot['name'] or lot['id']}: rows at {math.degrees(th):.1f} deg, {n_lot} stalls")

# one stall per spot: drop overlaps (tiles and leaning angles can find the same stall twice)
kept, taken = [], []
from shapely.strtree import STRtree  # noqa: E402
for s in sorted(stalls, key=lambda s: -s["_sup"]):
    sp = stall_poly(s, 0.45)
    if taken and STRtree(taken).query(sp, predicate="intersects").size:
        continue
    taken.append(sp)
    kept.append(s)
stalls = sorted(kept, key=lambda s: (s["lot"], s["x"]))
for s in stalls:
    s.pop("_sup")

# divider lines: both sides of every kept stall, shared sides drawn once
seen = set()
for s in stalls:
    d = s.pop("_div")
    for p0, p1 in ((d[0], d[1]), (d[2], d[3])):
        key = (round((p0[0] + p1[0]) / 2 / 0.4), round((p0[1] + p1[1]) / 2 / 0.4))
        if key in seen:
            continue
        seen.add(key)
        lines.append([round(p0[0], 2), round(p0[1], 2), round(p1[0], 2), round(p1[1], 2)])

# islands: pieces found tile by tile, merged and turned into straight strips
islands = []
for g in getattr(unary_union(isl_parts), "geoms", [unary_union(isl_parts)]) if isl_parts else []:
    g = g.buffer(-0.3)
    if g.is_empty or g.area < 6:
        continue
    for part in getattr(g, "geoms", [g]):
        c = list(part.minimum_rotated_rectangle.exterior.coords)
        e1, e2 = np.subtract(c[1], c[0]), np.subtract(c[2], c[1])
        long_, short = (e1, e2) if np.hypot(*e1) >= np.hypot(*e2) else (e2, e1)
        length, width = float(np.hypot(*long_)), float(np.hypot(*short))
        if length < 5 or width < 0.6:
            continue
        ctr = np.mean(c[:4], 0)
        d = long_ / length * (length / 2 - 0.3)
        islands.append(dict(a=[round(ctr[0] - d[0], 2), round(ctr[1] - d[1], 2)],
                            b=[round(ctr[0] + d[0], 2), round(ctr[1] + d[1], 2)],
                            w=round(float(np.clip(width, 1.0, 2.6)), 2)))

# ------------------------------------------------------------------ cars
rng = random.Random(SEED)
MODELS = [("sedan", 0.45), ("hatch", 0.30), ("suv", 0.25)]
COLOURS = [("#e9e9e6", 28), ("#b9bcc0", 18), ("#7d8085", 14), ("#1d1f22", 13), ("#8e1b1b", 8),
           ("#c23a2b", 4), ("#1f3e75", 7), ("#4b6d8f", 3), ("#c9b48a", 3), ("#2f4a37", 2)]
tree_pts = [Point(t[0], t[1]) for t in trees]
free = []
for i, s in enumerate(stalls):
    sp = stall_poly(s, 0.35)
    if not any(sp.contains(p) for p in tree_pts if abs(p.x - s["x"]) < 4 and abs(p.y - s["y"]) < 4):
        free.append(i)
n_cars = round(OCCUPANCY * len(stalls))
chosen = sorted(rng.sample(free, min(n_cars, len(free))))
cars = []
for i in chosen:
    s = stalls[i]
    model = rng.choices([m for m, _ in MODELS], [w for _, w in MODELS])[0]
    colour = rng.choices([c for c, _ in COLOURS], [w for _, w in COLOURS])[0]
    nose_in = rng.random() < 0.8  # most drivers park nose first
    h = s["h"] + (math.pi if nose_in else 0.0) + rng.uniform(-0.04, 0.04)
    off = rng.uniform(-0.12, 0.12)
    cars.append(dict(x=round(s["x"] + math.cos(s["h"]) * 0.15 + -math.sin(s["h"]) * off, 2),
                     y=round(s["y"] + math.sin(s["h"]) * 0.15 + math.cos(s["h"]) * off, 2),
                     h=round(math.atan2(math.sin(h), math.cos(h)), 3), m=model, c=colour))

out = dict(
    note="stalls, dividers and islands detected in the satellite photo; cars fill "
         f"{int(OCCUPANCY * 100)}% of the stalls at random (seed {SEED})",
    lots=[dict(id=l["id"], name=l["name"], outer=[[round(x, 2), round(y, 2)] for x, y in l["poly"].exterior.coords[:-1]])
          for l in lots],
    islands=islands, lines=lines, stalls=stalls, cars=cars,
)
json.dump(out, open(DATA / "parking.json", "w"), separators=(",", ":"))
print(f"lots {len(lots)} | islands {len(islands)} | dividers {len(lines)} | stalls {len(stalls)} | "
      f"cars {len(cars)} ({len(cars) / max(1, len(stalls)):.0%})")

if DEBUG:
    vis = img.copy()

    def P(x, y):
        return int((x - XMIN) / SAT_RES), int((YMAX - y) / SAT_RES)

    for i in islands:
        cv2.line(vis, P(*i["a"]), P(*i["b"]), (60, 200, 255), max(1, int(i["w"] / SAT_RES)))
    for x0, y0, x1, y1 in lines:
        cv2.line(vis, P(x0, y0), P(x1, y1), (255, 255, 255), 1)
    for s in stalls:
        cv2.polylines(vis, [np.array([P(*c) for c in stall_poly(s, 0.15).exterior.coords], np.int32)], True, (0, 200, 0), 1)
    for c in cars:
        s = dict(x=c["x"], y=c["y"], h=c["h"], l=4.5, w=1.8)
        cv2.fillPoly(vis, [np.array([P(*q) for q in stall_poly(s).exterior.coords], np.int32)],
                     tuple(int(c["c"][j:j + 2], 16) for j in (5, 3, 1)))
        hx, hy = math.cos(c["h"]), math.sin(c["h"])
        cv2.circle(vis, P(c["x"] + hx * 1.8, c["y"] + hy * 1.8), 1, (0, 0, 255), -1)
    for name, (x0, y0, x1, y1) in {"alumnos": (-305, 65, 120, 255), "profesores": (-440, -150, -330, 155)}.items():
        a, b = P(x0, y1), P(x1, y0)
        crop = vis[a[1]:b[1], a[0]:b[0]]
        cv2.imwrite(str(DATA / f"parking_debug_{name}.jpg"), cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST))
