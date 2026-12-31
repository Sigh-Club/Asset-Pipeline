# Engine low-cover integration · 2026-12-30

Isolated rendered test of the actual `ThreeCombatEngine` methods on the captured demo map, with the
shipped `ioa_line_11.glb` URL request-routed to the pilot GLB. No shipped asset or `frontend/dist`
was replaced. Current candidate: `output/stance-22/bar_unit.glb` (7,172 tris, 53 joints, 33 clips,
6 primitives, 3 materials, 1024 px; bar PASS; Python suite 328 passed).

## What the engine change is

`coverAim.ts` (new) + `ThreeCombatEngine.ts`: for a unit whose GLB declares
`ioaMotionProfile: line-pivot-v1`, the low-cover pivot stays tied to the wall normal and the residual
target yaw (≤ 45°) is applied to `spine_01` **after** mixing, restored before the next mix through the
existing `aimRestore` lifecycle. A bearing outside ±45° records
`cover-aim-reposition-required` and keeps the legacy path (explicit failure, no clamped shot).
`placeKneelingPilot` now reads the registered cover-prop bounds to keep the authored 175 mm inset
relative to the **actual near face** (0.55 m props, not the 0.19 m proxy). On exit the 175 mm inset is
transferred from the hold to the root by the exit clip's effective weight, and the hold facing is
preserved until the walk starts. `locomotion.ts` prefers the asset's authored support velocity
(`ioaNominalGait` extras: walk 1.939, run 2.969 m/s) over the foot-extrema estimate (2.117 / 2.707).
Assets without the extras (stock `ioa_line_11`, stance-20) keep the old behaviour.

## Evidence

| File | What it shows |
|---|---|
| `stock/` (stance-20, `engine-before.ts`) | original failure: 30° off-axis ankle travel 0.324 m left / 2.542 m right; `stock/control-sheet.jpg` |
| `corrected/` | first integration pass — ankle travel fixed, but the real 0.55 m wall swallowed 475/608 vertices up to 154.8 mm deep |
| `clearance-render/sheet.jpg` | after the near-face attachment: no wall intersection, both sides, 0–3.25 s |
| `final-cover/` | stance-22, both sides × bearings −60…+60 at 15° steps: travel, muzzle, grip, collision, events |
| `final-move/sheet.jpg`, `final-move/movement.json` | cover exit → walk → idle on the real map |
| `movement-before/` | exit regression before the inset transfer: yaw snap 0.31→0 and 248 mm foot drift in the 0.5 s fade |
| `exit-compare.json` | exit before/after: foot drift 0.248 m → ≤ 0.0029 m, root moves −0.175 m with clip weight |
| `summary.json` | compact per-case table of the stock and corrected runs |
| `engine-before.ts`, `cover-before.ts`, `probe-before.mjs` | frozen engine sources used for the control run |

Measured on stance-22 (vertex containment sampled every 6 ticks = 62.5 ms, kinematic):

| Bearing | Left travel | Right travel | Wall-inside vertices | Muzzle yaw error | Grip error |
|---:|---:|---:|---:|---:|---:|
| −45…+45 (7 bearings) | 0.074 m | 0.069 m | 0 | 2.06–2.58° | 1.0 / 0.9 mm |
| ±60 | 2.709 / 0.724 m | 0.587 / 2.256 m | 0 | — | 1.0 / 0.9 mm |

±60° emits `cover-aim-reposition-required` and is **not** supported: it remains a failed shot
presentation until repositioning or another clip is selected. Muzzle error is the horizontal bore
axis against the target direction at peak; the bore ray hit no wall geometry.

## Engine feedback pass (same day) — markers, layers, audio, contract

The first items of the engine-readiness programme (`Imperium-of-Ash/docs/governance/TODO.md`):

| Module (`frontend/src/three/`) | What it does |
|---|---|
| `clipMarkers.ts` | Authored marker table read from `author_clips.py` / `bar_stance.py` key frames: fire recoil 1/11 (1.5417 s on the 3 s low-cover shot, frame 75 of 145), reload insert 15/23, hit 3/15, melee 8/13, death 17/27, high-cover fire 8/15, peek 5/11, gait steps 0.25/0.75 walk and 0.1875/0.8125 run. Replaces the `.34/.5/.52` duration fractions; imported `fb_*` clips keep the legacy fraction. |
| `animationLayers.ts` | Upper-body mask (`upperBodyClip`) playing as a second mixer action; a hit on a moving or cover-holding soldier layers `flinch_a` over the base; `matchLoopPhase` carries stride phase across walk↔run. |
| `combatAudio.ts` | Web Audio player over the 34-cue bank + the shared `audioMixPolicy` (channel gains, voice caps, 40 ms de-dupe, ±0.7 pan, rate jitter, distance attenuation). Respects the owner's `isAudioEnabled()` switch (OFF by default); primed from the canvas pointer handler. |
| `assetContract.ts` | Load-time validation: skinned mesh, joints, required clip families (`idle/walk/run/hit/death`) with `CLIP_CANDIDATES` fallback; failure is named (`onRefusal`) and recorded; `playClip` records `missing-clip`. |

