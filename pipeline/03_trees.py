"""Find individual trees in the Meta / WRI 1 m global canopy height map (CC BY 4.0)
and write data/trees.json as [x, y, height, crown_radius, species] rows."""
import json
import math
import random

import numpy as np
import rasterio
from rasterio.warp import transform_bounds, transform
from rasterio.windows import from_bounds
from shapely.geometry import Point, Polygon
from shapely.prepared import prep
from shapely.ops import unary_union

from common import DATA, XMAX, XMIN, YMAX, YMIN, bounds_latlon, to_xy

URL = ("/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/"
       "alsgedi_global_v6_float/chm/023310033.tif")
MIN_H = 3.0   # metres
RADIUS = 3    # pixels for the local-maximum test (about 3.5 m)

random.seed(11)
s, w, n, e = bounds_latlon(10)
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
    with rasterio.open(URL) as src:
        b = transform_bounds("EPSG:4326", src.crs, w, s, e, n)
        win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
        chm = src.read(1, window=win).astype(np.float32)
        tr = src.window_transform(win)
        crs = src.crs
print("canopy window", chm.shape, "max height", chm.max())

# local maxima: pixel equals the max of its (2R+1)^2 neighbourhood
pad = np.pad(chm, RADIUS, mode="constant")
mx = np.zeros_like(chm)
for dy in range(-RADIUS, RADIUS + 1):
    for dx in range(-RADIUS, RADIUS + 1):
        if dx * dx + dy * dy > RADIUS * RADIUS + 1:
            continue
        sl = pad[RADIUS + dy: RADIUS + dy + chm.shape[0], RADIUS + dx: RADIUS + dx + chm.shape[1]]
        mx = np.maximum(mx, sl)
peaks = np.argwhere((chm >= MIN_H) & (chm >= mx))

# crown extent: fraction of neighbouring pixels that are canopy (>= 40% of the peak height)
def crown_radius(r, c, h):
    r0, r1 = max(r - 5, 0), min(r + 6, chm.shape[0])
    c0, c1 = max(c - 5, 0), min(c + 6, chm.shape[1])
    area = (chm[r0:r1, c0:c1] >= 0.4 * h).sum() * abs(tr.a * tr.e) * 0.9  # m², mercator -> ground
    return max(1.4, min(6.0, math.sqrt(area / math.pi)))

data = json.load(open(DATA / "campus.json"))
blds = prep(unary_union([Polygon(bd["outer"]).buffer(-0.8) for bd in data["buildings"]]))
campus = prep(Polygon(data["campus"]))

xs, ys = rasterio.transform.xy(tr, peaks[:, 0], peaks[:, 1])
lons, lats = transform(crs, "EPSG:4326", xs, ys)
trees = []
seen = set()
for (r, c), lat, lon in zip(peaks, lats, lons):
    x, y = to_xy(lat, lon)
    if not (XMIN < x < XMAX and YMIN < y < YMAX):
        continue
    key = (round(x / 1.5), round(y / 1.5))  # merge plateau duplicates
    if key in seen:
        continue
    seen.add(key)
    p = Point(x, y)
    if blds.contains(p):
        continue
    h = float(chm[r, c])
    rad = crown_radius(r, c, h)
    # species: tall and slender crowns read as casuarina/pine, the rest as broadleaf (fresno, jacaranda)
    slender = rad < 0.33 * h
    if h >= 8 and (slender or random.random() < 0.35):
        sp = 0  # conifer-like
    elif random.random() < 0.07:
        sp = 2  # jacaranda
    else:
        sp = 1  # broadleaf
    x += random.uniform(-0.4, 0.4)
    y += random.uniform(-0.4, 0.4)
    h = h + random.uniform(0.5, 2.0)  # canopy maps tend to underestimate tree tops
    trees.append([round(x, 2), round(y, 2), round(h, 2), round(rad, 2), sp])

on_campus = sum(campus.contains(Point(t[0], t[1])) for t in trees)
json.dump(dict(attribution="Meta & World Resources Institute, High Resolution Canopy Height Maps (CC BY 4.0)",
               columns=["x", "y", "height", "crown_radius", "species"], trees=trees),
          open(DATA / "trees.json", "w"))
print(f"trees: {len(trees)} total, {on_campus} inside the campus; species counts:",
      {s: sum(t[4] == s for t in trees) for s in (0, 1, 2)})
