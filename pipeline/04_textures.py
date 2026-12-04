"""Textures: CC0 materials from Poly Haven plus facade, fence and foliage
textures drawn here to match the campus photos (grey ribbed concrete,
horizontal window bands, blue planters with a yellow edge)."""
import json
import math
import random
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from common import TEX

random.seed(3)
rng = np.random.default_rng(3)
UA = {"User-Agent": "fes-3d-pipeline/1.0"}

# ------------------------------------------------------------- Poly Haven (CC0)
POLYHAVEN = {
    "asphalt": "asphalt_07",
    "paving": "herringbone_pavement_04",
    "grass": "leafy_grass",
    "concrete": "concrete_floor_01",
    "dirt": "grass_path_2",
    "wallbase": "concrete_wall_008",
    "bark": "bark_platanus",
}


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()


meta = {}
for key, pid in POLYHAVEN.items():
    files = json.loads(fetch(f"https://api.polyhaven.com/files/{pid}"))
    for kind, suffix in (("Diffuse", "diff"), ("nor_gl", "nor")):
        url = files[kind]["1k"]["jpg"]["url"]
        out = TEX / "src" / f"{key}_{suffix}.jpg"
        out.parent.mkdir(exist_ok=True)
        if not out.exists():
            out.write_bytes(fetch(url))
    info = json.loads(fetch(f"https://api.polyhaven.com/info/{pid}"))
    meta[key] = dict(id=pid, size_m=round(info["dimensions"][0] / 1000, 2))
    print("polyhaven", key, pid, meta[key]["size_m"], "m")

# ground textures go straight to the web folder
for key in ("asphalt", "paving", "grass", "concrete", "dirt"):
    for sfx in ("diff", "nor"):
        Image.open(TEX / "src" / f"{key}_{sfx}.jpg").convert("RGB").save(TEX / f"ground_{key}_{sfx}.jpg", quality=85)


def save(img, name, **kw):
    img.save(TEX / name, **kw)
    print("wrote", name, img.size)


def height_to_normal(h, strength):
    """h: float array 0..1 -> OpenGL tangent-space normal map image."""
    gy, gx = np.gradient(h)
    nx, ny, nz = -gx * strength, gy * strength, np.ones_like(h)
    n = np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx / n, ny / n, nz / n], -1) * 0.5 + 0.5
    return Image.fromarray((rgb * 255).astype(np.uint8))


# ------------------------------------------------------------- ribbed concrete wall
# One tile = 2 m x 2 m. Vertical ribs every 10 cm like the panels in the photos.
S = 1024
PX_M = S / 2.0
base = Image.open(TEX / "src" / "wallbase_diff.jpg").convert("L").resize((S, S))
b = np.asarray(base).astype(np.float32) / 255.0
b = (b - b.mean()) * 0.6 + 0.62
x = np.arange(S) / PX_M  # metres
phase = (x % 0.10) / 0.10
profile = np.clip(np.minimum(phase, 1 - phase) * 6, 0, 1)  # 0 in groove, 1 on rib face
rib = np.tile(profile, (S, 1))
ao = 0.78 + 0.22 * rib
for color_name, tint in (("grey", (0.93, 0.93, 0.95)), ("tan", (1.06, 0.88, 0.76))):
    rgb = np.stack([b * ao * t for t in tint], -1)
    save(Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)), f"wall_ribbed_{color_name}.jpg", quality=86)
save(height_to_normal(rib * 0.6 + b * 0.1, 22), "wall_ribbed_nor.jpg", quality=90)

# smooth concrete for slabs, parapets and canopies
smooth = np.stack([b * 0.97] * 3, -1)
save(Image.fromarray((np.clip(smooth, 0, 1) * 255).astype(np.uint8)), "concrete_smooth.jpg", quality=85)

# ------------------------------------------------------------- window band
# One tile = 4.8 m wide (four 1.2 m panes) x 1.8 m tall (sill to head).
WW, WH = 1024, 384
yy = np.linspace(0, 1, WH)[:, None]
sky = np.array([0.55, 0.62, 0.70]) * (1 - yy) ** 1.4 + np.array([0.13, 0.16, 0.20]) * (1 - (1 - yy) ** 1.4)
px = np.broadcast_to(sky[:, None, :], (WH, WW, 3)).astype(np.float32).copy()
pane_w = WW // 4
for i in range(4):
    x0 = i * pane_w
    # interior variation: some panes show blinds, some darker rooms
    kind = [0, 1, 0, 2][i]
    if kind == 1:
        blind_h = int(WH * random.uniform(0.35, 0.6))
        px[:blind_h, x0:x0 + pane_w] = px[:blind_h, x0:x0 + pane_w] * 0.35 + np.array([0.72, 0.70, 0.64]) * 0.65
        for yb in range(0, blind_h, 6):
            px[yb, x0:x0 + pane_w] *= 0.85
    elif kind == 2:
        px[:, x0:x0 + pane_w] *= 0.75
    # diagonal reflection streak
    for k in range(60):
        xs = x0 + int(pane_w * 0.15) + k
        if xs < x0 + pane_w:
            px[:, xs] = px[:, xs] * 0.92 + 0.08
img = Image.fromarray((np.clip(px, 0, 1) * 255).astype(np.uint8))
d = ImageDraw.Draw(img)
FRAME = (168, 170, 172)
fw = 9
for i in range(5):
    xm = i * pane_w
    d.rectangle([xm - fw, 0, xm + fw, WH], fill=FRAME)
