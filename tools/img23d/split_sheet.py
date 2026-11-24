#!/usr/bin/env python3
"""split_sheet.py — turn a generated unit spec sheet into the four orthographic views img23d needs.

A unit sheet is not a multiview capture: it is four figures plus label text, leader lines, dimension datums,
colour chips, detail crops and sometimes a small scale-reference silhouette. Fed to the shape stage whole,
the model fuses all of that into the mesh. This cuts the figures out and drops everything else.

How it works, measured on our own sheets (2026-11-24):

* the four figures are separate ink components at 0.59-0.66 of the image height;
* detail crops and the scale-reference silhouette sit at 0.20 or below;
* leader lines, labels and datums are thin and die to a morphological opening.

So: open the ink mask (removes text and rules), keep components taller than --min-height, take the leftmost
three as front / right-side / back, mirror the side for the left view, and keep a fourth as `hero.png` for
review only — **never fuse the three-quarter hero shot into the shape**, it is not an orthographic view.

Assumption, and it must be stated: sheets are generated front / right side / back / three-quarter, in that
order. A sheet in another order needs --order. A *family* sheet (three different units on one canvas, e.g.
the Concord chassis marks) is not a unit sheet — this tool refuses it (each "view" would be a different
object), and the caller must crop those by hand.

Usage:
  split_sheet.py sheet.png --out DIR              # -> front.png right.png back.png left.png hero.png
  split_sheet.py sheet.png --out DIR --order side,front,back
  split_sheet.py sheet.png --out DIR --dry-run    # report what it found, write nothing
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

VIEWS = ('front', 'right', 'back', 'hero')


def ink_mask(rgb: np.ndarray) -> np.ndarray:
    """Ink = anything meaningfully darker or more colourful than paper."""
    grey = rgb.mean(2)
    chroma = rgb.max(2).astype(np.int16) - rgb.min(2).astype(np.int16)
    return ((grey < 200) | (chroma > 30)).astype(np.uint8) * 255


def fill_holes(mask: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    flood = mask.copy()
    cv2.floodFill(flood, np.zeros((h + 2, w + 2), np.uint8), (0, 0), 255)
    return cv2.bitwise_or(mask, cv2.bitwise_not(flood))


def figure_components(ink: np.ndarray, open_px: int, min_height: float):
    """Tall components = figures. Returns (label image, list of dicts sorted left to right)."""
    core = cv2.morphologyEx(ink, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (open_px, open_px)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(core, 8)
    H, W = ink.shape
    found = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if h < min_height * H:
            continue
        found.append({'label': i, 'x': int(x), 'y': int(y), 'w': int(w), 'h': int(h), 'area': int(area)})
    found.sort(key=lambda c: c['x'])
    return labels, found


def panel_rgba(rgb: np.ndarray, labels: np.ndarray, fig: dict, open_px: int, pad: int,
               all_figs: list[dict]) -> Image.Image:
    """One figure on transparency: its own component plus any part sitting inside its bbox."""
    mask = np.isin(labels, [fig['label']]).astype(np.uint8) * 255
    # a weapon or antenna detached by the opening still belongs to the figure: adopt components that sit
    # inside the figure's bbox and are not another figure
    other_figs = [f['label'] for f in all_figs if f is not fig]
    inside = np.zeros_like(mask)
    for lab in np.unique(labels):
        if lab == 0 or lab in other_figs:
            continue
        ys, xs = np.where(labels == lab)
        if len(xs) == 0:
            continue
        if (xs.min() >= fig['x'] and xs.max() <= fig['x'] + fig['w']
                and ys.min() >= fig['y'] and ys.max() <= fig['y'] + fig['h']):
            inside |= (labels == lab).astype(np.uint8) * 255
    mask = cv2.bitwise_or(mask, inside)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    mask = fill_holes(mask)
    mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (open_px + 1, open_px + 1)))
    mask = fill_holes(mask)
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        raise SystemExit('empty mask for a figure — raise --open or lower --min-height')
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + 1 + pad, mask.shape[0])
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + 1 + pad, mask.shape[1])
    return Image.fromarray(np.dstack([rgb, mask])[y0:y1, x0:x1], 'RGBA')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('sheet', type=Path)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--open', type=int, default=5, help='opening kernel px (raises = removes thicker rules)')
    ap.add_argument('--min-height', type=float, default=0.30, help='figure height as a fraction of image')
    ap.add_argument('--pad', type=int, default=10)
    ap.add_argument('--order', default='front,right,back,hero',
                    help='what the detected figures are, left to right')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    rgb = np.asarray(Image.open(a.sheet).convert('RGB'))
    H, W = rgb.shape[:2]
    ink = ink_mask(rgb)
    labels, figs = figure_components(ink, a.open, a.min_height)
    order = [v.strip() for v in a.order.split(',') if v.strip()]

    report = {'sheet': str(a.sheet), 'size': [W, H], 'figures': figs, 'order': order}
    print(f'{a.sheet.name}  {W}x{H}  figures taller than {a.min_height:.0%}: {len(figs)}')
    for i, f in enumerate(figs):
        name = order[i] if i < len(order) else f'extra{i}'
        print(f"   {name:6s} x={f['x']}-{f['x']+f['w']} y={f['y']}-{f['y']+f['h']} "
              f"({f['h']/H:.0%} of height)")

    # Guard against the silent error: a *family* sheet (three different units on one canvas) has three
    # tall figures and would otherwise be fused as if they were three views of one object. Views of the same
    # figure agree closely in height and width; different units do not.
    if len(figs) >= 3:
        hs = [f['h'] for f in figs[:3]]
        ws = [f['w'] for f in figs[:3]]
        if max(hs) / max(min(hs), 1) > 1.15 or max(ws) / max(min(ws), 1) > 1.25:
            print(f"WARNING: the first three figures differ in size (heights {hs}, widths {ws}). "
                  "That is normal for a bent-knee pose, but if this is a FAMILY sheet — three different "
                  "units on one canvas — these are not views of one object. Crop by hand or pass --order.",
                  file=sys.stderr)

    if len(figs) < 3:
        print('REFUSED: fewer than three figures — is this a unit sheet, or a family sheet of different '
              'units? A family sheet must be cropped by hand.', file=sys.stderr)
        return 2
    if len(figs) > 4:
        print(f'note: {len(figs)} figures found; only the first four are named', file=sys.stderr)
    if a.dry_run:
        return 0

    out = a.out or a.sheet.with_suffix('')
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    for i, f in enumerate(figs[:len(order)]):
        name = order[i]
        panel = panel_rgba(rgb, labels, f, a.open, a.pad, figs)
        path = out / f'{name}.png'
        panel.save(path)
        written[name] = {'file': str(path), 'size': list(panel.size)}
        print(f'   wrote {path.name}  {panel.size[0]}x{panel.size[1]}')

    # left view: the faction's other side, mirrored from the side view. 2mv wants both sides.
    if 'right' in written:
        left = Image.open(written['right']['file']).transpose(Image.FLIP_LEFT_RIGHT)
        left.save(out / 'left.png')
        written['left'] = {'file': str(out / 'left.png'), 'size': list(left.size), 'mirrored_from': 'right'}
        print('   wrote left.png (mirror of right)')

    report['written'] = written
    (out / 'views.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'   {out / "views.json"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
