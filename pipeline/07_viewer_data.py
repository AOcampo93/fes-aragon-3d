"""Slim data for the web viewer: data/viewer.json, a minimap image and the
average brightness of each ground texture (the shader uses it to keep the
satellite colours while adding close-up grain), plus the parked cars and the
brightness of bare parking asphalt in the photo; the street furniture of
03d_details.py (one list per model, for instancing) and what the walker bumps into:
the A blocks without their open corridor, its columns and stairs, planters and the
monument."""
import json

import numpy as np
from PIL import Image

from common import DATA, TEX

d = json.load(open(DATA / "campus.json"))


def lin_lum(path):
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255.0
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return float((a @ np.array([0.2126, 0.7152, 0.0722])).mean())


stats = {k: round(lin_lum(TEX / f"ground_{k}_diff.jpg"), 4) for k in ("asphalt", "paving", "grass", "concrete", "dirt")}
stats["satellite"] = round(lin_lum(TEX / "satellite.jpg"), 4)

# typical brightness of the lot asphalt in the photo (dark pixels inside the lots only)
sat_small = Image.open(TEX / "satellite.jpg").convert("RGB")
detail = Image.open(TEX / "ground_detail.png")
sat_small = sat_small.resize(detail.size, Image.BOX)
a = np.asarray(sat_small).astype(np.float32) / 255.0
a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
lum = a @ np.array([0.2126, 0.7152, 0.0722])
lot = np.asarray(detail)[..., 0] > 200
stats["lot"] = round(float(np.median(lum[lot & (lum < 0.2)])), 4)

buildings = [dict(n=b["name"], s=1 if b["style"] == "campus" else 0, h=b["height"],
                  o=b["outer"], k=b["holes"]) for b in d["buildings"]]

# ------------------------------------------------------------------ campus details
det = json.load(open(DATA / "details.json"))
CORRIDOR = 2.3  # depth of the open corridor of an A block (05_blender_build.py)
walls = []      # collision polygons that are not building footprints
for b, src in zip(buildings, d["buildings"]):
    k = det["blocks"].get(str(src["id"]))
    if not k:
        continue
    (x0, y0), (ux, uy), (nx, ny), L, W = k["p0"], k["u"], k["n"], k["L"], k["W"]
    Q = lambda s, t: [round(x0 + ux * s - nx * t, 2), round(y0 + uy * s - ny * t, 2)]
    box = lambda s0, s1, t0, t1: [Q(s0, t0), Q(s1, t0), Q(s1, t1), Q(s0, t1)]
    b["c"] = box(0, L, CORRIDOR - 0.1, W + 0.6)  # the walker can enter the corridor
    n_bays = max(4, round(L / 7.2))
    for i in range(n_bays + 1):
        c = min(max(i * L / n_bays - 0.225, 0.0), L - 0.45)
        walls.append(box(c, c + 0.45, 0, 0.5))
    sa, sb = (-2.65, -0.15) if k["stair"] == 0 else (L + 0.15, L + 2.65)  # two lanes of the switchback
    walls.append(box(sa, sb, 0.3, CORRIDOR + 1.2 + 10 * 0.28 + 1.2))      # floor landing to half landing
props = dict(lamp=det["lamps"], bench=det["benches"], recycling=det["bins"],
             chess_table=det["tables"], sign_post=det["signs"])
planters = [[p["x"], p["y"], p["h"], p["w"], p["d"], p["z"]] for p in det["planters"]]
rng = np.random.default_rng(3)
shrubs = []  # [x, y, z, crown radius, height] on the soil of every planter
for x, y, h, w, dd, z in planters:
    n = int(np.clip(round(w * dd / 3.5), 1, 6))
    c, sn = np.cos(h), np.sin(h)
    for _ in range(n):
        a, e = rng.uniform(-0.5, 0.5) * (w - 1.0), rng.uniform(-0.5, 0.5) * (dd - 1.0)
        shrubs.append([round(x + c * a - sn * e, 2), round(y + sn * a + c * e, 2), round(z + 0.42, 2),
                       round(rng.uniform(0.45, 0.8), 2), round(rng.uniform(0.7, 1.4), 2)])
mo = det["monument"]
details = dict(props=props, planters=planters, shrubs=shrubs, walls=walls,
               monument=[mo["x"], mo["y"], mo["r"]] if mo else None)
paths = [dict(w=r["width"], p=r["pts"]) for r in d["roads"] if r["on_campus"] and r["mat"] == "paving"]

pk = json.load(open(DATA / "parking.json"))
MODEL_INDEX = {"sedan": 0, "hatch": 1, "suv": 2}
cars = [[c["x"], c["y"], c["h"], MODEL_INDEX[c["m"]], int(c["c"][1:], 16)] for c in pk["cars"]]

out = dict(bounds=d["bounds"], campus=d["campus"], buildings=buildings, fence=d["fence"],
           paths=paths, labels=d["labels"], groundLum=stats, cars=cars, details=details)
json.dump(out, open(DATA / "viewer.json", "w"), separators=(",", ":"))

# glTF as plain JSON with the binary chunk embedded, for hosts that do not serve .glb files
import base64
import struct

from common import MODELS

for name in ("city", "assets"):
    raw = (MODELS / f"{name}.glb").read_bytes()
    magic, _version, _length = struct.unpack_from("<4sII", raw, 0)
    assert magic == b"glTF"
    off, gltf, binchunk = 12, None, b""
    while off < len(raw):
        clen, ctype = struct.unpack_from("<II", raw, off)
        chunk = raw[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk)
        elif ctype == 0x004E4942:
            binchunk = chunk
        off += 8 + clen
    gltf["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(binchunk).decode()
    (MODELS / f"{name}.json").write_text(json.dumps(gltf, separators=(",", ":")))
    print(f"models/{name}.json", round((MODELS / f'{name}.json').stat().st_size / 1e6, 2), "MB")

sat = Image.open(TEX / "satellite.jpg")
sat.resize((640, 480), Image.LANCZOS).save(TEX / "satellite_small.jpg", quality=82)
print("viewer.json", round((DATA / "viewer.json").stat().st_size / 1e3), "KB | cars", len(cars),
      "| ground luminance", stats, "| props", {k: len(v) for k, v in props.items()},
      "| shrubs", len(shrubs), "| walls", len(walls))
