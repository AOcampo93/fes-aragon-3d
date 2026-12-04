"""Build the campus in Blender from data/campus.json and export the web models.

Run inside Blender:  exec(open('<project>/pipeline/05_blender_build.py').read())
Creates collections Campus, Context, Fence, Ground, Assets, Preview; 06_blender_export.py
writes models/city.glb (buildings, fence, raised walkways, parking islands and paint,
Las Torres, planters and meeting-point marks) and models/assets.glb (three tree species
and a shrub, unit sized for instancing, plus lamp, bench, recycling bins, chess table,
direction sign and three car models at real size). The classroom blocks A1..A12 get
their own design (a_block); data/details.json comes from 03d_details.py.
"""
import json
import math
import os
import random

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

ROOT = os.environ.get("FES_ROOT") or globals().get("FES_ROOT")
TEX = os.path.join(ROOT, "textures")
data = json.load(open(os.path.join(ROOT, "data", "campus.json")))
XMIN, YMIN, XMAX, YMAX = data["bounds"]
random.seed(5)

# ------------------------------------------------------------------ reset scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
for coll in list(bpy.data.collections):
    bpy.data.collections.remove(coll)
for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
    for item in list(block):
        if item.users == 0:
            block.remove(item)


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


C_CAMPUS, C_CONTEXT, C_FENCE, C_GROUND, C_ASSETS, C_PREVIEW = (
    collection(n) for n in ("Campus", "Context", "Fence", "Ground", "Assets", "Preview"))


# ------------------------------------------------------------------ materials
def image(name):
    return bpy.data.images.load(os.path.join(TEX, name), check_existing=True)


