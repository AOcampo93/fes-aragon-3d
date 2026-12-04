"""Ground that is built instead of painted.

data/ground3d.json        raised walkways (andadores) and parking islands as polygons,
                          extruded in Blender by 05_blender_build.py
textures/ground_detail.png R  parking lot asphalt (the viewer drops the photo there:
                              its painted lines and parked cars are now real geometry)
                          G  grass density for the 3D grass, from the photo
                          B  how green that grass is (0 = dry straw, 1 = green)
                          A  255 minus 127 x plaza: paved courtyards that OpenStreetMap
                              does not map (never 0, so browsers keep the colour channels)

Walkways are every paved area from OpenStreetMap inside the campus (footways buffered
to their width, plazas, concrete) minus buildings, roads, parking lots and pitches.
Grass grows on the unpaved ground of the campus and on mapped parks outside it:
dense and green where the photo is green, sparse and straw coloured where it is dry,
and not at all on bright bare soil such as worn shortcuts.

Plazas: the courtyards between the classroom blocks A1..A12 are paved (Google Maps
photos), but OpenStreetMap leaves them blank. Unmapped campus ground is paved where the
photo is lit and colourless (grey pavers; grass, even dry, is yellow), with small gaps
such as tree shadows closed, and in front of each block's corridor (14 m) and around the
rest of it (3 m), except where the photo shows a vivid lawn.
"""
import json

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import LineString, Polygon, shape
from shapely.ops import unary_union

from common import DATA, TEX, XMAX, XMIN, YMAX, YMIN, a_blocks

DETAIL_RES = 0.7  # metres per pixel of ground_detail.png

d = json.load(open(DATA / "campus.json"))
pk = json.load(open(DATA / "parking.json"))
campus = Polygon(d["campus"])
buildings = unary_union([Polygon(b["outer"]).buffer(0) for b in d["buildings"]])
asphalt = shape(d["ground"]["asphalt"])
lots = unary_union([Polygon(l["outer"]).buffer(0) for l in pk["lots"]])
pitches = unary_union([Polygon(p["outer"]).buffer(0) for p in d["pitches"]])
paved = unary_union([shape(d["ground"]["paving"]), shape(d["ground"]["concrete"])])
islands = unary_union([LineString([i["a"], i["b"]]).buffer(i["w"] / 2, quad_segs=4) for i in pk["islands"]]) \
    if pk["islands"] else Polygon()


def polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]


def rings(p):
    r = lambda c: [[round(x, 2), round(y, 2)] for x, y in list(c.coords)[:-1]]
    return [r(p.exterior)] + [r(h) for h in p.interiors]


# ------------------------------------------------------------------ raised walkways
walk = (paved.intersection(campus.buffer(1.0))
        .difference(buildings.buffer(0.2))
        .difference(asphalt.buffer(0.15))
        .difference(lots)
        .difference(pitches))
walk = walk.buffer(0.1, join_style=2).buffer(-0.1, join_style=2).simplify(0.1)
walk_polys = [p for p in polys(walk) if p.area > 4.0]
isl_polys = [p.simplify(0.05) for p in polys(islands)]

# ------------------------------------------------------------------ plazas around the A blocks
aprons = []
for k in a_blocks(d["buildings"]).values():
    (x0, y0), (ux, uy), (nx, ny), L, Wd = k["p0"], k["u"], k["n"], k["L"], k["W"]
    P = lambda s, t: (x0 + ux * s + nx * t, y0 + uy * s + ny * t)  # t > 0: out of the corridor side
    aprons.append(Polygon([P(-3, 14), P(L + 3, 14), P(L + 3, -Wd - 3), P(-3, -Wd - 3)]))
plazas = (unary_union(aprons).intersection(campus)
          .difference(buildings.buffer(0.2)).difference(asphalt.buffer(0.3))
          .difference(lots.buffer(0.5)).difference(pitches).difference(walk))
print(f"walkways: {len(walk_polys)} pieces, {sum(p.area for p in walk_polys):,.0f} m2 | "
      f"islands: {len(isl_polys)}")

# ------------------------------------------------------------------ detail map
W, H = round((XMAX - XMIN) / DETAIL_RES), round((YMAX - YMIN) / DETAIL_RES)


