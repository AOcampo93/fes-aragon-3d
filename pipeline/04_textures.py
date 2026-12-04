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

# ============================================================= campus details (step 03d)
# Drawn from Google Maps photos of the campus (the photos are only a reference).
from PIL import ImageFont  # noqa: E402

drng = np.random.default_rng(11)

# ------------------------------------------------------------- diagonal board-marked concrete
# End walls of the A blocks: square panels of boards laid at 45 degrees, each panel the
# mirror of its neighbour so the grooves meet in chevrons. One tile = one 4 m panel.
S = 1024
yy, xx = np.mgrid[0:S, 0:S] / (S / 4.0)  # metres
u = (xx + yy) / math.sqrt(2)  # across the boards
board = np.floor(u / 0.142)
phase = (u % 0.142) / 0.142
groove = np.clip(np.minimum(phase, 1 - phase) * 9, 0, 1)
tone = (np.sin(board * 12.9898) * 43758.5453) % 1.0  # each board a slightly different shade
grain = np.asarray(Image.fromarray((drng.random((S // 8, S // 8)) * 255).astype(np.uint8)).resize((S, S), Image.BICUBIC)) / 255.0
streak = np.asarray(Image.fromarray((drng.random((8, S // 16)) * 255).astype(np.uint8)).resize((S, S), Image.BICUBIC)) / 255.0
v = 0.70 + 0.05 * (tone - 0.5) + 0.06 * (grain - 0.5) - 0.07 * np.clip(streak - 0.55, 0, 1) * 3
v *= 0.62 + 0.38 * groove
rgb = np.stack([v * 0.98, v * 0.99, v * 1.01], -1)
save(Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)), "wall_diagonal.jpg", quality=86)
save(height_to_normal(groove * 0.7 + grain * 0.05, 18), "wall_diagonal_nor.jpg", quality=90)

# ------------------------------------------------------------- painted concrete (corridors, parapets)
paint = np.asarray(Image.open(TEX / "concrete_smooth.jpg").convert("L")).astype(np.float32) / 255.0
paint = 0.80 + (paint - paint.mean()) * 0.35
save(Image.fromarray((np.clip(np.stack([paint * 0.99, paint, paint * 1.0], -1), 0, 1) * 255).astype(np.uint8)),
     "concrete_paint.jpg", quality=85)

# ------------------------------------------------------------- blue steel door (1 m x 2.2 m)
db = Image.new("RGB", (256, 560), (28, 46, 120))
dbd = ImageDraw.Draw(db)
for i in range(560):
    s_ = 1.0 - 0.15 * i / 560
    dbd.line([(0, i), (256, i)], fill=(int(30 * s_), int(50 * s_), int(128 * s_)))
dbd.rectangle([0, 0, 255, 559], outline=(18, 28, 70), width=10)
for y0 in (60, 300):
    dbd.rectangle([34, y0, 222, y0 + 200], outline=(22, 36, 95), width=6)
dbd.rectangle([200, 270, 214, 330], fill=(190, 190, 196))
save(db, "door_blue.jpg", quality=88)

# ------------------------------------------------------------- block names (A1..A12), 4 x 3 atlas
font = ImageFont.load_default(size=150)
atlas = Image.new("RGB", (1024, 768), (196, 196, 192))
for i in range(12):
    cell = Image.new("RGB", (256, 256), (200, 200, 196))
    cd = ImageDraw.Draw(cell)
    cd.rectangle([0, 0, 255, 255], outline=(150, 150, 146), width=6)
    text = f"A{i + 1}"
    l, t, r, b_ = cd.textbbox((0, 0), text, font=font, stroke_width=7)
    txt = Image.new("L", (r - l + 40, b_ - t + 20), 0)
    ImageDraw.Draw(txt).text((20 - l, 10 - t), text, font=font, fill=255, stroke_width=7, stroke_fill=255)
    txt = txt.transform(txt.size, Image.AFFINE, (1, 0.22, -0.11 * txt.size[1], 0, 1, 0), Image.BICUBIC)  # italic
    scale = min(220 / txt.size[0], 150 / txt.size[1])
    txt = txt.resize((int(txt.size[0] * scale), int(txt.size[1] * scale)), Image.LANCZOS)
    blue = Image.new("RGB", txt.size, (40, 78, 170))
    cell.paste(blue, ((256 - txt.size[0]) // 2, (256 - txt.size[1]) // 2), txt)
    atlas.paste(cell, ((i % 4) * 256, (i // 4) * 256))
save(atlas, "a_signs.jpg", quality=90)

# ------------------------------------------------------------- direction sign plates, 4 rows
plates = Image.new("RGB", (512, 512), (244, 244, 240))
pdr = ImageDraw.Draw(plates)
for row, ang in enumerate((90, 135, 45, 0)):
    y0 = row * 128
    pdr.rectangle([0, y0, 511, y0 + 127], outline=(40, 60, 140), width=6)
    cx, cy = 60, y0 + 64
    ca, sa = math.cos(math.radians(ang)), -math.sin(math.radians(ang))
    tip = (cx + ca * 34, cy + sa * 34)
    tail = (cx - ca * 30, cy - sa * 30)
    pdr.line([tail, tip], fill=(20, 20, 24), width=12)
    left = (tip[0] - ca * 22 - sa * 18, tip[1] - sa * 22 + ca * 18)
    right = (tip[0] - ca * 22 + sa * 18, tip[1] - sa * 22 - ca * 18)
    pdr.polygon([tip, left, right], fill=(20, 20, 24))
    for k, wline in enumerate((300, 260, 330)):  # stand-in for the destination names
        yl = y0 + 26 + k * 30
        pdr.rectangle([120, yl, 120 + wline, yl + 13], fill=(60, 60, 66))
save(plates, "sign_plates.jpg", quality=90)

# ------------------------------------------------------------- "punto de reunion" floor mark
M_ = 512
mk = Image.new("RGB", (M_, M_), (236, 236, 230))
md = ImageDraw.Draw(mk)
md.rectangle([22, 22, M_ - 23, M_ - 23], fill=(28, 150, 74))
c = M_ / 2
for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):  # four arrows from the corners to the centre
    tip = (c + sx * 92, c + sy * 92)
    base_ = (c + sx * 205, c + sy * 205)
    md.line([base_, tip], fill=(240, 240, 236), width=34)
    px_, py_ = -sy, sx
    md.polygon([(tip[0] - sx * 4, tip[1] - sy * 4),
                (tip[0] + sx * 62 + px_ * 46, tip[1] + sy * 62 + py_ * 46),
                (tip[0] + sx * 62 - px_ * 46, tip[1] + sy * 62 - py_ * 46)], fill=(240, 240, 236))
md.ellipse([c - 62, c - 62, c + 62, c + 62], fill=(240, 240, 236))
for dx in (-26, 0, 26):  # three people in the circle
    md.ellipse([c + dx - 9, c - 40, c + dx + 9, c - 22], fill=(28, 150, 74))
    md.rounded_rectangle([c + dx - 11, c - 18, c + dx + 11, c + 34], 8, fill=(28, 150, 74))
wear = (drng.random((M_ // 4, M_ // 4)) * 255).astype(np.uint8)
wear = np.asarray(Image.fromarray(wear).resize((M_, M_), Image.BICUBIC)).astype(np.float32) / 255
mk = Image.fromarray(np.clip(np.asarray(mk).astype(np.float32) * (0.86 + 0.14 * wear[..., None]), 0, 255).astype(np.uint8))
save(mk, "meeting_point.jpg", quality=88)
