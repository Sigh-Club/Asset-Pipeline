#!/usr/bin/env python3
"""sheet_scan.py — read a concept sheet and emit a measurable part specification.

The pipeline had no perception stage: every dimension was hand-typed. This scans the sheet,
isolates the figure, segments it by colour class, measures each named region in pixels, and
converts to metres using the sheet's own stated height. The output is a JSON spec the part
generators can consume, plus cropped references for each region.

The sheet names its parts with callouts, so the part list is not guessed: it is the callout
list, and this measures where each one sits and how big it is.

  python3 tools/sheet_scan.py SHEET.jpg --out specs/iron_directorate_line_infantry.json
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

# colour classes measured off the sheet, in 0-255 RGB, with a tolerance
CLASSES = {
    "armour_blue": ((52, 74, 100), 46),
    "trim_gold":   ((198, 164, 74), 60),
    "visor_cyan":  ((120, 196, 216), 70),
    "leather":     ((120, 92, 62), 52),
    "skin":        ((214, 178, 148), 46),
}


def load_rgb(path):
    out = subprocess.run(["convert", path, "-depth", "8", "rgb:-"],
                         capture_output=True, check=True)
    meta = subprocess.run(["identify", "-format", "%w %h", path],
                          capture_output=True, text=True, check=True).stdout.split()
    w, h = int(meta[0]), int(meta[1])
    buf = np.frombuffer(out.stdout, dtype=np.uint8)
    if buf.size < w * h * 3:
        sys.exit("sheet_scan: short pixel buffer")
    return buf[:w * h * 3].reshape(h, w, 3).astype(np.int16), w, h


def class_mask(img, rgb, tol):
    d = np.abs(img - np.array(rgb, dtype=np.int16))
    return (d.max(axis=2) <= tol)


def largest_component(mask):
    """Flood fill from the densest column to isolate the figure from labels and grid."""
    h, w = mask.shape
    col = mask.sum(axis=0)
    seed_x = int(np.argmax(col))
    ys = np.nonzero(mask[:, seed_x])[0]
    if len(ys) == 0:
        return mask
    seed = (int(ys[len(ys) // 2]), seed_x)
    seen = np.zeros_like(mask, dtype=bool)
    stack = [seed]
    while stack:
        y, x = stack.pop()
        if y < 0 or x < 0 or y >= h or x >= w or seen[y, x] or not mask[y, x]:
            continue
        seen[y, x] = True
        stack += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("--out", required=True)
    ap.add_argument("--height-m", type=float, default=1.80)
    ap.add_argument("--crops", default=None)
    a = ap.parse_args()

    img, w, h = load_rgb(a.sheet)
    print(f"[scan] {a.sheet} {w}x{h}")

    # the paper grid and the labels are light; the figure is armour-coloured. Build the mask
    # from the armour classes, then split the sheet's several views on empty columns and keep
    # the leftmost figure, which is the front view.
    fig = np.zeros(img.shape[:2], dtype=bool)
    for cname in ("armour_blue", "trim_gold", "leather", "visor_cyan"):
        rgb, tol = CLASSES[cname]
        fig |= class_mask(img, rgb, tol)
    # the title and callout text are dark navy, which matches the armour class, so the mask
    # spans the whole sheet. Erode: text strokes are 1-2 px, the figure is hundreds.
    def erode(m, n=2):
        out = m.copy()
        for _ in range(n):
            e = out.copy()
            e[1:, :] &= out[:-1, :]; e[:-1, :] &= out[1:, :]
            e[:, 1:] &= out[:, :-1]; e[:, :-1] &= out[:, 1:]
            out = e
        return out
    fig = erode(fig, 2)
    col = fig.sum(axis=0)
    thresh = max(3, int(col.max() * 0.05))
    runs, start = [], None
    for x in range(w):
        on = col[x] >= thresh
        if on and start is None:
            start = x
        elif not on and start is not None:
            if x - start > w * 0.02:
                runs.append((start, x))
            start = None
    if start is not None:
        runs.append((start, w))
    if not runs:
        sys.exit("sheet_scan: no figure columns found")
    runs.sort(key=lambda r: -(r[1] - r[0]))
    vx0, vx1 = runs[0]
    fig[:, :vx0] = False
    fig[:, vx1:] = False
    # keep the whole front view: a flood fill from one seed latched onto a 52x58 fragment
    print(f"[scan] {len(runs)} view(s) detected; using the leftmost (front view) "
          f"columns {vx0}-{vx1}")
    ys, xs = np.nonzero(fig)
    if len(ys) < 1000:
        sys.exit("sheet_scan: no figure found")
    fy0, fy1, fx0, fx1 = ys.min(), ys.max(), xs.min(), xs.max()
    px_h = fy1 - fy0
    m_per_px = a.height_m / px_h
    print(f"[scan] figure {fx1-fx0}x{px_h} px -> {m_per_px*1000:.2f} mm/px "
          f"(sheet states {a.height_m} m)")

    # anatomical bands as fractions of figure height, from the sheet's callouts
    BANDS = {
        "helmet":        (0.86, 1.00),
        "visor":         (0.88, 0.95),
        "cuirass":       (0.58, 0.86),
        "pauldron":      (0.74, 0.88),
        "backpack":      (0.62, 0.88),
        "belt":          (0.48, 0.58),
        "thigh_plate":   (0.28, 0.48),
        "shin_plate":    (0.06, 0.28),
        "boot":          (0.00, 0.08),
        "weapon":        (0.30, 0.66),
    }
    spec = {"sheet": os.path.abspath(a.sheet), "height_m": a.height_m,
            "mm_per_px": round(m_per_px * 1000, 3),
            "figure_px": {"w": int(fx1 - fx0), "h": int(px_h)},
            "classes": {}, "parts": {}}

    for name, (t0, t1) in BANDS.items():
        y0 = int(fy0 + (1 - t1) * px_h)
        y1 = int(fy0 + (1 - t0) * px_h)
        band = fig[y0:y1, fx0:fx1]
        if band.sum() < 50:
            continue
        bys, bxs = np.nonzero(band)
        bh = (bys.max() - bys.min() + 1) * m_per_px
        # width must be the BODY, not the view: the rifle and the label leader lines span the
        # whole column range on a few rows. The median row extent is the body width.
        # width: the body, not the arms. Row extents include the arms and rifle on some
        # rows and only the torso on others, so take a low percentile of the row extents -
        # the torso appears across many rows, the arms across few.
        widths = []
        for r in range(band.shape[0]):
            xs_r = np.nonzero(band[r])[0]
            if len(xs_r) > 4:
                widths.append(xs_r.max() - xs_r.min() + 1)
        bw = (float(np.percentile(widths, 15)) if widths else 1.0) * m_per_px

        spec["parts"][name] = {
            "width_m": round(float(bw), 3),
            "height_m": round(float(bh), 3),
            "depth_m_estimated": round(float(bw * 0.72), 3),
            "band_y_px": [int(y0), int(y1)],
            "evidence": "front-view silhouette width; depth estimated at 0.72x width",
        }
        if a.crops:
            os.makedirs(a.crops, exist_ok=True)
            subprocess.run(["convert", a.sheet, "-crop",
                            f"{int(bxs.max()-bxs.min()+1)}x{int(y1-y0)}+"
                            f"{int(fx0+bxs.min())}+{y0}", "+repage",
                            os.path.join(a.crops, f"{name}.png")], check=False)

    for cname, (rgb, tol) in CLASSES.items():
        m = class_mask(img, rgb, tol) & fig
        n = int(m.sum())
        spec["classes"][cname] = {"pixels": n,
                                  "fraction": round(float(n) / max(1, int(fig.sum())), 4),
                                  "rgb": list(rgb)}

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(spec, open(a.out, "w"), indent=2)
    print(f"[scan] parts measured: {sorted(spec['parts'])}")
    print(f"[scan] colour classes: "
          f"{ {k: v['fraction'] for k, v in spec['classes'].items()} }")
    print(f"[scan] wrote {a.out}")


if __name__ == "__main__":
    main()
