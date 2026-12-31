# Engine testing — how the combat renderer is proved

Scope: `Imperium-of-Ash/frontend/src/three` (the Three.js combat renderer and its pure helpers),
the animation/audio/event layers added for the 2009-floor programme, and the measurement tools in
`asset-pipeline/tools`. Rule of the house applies: a gate reads authored data, never a duplicated
constant, and a number is only a verdict when the command that produced it can be re-run.

## The layers (cheap → expensive)

| # | Layer | Command | Proves | Cannot prove |
|---|---|---|---|---|
| 1 | Pure unit (Jest) | `npx jest src/three` | markers, event decoding, layer masks/phase maths, audio policy, asset contract, cover aim, locomotion | engine loop, WebGL |
| 2 | Engine integration (Jest, `Object.create(ThreeCombatEngine.prototype)`) | same | state transitions, marker firing, upper-body overlay, panic loop, phase sync, exit-inset transfer, muzzle-light decay, `missing-clip` | real GLB/mixer reality, rendering |
| 3 | Event/cue probe (Node, real TS methods + real GLB, 96 Hz tick) | `node tools/engine_event_probe.mjs output/stance-22` | exact cue order and times on authored markers (cover shot 1.5417 s, strike → hit at the target's hit frame, reload insert, death settle, footsteps), effects per event | rendering, host wiring |
| 4 | Cover probe (Node) | `node tools/engine_cover_probe.mjs output/stance-22` and `…/stance-20` | straight/angled/out-of-arc behaviour, authored pivot, legacy stock-angle failure control | rendering |
| 5 | Rendered harness (Playwright + headless WebGL + 96 Hz manual tick + route-substituted GLB) | `node tools/render_engine_review.mjs output/stance-22 reports/NEW --fixture reports/engine-integration-21/demo-state.json --assert [--move] [--audio]` | travel, wall containment, muzzle/grip, contracts, cue log, effect retirement, exit drift; `verdict.txt` + `samples.json` + contact sheet | GPU frame time, audio quality, full UI flow |
| 6 | GPU frame-time gate | `xvfb-run -a -s "-screen 0 1920x1080x24" node tools/engine_perf.mjs output/stance-23 reports/NEW --fixture … --headed` | hardware renderer string, median/p95 frame time at 1920×1080, draw calls, triangles | art quality |
| 7 | Host-level presentation | Jest (`combatEvents.test.ts::presentCommandEvents`) | report → typed events → engine calls, in order | real DOM/React wiring |
| 8 | Product E2E | Playwright combat config after a `frontend/dist` rebuild | live route, backend report shapes, HUD | art verdicts (owner P2) |

Python certify (`pytest tools/ -q`, `trap_audit.py --strict`, frontier briefs, concept inventory,
`docs-layout-check`) stays the asset-side gate; it does not test the renderer.

## DoW2 motion-tree timing reference (source-derived)

The decoded Retribution motion trees are the timing authority for two engine tables
(`tools/source_import/motiontree_reference.py` -> `configs/anim/dow2_motiontree_reference.json`):

| measured in the source | value |
|---|---|
| motion trees parsed | 728 |
| transition blends (`FOLDTRNS > DATADATA v4`) | 5,317 — p10 **0.1 s**, median **0.2 s**, p90 0.2 s, max 2.0 s |
| clip events (`FOLDEVCT > DATAEVNT`) | 8,766 — normalised time median 0.4 |
| named event medians | `att_weap_ranged_fire_sfx` 0.101, `att_sfx_weap_ranged_fire` 0.2, `trigger_melee_swing` 0.7, `att_sfx_weap_swing` 0.286, `sfx_reload_clink` 0.5, `sfx_reload_cock` 0.84 |

`tools/test_animation_reference.py` binds our metadata to it:
- every `ANIM_TRANSITIONS` fade must be ≥ the source p10 (0.1 s) and ≤ 0.35 s, table median
  inside the source band (this failed at 0.05–0.06 s for `fire`/`hit`/`flinch_*`; raised to 0.1 s);
- `clipMarkers` fire release in 0.05–0.25, melee contact in 0.28–0.72, reload insert in 0.40–0.85,
  gait steps ~half a cycle apart.

DoW2 death blends from animation into a ragdoll (`death_type = ragdoll`, `phys_ragdoll_begin/end`).
Our engine has no rigid bodies: `deathSettle.ts` (Jest `deathSettle.test.ts`) runs a kinematic
ragdoll — particles for pelvis/spine/head, arms and legs fall with gravity, floor friction and bone
length constraints for 1.0 s after the death clip ends, and the skeleton aims at them.

## What each new engine element is proved by

| Element | Deterministic proof | Rendered proof | Threshold |
|---|---|---|---|
| Clip markers (`clipMarkers.ts`) | unit table vs authoring frames | harness `verdict.txt` peak check (±0.02 s) | ±1 tick (10 ms) at the probe |
| Upper-body overlay (`animationLayers.ts`) | unit: masked tracks, overlay running, base untouched | sheet mid-flinch | visual |
| Turn-in-place (`turn_l/r 45/90/180`) | unit: turn-first sequencing, root ease, bucket choice, no turn in cover; probe: turn clip then fire cue | — | cue within 4 ticks |
| Panic loop, phase sync | unit | move sheet | visual + `phase-sync` record |
| Events decoder (`combatEvents.ts`) | unit (order, casings, malformed) + `presentCommandEvents` order | — | exact order |
| Audio (`combatAudio.ts`) | unit policy (switch, cap, de-dupe, pan, distance) + probe cue sequence | harness `--audio`: `directorate_fire` per shot; default run: zero cues | cue list equals expected |
| Asset contract (`assetContract.ts`) | unit pass / import-fallback / fail / unskinned | harness `contracts` for the real GLB | `ok: true` |
| Scene-clock effects | unit (retire, pooled light) | harness `effects === 0` at end | 0 leaks |
| Surface impacts, hit flash, dust | unit (flash restore) | `__FX_LOG__` surface field | visual |
| Post-FX (`?postfx=1`) | not unit-testable (WebGL) | harness `--postfx` sheet; exposure unchanged | default OFF until pixel gates |
| Cover aim / exit inset / wall clearance | coverAim + unit exit transfer | harness travel / collision / drift checks | travel <0.10 m in ±45°, >0.10 out; inside 0; drift ≤10 mm |
| Performance | — | `engine_perf.mjs` on a hardware GPU | ≥55 fps median, p95 ≥30 fps, ≤200 draw calls |

## Negative controls (must fail)

- `stance-20` (no motion extras) fails the stock-angle case in `engine_cover_probe.mjs`.
- Out-of-arc bearings (±60°) must exceed the travel guard and record `cover-aim-reposition-required`.
- Audio disabled (default) produces zero cues; the contract unit tests fail a GLB missing `run/hit/death`.
- `engine_perf.mjs` exits 2 with `NO-GPU` when only SwiftShader is available (this sandbox), rather
  than reporting software frames as a GPU result.

## Known limits

- Headless Chromium is always SwiftShader: correctness and visuals are valid, frame time is not. Hardware GL needs `--headed` under an isolated `xvfb-run` display (measured PASS on the RTX 3070 Ti).
  A 1080p software run crashed the renderer process; `--allow-software` uses a smaller viewport and a
  short sample and labels the result `SOFTWARE-BASELINE`, never `PASS`.
- `gl.finish()` is required in the perf loop: without it the browser reports 60 fps for a scene it
  renders at ~6 fps (measured), because submission is not execution.
- Audio is gated on the cue log; audibility and mix quality are human checks. The bank is OFF by
  default (`utils/audioSettings.ts`, owner decision).
- Post-FX default-on needs the screenshot/pixel E2E gates; it stays opt-in until then.
- Art quality, concept likeness and feel stay owner P2.

## Evidence locations

`asset-pipeline/reports/engine-integration-21/` — `assert-cover/`, `assert-move/`, `assert-audio/`
(`verdict.txt`), `postfx-3/`, `shot-vfx/`, `perf-sw-baseline/`, plus the earlier cover/move runs and
the frozen `engine-before.ts`/`cover-before.ts` control sources.
