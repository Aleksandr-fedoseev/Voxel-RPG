"""Рендер воксельной сцены из JSON (starter_assets.py) в PNG.

blender -b -P tools/voxel/render_blender.py -- --scene build/render/diorama.json --out x.png
  [--w 1600 --h 900 --engine cycles|eevee --samples 64]
"""
import argparse
import json
import math
import sys

import bpy
from mathutils import Vector

FACES = [
    ((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))),
    ((-1, 0, 0), ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0))),
    ((0, 1, 0), ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0))),
    ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
    ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
    ((0, 0, -1), ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0))),
]


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--w", type=int, default=1600)
    ap.add_argument("--h", type=int, default=900)
    ap.add_argument("--engine", default="cycles")
    ap.add_argument("--samples", type=int, default=64)
    return ap.parse_args(argv)


def lin(v):
    v /= 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def hex_lin(h):
    h = h.lstrip("#")
    return [lin(int(h[i:i + 2], 16)) for i in (0, 2, 4)]


def setp(obj, attr, value):
    if hasattr(obj, attr):
        try:
            setattr(obj, attr, value)
        except (TypeError, AttributeError, ValueError):
            pass


def inp(node, *names):
    for n in names:
        if n in node.inputs:
            return node.inputs[n]
    return None


def material(name, emit=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "Col"
    nt.links.new(attr.outputs["Color"], inp(bsdf, "Base Color"))
    inp(bsdf, "Roughness").default_value = 0.9
    spec = inp(bsdf, "Specular IOR Level", "Specular")
    if spec is not None:
        spec.default_value = 0.0    # без бликов неба на гранях: чистый цвет вокселей
    if emit:
        nt.links.new(attr.outputs["Color"], inp(bsdf, "Emission Color", "Emission"))
        inp(bsdf, "Emission Strength").default_value = emit
    return mat


def build(o, mats):
    v = o["voxels"]
    occ = {(v[i], v[i + 1], v[i + 2]): (v[i + 3], v[i + 4], v[i + 5]) for i in range(0, len(v), 6)}
    s = o["scale"]
    if o.get("center", True):
        xs, ys, zs = zip(*occ)
        cx, cy, z0 = (min(xs) + max(xs) + 1) / 2, (min(ys) + max(ys) + 1) / 2, min(zs)
    else:
        cx = cy = z0 = 0
    verts, faces, cols = [], [], []
    cache = {}
    for (x, y, z), c in occ.items():
        lc = cache.get(c)
        if lc is None:
            lc = cache[c] = [lin(c[0]), lin(c[1]), lin(c[2]), 1.0]
        for (dx, dy, dz), corners in FACES:
            if (x + dx, y + dy, z + dz) in occ:
                continue
            b = len(verts)
            for a, bb, cc in corners:
                verts.append(((x + a - cx) * s, (y + bb - cy) * s, (z + cc - z0) * s))
            faces.append((b, b + 1, b + 2, b + 3))
            cols.extend(lc * 4)
    me = bpy.data.meshes.new(o["name"])
    me.from_pydata(verts, [], faces)
    me.update()
    attr = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    attr.data.foreach_set("color", cols)
    emit = o.get("emit", 0.0)
    key = f"vox_{emit}"
    if key not in mats:
        mats[key] = material(key, emit)
    me.materials.append(mats[key])
    ob = bpy.data.objects.new(o["name"], me)
    ob.location = o["pos"]
    ob.rotation_euler = (0, 0, math.radians(o.get("rot", 0)))
    bpy.context.scene.collection.objects.link(ob)
    return ob, len(faces)


def main():
    a = args()
    data = json.load(open(a.scene))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    mats, objs, nfaces = {}, [], 0
    for o in data["objects"]:
        ob, n = build(o, mats)
        objs.append(ob)
        nfaces += n
        if o.get("emit"):
            bpy.context.view_layer.update()
            c = sum((ob.matrix_world @ Vector(p) for p in ob.bound_box), Vector()) / 8
            ld = bpy.data.lights.new("fire", "POINT")
            ld.energy, ld.color, ld.shadow_soft_size = 120 * o["emit"] / 4, (1.0, 0.55, 0.25), 0.3
            lo = bpy.data.objects.new("fire", ld)
            lo.location = c + Vector((0, 0, 0.4))
            sc.collection.objects.link(lo)
    bpy.context.view_layer.update()

    pts = [ob.matrix_world @ Vector(p) for ob in objs for p in ob.bound_box]
    lo_ = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi_ = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (lo_ + hi_) / 2
    radius = (hi_ - lo_).length / 2

    if data.get("ground"):
        bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
        g = bpy.context.active_object
        gm = bpy.data.materials.new("ground")
        gm.use_nodes = True
        b = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        inp(b, "Base Color").default_value = (*hex_lin(data["bg"]), 1)
        inp(b, "Roughness").default_value = 1.0
        g.data.materials.append(gm)

    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (*hex_lin(data.get("bg", "#9fcbe8")), 1)
    bg.inputs[1].default_value = 0.9 if not data.get("ground") else 0.35

    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy, sun_d.angle, sun_d.color = 4.0, math.radians(3), (1.0, 0.95, 0.85)
    sun = bpy.data.objects.new("sun", sun_d)
    sun.rotation_euler = (math.radians(40), 0, math.radians(-35))
    sc.collection.objects.link(sun)
    if data.get("ground"):
        fill_d = bpy.data.lights.new("fill", "SUN")
        fill_d.energy, fill_d.color = 1.2, (0.75, 0.85, 1.0)
        fill = bpy.data.objects.new("fill", fill_d)
        fill.rotation_euler = (math.radians(60), 0, math.radians(140))
        sc.collection.objects.link(fill)

    cam_cfg = data["camera"]
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    az, el = math.radians(cam_cfg["az"]), math.radians(cam_cfg["el"])
    direction = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    target = Vector(cam_cfg["target"]) if "target" in cam_cfg else center
    zoom = cam_cfg.get("zoom", 1.0)
    if cam_cfg["mode"] == "ortho":
        cd.type = "ORTHO"
        cd.ortho_scale = 2 * radius * zoom
        cam.location = target + direction * (radius * 4)
    else:
        cd.lens = cam_cfg.get("lens", 40)
        hfov = 2 * math.atan(18 / cd.lens)
        vfov = 2 * math.atan(math.tan(hfov / 2) * a.h / a.w)
        dist = cam_cfg.get("dist") or radius / math.sin(vfov / 2) * zoom
        cam.location = target + direction * dist
    cd.clip_end = 1000
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

    if a.engine == "cycles":
        sc.render.engine = "CYCLES"
        sc.cycles.samples = a.samples
        setp(sc.cycles, "use_denoising", True)
        setp(sc.cycles, "device", "CPU")
    else:
        for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                sc.render.engine = e
                break
            except TypeError:
                pass
        setp(sc.eevee, "use_gtao", True)
        setp(sc.eevee, "use_shadows", True)
    sc.render.resolution_x, sc.render.resolution_y = a.w, a.h
    sc.render.resolution_percentage = 100
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        setp(sc.view_settings, "look", look)
    sc.render.filepath = a.out
    sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print(f"RESULT {a.out} objects={len(objs)} faces={nfaces}")


main()
