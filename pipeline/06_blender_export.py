"""Export the Blender scene for the web (run inside Blender after 05_blender_build.py).

models/city.glb    campus buildings, surrounding houses, fence, raised walkways,
                   parking islands and stall lines, Las Torres, planters and
                   meeting-point marks
models/assets.glb  tree_conifer, tree_broad, tree_jacaranda, shrub (unit size, at the
                   origin); lamp, bench, recycling, chess_table, sign_post and
                   car_sedan, car_hatch, car_suv (real size, at the origin)

The roof and raised-ground materials carry the 4 MB satellite image; the web viewer
already loads that image for the ground, so it is swapped for a 4x4 placeholder
during export.
"""
import os

import bpy

ROOT = os.environ.get("FES_ROOT") or globals().get("FES_ROOT")
OUT = os.path.join(ROOT, "models")
os.makedirs(OUT, exist_ok=True)


def select_only(objs):
    bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects:
        if o is not None:
            o.select_set(False)
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def export(path, objs):
    select_only(objs)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_apply=True,
        export_yup=True, export_texcoords=True, export_normals=True, export_materials="EXPORT",
        export_image_format="AUTO", export_extras=True,
    )
    print("exported", os.path.basename(path), round(os.path.getsize(path) / 1e6, 2), "MB")


sat_nodes = [n for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes
             if n.type == "TEX_IMAGE" and n.image and os.path.basename(n.image.filepath) == "satellite.jpg"]
sat = sat_nodes[0].image
placeholder = bpy.data.images.get("sat_placeholder") or bpy.data.images.new("sat_placeholder", 4, 4)
for n in sat_nodes:
    n.image = placeholder
try:
    city = [o for c in ("Campus", "Context", "Fence", "Ground") for o in bpy.data.collections[c].objects]
    export(os.path.join(OUT, "city.glb"), city)
finally:
    for n in sat_nodes:
        n.image = sat

assets = list(bpy.data.collections["Assets"].objects)
saved = {o.name: o.location.copy() for o in assets}
for o in assets:
    o.location = (0, 0, 0)
try:
    export(os.path.join(OUT, "assets.glb"), assets)
finally:
    for o in assets:
        o.location = saved[o.name]

blend_dir = os.path.join(ROOT, "blender")
os.makedirs(blend_dir, exist_ok=True)
# Store image paths relative to the .blend (//../textures/...) so the file opens on any machine,
# then put the absolute paths back in the live session.
absolute = {}
for im in bpy.data.images:
    if im.filepath and not im.filepath.startswith("//") and not im.packed_file:
        absolute[im.name] = im.filepath
        im.filepath = "//" + os.path.relpath(bpy.path.abspath(im.filepath), blend_dir).replace(os.sep, "/")
try:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(blend_dir, "fes_aragon.blend"), copy=True,
                                relative_remap=False)
finally:
    for name, path in absolute.items():
        bpy.data.images[name].filepath = path
print("saved blender/fes_aragon.blend")
