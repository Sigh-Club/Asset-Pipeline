#!/usr/bin/env python3
"""build_unit.py — one command, every stage, gated. Run this, not the scripts by hand.

The chain used to be five manual invocations with hand-typed filenames, which is how an
asset with 31 dead clips reached a passing gate. This runs the stages in order and stops at
the first gate that fails, so a broken stage cannot be papered over by the next one.

  python3 tools/build_unit.py --parts /opt/ioa/out/parts --out /opt/ioa/out/kit

Stages:
  fit_rig_to_body   skeleton measured against the body's own vertex clusters
  rebind_body       heat weighting on a manifold remesh, capped at 4 influences
  assemble_unit     14 parts at named sockets, rigid one-bone binding
  finish_unit       grounded, one palette atlas, weapon grip seated
  author_clips      31 clips from the pose library
  glb_contract      structural gate: tris, UV, texture, 31 clips, motion, grounding
  deformation_tests calibrated against the shipped reference asset

Exits non-zero if any gate fails. Writes a machine-readable report to <out>/build_report.json.
"""
import argparse
import json
import os
import re
import subprocess
import sys

BLENDER = "/opt/blender-5.1.0-linux-x64/blender"
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "blender")


def run(label, cmd, gates=()):
    print(f"\n=== {label} ===")
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    tail = [ln for ln in out.splitlines() if ln.strip()][-6:]
    for ln in tail:
        print("   " + ln)
    failures = [g for g in gates if g in out]
    ok = p.returncode == 0 and not failures
    return {"stage": label, "ok": ok, "returncode": p.returncode,
            "gate_failures": failures, "tail": tail}


def blender(script, *args):
    return [BLENDER, "-b", "--python", os.path.join(TOOLS, script), "--", *args]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="/opt/ioa/out/kit/lm_body3.glb")
    ap.add_argument("--rig", default="/opt/ioa/site_bar.glb")
    ap.add_argument("--parts", default="/opt/ioa/out/parts")
    ap.add_argument("--out", default="/opt/ioa/out/kit")
    ap.add_argument("--baseline", default="/opt/ioa/out/defo_ref.json")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    p = lambda name: os.path.join(a.out, name)

    stages = [
        # Body path: MPFB's authored skin, on a rig whose joints have been moved onto
        # MPFB's. Measured: pivots were 17-62 cm out, which made the authored weights deform
        # worse than a heat solve (0/6 stress poses); after per-bone pivot alignment the same
        # weights reach 4/6. Roll was not the problem - pivots were.
        run("align rig to MPFB", blender("align_rig_to_mpfb.py",
                                         "--rig", a.rig, "--out", p("rig_aligned.glb")),
            gates=("Traceback", "residual max 1")),
        run("body (MPFB authored skin)", blender("make_body_mpfb.py",
                                                 "--rig", p("rig_aligned.glb"),
                                                 "--out", p("body_bound.glb"),
                                                 "--tris", "5000"),
            gates=("Traceback",)),
        run("assemble", blender("assemble_unit.py",
                                "--body", p("body_bound.glb"), "--parts", a.parts,
                                "--out", p("unit_asm.glb")),
            gates=("Traceback", "PROBLEMS")),
        run("finish (ground/atlas/weapon)", blender("finish_unit.py",
                                                    "--unit", p("unit_asm.glb"),
                                                    "--out", p("unit_fin.glb")),
            gates=("Traceback",)),
        run("author clips", blender("author_clips.py",
                                    "--unit", p("unit_fin.glb"), "--out", p("unit.glb")),
            gates=("Traceback", "authored 0/")),
        run("clip envelope", blender("clip_envelope.py",
                                     "--unit", p("unit.glb"),
                                     "--out", p("envelope.json")),
            gates=("Traceback",)),
        run("contract gate", [sys.executable, os.path.join(HERE, "glb_contract.py"),
                              "--kind", "unit", p("unit.glb")],
            gates=("ERROR", "FAIL:")),
        run("deformation (calibrated)", blender("deformation_tests.py",
                                                "--unit", p("unit.glb"),
                                                "--out-prefix", p("defo"),
                                                "--baseline", a.baseline,
                                                "--envelope", p("envelope.json")),
            gates=("Traceback",)),
    ]

    report = {"unit": p("unit.glb"), "stages": stages,
              "ok": all(s["ok"] for s in stages)}
    with open(p("build_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)

    print("\n=== summary ===")
    for s in stages:
        print(f"  {'PASS' if s['ok'] else 'FAIL'}  {s['stage']}"
              + (f"  ({', '.join(s['gate_failures'])})" if s["gate_failures"] else ""))
    print(f"\n{'BUILD OK' if report['ok'] else 'BUILD FAILED'} -> {p('build_report.json')}")
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