Scene-clock effects: `spawnEffect` and the vigil tracer now retire through `updateEffects(delta)` in the
render loop instead of per-effect `requestAnimationFrame` loops.

Evidence: `events-cover/`, `events-move/` (markers, 3 footstep events in the 1.4 s walk), `audio-cues/`
(headless Chromium, audio enabled for the run: `directorate_fire` logged once per shot at the authored
release frame; suppressed beyond the 40 ms de-dupe window), `engine_cover_probe.mjs` now asserts the
authored peak `74/144 × 3.0 s = 1.5417 s` and passes for stance-22 and the legacy stance-20 control.
Three.js Jest 37 suites / 247 tests; typecheck clean.

## Events decoder and shot feedback (same day)

- `frontend/src/three/combatEvents.ts`: typed, ordered `CombatEvent` decoder for the backend report
  (`normaliseCommandResult`, `normaliseEnemyStep`, `normaliseReactions`); `CombatThreeView.runCommand`
  presents strikes/casts/cover destruction/contacts from that list. 8 Jest cases.
- Shot feedback: every ranged attack draws a `shot-tracer` line (hit or miss; cast/tracer tinted) and
  fires one pooled `muzzle-flash` point light decaying in 90 ms on the scene clock (the overwatch
  tracer shares the same effect path). Evidence: `shot-vfx/`, `final-events-move/`, `final-events-cover/`.
  Frontend Jest 136 suites / 1012 tests; three.ts 38 suites / 255.

## Test gates (same day)

- `render_engine_review.mjs --assert`: turns the rendered harness from evidence into a gate.
  `assert-cover/verdict.txt` — 176 PASS (travel in/out of the ±45° arc, wall containment, muzzle yaw,
  grip, peak at the authored marker, effects retired, audio on/off cue log, contract, left/right
  symmetry); `assert-move/verdict.txt` — 4 PASS (walk steps, exit drift 0.0032 m, idle at destination)
  `assert-audio/verdict.txt` — 176 PASS with `--audio`.
- `tools/engine_event_probe.mjs` (Node, real engine + GLB, 96 Hz): 11/11 cue/marker/effect assertions.
  It found a real defect: the fire clip's `settle` marker played `death_cry`; fixed by scoping the
  death cue to death clips.
- `tools/engine_perf.mjs`: hardware GPU frame-time gate (renderer string recorded, `gl.finish()` so
  submission ≠ execution). On this sandbox it exits 2 `NO-GPU` (SwiftShader only); `perf-sw-baseline/`
  is the labelled `SOFTWARE-BASELINE` run.
- `tools/lib/review_server.mjs`: shared bundle + static server for both scripts.
- Strategy and limits: `asset-pipeline/docs/ENGINE_TESTING.md`.

## Committed vs local evidence

Committed with the engine commit: this README, `demo-state.json`, `summary.json`, `exit-compare.json`,
the `assert-*/verdict.txt` files, the contact sheets and `perf-sw-baseline/perf.json`. The large run
artefacts (`review.js` bundles, per-run `samples.json`/`movement.json`, `build.log`, raw logs and the
other run directories) stay local — regenerate any of them with the commands below.

## Commands

    node tools/engine_cover_probe.mjs output/stance-20      # legacy control: stock-angle must fail
    node tools/engine_cover_probe.mjs output/stance-22      # profiled: straight + 26.6° + out-of-arc
    node tools/render_engine_review.mjs output/stance-22 reports/NEW --fixture reports/engine-integration-21/demo-state.json
    node tools/render_engine_review.mjs output/stance-22 reports/NEW --fixture reports/engine-integration-21/demo-state.json --move

`tools/review/engine_scene.ts` is a test-only fixture (bundled to the evidence directory by
`render_engine_review.mjs`): it seeds the captured `demo-state.json` into the real engine, replaces
the line-pilot GLB through Playwright routing, renders with headless SwiftShader WebGL, and samples
96 Hz ticks. Fixtures and samples are in `demo-state.json`, `samples.json`, `movement.json`.

## What this does not certify

- The harness re-seats the captured demo unit on its real cover cell; it is not the full combat UI,
  turn flow, cover discovery or approach. Approach, uneven ground and animation blending during a
  moving entry are still open.
- Vertex containment is sampled, not a continuous collision proof; the muzzle probe approximates the
  bore axis from the authored weapon construction space.
- The muzzle stays 1.9–3.0° off the target horizontal direction at peak (authored carry pose); hand
  origins meet their targets to ~1 mm, fingers are not contact-solved.
- Art quality, material separation and silhouette remain below the owner's 2009 benchmark. P2 open.
- The live `frontend/dist` was not rebuilt or redeployed; only source and tests changed.