def px(x, y):
    return ((x - XMIN) / DETAIL_RES, (YMAX - y) / DETAIL_RES)


def raster(geom, blur=0.0):
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for p in polys(geom):
        dr.polygon([px(x, y) for x, y in p.exterior.coords], fill=255)
        for h in p.interiors:
            dr.polygon([px(x, y) for x, y in h.coords], fill=0)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(im).astype(np.float32) / 255.0


lot_mask = raster(lots.difference(islands.buffer(0.3)), 0.6)
hard = unary_union([paved, asphalt, buildings.buffer(0.3), lots, pitches, walk])
soft = raster(campus.difference(hard)) + raster(shape(d["ground"]["grass"]).difference(hard).difference(campus))
soft = np.clip(soft, 0, 1)

sat = Image.open(TEX / "satellite.jpg").convert("RGB").resize((W, H), Image.BOX)
rgb = np.asarray(sat).astype(np.float32) / 255.0
r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
lum = 0.2126 * r + 0.7152 * g + 0.0722 * b


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


green = smooth(-0.01, 0.05, g - np.maximum(r, b))
bare = smooth(0.58, 0.72, lum) * (1 - green)
# a lawn worth keeping inside a plaza: clearly green and yellow in CIELAB, not grey pavers
lab = np.ascontiguousarray(np.asarray(sat.filter(ImageFilter.GaussianBlur(1.2)).convert("LAB")))
a_star, b_star = (lab[..., i].view(np.int8).astype(np.float32) for i in (1, 2))  # PIL stores a*, b* as int8
lawn = smooth(10, 16, -a_star) * smooth(10, 16, b_star)
# lit, colourless ground in the photo (full resolution, then 0.7 m cells)
full = cv2.cvtColor(cv2.GaussianBlur(cv2.imread(str(TEX / "satellite.jpg")), (0, 0), 1.5), cv2.COLOR_BGR2LAB).astype(np.float32)
grey = ((full[..., 2] - 128 < 11) & (full[..., 1] - 128 > -11) & (full[..., 0] > 60)).astype(np.float32)
grey = (cv2.resize(grey, (W, H), interpolation=cv2.INTER_AREA) > 0.5).astype(np.uint8)
disc = lambda m: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(m / DETAIL_RES) | 1,) * 2)
grey = cv2.morphologyEx(cv2.morphologyEx(grey, cv2.MORPH_OPEN, disc(1.5)), cv2.MORPH_CLOSE, disc(5.0))
in_campus = raster(campus.difference(hard))
plaza = np.clip(raster(plazas) + grey, 0, 1) * in_campus * (1 - lawn)
plaza = (cv2.morphologyEx((plaza > 0.5).astype(np.uint8), cv2.MORPH_OPEN, disc(2.0)))
cnts, _ = cv2.findContours(plaza, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
plaza_polys = []
for c in cnts:
    if len(c) >= 4:
        q = Polygon([(XMIN + (x + 0.5) * DETAIL_RES, YMAX - (y + 0.5) * DETAIL_RES) for x, y in c[:, 0]]).buffer(0)
        if q.area > 8:
            plaza_polys += polys(q.simplify(0.5))
plaza = cv2.GaussianBlur(plaza.astype(np.float32), (0, 0), 0.6)
g3 = json.load(open(DATA / "ground3d.json"))
g3["plazas"] = [rings(p) for p in plaza_polys]
json.dump(g3, open(DATA / "ground3d.json", "w"), separators=(",", ":"))
print(f"plazas: {len(plaza_polys)} pieces, {np.sum(plaza > 0.5) * DETAIL_RES ** 2:,.0f} m2")
density = np.clip(0.38 + 0.62 * green - 1.0 * bare, 0, 1) * soft * (1 - plaza)
density = np.asarray(Image.fromarray((density * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)))
out = np.dstack([(lot_mask * 255).astype(np.uint8), density, (green * 255).astype(np.uint8),
                 (255 - 127 * plaza).astype(np.uint8)])
Image.fromarray(out, "RGBA").save(TEX / "ground_detail.png", optimize=True)
print(f"ground_detail.png {W}x{H} | grass on {np.mean(density > 40) * (XMAX - XMIN) * (YMAX - YMIN):,.0f} m2")