def material(name, tex=None, color=(0.8, 0.8, 0.8), rough=0.85, normal=None, alpha=False, nonrepeat=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    if tex:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image(tex)
        if nonrepeat:
            t.extension = "EXTEND"
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha:
            nt.links.new(t.outputs["Alpha"], bsdf.inputs["Alpha"])
    if normal:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = image(normal)
        n.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    m.use_backface_culling = False
    return m


M = dict(
    wall_grey=material("wall_ribbed_grey", "wall_ribbed_grey.jpg", normal="wall_ribbed_nor.jpg", rough=0.9),
    wall_tan=material("wall_ribbed_tan", "wall_ribbed_tan.jpg", normal="wall_ribbed_nor.jpg", rough=0.9),
    smooth=material("concrete_smooth", "concrete_smooth.jpg", rough=0.85),
    glass=material("window_band", "window_band.jpg", rough=0.15),
    door=material("door", "door.jpg", rough=0.3, nonrepeat=True),
    roof=material("roof_satellite", "satellite.jpg", rough=0.95, nonrepeat=True),
    planter=material("planter", "planter.jpg", rough=0.6),
    soil=material("planter_soil", color=(0.16, 0.12, 0.09), rough=1.0),
    fence=material("fence_bars", "fence_bars.png", rough=0.5, alpha=True),
    # raised ground: the viewer gives its top the same shader as the flat ground
    raised=material("ground_raised", "satellite.jpg", rough=0.95, nonrepeat=True),
    curb=material("curb", "concrete_smooth.jpg", color=(0.75, 0.74, 0.71), rough=0.8),
    island=material("island_top", "concrete_smooth.jpg", rough=0.85),
    curb_yellow=material("curb_yellow", color=(0.86, 0.64, 0.12), rough=0.6),
    paint=material("lot_paint", color=(0.86, 0.85, 0.80), rough=0.7),
    # classroom blocks A1..A12 and campus details (data/details.json)
    a_paint=material("a_paint", "concrete_paint.jpg", rough=0.85),
    a_diag=material("a_diagonal", "wall_diagonal.jpg", normal="wall_diagonal_nor.jpg", rough=0.9),
    door_blue=material("door_blue", "door_blue.jpg", rough=0.4, nonrepeat=True),
    a_sign=material("a_sign", "a_signs.jpg", rough=0.6, nonrepeat=True),
    steel=material("steel_blue", color=(0.05, 0.09, 0.32), rough=0.45),
    rail_yellow=material("rail_yellow", color=(0.86, 0.66, 0.10), rough=0.5),
    torres=material("torres_concrete", "concrete_smooth.jpg", rough=0.85),
    torres_red=material("torres_red", color=(0.80, 0.26, 0.15), rough=0.6),
    water=material("pond_water", color=(0.10, 0.14, 0.15), rough=0.08),
    mark=material("floor_mark", "meeting_point.jpg", rough=0.7, nonrepeat=True),
)
DET = json.load(open(os.path.join(ROOT, "data", "details.json")))
HOUSE_COLORS = [(0.80, 0.74, 0.62), (0.70, 0.46, 0.36), (0.55, 0.55, 0.53), (0.86, 0.78, 0.46),
                (0.62, 0.72, 0.80), (0.84, 0.62, 0.56), (0.90, 0.88, 0.82), (0.52, 0.58, 0.46)]
M_HOUSE = [material(f"house_wall_{i}", color=c, rough=0.9) for i, c in enumerate(HOUSE_COLORS)]


# ------------------------------------------------------------------ mesh builder
class Builder:
    def __init__(self, mats):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.verify()
        self.mats = list(mats)

    def mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def face(self, pts, uvs, mat, want=None):
        pts = [Vector(p) for p in pts]
        if want is not None:
            nrm = (pts[1] - pts[0]).cross(pts[-1] - pts[0])
            if nrm.dot(Vector(want)) < 0:
                pts, uvs = pts[::-1], uvs[::-1]
        f = self.bm.faces.new([self.bm.verts.new(p) for p in pts])
        f.material_index = self.mi(mat)
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv].uv = uv
        return f

    def box(self, cx, cy, w, d, z0, z1, ang, side_mat, top_mat, v_full=True):
        ca, sa = math.cos(ang), math.sin(ang)
        corners = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
        P = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in corners]
        for i in range(4):
            a, b = P[i], P[(i + 1) % 4]
            L = math.dist(a, b)
            out = ((a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cy, 0)
            self.face([(*a, z0), (*b, z0), (*b, z1), (*a, z1)],
                      [(0, 0), (L, 0), (L, 1), (0, 1)], side_mat, want=out)
        self.face([(*p, z1) for p in P], [(0, 0), (1, 0), (1, 1), (0, 1)], top_mat, want=(0, 0, 1))

    def obj(self, name, coll):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        return ob


def sat_uv(x, y):
    return ((x - XMIN) / (XMAX - XMIN), (y - YMIN) / (YMAX - YMIN))


def roof(B, rings, z):
    verts = [[Vector((x, y, z)) for x, y in r] for r in rings]
    flat = [v for r in verts for v in r]
    for tri in tessellate_polygon(verts):
        pts = [flat[i] for i in tri]
        B.face(pts, [sat_uv(p.x, p.y) for p in pts], M["roof"], want=(0, 0, 1))


WALL_TILE = 2.0


def wall_strip(B, p0, u, n, s0, s1, z0, z1, mat, s_off):
    if s1 - s0 < 0.01 or z1 - z0 < 0.01:
        return
    a = (p0[0] + u[0] * s0, p0[1] + u[1] * s0)
    b = (p0[0] + u[0] * s1, p0[1] + u[1] * s1)
    us0, us1 = (s_off + s0) / WALL_TILE, (s_off + s1) / WALL_TILE
    B.face([(*a, z0), (*b, z0), (*b, z1), (*a, z1)],
           [(us0, z0 / WALL_TILE), (us1, z0 / WALL_TILE), (us1, z1 / WALL_TILE), (us0, z1 / WALL_TILE)],
           mat, want=(n[0], n[1], 0))


def window(B, p0, u, n, s0, s1, z0, z1, depth=0.16):
    P = lambda s, z, d=0.0: (p0[0] + u[0] * s - n[0] * d, p0[1] + u[1] * s - n[1] * d, z)
    gu0, gu1 = s0 / 4.8, s1 / 4.8
    B.face([P(s0, z0, depth), P(s1, z0, depth), P(s1, z1, depth), P(s0, z1, depth)],
           [(gu0, 0), (gu1, 0), (gu1, 1), (gu0, 1)], M["glass"], want=(n[0], n[1], 0))
    sm = M["smooth"]
    uvq = [(0, 0), (1, 0), (1, 0.1), (0, 0.1)]
    B.face([P(s0, z0), P(s1, z0), P(s1, z0, depth), P(s0, z0, depth)], uvq, sm, want=(0, 0, 1))
    B.face([P(s0, z1), P(s1, z1), P(s1, z1, depth), P(s0, z1, depth)], uvq, sm, want=(0, 0, -1))
    B.face([P(s0, z0), P(s0, z1), P(s0, z1, depth), P(s0, z0, depth)], uvq, sm, want=(u[0], u[1], 0))
    B.face([P(s1, z0), P(s1, z1), P(s1, z1, depth), P(s1, z0, depth)], uvq, sm, want=(-u[0], -u[1], 0))


def campus_building(b):
    B = Builder([M["wall_tan"] if b["color"] == "tan" else M["wall_grey"]])
    wall = B.mats[0]
    H, n_lv, fh, style = b["height"], b["levels"], b["floor"], b["windows"]
    rings = [b["outer"]] + b["holes"]
    door_edge = None
    if style in ("bands", "clerestory"):
        ext = b["outer"]
        lens = [math.dist(ext[i], ext[(i + 1) % len(ext)]) for i in range(len(ext))]
        door_edge = max(range(len(ext)), key=lambda i: lens[i]) if max(lens) > 8 else None
    for ri, r in enumerate(rings):
        s_off = 0.0
        for i in range(len(r)):
            p0, p1 = r[i], r[(i + 1) % len(r)]
            L = math.dist(p0, p1)
            if L < 0.05:
                continue
            u = ((p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L)
            n = (u[1], -u[0])
            m = min(1.6, L * 0.14)
            if style == "bands" and L >= 6:
                for k in range(n_lv):
                    z0 = k * fh
                    sill, head = z0 + 0.9, min(z0 + 2.7, z0 + fh - 0.45)
                    wall_strip(B, p0, u, n, 0, L, z0, sill, wall, s_off)
                    wall_strip(B, p0, u, n, 0, m, sill, head, wall, s_off)
                    wall_strip(B, p0, u, n, L - m, L, sill, head, wall, s_off)
                    window(B, p0, u, n, m, L - m, sill, head)
                    wall_strip(B, p0, u, n, 0, L, head, z0 + fh, M["smooth"], s_off)
                wall_strip(B, p0, u, n, 0, L, n_lv * fh, H, wall, s_off)
            elif style == "clerestory" and L >= 6:
                sill, head = H - 2.4, H - 0.9
                wall_strip(B, p0, u, n, 0, L, 0, sill, wall, s_off)
                wall_strip(B, p0, u, n, 0, m, sill, head, wall, s_off)
                wall_strip(B, p0, u, n, L - m, L, sill, head, wall, s_off)
                window(B, p0, u, n, m, L - m, sill, head)
                wall_strip(B, p0, u, n, 0, L, head, H, M["smooth"], s_off)
            else:
                wall_strip(B, p0, u, n, 0, L, 0, H, wall, s_off)
            # cornice line on top of every wall
            if ri == 0 and i == door_edge:
                c = L / 2
                P = lambda s, d, z: (p0[0] + u[0] * s + n[0] * d, p0[1] + u[1] * s + n[1] * d, z)
                B.face([P(c - 1.2, 0.03, 0), P(c + 1.2, 0.03, 0), P(c + 1.2, 0.03, 2.6), P(c - 1.2, 0.03, 2.6)],
                       [(0, 0), (1, 0), (1, 1), (0, 1)], M["door"], want=(n[0], n[1], 0))
                cx, cy, _ = P(c, 0.75, 0)
                ang = math.atan2(u[1], u[0])
                B.box(cx, cy, 3.6, 1.5, 2.85, 3.0, ang, M["smooth"], M["smooth"])  # canopy slab
                for side in (-1, 1):
                    px, py, _ = P(c + side * 3.0, 0.9, 0)
                    B.box(px, py, 1.8, 0.8, 0.0, 0.55, ang, M["planter"], M["soil"])
            s_off += L
    roof(B, rings, H)
    ob = B.obj(b["name"] or b["id"], C_CAMPUS)
    ob["osm_id"] = b["id"]
    ob["levels"] = b["levels"]
    return ob


def beam(B, a, b, w, mat):
    """Square bar of side w from point a to point b (no end caps)."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    side = d.cross(Vector((0, 0, 1)))
    side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
    up = side.cross(d).normalized()
    hw = w / 2
    cs = [side * hw + up * hw, -side * hw + up * hw, -side * hw - up * hw, side * hw - up * hw]
    for i in range(4):
        c0, c1 = cs[i], cs[(i + 1) % 4]
        B.face([tuple(a + c0), tuple(b + c0), tuple(b + c1), tuple(a + c1)],
               [(0, 0), (1, 0), (1, 0.1), (0, 0.1)], mat, want=tuple((c0 + c1).normalized()))


def a_block(b, k):
    """Classroom block (photos of A3 and A12), three floors: open corridor on the courtyard
    side with columns, a painted parapet on every upper floor and doors and windows set
    back 2.3 m; window bands between concrete fins on the back; blank end walls of diagonal
    board-marked concrete carrying the block's name; a blue steel stair at one end."""
    (x0, y0), (ux, uy), (nx, ny), L, Wd = k["p0"], k["u"], k["n"], k["L"], k["W"]
    H, fh, LV = b["height"], b["floor"], b["levels"]
    top = LV * fh  # underside of the roof fascia
    D = 2.3  # corridor depth
    P_, A, ST = M["a_paint"], M["a_diag"], M["steel"]
    B = Builder([P_])

    def Q(s_, t, z):  # s along the corridor edge, t into the block, z up
        return (x0 + ux * s_ - nx * t, y0 + uy * s_ - ny * t, z)

    def N(ns, nt, nz=0.0):
        return (ux * ns - nx * nt, uy * ns - ny * nt, nz)

    def lbox(s0, s1, t0, t1, z0, z1, mat, sides="sStT", top=True, bottom=False, tile=2.0):
        f = {"s": ([Q(s0, t0, z0), Q(s0, t1, z0), Q(s0, t1, z1), Q(s0, t0, z1)], N(-1, 0), t1 - t0),
             "S": ([Q(s1, t0, z0), Q(s1, t1, z0), Q(s1, t1, z1), Q(s1, t0, z1)], N(1, 0), t1 - t0),
             "t": ([Q(s0, t0, z0), Q(s1, t0, z0), Q(s1, t0, z1), Q(s0, t0, z1)], N(0, -1), s1 - s0),
             "T": ([Q(s0, t1, z0), Q(s1, t1, z0), Q(s1, t1, z1), Q(s0, t1, z1)], N(0, 1), s1 - s0)}
        for key in sides:
            pts, nrm, w = f[key]
            B.face(pts, [(0, z0 / tile), (w / tile, z0 / tile), (w / tile, z1 / tile), (0, z1 / tile)], mat, want=nrm)
        for z, on, want in ((z1, top, (0, 0, 1)), (z0, bottom, (0, 0, -1))):
            if on:
                B.face([Q(s0, t0, z), Q(s1, t0, z), Q(s1, t1, z), Q(s0, t1, z)],
                       [(s0 / tile, t0 / tile), (s1 / tile, t0 / tile), (s1 / tile, t1 / tile), (s0 / tile, t1 / tile)],
                       mat, want=want)

    # corridor: floor, a slab with a painted parapet on every upper floor, roof edge, columns
    lbox(0, L, 0, D, 0, 0.15, P_, sides="sSt")
    for j in range(1, LV):
        lbox(0, L, 0, D, j * fh - 0.3, j * fh, P_, sides="sSt", bottom=True)
        lbox(0, L, 0, 0.15, j * fh, j * fh + 1.05, P_, sides="sStT")
    lbox(0, L, 0, D, top, H, P_, sides="sSt", top=False, bottom=True)
    n_bays = max(4, round(L / 7.2))
    bay = L / n_bays
    for i in range(n_bays + 1):
        c = min(max(i * bay - 0.225, 0.0), L - 0.45)
        lbox(c, c + 0.45, 0, 0.5, 0.15, top, P_, top=False)
    # set-back corridor wall: a door and a window in every bay, on every floor
    pf, uu, nf = (x0 - nx * D, y0 - ny * D), (ux, uy), (nx, ny)
    for kf in range(LV):
        zf = 0.15 if kf == 0 else kf * fh
        zc = top if kf == LV - 1 else (kf + 1) * fh - 0.3
        for i in range(n_bays):
            a, e = i * bay, (i + 1) * bay
            ops = []  # (s0, s1, z0, z1, kind)
            if e - a >= 5.0:
                ops.append((a + 0.8, a + 1.8, zf, zf + 2.2, "door"))
                ops.append((a + 2.4, e - 0.7, zf + 1.0, zf + 2.6, "win"))
            else:
                ops.append((a + 0.7, e - 0.7, zf + 1.0, zf + 2.6, "win"))
            cur = a
            for s0, s1, z0, z1, kind in ops:
                wall_strip(B, pf, uu, nf, cur, s0, zf, zc, P_, 0)
                wall_strip(B, pf, uu, nf, s0, s1, z1, zc, P_, 0)
                if kind == "win":
                    wall_strip(B, pf, uu, nf, s0, s1, zf, z0, P_, 0)
                    window(B, pf, uu, nf, s0, s1, z0, z1)
                else:
                    B.face([Q(s0, D - 0.02, z0), Q(s1, D - 0.02, z0), Q(s1, D - 0.02, z1), Q(s0, D - 0.02, z1)],
                           [(0, 0), (1, 0), (1, 1), (0, 1)], M["door_blue"], want=N(0, -1))
                    wall_strip(B, pf, uu, nf, s0, s1, zf, z0, P_, 0)
                cur = s1
            wall_strip(B, pf, uu, nf, cur, e, zf, zc, P_, 0)
    # back: window bands between concrete fins
    pb, nb = (x0 - nx * Wd, y0 - ny * Wd), (-nx, -ny)
    wall = M["smooth"]
    for kf in range(b["levels"]):
        z0 = kf * fh
        sill, head = z0 + 0.9, z0 + 2.7
        wall_strip(B, pb, uu, nb, 0, L, z0, sill, wall, 0)
        wall_strip(B, pb, uu, nb, 0, 0.8, sill, head, wall, 0)
        wall_strip(B, pb, uu, nb, L - 0.8, L, sill, head, wall, 0)
        window(B, pb, uu, nb, 0.8, L - 0.8, sill, head)
        wall_strip(B, pb, uu, nb, 0, L, head, z0 + fh, wall, 0)
    wall_strip(B, pb, uu, nb, 0, L, b["levels"] * fh, H, wall, 0)
    sf = 1.8
    while sf < L - 1.0:
        lbox(sf - 0.12, sf + 0.12, Wd, Wd + 0.55, 0, H - 0.05, wall)
        sf += 3.6
    # end walls: 2 x 2 diagonal panels, mirrored like a chevron, and the block's name
    tm = (D + Wd) / 2
    idx = int(k["label"][1:]) - 1
    cu0, cu1 = (idx % 4) / 4, (idx % 4 + 1) / 4
    cv1, cv0 = 1 - (idx // 4) / 3, 1 - (idx // 4 + 1) / 3
    for se, sgn in ((0.0, -1), (L, 1)):
        for i, (ta, tb) in enumerate(((D, tm), (tm, Wd))):
            for j, (za, zb) in enumerate(((0, H / 2), (H / 2, H))):
                pw, ph = (tb - ta) / 4, (zb - za) / 4
                uvs = [(0, 0), (pw, 0), (pw, ph), (0, ph)]
                if (i + j) % 2:
                    uvs = [(pw - u_, v_) for u_, v_ in uvs]
                B.face([Q(se, ta, za), Q(se, tb, za), Q(se, tb, zb), Q(se, ta, zb)], uvs, A, want=N(sgn, 0))
        s0, s1 = (se - 0.12, se) if sgn < 0 else (se, se + 0.12)
        ta, tb, za, zb = Wd - 3.1, Wd - 0.7, H - 3.2, H - 0.8
        lbox(s0, s1, ta, tb, za, zb, P_, sides="tT")
        face_s = s0 if sgn < 0 else s1
        # the name reads left to right for someone facing the wall
        uv = [(cu1, cv0), (cu0, cv0), (cu0, cv1), (cu1, cv1)] if sgn < 0 else [(cu0, cv0), (cu1, cv0), (cu1, cv1), (cu0, cv1)]
        B.face([Q(face_s, ta, za), Q(face_s, tb, za), Q(face_s, tb, zb), Q(face_s, ta, zb)], uv, M["a_sign"], want=N(sgn, 0))
    # blue steel stair against the end wall, a switchback in two lanes up to every upper
    # corridor: 10 steps out along the wall to a half landing, 10 back to the floor landing
    se, sgn = (0.0, -1) if k["stair"] == 0 else (L, 1)
    S = lambda d: se + sgn * d  # d = distance out from the end wall
    tA, n_st, run = D + 1.2, 10, 0.28
    rise = fh / (2 * n_st)
    tH = tA + n_st * run  # start of the half landing
    tE = tH + 1.2         # its far edge

    def sbox(d0, d1, t0, t1, z0, z1, **kw):
        lbox(min(S(d0), S(d1)), max(S(d0), S(d1)), t0, t1, z0, z1, ST, **kw)

    def rail(p, q):  # hand rail and yellow mid rail 1.0 and 0.5 m over the walking line p-q
        (d0, t0, z0), (d1, t1, z1) = p, q
        for hgt, mat, w in ((1.0, ST, 0.05), (0.5, M["rail_yellow"], 0.035)):
            beam(B, Q(S(d0), t0, z0 + hgt), Q(S(d1), t1, z1 + hgt), w, mat)
        nseg = max(1, round(math.hypot(d1 - d0, t1 - t0) / 1.4))
        for i in range(nseg + 1):
            f = i / nseg
            d_, t_, z_ = d0 + (d1 - d0) * f, t0 + (t1 - t0) * f, z0 + (z1 - z0) * f
            beam(B, Q(S(d_), t_, z_), Q(S(d_), t_, z_ + 1.0), 0.04, ST)

    for j in range(LV - 1):
        z0, zh, zf = j * fh, j * fh + fh / 2, (j + 1) * fh
        sbox(0.15, 2.65, 0.35, tA, zf - 0.08, zf, bottom=True)  # floor landing at the corridor
        sbox(0.15, 2.65, tH, tE, zh - 0.08, zh, bottom=True)    # half landing
        for i in range(n_st):
            zt = z0 + (i + 1) * rise  # inner lane, going out
            sbox(0.2, 1.35, tA + i * run, tA + (i + 1) * run, zt - 0.04, zt, sides="sStT")
            zt = zh + (i + 1) * rise  # outer lane, coming back
            sbox(1.45, 2.6, tH - (i + 1) * run, tH - i * run, zt - 0.04, zt, sides="sStT")
        for d in (0.2, 1.35):
            beam(B, Q(S(d), tA, z0 - 0.12), Q(S(d), tH, zh - 0.12), 0.12, ST)
        for d in (1.45, 2.6):
            beam(B, Q(S(d), tH, zh - 0.12), Q(S(d), tA, zf - 0.12), 0.12, ST)
        rail((1.4, tA, z0), (1.4, tH, zh))
        rail((1.4, tH, zh), (1.4, tA, zf))
        rail((2.61, tH, zh), (2.61, tA, zf))
        rail((2.61, tH, zh), (2.61, tE - 0.04, zh))
        rail((2.61, tE - 0.04, zh), (0.15, tE - 0.04, zh))
        rail((2.61, tA, zf), (2.61, 0.4, zf))
        rail((2.61, 0.4, zf), (0.15, 0.4, zf))
    rail((1.4, tA, top), (0.15, tA, top))  # top landing: guard over the inner lane
    for d, t, z1 in ((2.55, 0.45, top), (2.55, tA - 0.1, top), (2.55, tH + 0.1, top - fh / 2),
                     (2.55, tE - 0.1, top - fh / 2), (0.25, tE - 0.1, top - fh / 2)):
        sbox(d - 0.05, d + 0.05, t - 0.05, t + 0.05, 0, z1 - 0.08, top=False)
    roof(B, [[Q(0, 0, 0)[:2], Q(L, 0, 0)[:2], Q(L, Wd, 0)[:2], Q(0, Wd, 0)[:2]]], H)
    ob = B.obj(b["name"] or b["id"], C_CAMPUS)
    ob["osm_id"] = b["id"]
    ob["levels"] = b["levels"]
    return ob


def context_houses(blds):
    B = Builder([])
    for b in blds:
        mat = M_HOUSE[b["color"] % len(M_HOUSE)]
        rings = [b["outer"]] + b["holes"]
        for r in rings:
            s_off = 0
            for i in range(len(r)):
                p0, p1 = r[i], r[(i + 1) % len(r)]
                L = math.dist(p0, p1)
                if L < 0.05:
                    continue
                u = ((p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L)
                wall_strip(B, p0, u, (u[1], -u[0]), 0, L, 0, b["height"], mat, s_off)
                s_off += L
        roof(B, rings, b["height"])
    return B.obj("Casas_alrededor", C_CONTEXT)


def fence():
    B = Builder([M["fence"], M["smooth"]])
    for line in data["fence"]:
        s = 0
        for i in range(len(line) - 1):
            p0, p1 = line[i], line[i + 1]
            L = math.dist(p0, p1)
            if L < 0.05:
                continue
            u = ((p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L)
            n = (u[1], -u[0])
            B.face([(*p0, 0.35), (*p1, 0.35), (*p1, 2.75), (*p0, 2.75)],
                   [(s, 0), (s + L, 0), (s + L, 1), (s, 1)], M["fence"], want=(n[0], n[1], 0))
            for side in (1, -1):
                o = (n[0] * 0.12 * side, n[1] * 0.12 * side)
                a, b = (p0[0] + o[0], p0[1] + o[1]), (p1[0] + o[0], p1[1] + o[1])
                B.face([(*a, 0), (*b, 0), (*b, 0.35), (*a, 0.35)],
                       [(s / 2, 0), ((s + L) / 2, 0), ((s + L) / 2, 0.17), (s / 2, 0.17)],
                       M["smooth"], want=(o[0], o[1], 0))
            a = (p0[0] + n[0] * 0.12, p0[1] + n[1] * 0.12)
            b = (p1[0] + n[0] * 0.12, p1[1] + n[1] * 0.12)
            c = (p1[0] - n[0] * 0.12, p1[1] - n[1] * 0.12)
            d = (p0[0] - n[0] * 0.12, p0[1] - n[1] * 0.12)
            B.face([(*a, 0.35), (*b, 0.35), (*c, 0.35), (*d, 0.35)], [(0, 0), (1, 0), (1, 0.1), (0, 0.1)],
                   M["smooth"], want=(0, 0, 1))
            s += L
    return B.obj("Reja_perimetral", C_FENCE)


# ------------------------------------------------------------------ assets (unit size)
M_BARK = material("bark", "bark.jpg", rough=0.95)
M_LEAF = {k: material(f"leaves_{k}", f"leaves_{k}.png", rough=0.8, alpha=True)
          for k in ("broad", "conifer", "jacaranda")}
M_METAL = material("lamp_metal", color=(0.22, 0.23, 0.24), rough=0.4)
M_LIGHT = material("lamp_glass", color=(0.95, 0.94, 0.86), rough=0.2)


def tree(name, leaf, trunk_top, crown_c, crown_r, cards, seed, cone=False):
    """Unit tree: height 1, crown horizontal radius 1. Instances scale by (r, r, h)."""
    rnd = random.Random(seed)
    B = Builder([M_BARK, M_LEAF[leaf]])
    seg = 7
    r0, r1 = 0.07, 0.035
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        p = lambda a, r, z: (math.cos(a) * r, math.sin(a) * r, z)
        B.face([p(a0, r0, 0), p(a1, r0, 0), p(a1, r1, trunk_top), p(a0, r1, trunk_top)],
               [(i / seg, 0), ((i + 1) / seg, 0), ((i + 1) / seg, 1), (i / seg, 1)], M_BARK,
               want=(math.cos((a0 + a1) / 2), math.sin((a0 + a1) / 2), 0))
    centre = Vector((0, 0, crown_c))
    leaf_faces = []
    for k in range(cards):
        if cone:
            t = rnd.random()
            z = crown_c - crown_r + t * 2 * crown_r
            rad = (1 - t) * 0.85 + 0.15
        else:
            z = crown_c + rnd.uniform(-0.7, 0.7) * crown_r
            rad = math.sqrt(max(0.05, 1 - ((z - crown_c) / crown_r) ** 2))
        a = rnd.uniform(0, 2 * math.pi)
        d = rnd.uniform(0.15, 0.6) * rad
        cx, cy = math.cos(a) * d, math.sin(a) * d
        size = rnd.uniform(0.5, 0.72) * (1.0 if not cone else 0.8) * max(rad, 0.4)
        yaw = rnd.uniform(0, math.pi)
        tilt = rnd.uniform(-0.9, 0.9)  # tilted cards also read as foliage from above
        ux, uy = math.cos(yaw), math.sin(yaw)
        vz = math.cos(tilt)
        vx, vy = -uy * math.sin(tilt), ux * math.sin(tilt)
        hs = size
        hv = size * (crown_r if not cone else 0.6) * 1.4
        pts = [(cx - ux * hs - vx * hv, cy - uy * hs - vy * hv, z - vz * hv),
               (cx + ux * hs - vx * hv, cy + uy * hs - vy * hv, z - vz * hv),
               (cx + ux * hs + vx * hv, cy + uy * hs + vy * hv, z + vz * hv),
               (cx - ux * hs + vx * hv, cy - uy * hs + vy * hv, z + vz * hv)]
        leaf_faces.append(B.face(pts, [(0, 0), (1, 0), (1, 1), (0, 1)], M_LEAF[leaf]))
    # horizontal cards inside the crown so it reads as a full disc from above
    for zf, s, rot in ((crown_c + crown_r * 0.6, 0.62, 0.0), (crown_c + crown_r * 0.2, 0.85, 0.78)):
        if cone:
            s *= 0.55
        c, sn = math.cos(rot) * s, math.sin(rot) * s
        leaf_faces.append(B.face([(-c + sn, -sn - c, zf), (c + sn, sn - c, zf), (c - sn, sn + c, zf), (-c - sn, -sn + c, zf)],
                                 [(0, 0), (1, 0), (1, 1), (0, 1)], M_LEAF[leaf]))
    ob = B.obj(name, C_ASSETS)
    # foliage normals point away from the crown centre: soft, volumetric shading
    me = ob.data
    normals = []
    for poly in me.polygons:
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if poly.material_index == 1:
                nv = (v - centre)
                nv.z *= 0.6
                nv = (nv.normalized() * 0.8 + Vector((0, 0, 0.6))).normalized()
            else:
                nv = poly.normal.copy()
            normals.append(nv)
    me.normals_split_custom_set(normals)
    return ob


M_IRON = material("iron_blue", color=(0.07, 0.12, 0.38), rough=0.5)
M_TABLE = material("table_concrete", "concrete_smooth.jpg", rough=0.8)
M_PLATE = material("sign_plates", "sign_plates.jpg", rough=0.5, nonrepeat=True)
M_BINS = [material(f"bin_{n}", color=c, rough=0.55) for n, c in (
    ("green", (0.10, 0.42, 0.16)), ("blue", (0.08, 0.26, 0.62)), ("yellow", (0.90, 0.70, 0.08)),
    ("grey", (0.42, 0.44, 0.47)), ("red", (0.68, 0.09, 0.07)))]


def cyl(B, cx, cy, r0, r1, z0, z1, seg, mat, top=True):
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        p = lambda a, r, z: (cx + math.cos(a) * r, cy + math.sin(a) * r, z)
        B.face([p(a0, r0, z0), p(a1, r0, z0), p(a1, r1, z1), p(a0, r1, z1)],
               [(i / seg, 0), ((i + 1) / seg, 0), ((i + 1) / seg, 1), (i / seg, 1)], mat,
               want=(math.cos((a0 + a1) / 2), math.sin((a0 + a1) / 2), 0))
    if top and r1 > 0.001:
        B.face([(cx + math.cos(2 * math.pi * i / seg) * r1, cy + math.sin(2 * math.pi * i / seg) * r1, z1) for i in range(seg)],
               [(0.5 + 0.5 * math.cos(2 * math.pi * i / seg), 0.5 + 0.5 * math.sin(2 * math.pi * i / seg)) for i in range(seg)],
               mat, want=(0, 0, 1))


def lamp():
    """Walkway lamp of the photos: slim dark-blue pole and a round lantern with a cap."""
    B = Builder([M_IRON, M_LIGHT])
    cyl(B, 0, 0, 0.07, 0.05, 0, 4.35, 8, M_IRON, top=False)
    rings = [(0.0, 4.36), (0.2, 4.42), (0.28, 4.55), (0.27, 4.68), (0.18, 4.78)]
    for (r0, z0), (r1, z1) in zip(rings[:-1], rings[1:]):
        cyl(B, 0, 0, r0, r1, z0, z1, 12, M_LIGHT, top=False)
    cyl(B, 0, 0, 0.34, 0.05, 4.76, 4.92, 12, M_IRON)
    return B.obj("lamp", C_ASSETS)


def bench():
    """Blue wrought-iron bench, 1.8 m, front towards +Y."""
    I = M_IRON
    B = Builder([I])
    for sx in (-0.86, 0.86):
        B.box(sx, 0.22, 0.05, 0.05, 0, 0.42, 0, I, I)
        B.box(sx, -0.21, 0.05, 0.05, 0, 0.92, 0, I, I)
        B.box(sx, 0.02, 0.05, 0.5, 0.62, 0.66, 0, I, I)
        B.box(sx, 0.24, 0.04, 0.04, 0.42, 0.64, 0, I, I)
    for k_ in range(5):
        B.box(0, -0.17 + k_ * 0.095, 1.8, 0.07, 0.40, 0.44, 0, I, I)
    for k_ in range(3):
        z = 0.55 + k_ * 0.12
        B.box(0, -0.23, 1.76, 0.03, z, z + 0.07, 0, I, I)
    return B.obj("bench", C_ASSETS)


def recycling():
    """Five coloured bins under a blue frame (photo of the A12 courtyard), along +X."""
    I = M_IRON
    B = Builder([I] + M_BINS)
    for sx in (-1.52, 1.52):
        B.box(sx, 0, 0.06, 0.06, 0, 1.25, 0, I, I)
    B.box(0, 0, 3.1, 0.08, 1.15, 1.25, 0, I, I)
    B.box(0, -0.27, 3.04, 0.05, 0.3, 0.36, 0, I, I)
    for i, m in enumerate(M_BINS):
        x = -1.16 + i * 0.58
        B.box(x, 0, 0.5, 0.48, 0.03, 0.9, 0, m, m)
        B.box(x, 0, 0.53, 0.51, 0.9, 0.97, 0, m, m)
    return B.obj("recycling", C_ASSETS)


def chess_table():
    """Concrete table with four stools (plaza photo)."""
    C = M_TABLE
    B = Builder([C])
    B.box(0, 0, 0.3, 0.3, 0, 0.7, 0, C, C)
    B.box(0, 0, 0.9, 0.9, 0.7, 0.78, 0, C, C)
    for sx, sy in ((0.8, 0), (-0.8, 0), (0, 0.8), (0, -0.8)):
        cyl(B, sx, sy, 0.17, 0.17, 0, 0.45, 8, C)
    return B.obj("chess_table", C_ASSETS)


def sign_post():
    """Blue post with four white direction plates (photo of the A12 courtyard)."""
    B = Builder([M_IRON, M_PLATE])
    B.box(0, 0, 0.1, 0.1, 0, 2.75, 0, M_IRON, M_IRON)
    for row in range(4):
        z0 = 2.48 - row * 0.27
        side = 1 if row % 2 == 0 else -1
        xa, xb = side * 0.06, side * 1.0
        v0, v1 = 1 - (row + 1) / 4, 1 - row / 4
        x_lo, x_hi = min(xa, xb), max(xa, xb)
        for y, want in ((0.016, (0, 1, 0)), (-0.016, (0, -1, 0))):
            # text reads left to right from either side
            ua, ub = (1, 0) if y > 0 else (0, 1)
            B.face([(x_lo, y, z0), (x_hi, y, z0), (x_hi, y, z0 + 0.22), (x_lo, y, z0 + 0.22)],
                   [(ua, v0), (ub, v0), (ub, v1), (ua, v1)], M_PLATE, want=want)
    return B.obj("sign_post", C_ASSETS)




# ------------------------------------------------------------------ built ground (data/ground3d.json, data/parking.json)
WALK_H, ISLAND_H = 0.12, 0.15


def extrude(B, rings, h, top_mat, side_mat, top_uv):
    """Flat slab from polygon rings (outer counter-clockwise first, then holes): top + side walls."""
    roof_verts = [[Vector((x, y, h)) for x, y in r] for r in rings]
    flat = [v for r in roof_verts for v in r]
    for tri in tessellate_polygon(roof_verts):
        pts = [flat[i] for i in tri]
        B.face(pts, [top_uv(p.x, p.y) for p in pts], top_mat, want=(0, 0, 1))
    for ri, r in enumerate(rings):
        s = 0.0
        sign = 1 if ri == 0 else -1  # outer ring faces out, holes face in
        area = sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r)))
        if area < 0:
            sign = -sign
        for i in range(len(r)):
            p0, p1 = r[i], r[(i + 1) % len(r)]
            L = math.dist(p0, p1)
            if L < 0.02:
                continue
            n = ((p1[1] - p0[1]) / L * sign, -(p1[0] - p0[0]) / L * sign)
            B.face([(*p0, 0), (*p1, 0), (*p1, h), (*p0, h)],
                   [(s / 2, 0), ((s + L) / 2, 0), ((s + L) / 2, h / 2), (s / 2, h / 2)], side_mat, want=(*n, 0))
            s += L


def built_ground():
    g3 = json.load(open(os.path.join(ROOT, "data", "ground3d.json")))
    pk = json.load(open(os.path.join(ROOT, "data", "parking.json")))
    B = Builder([M["raised"], M["curb"]])
    for rings in g3["walk"]:
        extrude(B, rings, WALK_H, M["raised"], M["curb"], sat_uv)
    walk = B.obj("Andadores", C_GROUND)
    B = Builder([M["island"], M["curb_yellow"]])
    for rings in g3["islands"]:
        extrude(B, rings, ISLAND_H, M["island"], M["curb_yellow"], lambda x, y: (x / 2, y / 2))
    isl = B.obj("Camellones", C_GROUND)
    B = Builder([M["paint"]])
    for x0, y0, x1, y1 in pk["lines"]:
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 0.5:
            continue
        nx, ny = -(y1 - y0) / L * 0.06, (x1 - x0) / L * 0.06
        B.face([(x0 - nx, y0 - ny, 0.012), (x1 - nx, y1 - ny, 0.012), (x1 + nx, y1 + ny, 0.012), (x0 + nx, y0 + ny, 0.012)],
               [(0, 0), (1, 0), (1, 1), (0, 1)], M["paint"], want=(0, 0, 1))
    paint = B.obj("Lineas_cajones", C_GROUND)
    return walk, isl, paint


def las_torres(mo):
    """Las Torres (Google Maps photos): six concrete blades rising from a round pool,
    each with its inner edge painted red, the tallest about 20 m (from its shadow)."""
    B = Builder([M["torres"], M["torres_red"], M["water"]])
    cx, cy, r = mo["x"], mo["y"], mo["r"]
    seg = 32
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        am = (a0 + a1) / 2
        ring = lambda a, rr, z: (cx + math.cos(a) * rr, cy + math.sin(a) * rr, z)
        for rr, sgn in ((r, 1), (r - 0.3, -1)):
            B.face([ring(a0, rr, 0), ring(a1, rr, 0), ring(a1, rr, 0.45), ring(a0, rr, 0.45)],
                   [(i / 4, 0), ((i + 1) / 4, 0), ((i + 1) / 4, 0.2), (i / 4, 0.2)], M["torres"],
                   want=(math.cos(am) * sgn, math.sin(am) * sgn, 0))
        B.face([ring(a0, r, 0.45), ring(a1, r, 0.45), ring(a1, r - 0.3, 0.45), ring(a0, r - 0.3, 0.45)],
               [(0, 0), (1, 0), (1, 0.1), (0, 0.1)], M["torres"], want=(0, 0, 1))
        B.face([(cx, cy, 0.3), ring(a0, r - 0.3, 0.3), ring(a1, r - 0.3, 0.3)],
               [(0.5, 0.5), (0, 0), (1, 0)], M["water"], want=(0, 0, 1))
    heights = [20.0, 17.0, 19.0, 16.0, 18.5, 17.5]
    for k_, hh in enumerate(heights):
        th = math.radians(15 + 60 * k_)
        dx, dy, px_, py_ = math.cos(th), math.sin(th), -math.sin(th), math.cos(th)
        W_ = lambda rad, side, z: (cx + dx * rad + px_ * side, cy + dy * rad + py_ * side, z)
        r_in, r_out0, r_out1, hw = 0.75, 3.4, 1.9, 0.28
        top_in, top_out = hh, hh - 1.6
        for side in (hw, -hw):
            B.face([W_(r_in, side, 0), W_(r_out0, side, 0), W_(r_out1, side, top_out), W_(r_in, side, top_in)],
                   [(0, 0), (0.6, 0), (0.3, top_out / 4), (0, top_in / 4)], M["torres"],
                   want=(px_ * side, py_ * side, 0))
            # a red strip along the inner edge, a little proud of the face
            sd = side * 1.03
            B.face([W_(r_in, sd, 0), W_(r_in + 0.32, sd, 0), W_(r_in + 0.32, sd, top_in - 0.3), W_(r_in, sd, top_in)],
                   [(0, 0), (1, 0), (1, 1), (0, 1)], M["torres_red"], want=(px_ * side, py_ * side, 0))
        B.face([W_(r_out0, -hw, 0), W_(r_out0, hw, 0), W_(r_out1, hw, top_out), W_(r_out1, -hw, top_out)],
               [(0, 0), (0.15, 0), (0.15, top_out / 4), (0, top_out / 4)], M["torres"], want=(dx, dy, 0.1))
        B.face([W_(r_in, -hw, 0), W_(r_in, hw, 0), W_(r_in, hw, top_in), W_(r_in, -hw, top_in)],
               [(0, 0), (1, 0), (1, 1), (0, 1)], M["torres_red"], want=(-dx, -dy, 0))
        B.face([W_(r_in, -hw, top_in), W_(r_in, hw, top_in), W_(r_out1, hw, top_out), W_(r_out1, -hw, top_out)],
               [(0, 0), (0.15, 0), (0.15, 0.3), (0, 0.3)], M["torres"], want=(0, 0, 1))
    return B.obj("Las_Torres", C_GROUND)


def plaza_details():
    """Planters found in the photo (blue sides, yellow edge, soil) and the green
    meeting-point squares painted on the plazas."""
    B = Builder([M["planter"], M["curb_yellow"], M["soil"]])
    for p in DET["planters"]:
        c, sn = math.cos(p["h"]), math.sin(p["h"])
        hw, hd, z0, z1 = p["w"] / 2, p["d"] / 2, p["z"], p["z"] + 0.5
        C = lambda a, b_, g=0.0: (p["x"] + c * a * (hw - g) - sn * b_ * (hd - g), p["y"] + sn * a * (hw - g) + c * b_ * (hd - g))
        corners = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
        for i in range(4):
            (a0, b0), (a1, b1) = corners[i], corners[(i + 1) % 4]
            p0, p1 = C(a0, b0), C(a1, b1)
            Lq = math.dist(p0, p1)
            mx, my = (p0[0] + p1[0]) / 2 - p["x"], (p0[1] + p1[1]) / 2 - p["y"]
            B.face([(*p0, z0), (*p1, z0), (*p1, z1), (*p0, z1)], [(0, 0), (Lq, 0), (Lq, 1), (0, 1)],
                   M["planter"], want=(mx, my, 0))
            q0, q1 = C(a0, b0, 0.15), C(a1, b1, 0.15)
            B.face([(*p0, z1), (*p1, z1), (*q1, z1), (*q0, z1)], [(0, 0), (1, 0), (1, 0.1), (0, 0.1)],
                   M["curb_yellow"], want=(0, 0, 1))
        B.face([(*C(a, b_, 0.15), z1 - 0.08) for a, b_ in corners], [(0, 0), (1, 0), (1, 1), (0, 1)], M["soil"], want=(0, 0, 1))
    planters = B.obj("Jardineras", C_GROUND)
    B = Builder([M["mark"]])
    for x, y, h, z in DET["marks"]:
        c, sn = math.cos(h), math.sin(h)
        pts = [(x + c * a * 1.2 - sn * b_ * 1.2, y + sn * a * 1.2 + c * b_ * 1.2, z + 0.012)
               for a, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        B.face(pts, [(0, 0), (1, 0), (1, 1), (0, 1)], M["mark"], want=(0, 0, 1))
    marks = B.obj("Puntos_de_reunion", C_GROUND)
    return planters, marks


# ------------------------------------------------------------------ cars (real size, front towards +X)
M_CAR = dict(
    paint=material("car_paint", color=(0.92, 0.92, 0.92), rough=0.35),
    glass=material("car_glass", color=(0.05, 0.07, 0.09), rough=0.08),
    trim=material("car_trim", color=(0.03, 0.03, 0.03), rough=0.75),
    light=material("car_light", color=(0.95, 0.95, 0.9), rough=0.2),
    tail=material("car_tail", color=(0.6, 0.03, 0.02), rough=0.3),
)


def prism(B, profile, y0, y1, side_mat, edge_mats):
    """Side profile [(x, z)] counter-clockwise, extruded from y0 to y1. edge_mats[i]
    is the material of the band from profile[i] to profile[i+1]."""
    for y, want in ((y0, (0, -1, 0)), (y1, (0, 1, 0))):
        verts = [[Vector((x, y, z)) for x, z in profile]]
        for tri in tessellate_polygon(verts):
            pts = [verts[0][i] for i in tri]
            B.face(pts, [(p.x / 4, p.z / 4) for p in pts], side_mat, want=want)
    n = len(profile)
    for i in range(n):
        (xa, za), (xb, zb) = profile[i], profile[(i + 1) % n]
        out = (zb - za, 0, -(xb - xa))  # outward normal of a counter-clockwise profile in x-z
        B.face([(xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)],
               [(0, 0), (1, 0), (1, 1), (0, 1)], edge_mats[i], want=out)


def wheel(B, x, y, r, w):
    seg = 12
    side = 1 if y > 0 else -1
    yi, yo = y - side * w / 2, y + side * w / 2
    rim = []
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        p = lambda a, yy: (x + math.cos(a) * r, yy, r + math.sin(a) * r)
        B.face([p(a0, yi), p(a1, yi), p(a1, yo), p(a0, yo)], [(0, 0), (1, 0), (1, 1), (0, 1)],
               M_CAR["trim"], want=(math.cos((a0 + a1) / 2), 0, math.sin((a0 + a1) / 2)))
        rim.append(p(a0, yo))
    B.face(rim, [(0.5 + 0.5 * math.cos(2 * math.pi * i / seg), 0.5 + 0.5 * math.sin(2 * math.pi * i / seg)) for i in range(seg)],
           M_CAR["trim"], want=(0, side, 0))


def car(name, L, W, H, belt, cabin, rear_drop, wheel_r, overhang):
    """L length, W width, H roof height, belt = hood / waist height, cabin = (x where the
    windshield starts, x where the rear window ends, windshield run, rear window run)."""
    B = Builder([M_CAR["paint"], M_CAR["glass"], M_CAR["trim"], M_CAR["light"], M_CAR["tail"]])
    c = 0.2  # ground clearance of the body
    xf, xr = L / 2, -L / 2
    body = [(xr + 0.12, c), (xf - 0.12, c), (xf, c + 0.18), (xf - 0.02, belt - 0.14), (xf - 0.3, belt),
            (xr + 0.25, belt - rear_drop), (xr + 0.02, belt - rear_drop - 0.12), (xr, c + 0.2)]
    P, T = M_CAR["paint"], M_CAR["trim"]
    prism(B, body, -W / 2, W / 2, P, [T, T, P, P, P, P, P, T])
    w0, w1, wf, wr = cabin
    zc = belt - rear_drop * (0.0 if w1 > xr + 0.6 else 1.0)
    cab = [(w1, zc), (w0, belt), (w0 - wf, H), (w1 + wr, H)]
    G = M_CAR["glass"]
    prism(B, cab, -W / 2 + 0.14, W / 2 - 0.14, G, [G, G, P, G])
    # lights: front pair and rear pair, slightly proud of the body
    for sy in (-1, 1):
        y = sy * (W / 2 - 0.28)
        B.face([(xf - 0.01, y - 0.2, belt - 0.3), (xf - 0.01, y + 0.2, belt - 0.3), (xf - 0.03, y + 0.2, belt - 0.17),
                (xf - 0.03, y - 0.2, belt - 0.17)], [(0, 0), (1, 0), (1, 1), (0, 1)], M_CAR["light"], want=(1, 0, 0))
        zt = belt - rear_drop - 0.22
        B.face([(xr + 0.005, y - 0.22, zt), (xr + 0.005, y + 0.22, zt), (xr + 0.015, y + 0.22, zt + 0.12),
                (xr + 0.015, y - 0.22, zt + 0.12)], [(0, 0), (1, 0), (1, 1), (0, 1)], M_CAR["tail"], want=(-1, 0, 0))
    for wx in (xf - overhang, xr + overhang):
        for sy in (-1, 1):
            wheel(B, wx, sy * (W / 2 - 0.08), wheel_r, 0.22)
    return B.obj(name, C_ASSETS)


# ------------------------------------------------------------------ build
A_BLOCKS = DET["blocks"]
campus_objs = [a_block(b, A_BLOCKS[str(b["id"])]) if str(b["id"]) in A_BLOCKS else campus_building(b)
               for b in data["buildings"] if b["style"] == "campus"]
houses = context_houses([b for b in data["buildings"] if b["style"] == "house"])
fence_obj = fence()
ground_objs = built_ground()
detail_objs = [las_torres(DET["monument"]), *plaza_details()] if DET["monument"] else list(plaza_details())
assets = [
    tree("tree_conifer", "conifer", 0.3, 0.6, 0.4, 44, 1, cone=True),
    tree("tree_broad", "broad", 0.34, 0.6, 0.37, 40, 2),
    tree("tree_jacaranda", "jacaranda", 0.36, 0.62, 0.34, 40, 3),
    lamp(),
    car("car_sedan", 4.45, 1.76, 1.45, 0.9, (0.75, -1.05, 0.7, 0.55), 0.06, 0.31, 0.95),
    car("car_hatch", 3.95, 1.70, 1.50, 0.92, (0.55, -1.6, 0.65, 0.12), 0.0, 0.30, 0.8),
    car("car_suv", 4.60, 1.85, 1.72, 1.12, (0.85, -2.0, 0.55, 0.1), 0.0, 0.36, 0.9),
    bench(), recycling(), chess_table(), sign_post(),
    tree("shrub", "broad", 0.06, 0.45, 0.42, 18, 9),
]
for i, a in enumerate(assets):  # line them up next to the campus for inspection
    a.location = (XMAX + 20 + i * 8, 0, 0)



# ------------------------------------------------------------------ preview in Blender (not exported)
def preview():
    me = bpy.data.meshes.new("ground_preview")
    me.from_pydata([(XMIN, YMIN, 0), (XMAX, YMIN, 0), (XMAX, YMAX, 0), (XMIN, YMAX, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for loop, c in zip(me.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[loop.index].uv = c
    me.materials.append(M["roof"])
    C_PREVIEW.objects.link(bpy.data.objects.new("Suelo_satelital", me))
    trees = json.load(open(os.path.join(ROOT, "data", "trees.json")))["trees"]
    names = ["tree_conifer", "tree_broad", "tree_jacaranda"]
    tc = bpy.data.collections.new("Arboles")
    C_PREVIEW.children.link(tc)
    rnd = random.Random(1)
    for i, (x, y, h, r, sp) in enumerate(trees):
        o = bpy.data.objects.new(f"arbol_{i}", bpy.data.objects[names[sp]].data)
        o.location = (x, y, 0)
        o.scale = (r, r, h)
        o.rotation_euler = (0, 0, rnd.uniform(0, 6.283))
        tc.objects.link(o)
    sun = bpy.data.lights.new("Sol", "SUN")
    sun.energy = 4.0
    so = bpy.data.objects.new("Sol", sun)
    so.rotation_euler = (math.radians(48), 0, math.radians(-30))
    C_PREVIEW.objects.link(so)
    w = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.55, 0.7, 0.9, 1)
    bg.inputs[1].default_value = 0.8
    return len(trees)


n_trees = preview()
print("ground pieces:", [(o.name, len(o.data.polygons)) for o in ground_objs])
print("details:", [(o.name, len(o.data.polygons)) for o in detail_objs])
print("campus buildings:", len(campus_objs), "| houses faces:", len(houses.data.polygons),
      "| fence faces:", len(fence_obj.data.polygons), "| preview trees:", n_trees)
