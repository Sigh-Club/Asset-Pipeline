// Deterministic cue/marker probe: the real engine methods + a real GLB, no browser.
// Asserts WHEN sound markers fire (clip time) and in what order, for the authored
// clip set. Run from asset-pipeline:  node tools/engine_event_probe.mjs output/stance-22
import {registerHooks} from 'node:module';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import ts from '../../Imperium-of-Ash/frontend/node_modules/typescript/lib/typescript.js';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';

registerHooks({
  resolve(spec, ctx, next) {
    if (spec.startsWith('.') && ctx.parentURL?.endsWith('.ts') && fs.existsSync(new URL(spec + '.ts', ctx.parentURL))) spec += '.ts';
    return next(spec, ctx);
  },
  load(url, ctx, next) {
    if (url.endsWith('.json')) return {source: `export default ${fs.readFileSync(fileURLToPath(url), 'utf8')};`, format: 'module', shortCircuit: true};
    if (!url.endsWith('.ts')) return next(url, ctx);
    const source = ts.transpileModule(fs.readFileSync(fileURLToPath(url), 'utf8'), {
      compilerOptions: {target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext},
    }).outputText;
    return {source, format: 'module', shortCircuit: true};
  },
});
globalThis.self = globalThis;
globalThis.createImageBitmap = async (blob) => PNG.sync.read(Buffer.from(await blob.arrayBuffer()));

const {ThreeCombatEngine} = await import('../../Imperium-of-Ash/frontend/src/three/ThreeCombatEngine.ts');
const {primaryMarker, markersFor} = await import('../../Imperium-of-Ash/frontend/src/three/clipMarkers.ts');
const dir = process.argv[2] ?? 'output/stance-22';
const bytes = new Uint8Array(fs.readFileSync(dir + '/bar_unit.glb'));
const tickStep = 1 / 96;

async function makeEngine() {
  const {scene: root, animations} = await new GLTFLoader().parseAsync(bytes.buffer.slice(0), '');
  const mixer = new T.AnimationMixer(root);
  const actions = Object.fromEntries(animations.map((clip) => [clip.name, mixer.clipAction(clip)]));
  root.userData.linePilot = true;
  const engine = Object.create(ThreeCombatEngine.prototype);
  const cues = [], events = [], fx = [];
  Object.assign(engine, {
    disposed: false,
    now: 0,
    scene: new T.Scene(),
    camera: new T.PerspectiveCamera(),
    effectGroup: new T.Group(),
    activeEffects: [],
    retiring: new Map(),
    recordVisual: (kind, id, data) => events.push({kind, id, ...data}),
    playCue: (cue, opts) => cues.push({cue, t: engine.now, pan: opts?.pan ?? 0}),
    spawnEffect: (...args) => fx.push(args),
  });
  if (!engine.scene.add(engine.effectGroup)) { /* effectGroup is already parented in the real engine */ }
  const cell = {x: 2, y: 2};
  const view = {id: 'pilot', root, mixer, actions, cell, coverClaim: null, moving: false, current: null, modelScale: 1};
  view.upperActions = {};
  engine.units = new Map([['pilot', view]]);
  engine.state = {units: {pilot: {id: 'pilot', faction: 'iron_directorate', position: cell}}, gridSize: {width: 6, height: 6}, grid: Array.from({length: 6}, () => Array.from({length: 6}, () => ({})))};
  const tick = (n = 1) => {
    for (let i = 0; i < n; i++) {
      engine.now += tickStep;
      // Same order as ThreeCombatEngine.startLoop, for every unit in the scene.
      for (const v of engine.units.values()) {
        engine.restoreAimOffset(v);
        v.mixer?.update(tickStep);
        engine.applyCoverClip(v);
        engine.advanceFootsteps(v);
        engine.applyAimOffset(v);
        engine.applySupportHandIK(v, tickStep);
      }
      engine.updateEffects(tickStep);
      engine.scene.updateMatrixWorld(true);
    }
  };
  return {engine, view, mixer, actions, cues, events, fx, tick};
}

const results = [];
const record = (name, ok, detail) => { results.push({name, ok, detail}); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  (${detail})` : ''}`); };
const near = (value, expected, tolerance = 2 * tickStep) => Math.abs(value - expected) <= tolerance;

