"""Build the campus in Blender from data/campus.json and export the web models.

Run inside Blender:  exec(open('<project>/pipeline/05_blender_build.py').read())
Creates collections Campus, Context, Fence, Ground, Assets, Preview; 06_blender_export.py
writes models/city.glb (buildings, fence, raised walkways, parking islands and paint)
and models/assets.glb (three tree species and a lamp post, unit sized for instancing,
plus three car models at real size).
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
)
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


def lamp():
    B = Builder([M_METAL, M_LIGHT])
    seg = 6
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        p = lambda a, r, z: (math.cos(a) * r, math.sin(a) * r, z)
        B.face([p(a0, 0.07, 0), p(a1, 0.07, 0), p(a1, 0.045, 4.2), p(a0, 0.045, 4.2)],
               [(0, 0), (1, 0), (1, 1), (0, 1)], M_METAL, want=(math.cos(a0 + 0.5), math.sin(a0 + 0.5), 0))
    B.box(0.35, 0, 0.8, 0.08, 4.12, 4.2, 0, M_METAL, M_METAL)
    B.box(0.65, 0, 0.5, 0.3, 3.98, 4.12, 0, M_METAL, M_METAL)
    B.box(0.65, 0, 0.42, 0.24, 3.94, 3.98, 0, M_LIGHT, M_LIGHT)
    return B.obj("lamp", C_ASSETS)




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
campus_objs = [campus_building(b) for b in data["buildings"] if b["style"] == "campus"]
houses = context_houses([b for b in data["buildings"] if b["style"] == "house"])
fence_obj = fence()
ground_objs = built_ground()
assets = [
    tree("tree_conifer", "conifer", 0.3, 0.6, 0.4, 44, 1, cone=True),
    tree("tree_broad", "broad", 0.34, 0.6, 0.37, 40, 2),
    tree("tree_jacaranda", "jacaranda", 0.36, 0.62, 0.34, 40, 3),
    lamp(),
    car("car_sedan", 4.45, 1.76, 1.45, 0.9, (0.75, -1.05, 0.7, 0.55), 0.06, 0.31, 0.95),
    car("car_hatch", 3.95, 1.70, 1.50, 0.92, (0.55, -1.6, 0.65, 0.12), 0.0, 0.30, 0.8),
    car("car_suv", 4.60, 1.85, 1.72, 1.12, (0.85, -2.0, 0.55, 0.1), 0.0, 0.36, 0.9),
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
print("campus buildings:", len(campus_objs), "| houses faces:", len(houses.data.polygons),
      "| fence faces:", len(fence_obj.data.polygons), "| preview trees:", n_trees)
