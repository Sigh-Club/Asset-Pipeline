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

Exits non-zero if any gate fails. Writes a machine-readable report to <out>/build_report.json,
and on failure a durable record under reports/failures/<utc>-<stage>/ so the next session starts
from the evidence instead of re-running the build to see what happened (docs/TRAPS.md).
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

BLENDER = os.environ.get("BLENDER") or next(
    (p for p in (shutil.which("blender"), "/usr/local/bin/blender",
                 "/opt/blender-5.1.0-linux-x64/blender", "/opt/blender/blender")
     if p and os.path.exists(p)),
    "/usr/local/bin/blender")
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "blender")
REPO = os.path.dirname(HERE)


def run(label, cmd, gates=()):
    print(f"\n=== {label} ===")
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        # A missing toolchain is a stage failure with evidence, not a traceback: the failure
        # record is what the next session reads.
        print(f"   {exc}")
        return {"stage": label, "ok": False, "returncode": None,
                "gate_failures": [str(exc)], "tail": [str(exc)],
                "output_tail": [str(exc)], "command": cmd}
    out = (p.stdout or "") + (p.stderr or "")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    tail = lines[-6:]
    for ln in tail:
        print("   " + ln)
    failures = [g for g in gates if g in out]
    ok = p.returncode == 0 and not failures
    return {"stage": label, "ok": ok, "returncode": p.returncode,
            "gate_failures": failures, "tail": tail, "output_tail": lines[-80:],
            "command": cmd}


def blender(script, *args):
    return [BLENDER, "-b", "--python", os.path.join(TOOLS, script), "--", *args]


def git_rev():
    try:
        return subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True).stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def write_failure(stage, failures_dir):
    """Persist the evidence for a failed stage where the next session will find it."""
    slug = re.sub(r"[^a-z0-9]+", "-", stage["stage"].lower()).strip("-")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    d = os.path.join(failures_dir, f"{stamp}-{slug}")
    os.makedirs(d, exist_ok=True)
    record = {"stage": stage["stage"], "gate_failures": stage["gate_failures"],
              "returncode": stage["returncode"], "command": stage["command"],
              "git_rev": git_rev(), "output_tail": stage["output_tail"]}
    with open(os.path.join(d, "failure.json"), "w") as fh:
        json.dump(record, fh, indent=2)
    with open(os.path.join(d, "output.txt"), "w") as fh:
        fh.write("\n".join(stage["output_tail"]) + "\n")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="/opt/ioa/out/kit/lm_body3.glb")
    ap.add_argument("--rig", default="/opt/ioa/site_bar.glb")
    ap.add_argument("--parts", default="/opt/ioa/out/parts")
    ap.add_argument("--out", default="/opt/ioa/out/kit")
    ap.add_argument("--baseline", default="/opt/ioa/out/defo_ref.json")
    ap.add_argument("--failures-dir", default=os.path.join(REPO, "reports", "failures"),
                    help="where a failed stage's evidence is written")
    a = ap.parse_args()
    # The defaults name the Longman working set. On the workstation they do not exist, and a
    # missing input used to surface as a Blender traceback from stage 1 (docs/TRAPS.md).
    missing = [f"{flag}={path}" for flag, path in
               (("--source", a.source), ("--rig", a.rig), ("--parts", a.parts))
               if not os.path.exists(path)]
    if missing:
        print("build_unit: input not found — pass the paths for this machine:\n  "
              + "\n  ".join(missing))
        return 2
    os.makedirs(a.out, exist_ok=True)
    p = lambda name: os.path.join(a.out, name)

    specs = [
        # Body path: MPFB's authored skin, on a rig whose joints have been moved onto
        # MPFB's. Measured: pivots were 17-62 cm out, which made the authored weights deform
        # worse than a heat solve (0/6 stress poses); after per-bone pivot alignment the same
        # weights reach 4/6. Roll was not the problem - pivots were.
        ("align rig to MPFB",
         blender("align_rig_to_mpfb.py", "--rig", a.rig, "--out", p("rig_aligned.glb")),
         ("Traceback", "residual max 1")),
        ("body (MPFB authored skin)",
         blender("make_body_mpfb.py", "--rig", p("rig_aligned.glb"),
                 "--out", p("body_bound.glb"), "--tris", "5000"),
         ("Traceback",)),
        ("assemble",
         blender("assemble_unit.py", "--body", p("body_bound.glb"),
                 "--parts", a.parts, "--out", p("unit_asm.glb")),
         ("Traceback", "PROBLEMS")),
        ("finish (ground/atlas/weapon)",
         blender("finish_unit.py", "--unit", p("unit_asm.glb"), "--out", p("unit_fin.glb")),
         ("Traceback",)),
        ("author clips",
         blender("author_clips.py", "--unit", p("unit_fin.glb"), "--out", p("unit.glb")),
         ("Traceback", "authored 0/")),
        ("clip envelope",
         blender("clip_envelope.py", "--unit", p("unit.glb"), "--out", p("envelope.json")),
         ("Traceback",)),
        ("contract gate",
         [sys.executable, os.path.join(HERE, "glb_contract.py"),
          "--kind", "unit", p("unit.glb")],
         ("ERROR", "FAIL:")),
        ("deformation (calibrated)",
         blender("deformation_tests.py", "--unit", p("unit.glb"), "--out-prefix", p("defo"),
                 "--baseline", a.baseline, "--envelope", p("envelope.json")),
         ("Traceback",)),
    ]

    # Stop at the first failing gate: the later stages consume the failed stage's output, so
    # running them produces noise, not evidence. Each spec is (label, command, gates).
    stages = []
    for label, cmd, gates in specs:
        stage = run(label, cmd, gates)
        stages.append(stage)
        if not stage["ok"]:
            break

    report = {"unit": p("unit.glb"), "stages": stages, "git_rev": git_rev(),
              "ok": all(s["ok"] for s in stages) and len(stages) == len(specs)}
    if not report["ok"]:
        failed = stages[-1]
        report["failure_record"] = write_failure(failed, a.failures_dir)
    with open(p("build_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    if not report["ok"]:
        print(f"\nfailure evidence -> {report['failure_record']}")

    print("\n=== summary ===")
    for s in stages:
        print(f"  {'PASS' if s['ok'] else 'FAIL'}  {s['stage']}"
              + (f"  ({', '.join(s['gate_failures'])})" if s["gate_failures"] else ""))
    print(f"\n{'BUILD OK' if report['ok'] else 'BUILD FAILED'} -> {p('build_report.json')}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
