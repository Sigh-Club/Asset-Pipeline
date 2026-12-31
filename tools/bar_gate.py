#!/usr/bin/env python3
"""bar_gate.py — the real 2009-DoW2 acceptance bar for an IoA unit GLB.

One command, one verdict. Every number is either measured from the real Dawn of
War II Retribution unit corpus or a functional usability check on the candidate:

  budget      triangles, primitives, materials, joints, images, bytes  (vs corpus)
  structure   glTF skin/rig integrity, <=4 influences, normalised weights
  deformation actual skinning of the uploaded clips: tear / area / inversion / floor
  animation   action-family coverage, non-static clips, loop seams, durations
  surface     UV in [0,1], texture map present, texture resolution
  usability   optional Three.js load + play every clip  (tools/bar_three.mjs)

The bar is calibrated from the converted DoW2 corpus (46 shipped units) so a
real DoW2 unit passes by construction, and a heavyweight study or a clip-name
shell fails. Calibrate again with `--calibrate <corpus-dir>`.

Usage:
  python3 tools/bar_gate.py --calibrate <corpus-dir> [--out configs/bar/dow2_bar.json]
  python3 tools/bar_gate.py <candidate.glb> [--profile infantry|corpus] [--three] [--json]

Exit 0 PASS, 1 FAIL, 2 usage.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from glb_contract import image_bytes, png_size, read_glb, validate_primitives  # noqa: E402

BAR_PATH = HERE.parent / "configs" / "bar" / "dow2_bar.json"
CORPUS_DEFAULT = HERE.parent.parent / "Imperium-of-Ash/frontend/public/assets/models/units/lab"

# Action families a usable 2009 line-infantryman must carry (DoW2 clip naming
# families: fb_idle_*, fb_run_*, fb_aim_*, fb_fire_*, ...). One clip per family.
INFANTRY_FAMILIES = {
    "idle": ("idle",),
    "walk": ("walk",),
    "run": ("run",),
    "aim": ("aim",),
    "fire": ("fire", "shoot"),
    "reload": ("reload",),
    "melee": ("melee", "swing", "attack"),
    "death": ("death", "die"),
    "hit": ("hit", "flinch"),
    "cover": ("cover",),
}
# Families whose clips must loop: first and last key must agree.
LOOP_HINTS = ("idle", "walk", "run", "loop", "cycle")
MIN_CLIP_AMPLITUDE = 0.01          # radians or metres; below this a clip is a placeholder
LOOP_SEAM_LIMIT = 0.05             # max first/last spread on a looping clip
MIN_TEX_DIM = 256                  # a shipped DoW2 map is >=128; 256x256 is the practical floor

DTYPE = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16,
         5125: np.uint32, 5126: np.float32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


# ----------------------------------------------------------------- accessors
def acc_np(js, binc, idx):
    """Dense accessor -> numpy (count, ncomp) array, honouring byteStride and normalisation."""
    acc = js["accessors"][idx]
    if "sparse" in acc or "bufferView" not in acc:
        raise ValueError("unsupported sparse or bufferless accessor")
    bv = js["bufferViews"][acc["bufferView"]]
    comp = acc["componentType"]
    nc = NCOMP[acc["type"]]
    dtype = np.dtype(DTYPE[comp]).newbyteorder("<")
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", dtype.itemsize * nc)
    count = acc["count"]
    if stride == dtype.itemsize * nc:
        arr = np.frombuffer(binc, dtype=dtype, count=count * nc, offset=start).reshape(count, nc)
    else:
        arr = np.empty((count, nc), dtype=dtype)
        for i in range(count):
            arr[i] = np.frombuffer(binc, dtype=dtype, count=nc, offset=start + i * stride)
    if acc.get("normalized"):
        arr = arr.astype(np.float32)
        if comp == 5121:
            arr /= 255.0
        elif comp == 5123:
            arr /= 65535.0
        elif comp == 5120:
            arr = np.maximum(arr / 127.0, -1.0)
        elif comp == 5122:
            arr = np.maximum(arr / 32767.0, -1.0)
    return np.ascontiguousarray(arr)


# ----------------------------------------------------------------- transforms
def trs_matrix(t, r, s):
    x, y, z, w = [float(v) for v in r]
    R = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ], dtype=float)
    M = np.eye(4)
    M[:3, :3] = R * np.asarray(s, dtype=float)
    M[:3, 3] = t
    return M


def worlds(js, overrides=None):
    """Node world matrices for the skeleton, with optional per-node TRS overrides."""
    nodes = js["nodes"]
    overrides = overrides or {}
    local = []
    for i, node in enumerate(nodes):
        if i in overrides:
            o = overrides[i]
            t = o.get("translation", node.get("translation", (0, 0, 0)))
            r = o.get("rotation", node.get("rotation", (0, 0, 0, 1)))
            s = o.get("scale", node.get("scale", (1, 1, 1)))
            local.append(trs_matrix(t, r, s))
        elif "matrix" in node:
            local.append(np.array(node["matrix"], dtype=float).reshape(4, 4).T)
        else:
            local.append(trs_matrix(node.get("translation", (0, 0, 0)),
                                    node.get("rotation", (0, 0, 0, 1)),
                                    node.get("scale", (1, 1, 1))))
    parent = {}
    for i, node in enumerate(nodes):
        for c in node.get("children", []):
            parent[c] = i
    out = np.zeros((len(nodes), 4, 4))
    done = [False] * len(nodes)

    def resolve(i):
        if done[i]:
            return out[i]
        m = local[i] if i not in parent else resolve(parent[i]) @ local[i]
        out[i] = m
        done[i] = True
        return m

    for i in range(len(nodes)):
        resolve(i)
    return out


# ----------------------------------------------------------------- animation
def clip_channels(js, binc, anim):
    """[(node, path, times, values)] for one clip."""
    out = []
    for ch in anim.get("channels", []):
        smp = anim["samplers"][ch["sampler"]]
        times = acc_np(js, binc, smp["input"]).ravel()
        vals = acc_np(js, binc, smp["output"])
        out.append((ch["target"]["node"], ch["target"]["path"], times, vals))
    return out


def sample_overrides(js, binc, anim, fraction):
    ov = {}
    for node, path, times, vals in clip_channels(js, binc, anim):
        i = int(round(fraction * (len(vals) - 1)))
        ov.setdefault(node, {})[path] = vals[i]
    return ov


# ----------------------------------------------------------------- skinning
def skinned_parts(js, binc):
    """Every skinned primitive: rest verts, tris, joints, weights, inverse binds, node."""
    parts = []
    for mi, mesh in enumerate(js.get("meshes", [])):
        for pi, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim.get("attributes", {})
            if "JOINTS_0" not in attrs or "WEIGHTS_0" not in attrs:
                continue
            node_i = next((ni for ni, nd in enumerate(js.get("nodes", []))
                           if nd.get("mesh") == mi and "skin" in nd), None)
            if node_i is None:
                continue
            skin = js["skins"][js["nodes"][node_i]["skin"]]
            pos = acc_np(js, binc, attrs["POSITION"]).astype(float)
            joints = acc_np(js, binc, attrs["JOINTS_0"]).astype(np.int64)
            weights = acc_np(js, binc, attrs["WEIGHTS_0"]).astype(float)
            ibm_raw = acc_np(js, binc, skin["inverseBindMatrices"]).astype(float)
            ibm = ibm_raw.reshape(-1, 4, 4).transpose(0, 2, 1)
            if "indices" in prim:
                idx = acc_np(js, binc, prim["indices"]).ravel().astype(np.int64)
            else:
                idx = np.arange(len(pos), dtype=np.int64)
            parts.append({"name": f"mesh{mi}:prim{pi}", "pos": pos, "tris": idx.reshape(-1, 3),
                          "joints": joints, "weights": weights, "ibm": ibm,
                          "skin_joints": skin["joints"]})
    return parts


def skin(part, world):
    """Deform one part with node world matrices (glTF: skinned node transform is ignored)."""
    jl = np.asarray(part["skin_joints"], dtype=np.int64)
    mats = np.einsum("jab,jbc->jac", world[jl], part["ibm"])  # per-skin-joint skin matrix
    pos = part["pos"]
    v4 = np.c_[pos, np.ones(len(pos))]
    out = np.zeros_like(v4)
    for k in range(part["joints"].shape[1]):
        w = part["weights"][:, k]
        if not np.any(w):
            continue
        M = mats[part["joints"][:, k]]
        out += w[:, None] * np.einsum("nab,nb->na", M, v4)
    return out[:, :3]


# ----------------------------------------------------------------- metrics
# ----------------------------------------------------------------- deformation
def deform_stats(gltf, binc):
    """Sample the real clips on the real skin: tear / area / inversion / floor / rest-ground."""
    parts = skinned_parts(gltf, binc)
    rest_min_y = min((float(p["pos"][:, 1].min()) for p in parts), default=0.0)
    tear = area = inv = 0.0
    min_y = rest_min_y
    frames = 0
    if parts and gltf.get("animations"):
        rest_world = worlds(gltf)
        rest = [skin(p, rest_world) for p in parts]
        clip_spread = []
        for anim in gltf["animations"]:
            spread = 0.0
            for node, pth, times, vals in clip_channels(gltf, binc, anim):
                if len(vals) >= 2:
                    spread = max(spread, float((vals.max(0) - vals.min(0)).max()))
            clip_spread.append(spread)
        pairs = list(zip(gltf["animations"], clip_spread))
        anims = [p for p in pairs if p[1] >= MIN_CLIP_AMPLITUDE] or pairs
        anims = sorted(anims, key=lambda p: -p[1])[:8]
        for anim, _ in anims:
            for frac in (0.0, 0.33, 0.66, 1.0):
                overrides = sample_overrides(gltf, binc, anim, frac)
                world = worlds(gltf, overrides)
                posed = [skin(p, world) for p in parts]
                for p, r0, p0 in zip(parts, rest, posed):
                    tri = p["tris"]
                    if not len(tri):
                        continue
                    a0 = r0[tri]
                    a1 = p0[tri]
                    e0 = np.stack([np.linalg.norm(a0[:, i] - a0[:, (i + 1) % 3], axis=1) for i in range(3)], 1)
                    e1 = np.stack([np.linalg.norm(a1[:, i] - a1[:, (i + 1) % 3], axis=1) for i in range(3)], 1)
                    keep = e0 > 1e-3
                    if keep.any():
                        ratio = e1[keep] / e0[keep]
                        tear = max(tear, float((ratio > 1.5).mean()))
                    s0 = 0.5 * np.linalg.norm(np.cross(a0[:, 1] - a0[:, 0], a0[:, 2] - a0[:, 0]), axis=1)
                    s1 = 0.5 * np.linalg.norm(np.cross(a1[:, 1] - a1[:, 0], a1[:, 2] - a1[:, 0]), axis=1)
                    area = max(area, float((np.abs(s1 - s0) / np.maximum(s0, 1e-9) > 0.5).mean()))
                    n0 = np.cross(a0[:, 1] - a0[:, 0], a0[:, 2] - a0[:, 0])
                    n1 = np.cross(a1[:, 1] - a1[:, 0], a1[:, 2] - a1[:, 0])
                    dom = p["joints"][tri[:, 0], np.argmax(p["weights"][tri[:, 0]], axis=1)]
                    jl = np.asarray(p["skin_joints"], dtype=np.int64)
                    mats = np.einsum("jab,jbc->jac", world[jl], p["ibm"])
                    R = mats[dom][:, :3, :3]
                    expect = np.einsum("nab,nb->na", R, n0)
                    lg = np.linalg.norm(expect, axis=1) * np.linalg.norm(n1, axis=1)
                    flip = ((expect * n1).sum(1) < 0) & (lg > 1e-12)
                    inv = max(inv, float(flip.mean()))
                    min_y = min(min_y, float(p0[:, 1].min()))
                frames += 1
    return {"tear": tear, "area": area, "inverted": inv,
            "min_y": min_y, "rest_min_y": rest_min_y, "frames": frames}


def measure(path, profile="infantry", bar=None):
    path = Path(path)
    gltf, binc, size = read_glb(path)
    nodes = gltf.get("nodes", [])
    skins = gltf.get("skins", [])
    acc = gltf.get("accessors", [])

    tris = prims = 0
    verts = 0
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            prims += 1
            verts += acc[prim["attributes"]["POSITION"]]["count"]
            if "indices" in prim:
                tris += acc[prim["indices"]]["count"] // 3
            else:
                tris += acc[prim["attributes"]["POSITION"]]["count"] // 3
    joints = max((len(s["joints"]) for s in skins), default=0)
    clips = [a.get("name", "") for a in gltf.get("animations", [])]
    materials = len(gltf.get("materials", []))
    images = gltf.get("images", [])
    bytes_ = size

    # surface: UV present and finite; image dimensions; texture map present
    uv_ok = True
    uv_min, uv_max = 0.0, 1.0
    uv_present = False
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if "TEXCOORD_0" in prim["attributes"]:
                uv_present = True
                uv = acc_np(gltf, binc, prim["attributes"]["TEXCOORD_0"])
                if not np.isfinite(uv).all():
                    uv_ok = False
                uv_min = min(uv_min, float(uv.min()))
                uv_max = max(uv_max, float(uv.max()))
    dims = []
    for i in range(len(images)):
        dim = png_size(image_bytes(gltf, binc, i))
        if dim:
            dims.append(dim)
    tex_max = max((max(d) for d in dims), default=0)
    has_albedo = any((m.get("pbrMetallicRoughness", {}).get("baseColorTexture")) is not None
                     for m in gltf.get("materials", []))
    has_material_tex = has_albedo or bool(images)

    # structure (real skin/rig checks, 4-influence policy)
    struct_errors, _ = validate_primitives(gltf, binc, {"need_uv": True, "skinned": True})

    # clip amplitude + loop seams
    clip_info = []
    avg_clip = 0.0
    for anim in gltf.get("animations", []):
        spread = 0.0
        for node, pth, times, vals in clip_channels(gltf, binc, anim):
            if len(vals) < 2:
                continue
            rng = float((vals.max(0) - vals.min(0)).max())
            spread = max(spread, rng)
        first_last = 0.0
        name = anim.get("name", "")
        if any(h in name.lower() for h in LOOP_HINTS):
            for node, pth, times, vals in clip_channels(gltf, binc, anim):
                if len(vals) >= 2:
                    first_last = max(first_last, float(np.abs(vals[0] - vals[-1]).max()))
        clip_info.append({"name": name, "amplitude": round(spread, 4),
                          "seam": round(first_last, 4), "static": spread < MIN_CLIP_AMPLITUDE})
    moving = [c for c in clip_info if not c["static"]]
    if moving:
        avg_clip = float(np.mean([c["amplitude"] for c in moving]))

    # deformation: sample the moving clips on the real skin
    dstats = deform_stats(gltf, binc)
    tear, area, inv = dstats["tear"], dstats["area"], dstats["inverted"]
    min_y, rest_min_y, frames = dstats["min_y"], dstats["rest_min_y"], dstats["frames"]

    # corpus bar
    if bar is None:
        bar = load_bar()

    def band(name):
        return bar["metrics"].get(name, {})

    failures = []
    warnings = []
    b = band("tris")
    if b:
        if tris > b["max"]:
            failures.append(f"tris {tris} > corpus max {b['max']:.0f}")
        elif tris > b["p90"]:
            warnings.append(f"tris {tris} above corpus p90 {b['p90']:.0f}")
    if band("materials") and materials > band("materials")["max"]:
        failures.append(f"materials {materials} > corpus max {band('materials')['max']:.0f}")
    if band("prims") and prims > band("prims")["max"]:
        failures.append(f"prims {prims} > corpus max {band('prims')['max']:.0f}")
    if band("joints"):
        jb = band("joints")
        if joints < jb["min"] or joints > jb["max"]:
            failures.append(f"joints {joints} outside corpus range {jb['min']:.0f}-{jb['max']:.0f}")
        elif joints < jb["p10"] or joints > jb["p90"]:
            warnings.append(f"joints {joints} outside corpus p10-p90 {jb['p10']:.0f}-{jb['p90']:.0f}")
    if band("bytes") and bytes_ > band("bytes")["max"]:
        failures.append(f"bytes {bytes_ // 1024}KiB > corpus max {band('bytes')['max'] // 1024}KiB")

    if struct_errors:
        failures.append("structure: " + "; ".join(struct_errors[:4]))
    if not uv_present:
        failures.append("no UV (TEXCOORD_0) on any primitive")
    elif not uv_ok:
        failures.append("non-finite UV values")
    if not has_material_tex:
        failures.append("no texture map on any material")
    if tex_max < MIN_TEX_DIM:
        failures.append(f"max texture {tex_max}px < {MIN_TEX_DIM}px")
    if tex_max < 512:
        warnings.append(f"max texture {tex_max}px < 512px")
    # deformation against the measured DoW2 envelope (fail > corpus max, warn > p90)
    for key, val in (("tear", tear), ("area", area), ("inverted", inv)):
        tb = band(key)
        if tb:
            if val > tb["max"]:
                failures.append(f"{key} {val:.4f} > DoW2 max {tb['max']:.4f}")
            elif val > tb["p90"]:
                warnings.append(f"{key} {val:.4f} > DoW2 p90 {tb['p90']:.4f}")
    if profile == "infantry":
        if rest_min_y < -0.02 or rest_min_y > 0.05:
            failures.append(f"rest feet not grounded (minY={rest_min_y:.3f})")
        if min_y < rest_min_y - 0.10:
            failures.append(f"floor penetration minY={min_y:.3f}")
        static = [c["name"] for c in clip_info if c["static"]]
        if static:
            failures.append("static placeholder clips: " + ", ".join(static[:6]))
    seams = [c["name"] for c in clip_info
             if any(h in c["name"].lower() for h in LOOP_HINTS) and c["seam"] > LOOP_SEAM_LIMIT]
    if seams:
        warnings.append("loop seam > %.2f: %s" % (LOOP_SEAM_LIMIT, ", ".join(seams[:6])))

    if profile == "infantry":
        if band("clips") and len(clips) < band("clips")["median"]:
            failures.append(f"clips {len(clips)} < corpus median {band('clips')['median']:.0f}")
        for fam, hints in INFANTRY_FAMILIES.items():
            if not any(any(h in c.lower() for h in hints) for c in clips):
                failures.append(f"missing action family: {fam}")
        if joints < 45:
            failures.append(f"joints {joints} < 45 for a humanoid rig")

    report = {
        "file": str(path), "profile": profile,
        "verdict": "FAIL" if failures else "PASS",
        "failures": failures, "warnings": warnings,
        "metrics": {"tris": tris, "verts": verts, "prims": prims, "materials": materials,
                    "joints": joints, "clips": len(clips), "images": len(images),
                    "bytes": bytes_, "tex_max": tex_max, "uv": [round(uv_min, 3), round(uv_max, 3)],
                    "tear": round(tear, 4), "area": round(area, 4), "inverted": round(inv, 4),
                    "min_y": round(min_y, 4), "rest_min_y": round(rest_min_y, 4),
                    "frames": frames, "clip_amplitude_mean": round(avg_clip, 4)},
        "clips": clip_info,
    }
    return report


# ----------------------------------------------------------------- calibration
def percentile(vals, p):
    vals = sorted(vals)
    if not vals:
        return 0.0
    k = (len(vals) - 1) * p
    lo = int(math.floor(k))
    hi = int(math.ceil(k))
    return vals[lo] if lo == hi else vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def calibrate(corpus_dir):
    files = sorted(Path(corpus_dir).glob("*.glb"))
    rows = {"tris": [], "verts": [], "prims": [], "materials": [], "joints": [],
            "clips": [], "images": [], "bytes": [], "tex_max": [],
            "tear": [], "area": [], "inverted": []}
    for f in files:
        gltf, binc, size = read_glb(f)
        acc = gltf.get("accessors", [])
        tris = prims = verts = 0
        for mesh in gltf.get("meshes", []):
            for prim in mesh.get("primitives", []):
                prims += 1
                verts += acc[prim["attributes"]["POSITION"]]["count"]
                tris += (acc[prim["indices"]]["count"] // 3) if "indices" in prim else \
                        (acc[prim["attributes"]["POSITION"]]["count"] // 3)
        joints = max((len(s["joints"]) for s in gltf.get("skins", [])), default=0)
        tex_max = 0
        for i in range(len(gltf.get("images", []))):
            dim = png_size(image_bytes(gltf, binc, i))
            if dim:
                tex_max = max(tex_max, max(dim))
        ds = deform_stats(gltf, binc)
        rows["tris"].append(tris); rows["verts"].append(verts); rows["prims"].append(prims)
        rows["materials"].append(len(gltf.get("materials", [])))
        rows["joints"].append(joints); rows["clips"].append(len(gltf.get("animations", [])))
        rows["images"].append(len(gltf.get("images", []))); rows["bytes"].append(size)
        rows["tex_max"].append(tex_max)
        rows["tear"].append(ds["tear"]); rows["area"].append(ds["area"])
        rows["inverted"].append(ds["inverted"])
    metrics = {}
    for k, v in rows.items():
        if not v:
            continue
        metrics[k] = {"n": len(v), "min": min(v), "p10": percentile(v, 0.10),
                      "median": percentile(v, 0.50), "p90": percentile(v, 0.90), "max": max(v)}
    return {"_comment": "Measured from the converted DoW2 Retribution unit corpus. "
                        "Regenerate with tools/bar_gate.py --calibrate <corpus-dir>.",
            "calibrated": "2026-12-29", "source": str(corpus_dir),
            "units": len(files), "metrics": metrics}


def load_bar():
    if not BAR_PATH.exists():
        raise SystemExit(f"missing bar config {BAR_PATH}; run --calibrate first")
    return json.loads(BAR_PATH.read_text())


# ----------------------------------------------------------------- cli
def _human(r):
    m = r["metrics"]
    print(f"{r['verdict']}  {Path(r['file']).name}  [{r['profile']}]")
    print(f"  tris={m['tris']} prims={m['prims']} materials={m['materials']} joints={m['joints']} "
          f"clips={m['clips']} images={m['images']} tex={m['tex_max']}px "
          f"{m['bytes'] // 1024}KiB")
    print(f"  deform: tear={m['tear']} area={m['area']} inverted={m['inverted']} "
          f"minY={m['min_y']} ({m['frames']} frames)")
    if r["failures"]:
        print("  FAIL: " + " | ".join(r["failures"]))
    if r["warnings"]:
        print("  warn: " + " | ".join(r["warnings"]))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("glb", nargs="?")
    ap.add_argument("--calibrate", metavar="CORPUS_DIR")
    ap.add_argument("--validate-corpus", metavar="CORPUS_DIR",
                    help="gate every corpus unit; must be 100%% PASS or the bar is wrong")
    ap.add_argument("--out", default=str(BAR_PATH))
    ap.add_argument("--profile", choices=["infantry", "corpus"], default="infantry")
    ap.add_argument("--three", action="store_true", help="also run the Three.js load/play proof")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if a.calibrate:
        bar = calibrate(a.calibrate)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(bar, indent=1))
        print(f"calibrated {bar['units']} units -> {a.out}")
        return 0
    if a.validate_corpus:
        files = sorted(Path(a.validate_corpus).glob("*.glb"))
        bad = []
        for f in files:
            r = measure(f, "corpus")
            if r["verdict"] != "PASS":
                bad.append((f.name, "; ".join(r["failures"])[:160]))
        print(f"corpus: {len(files) - len(bad)}/{len(files)} PASS")
        for name, why in bad:
            print(f"  FAIL {name} :: {why}")
        return 0 if files and not bad else 1
    if not a.glb:
        raise SystemExit("usage: bar_gate.py <file.glb> | --calibrate <corpus-dir>")
    report = measure(Path(a.glb), a.profile)
    if a.three:
        import subprocess
        res = subprocess.run(["node", str(HERE / "bar_three.mjs"), a.glb],
                             capture_output=True, text=True)
        report["three"] = {"ok": res.returncode == 0, "out": res.stdout.strip(),
                           "err": res.stderr.strip()[-400:]}
        if res.returncode != 0:
            report["failures"].append("three.js: " + (res.stdout.strip() or res.stderr.strip())[-300:])
            report["verdict"] = "FAIL"
    if a.json:
        print(json.dumps(report, indent=1))
    else:
        _human(report)
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
