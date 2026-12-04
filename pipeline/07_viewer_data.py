"""Slim data for the web viewer: data/viewer.json, a minimap image and the
average brightness of each ground texture (the shader uses it to keep the
satellite colours while adding close-up grain), plus the parked cars and the
brightness of bare parking asphalt in the photo."""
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
paths = [dict(w=r["width"], p=r["pts"]) for r in d["roads"] if r["on_campus"] and r["mat"] == "paving"]

pk = json.load(open(DATA / "parking.json"))
MODEL_INDEX = {"sedan": 0, "hatch": 1, "suv": 2}
cars = [[c["x"], c["y"], c["h"], MODEL_INDEX[c["m"]], int(c["c"][1:], 16)] for c in pk["cars"]]

out = dict(bounds=d["bounds"], campus=d["campus"], buildings=buildings, fence=d["fence"],
           paths=paths, labels=d["labels"], groundLum=stats, cars=cars)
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
      "| ground luminance", stats)