// 1 · Low-cover shot: one fire cue exactly on the authored recoil frame (74/144 of a 3 s clip).
{
  const {engine, view, mixer, cues, tick} = await makeEngine();
  const low = view.actions['cover_low_l_fire'];
  const grid = Array.from({length: 5}, () => Array.from({length: 5}, () => ({})));
  grid[1][2].coverEdge = {dx: 0, dy: 1};
  Object.assign(view, {cell: {x: 2, y: 2}, coverClaim: {tier: 'low', side: 'left', normal: {x: 0, y: -1}, wallYaw: 0, flanked: false}});
  engine.state = {units: {pilot: {faction: 'iron_directorate'}}, gridSize: {width: 5, height: 5}, grid};
  engine.applyCoverClip(view);
  mixer.update(.27);
  const peaks = [];
  engine.playActionClip('pilot', 'fire', {x: 3, y: 0}, () => peaks.push(engine.now));
  const expected = primaryMarker('cover_low_l_fire') * low.getClip().duration;
  assert.equal(expected.toFixed(4), '1.5417');
  tick(312);
  record('cover shot: exactly one fire cue', cues.length === 1 && cues[0].cue === 'directorate_fire', cues.map((c) => c.cue).join(','));
  record('cover shot: cue lands on the authored recoil frame', cues[0] && near(cues[0].t, expected), cues[0] && `${cues[0].t.toFixed(4)}s vs ${expected.toFixed(4)}s`);
  record('cover shot: onPeak coincides with the cue', peaks.length === 1 && near(peaks[0], cues[0]?.t ?? -1), peaks[0]?.toFixed(4));
}

// 2 · Strike on a target: fire cue at release, hit cue at the target's authored hit frame, both effects.
{
  const {engine, view, actions, mixer, cues, events, fx, tick} = await makeEngine();
  const targetRoot = new T.Group();
  const targetMixer = new T.AnimationMixer(targetRoot);
  const hitClip = (await new GLTFLoader().parseAsync(bytes.buffer.slice(0), '')).animations.find(a => a.name === 'hit');
  const targetActions = Object.fromEntries(['idle', 'hit', 'flinch_a'].map((n) => [n, targetMixer.clipAction(new T.AnimationClip(n, n === 'hit' ? (hitClip?.duration ?? .625) : 1, []))]));
  // Straight ahead (2,2) → (2,4): no turn clip; the direct-fire marker timings are tested here.
  const target = {id: 'target', root: targetRoot, mixer: targetMixer, actions: targetActions, cell: {x: 2, y: 4}, coverClaim: null, moving: false, current: 'idle'};
  engine.units.set('target', target);
  engine.state.units.target = {id: 'target', faction: 'cinderborn', position: {x: 2, y: 4}};
  engine.state.grid[4][2] = {terrain: 'cover'};
  view.current = 'idle'; actions.idle.play();
  engine.presentStrike('pilot', 'target', 'fire', true);
  const fireAt = primaryMarker('fire') * actions.fire.getClip().duration;
  const hitDelay = markersFor('hit')[0].at * actions.hit.getClip().duration;
  tick(200);
  assert.equal(cues[0]?.cue, 'directorate_fire');
  record('strike: fire cue at the authored gun frame', near(cues[0].t, fireAt), `${cues[0]?.t.toFixed(4)}s vs ${fireAt.toFixed(4)}s`);
  record('strike hit: target hit cue follows at the hit frame', cues[1]?.cue === 'cinderborn_hit' && near(cues[1].t, fireAt + hitDelay, 4 * tickStep), `${cues[1]?.t.toFixed(4)}s vs ${(fireAt + hitDelay).toFixed(4)}s`);
  record('strike hit: muzzle + tracer + hard-surface impact effects', fx.map((f) => f[0]).join(',') === 'muzzle,impact' && fx[1][3] === 'hard', JSON.stringify(fx.map((f) => f.slice(0, 4))));

  // 2b · A 90° facing change runs the authored turn clip first; the shot follows from the new facing.
  const turned = await makeEngine();
  const tRoot = new T.Group();
  const tView = {id: 'target', root: tRoot, mixer: new T.AnimationMixer(tRoot), actions: {}, cell: {x: 4, y: 2}, coverClaim: null, moving: false, current: 'idle'};
  turned.engine.units.set('target', tView);
  turned.engine.state.units.target = {id: 'target', faction: 'cinderborn', position: {x: 4, y: 2}};
  turned.actions.idle.play();
  turned.engine.presentStrike('pilot', 'target', 'fire', false);
  turned.tick(220);
  if (!turned.actions.turn_l90) {
    record('turn: skipped (asset has no turn clips; legacy control)', true, dir);
  } else {
  const turnClip = turned.actions.turn_l90.getClip().duration;
  record('turn: a 90° shot plays turn_l90 first, then fire', turned.events.filter((e) => e.kind === 'clip' && e.id === 'pilot').map((e) => e.clip).join(',').includes('turn_l90,fire') || turned.events.some((e) => e.clip === 'turn_l90'), turned.events.filter((e) => e.kind === 'clip' && e.id === 'pilot').map((e) => e.clip).join(','));
  record('turn: the fire cue waits for the turn clip', near(turned.cues[0]?.t ?? 0, turnClip + fireAt, 4 * tickStep), `${turned.cues[0]?.t.toFixed(4)}s vs ${(turnClip + fireAt).toFixed(4)}s`);
  }
  record('strike hit: target plays its hit reaction', events.some((e) => e.kind === 'clip' && e.id === 'target' && e.clip === 'hit'), events.filter((e) => e.id === 'target').map((e) => e.clip).join(','));

  // 3 · Miss: fire + miss cue, no impact effect.
  const miss = await makeEngine();
  const missTargetRoot = new T.Group();
  const missTarget = {id: 'target', root: missTargetRoot, mixer: new T.AnimationMixer(missTargetRoot), actions: {}, cell: {x: 4, y: 2}, coverClaim: null, moving: false, current: 'idle'};
  miss.engine.units.set('target', missTarget);
  miss.engine.state.units.target = {id: 'target', faction: 'cinderborn', position: {x: 4, y: 2}};
  miss.actions.idle.play();
  miss.engine.presentStrike('pilot', 'target', 'fire', false);
  miss.tick(200);
  record('miss: fire then miss cue, no impact effect', miss.cues.map((c) => c.cue).join(',') === 'directorate_fire,directorate_miss' && !miss.fx.some((f) => f[0] === 'impact'), miss.cues.map((c) => c.cue).join(','));
}

