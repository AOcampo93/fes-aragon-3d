"""Ground that is built instead of painted.

data/ground3d.json        raised walkways (andadores) and parking islands as polygons,
                          extruded in Blender by 05_blender_build.py
textures/ground_detail.png R  parking lot asphalt (the viewer drops the photo there:
                              its painted lines and parked cars are now real geometry)
                          G  grass density for the 3D grass, from the photo
                          B  how green that grass is (0 = dry straw, 1 = green)

Walkways are every paved area from OpenStreetMap inside the campus (footways buffered
to their width, plazas, concrete) minus buildings, roads, parking lots and pitches.
Grass grows on the unpaved ground of the campus and on mapped parks outside it:
dense and green where the photo is green, sparse and straw coloured where it is dry,
and not at all on bright bare soil such as worn shortcuts.
"""
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import LineString, Polygon, shape
from shapely.ops import unary_union

from common import DATA, TEX, XMAX, XMIN, YMAX, YMIN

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
json.dump(dict(walk=[rings(p) for p in walk_polys], islands=[rings(p) for p in isl_polys]),
          open(DATA / "ground3d.json", "w"), separators=(",", ":"))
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
density = np.clip(0.38 + 0.62 * green - 1.0 * bare, 0, 1) * soft
density = np.asarray(Image.fromarray((density * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)))
out = np.dstack([(lot_mask * 255).astype(np.uint8), density, (green * 255).astype(np.uint8)])
Image.fromarray(out, "RGB").save(TEX / "ground_detail.png", optimize=True)
print(f"ground_detail.png {W}x{H} | grass on {np.mean(density > 40) * (XMAX - XMIN) * (YMAX - YMIN):,.0f} m2")
