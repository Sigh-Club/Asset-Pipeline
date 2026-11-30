#!/usr/bin/env python3
"""silhouette_compare.py — how close is our render to the reference, numerically.

"Is this visually ready" is answerable without taste: normalise both figures to the same
height, align their bounding boxes, and measure the overlap of their silhouettes, plus the
width profile band by band. The width profile is what reveals wrong proportions - a stockier
figure shows up as consistently wider bands.

  python3 tools/silhouette_compare.py REF.png OURS.png
"""
import subprocess
import sys

import numpy as np


def load_mask(path, crop=None):
    if crop:
        subprocess.run(["convert", path, "-crop", crop, "+repage", "/tmp/_cmp_ref.png"],
                       check=True)
        path = "/tmp/_cmp_ref.png"
    meta = subprocess.run(["identify", "-format", "%w %h", path],
                          capture_output=True, text=True, check=True).stdout.split()
    w, h = int(meta[0]), int(meta[1])
    raw = subprocess.run(["convert", path, "-depth", "8", "rgb:-"],
                         capture_output=True, check=True).stdout
    img = np.frombuffer(raw, dtype=np.uint8)[:w * h * 3].reshape(h, w, 3).astype(np.int16)
    # background = the border colour, which is paper on the reference and a dark plate on
    # our render. Anything far from it is the figure. The Otsu/minority heuristic selected
    # paper instead of figure and produced an IoU of 0.08 against an obviously similar pair.
    corners = np.concatenate([img[:8, :8].reshape(-1, 3), img[:8, -8:].reshape(-1, 3),
                              img[-8:, :8].reshape(-1, 3), img[-8:, -8:].reshape(-1, 3)])
    bg = np.median(corners, axis=0)
    dist = np.abs(img - bg).max(axis=2)
    mask = dist > 40
    return mask


def normalise(mask, size=256):
    ys, xs = np.nonzero(mask)
    if len(ys) < 100:
        return None
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = crop.shape
    k = size / h
    nw = max(1, int(w * k))
    out = np.zeros((size, nw), dtype=bool)
    for y in range(size):
        sy = min(h - 1, int(y / k))
        for x in range(nw):
            sx = min(w - 1, int(x / k))
            out[y, x] = crop[sy, sx]
    return out


def main():
    ref = normalise(load_mask(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None))
    ours = normalise(load_mask(sys.argv[2]))
    if ref is None or ours is None:
        sys.exit("silhouette_compare: could not segment a figure")
    w = max(ref.shape[1], ours.shape[1])
    R = np.zeros((256, w), bool); R[:, :ref.shape[1]] = ref
    O = np.zeros((256, w), bool); O[:, :ours.shape[1]] = ours
    inter = (R & O).sum(); union = (R | O).sum()
    print(f"silhouette IoU {inter/union:.3f}  (1.000 = identical, 0.90 = close)")
    print(f"width ratio ours/reference, by height band (0=top):")
    for i in range(10):
        a, b = i * 25, (i + 1) * 25
        rw = R[a:b].sum(axis=1).mean(); ow = O[a:b].sum(axis=1).mean()
        flag = "  <-- " + ("WIDE" if ow > rw * 1.15 else "NARROW" if ow < rw * 0.85 else "")
        print(f"  band {i}: ref {rw:5.1f}  ours {ow:5.1f}  ratio {ow/max(rw,1e-6):.2f}{flag}")


if __name__ == "__main__":
    main()