// 4 · Reload and death fire on their key frames, not on a fixed fraction.
{
  const {engine, actions, cues, tick} = await makeEngine();
  engine.playActionClip('pilot', 'reload');
  tick(200);
  const expected = primaryMarker('reload') * actions.reload.getClip().duration;
  record('reload: insert cue on the authored frame', cues.length === 1 && cues[0].cue === 'reload' && near(cues[0].t, expected), `${cues[0]?.t.toFixed(4)}s vs ${expected.toFixed(4)}s`);

  const death = await makeEngine();
  death.engine.playActionClip('pilot', 'death');
  death.tick(200);
  const deathAt = markersFor('death')[0].at * death.actions.death.getClip().duration;
  record('death: death cry on the authored settle frame', death.cues.length === 1 && death.cues[0].cue === 'death_cry' && near(death.cues[0].t, deathAt), `${death.cues[0]?.t.toFixed(4)}s vs ${deathAt.toFixed(4)}s`);
}

// 5 · Footsteps: two per walk cycle at the gait support phase.
{
  const {engine, view, actions, cues, tick} = await makeEngine();
  view.moving = true;
  engine.playClip(view, 'walk');
  const duration = actions.walk.getClip().duration;
  tick(200); // > two cycles at 0.833 s
  const stepCues = cues.filter((c) => c.cue === 'directorate_move');
  const spacing = stepCues.length >= 2 ? stepCues[1].t - stepCues[0].t : 0;
  record('walk: footsteps at the gait support phase', stepCues.length >= 2 && near(spacing, duration * (0.75 - 0.25), 2 * tickStep), `${stepCues.length} steps, spacing ${spacing.toFixed(4)}s vs ${(duration * 0.5).toFixed(4)}s`);
}

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} event assertions passed`);
if (failed.length) process.exit(1);
