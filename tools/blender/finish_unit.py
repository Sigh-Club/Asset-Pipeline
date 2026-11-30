#!/usr/bin/env python3
"""finish_unit.py — ground the unit, collapse it to one palette atlas, seat the weapon.

Three defects the gate now catches, fixed here:

  * the unit was centred on the origin instead of standing on it (glTF min Y -0.894), so it
    would float or sink in game and break selection rings and foot planting;
  * 29 materials existed because each part import duplicated its material (forge_blue.001
    ..007). A modular kit wants one atlas with a faction tint, not one material per part;
  * the weapon sat 0.367 m from the hand because its bounding-box centre was placed on the
    socket rather than its grip.

The atlas is a palette: each material class owns a swatch cell, and every face of a part is
UV'd to the centre of its cell. That is the standard team-colour/palette workflow - colour
comes from a texture, faction variation comes from tinting the swatches, and the whole kit
costs one material and one texture instead of twenty-nine.

  blender -b --python finish_unit.py -- --unit unit.glb --out unit_final.glb
"""
import bpy, bmesh, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coordinate_utils as cu

ATLAS = 512
GRID = 4                      # 4x4 swatch cells
# material class -> sRGB colour. Body included so the kit needs exactly one material.
PALETTE = {
    "forge_blue": (0.188, 0.282, 0.376),
    "deep_blue":  (0.282, 0.376, 0.471),
    "acid_gold":  (0.831, 0.686, 0.216),
    "gunmetal":   (0.149, 0.161, 0.180),
    "visor":      (0.910, 0.886, 0.784),
    "body_base":  (0.620, 0.560, 0.500),
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"unit": None, "out": "/tmp/unit_final.glb"}
    for i, v in enumerate(argv):
        if v.startswith("--"):
            a[v[2:]] = argv[i + 1] if i + 1 < len(argv) else True
    return a


def build_atlas(path):
    """A swatch grid: cell centres are the UV targets for each material class."""
    import struct, zlib
    names = list(PALETTE)
    px = bytearray(ATLAS * ATLAS * 3)
    cell = ATLAS // GRID
    for idx, name in enumerate(names):
        gx, gy = idx % GRID, idx // GRID
        r, g, b = (int(c * 255) for c in PALETTE[name])
        for y in range(gy * cell, (gy + 1) * cell):
            for x in range(gx * cell, (gx + 1) * cell):
                o = (y * ATLAS + x) * 3
                px[o:o + 3] = bytes((r, g, b))
    raw = b"".join(b"\x00" + bytes(px[y * ATLAS * 3:(y + 1) * ATLAS * 3])
                   for y in range(ATLAS))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", ATLAS, ATLAS, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return names, cell


def swatch_uv(name, names, cell):
    idx = names.index(name)
    gx, gy = idx % GRID, idx // GRID
    # image origin is top-left in PNG; glTF UV origin is bottom-left
    u = (gx * cell + cell * 0.5) / ATLAS
    v = 1.0 - (gy * cell + cell * 0.5) / ATLAS
    return u, v


def material_class(name):
    base = name.split(".")[0]
    return base if base in PALETTE else "body_base"


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a["unit"])
    arm = cu.armature()
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH' and len(o.vertex_groups) > 0]

    # ---- 1. normalise to spec height, ground, centre ----------------------
    pts = []
    for ob in meshes:
        pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    # upstream drift (MPFB's rigged human is not 1.80 m) must not leak into the shipped
    # asset: scale the whole unit to the spec height before grounding
    raw_h = hi.z - lo.z
    if abs(raw_h - cu.NOMINAL_HEIGHT_M) > 0.02:
        k = cu.NOMINAL_HEIGHT_M / raw_h
        for ob in [arm] + meshes:
            if ob.parent is None:
                ob.scale = tuple(v * k for v in ob.scale)
                ob.location = tuple(v * k for v in ob.location)
        bpy.context.view_layer.update()
        pts = []
        for ob in meshes:
            pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        print(f"[finish] rescaled {raw_h:.2f} m -> {hi.z - lo.z:.2f} m (spec {cu.NOMINAL_HEIGHT_M})")
    shift = Vector((-(lo.x + hi.x) * 0.5, -(lo.y + hi.y) * 0.5, -lo.z))
    for ob in [arm] + meshes:
        if ob.parent is None:
            ob.location += shift
    bpy.context.view_layer.update()
    pts = []
    for ob in meshes:
        pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo2 = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    print(f"[finish] grounded: feet z {lo2.z:+.3f} (was {lo.z:+.3f}), "
          f"height {max(p.z for p in pts) - lo2.z:.2f} m")

    # ---- 2. one palette atlas instead of 29 materials ---------------------
    tex_path = os.path.join(os.path.dirname(a["out"]) or ".", "unit_palette.png")
    names, cell = build_atlas(tex_path)
    print(f"[finish] atlas {ATLAS}x{ATLAS}, {len(names)} swatches -> {tex_path}")

    mat = bpy.data.materials.new("unit_palette")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    img = bpy.data.images.load(tex_path)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = 'Closest'
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Metallic"].default_value = 0.0

    for ob in meshes:
        cls = "body_base"
        if ob.data.materials:
            cls = material_class(ob.data.materials[0].name)
        ob.data.materials.clear()
        ob.data.materials.append(mat)
        # every face UV'd to its swatch centre
        uv = ob.data.uv_layers.get("UVMap") or ob.data.uv_layers.new(name="UVMap")
        u, v = swatch_uv(cls, names, cell)
        for loop in ob.data.loops:
            uv.data[loop.index].uv = (u, v)
    print(f"[finish] materials collapsed to 1 atlas; parts re-UV'd to swatch centres")

    # ---- 3. seat the weapon in the hand ----------------------------------
    rifle = next((o for o in meshes if "rifle" in o.name.lower()), None)
    hand = arm.data.bones.get(cu.resolve("weapon_R"))
    if rifle and hand:
        grip = arm.matrix_world @ hand.head_local
        rp = [rifle.matrix_world @ Vector(c) for c in rifle.bound_box]
        ylo, yhi = min(p.y for p in rp), max(p.y for p in rp)
        # the grip sits about 40% along the weapon from the stock end
        gy = ylo + (yhi - ylo) * 0.40
        cx = sum(p.x for p in rp) / 8
        cz = sum(p.z for p in rp) / 8
        rifle.location += grip - Vector((cx, gy, cz))
        bpy.context.view_layer.update()
        rp2 = [rifle.matrix_world @ Vector(c) for c in rifle.bound_box]
        c2 = sum(rp2, Vector()) / 8
        print(f"[finish] weapon grip seated; centre is now {(c2 - grip).length:.3f} m from the hand")

    os.makedirs(os.path.dirname(a["out"]) or ".", exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format='GLB',
                              export_animations=True, export_skins=True,
                              export_animation_mode='ACTIONS', use_selection=True)
    print(f"[ok] {a['out']} ({os.path.getsize(a['out'])/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
