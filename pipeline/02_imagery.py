"""Satellite ground image and material masks for the ground shader.

textures/satellite.jpg  Esri World Imagery mosaic cropped to the model extent
textures/splat_a.png    R asphalt, G paving (adoquín), B grass
textures/splat_b.png    R concrete, G sports turf, B building footprints
"""
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import Polygon, shape

from common import DATA, TEX, XMAX, XMIN, YMAX, YMIN, bounds_latlon

Image.MAX_IMAGE_PIXELS = None
Z = 19
SAT_RES = 0.28    # metres per pixel of satellite.jpg
SPLAT_RES = 0.35  # metres per pixel of the masks
CACHE = Path(os.environ.get("TILE_CACHE", "/tmp/fes_tiles")) / str(Z)
CACHE.mkdir(parents=True, exist_ok=True)


def merc(lat, lon, z=Z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def satellite():
    s, w, n, e = bounds_latlon()
    x0, y0 = merc(n, w)
    x1, y1 = merc(s, e)
    tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
    mosaic = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    total = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
    done = 0
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            p = CACHE / f"{tx}_{ty}.jpg"
            if not p.exists():
                url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{Z}/{ty}/{tx}"
                req = urllib.request.Request(url, headers={"User-Agent": "fes-3d-pipeline/1.0"})
                for attempt in range(4):
                    try:
                        p.write_bytes(urllib.request.urlopen(req, timeout=30).read())
                        break
                    except Exception as ex:  # noqa: BLE001
                        time.sleep(2 * (attempt + 1))
                time.sleep(0.05)
            mosaic.paste(Image.open(p).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
            done += 1
    print(f"satellite tiles: {done}/{total}")
    box = ((x0 - tx0) * 256, (y0 - ty0) * 256, (x1 - tx0) * 256, (y1 - ty0) * 256)
    W = round((XMAX - XMIN) / SAT_RES)
    H = round((YMAX - YMIN) / SAT_RES)
    img = mosaic.resize((W, H), Image.LANCZOS, box=box)
    img.save(TEX / "satellite.jpg", quality=86, optimize=True, progressive=True)
    print("satellite.jpg", img.size)
    return img


def to_px(x, y, res):
    return ((x - XMIN) / res, (YMAX - y) / res)


def draw_geom(draw, geom, res, value=255):
    polys = getattr(geom, "geoms", [geom])
    for p in polys:
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        draw.polygon([to_px(x, y, res) for x, y in p.exterior.coords], fill=value)
        for h in p.interiors:
            draw.polygon([to_px(x, y, res) for x, y in h.coords], fill=0)


def masks(sat):
    data = json.load(open(DATA / "campus.json"))
    W = round((XMAX - XMIN) / SPLAT_RES)
    H = round((YMAX - YMIN) / SPLAT_RES)
    # One label map with draw order = priority, then split into soft channels.
    lab = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(lab)
    LBL = {"asphalt": 1, "paving": 2, "grass": 3, "concrete": 4, "turf": 5}
    for kind in ["grass", "asphalt", "concrete"]:
        g = shape(data["ground"][kind])
        draw_geom(d, g, SPLAT_RES, LBL[kind])
    # Sports pitches: decide turf / concrete / leave-satellite from their colour in the image.
    sat_np = np.asarray(sat).astype(np.float32)
    for p in data["pitches"]:
        poly = Polygon(p["outer"])
        mask = Image.new("L", sat.size, 0)
        ImageDraw.Draw(mask).polygon([to_px(x, y, SAT_RES) for x, y in poly.exterior.coords], fill=1)
        m = np.asarray(mask).astype(bool)
        r, g, b = (sat_np[..., i][m].mean() for i in range(3))
        if p["sport"] in ("basketball", "volleyball", "tennis") or p["surface"] in ("concrete", "asphalt"):
            kind = "concrete"
        elif g > r * 1.08 and g > b * 1.15:
            kind = "turf"
        else:
            kind = None  # dirt fields: the satellite colour already looks right
        p["material"] = kind or "dirt"
        if kind:
            draw_geom(d, poly, SPLAT_RES, LBL[kind])
    draw_geom(d, shape(data["ground"]["paving"]), SPLAT_RES, LBL["paving"])
    lab_np = np.asarray(lab)
    bmask = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(bmask)
    for b in data["buildings"]:
        bd.polygon([to_px(x, y, SPLAT_RES) for x, y in b["outer"]], fill=255)

    def ch(v):
        return Image.fromarray(((lab_np == v) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9))

    Image.merge("RGB", (ch(1), ch(2), ch(3))).save(TEX / "splat_a.png", optimize=True)
    Image.merge("RGB", (ch(4), ch(5), bmask.filter(ImageFilter.GaussianBlur(1.2)))).save(TEX / "splat_b.png", optimize=True)
    json.dump(data, open(DATA / "campus.json", "w"))
    print("splat maps", (W, H), "pitches:", [p["material"] for p in data["pitches"]])


if __name__ == "__main__":
    sat = Image.open(TEX / "satellite.jpg") if "--skip-download" in sys.argv else satellite()
    masks(sat)