d.rectangle([0, 0, WW, fw * 2], fill=FRAME)
d.rectangle([0, WH - fw * 2, WW, WH], fill=FRAME)
ty = int(WH * 0.32)  # transom with top-hung vents
d.rectangle([0, ty - 5, WW, ty + 5], fill=FRAME)
for i in range(4):
    xm = i * pane_w + pane_w // 2
    d.rectangle([xm - 4, ty, xm + 4, WH], fill=FRAME)
save(img, "window_band.jpg", quality=88)

# ------------------------------------------------------------- door (2.4 m x 2.6 m)
DW, DH = 512, 560
door = Image.new("RGB", (DW, DH), (40, 46, 52))
dd = ImageDraw.Draw(door)
for i in range(DH):
    t = i / DH
    dd.line([(0, i), (DW, i)], fill=(int(70 - 30 * t), int(80 - 32 * t), int(92 - 34 * t)))
dd.rectangle([0, 0, DW, 22], fill=FRAME)
dd.rectangle([0, 0, 22, DH], fill=FRAME)
dd.rectangle([DW - 22, 0, DW, DH], fill=FRAME)
dd.rectangle([DW // 2 - 10, 0, DW // 2 + 10, DH], fill=FRAME)
dd.rectangle([0, int(DH * 0.22), DW, int(DH * 0.22) + 14], fill=FRAME)
dd.rectangle([0, DH - 30, DW, DH], fill=(120, 122, 125))
for xh in (DW // 2 - 40, DW // 2 + 28):
    dd.rectangle([xh, int(DH * 0.5), xh + 12, int(DH * 0.62)], fill=(200, 200, 205))
save(door, "door.jpg", quality=88)

# ------------------------------------------------------------- perimeter fence (bars, alpha)
FWp, FHp = 256, 512  # 1 m wide x 2.4 m tall
fence = Image.new("RGBA", (FWp, FHp), (0, 0, 0, 0))
fd = ImageDraw.Draw(fence)
BAR = (52, 58, 56, 255)
for i in range(8):
    xb = int((i + 0.5) * FWp / 8)
    fd.rectangle([xb - 3, 0, xb + 3, FHp], fill=BAR)
    fd.polygon([(xb - 7, 10), (xb + 7, 10), (xb, 0)], fill=BAR)
for yr in (int(FHp * 0.08), int(FHp * 0.93)):
    fd.rectangle([0, yr - 6, FWp, yr + 6], fill=BAR)
save(fence, "fence_bars.png", optimize=True)

# ------------------------------------------------------------- planter (blue with yellow edge)
pl = Image.new("RGB", (256, 128), (24, 44, 112))
pd = ImageDraw.Draw(pl)
pd.rectangle([0, 0, 256, 16], fill=(226, 172, 30))
save(pl, "planter.jpg", quality=88)


# ------------------------------------------------------------- foliage cards (alpha)
def foliage(name, palette, leaf_len, leaf_w, count, needle=False, blossom=None):
    N = 512
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    lay = ImageDraw.Draw(im)
    cx = cy = N / 2
    # branches first
    for _ in range(7):
        a = random.uniform(0, 2 * math.pi)
        r = random.uniform(0.25, 0.45) * N
        lay.line([(cx, cy), (cx + math.cos(a) * r, cy + math.sin(a) * r)], fill=(70, 55, 40, 255), width=4)
    for _ in range(count):
        # denser toward the centre, ragged outline
        rr = (random.random() ** 0.65) * N * 0.47
        a = random.uniform(0, 2 * math.pi)
        x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr
        ang = random.uniform(0, math.pi)
        shade = 0.55 + 0.45 * (1 - y / N) * random.uniform(0.7, 1.1)
        if blossom and random.random() < blossom[1]:
            col = blossom[0]
        else:
            col = random.choice(palette)
        col = tuple(int(min(255, c * shade)) for c in col) + (255,)
        if needle:
            for k in range(5):
                a2 = ang + random.uniform(-0.5, 0.5)
                lay.line([(x, y), (x + math.cos(a2) * leaf_len, y + math.sin(a2) * leaf_len)], fill=col, width=2)
        else:
            dx, dy = math.cos(ang) * leaf_len / 2, math.sin(ang) * leaf_len / 2
            nx, ny = -math.sin(ang) * leaf_w / 2, math.cos(ang) * leaf_w / 2
            lay.polygon([(x - dx, y - dy), (x + nx, y + ny), (x + dx, y + dy), (x - nx, y - ny)], fill=col)
    save(im, f"leaves_{name}.png", optimize=True)


foliage("broad", [(64, 104, 46), (82, 122, 52), (52, 88, 40), (96, 132, 60)], 26, 13, 2600)
foliage("conifer", [(38, 64, 38), (48, 78, 44), (34, 56, 34)], 22, 2, 1500, needle=True)
foliage("jacaranda", [(70, 104, 50), (60, 92, 44)], 18, 9, 2600, blossom=((146, 124, 190), 0.3))

# bark with the whitewashed base typical of Mexican campuses (bottom 9 %)
bark = Image.open(TEX / "src" / "bark_diff.jpg").convert("RGB").resize((256, 1024))
bd = np.asarray(bark).astype(np.float32)
white = np.full_like(bd, 228)
white = white * (0.85 + 0.15 * bd / 255.0)
cut = int(1024 * 0.91)
bd[cut:] = white[cut:]
save(Image.fromarray(bd.astype(np.uint8)), "bark.jpg", quality=85)

json.dump(meta, open(TEX / "polyhaven.json", "w"), indent=1)
