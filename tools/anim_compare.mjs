// Animation family comparison: a candidate unit GLB vs the DoW2 reference corpus.
// Reports, per clip family, the clip count, mean duration and mean number of bones
// that actually articulate (local quaternion change > 8° from start to end of clip).
// Usage: node tools/anim_compare.mjs <unit.glb> <corpus-dir>
import fs from 'node:fs';
import path from 'node:path';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';
globalThis.self = globalThis;
globalThis.createImageBitmap = async (b) => PNG.sync.read(Buffer.from(await b.arrayBuffer()));

const FAMILIES = {
  idle: /idle(?!_?crouch)|(^|_)stand/i,
  locomotion: /walk|run|sprint/i,
  fire: /fire|shoot/i,
  reload: /reload/i,
  melee: /melee|swing/i,
  hit: /hit|flinch/i,
  death: /die|death/i,
  cover: /cover|crouch/i,
};

const deg = (a, b) => 2 * Math.acos(Math.min(1, Math.abs(a.dot(b)))) * 180 / Math.PI;

async function analyse(file) {
  const bytes = new Uint8Array(fs.readFileSync(file));
  const {scene, animations} = await new GLTFLoader().parseAsync(bytes.buffer.slice(0), '');
  const bones = [];
  scene.traverse((n) => { if (n.isBone) bones.push(n); });
  const rows = [];
  for (const clip of animations) {
    let family = Object.keys(FAMILIES).find((f) => FAMILIES[f].test(clip.name));
    if (!family) continue;
    const mixer = new T.AnimationMixer(scene);
    const act = mixer.clipAction(clip); act.play();
    const sample = (t) => {
      act.time = clip.duration * t; mixer.update(0); scene.updateMatrixWorld(true);
      return Object.fromEntries(bones.map((b) => [b.name, b.quaternion.clone()]));
    };
    // Max excursion from the first frame across the clip (a clip that returns to its
    // start pose — hit, reload — still articulates mid-clip; start-vs-end would miss it).
    const start = sample(0);
    const peak = Object.fromEntries(Object.keys(start).map((n) => [n, 0]));
    for (const t of [0.25, 0.5, 0.75, 0.98]) {
      const frame = sample(t);
      for (const n of Object.keys(start)) peak[n] = Math.max(peak[n], deg(start[n], frame[n]));
    }
    const articulated = Object.keys(start).filter((n) => peak[n] > 8).length;
    rows.push({name: clip.name, family, duration: clip.duration, articulated});
    act.stop(); mixer.uncacheRoot(scene);
  }
  return rows;
}

function summarise(rows) {
  const out = {};
  for (const family of Object.keys(FAMILIES)) {
    const list = rows.filter((r) => r.family === family);
    if (!list.length) continue;
    out[family] = {
      count: list.length,
      duration: +(list.reduce((s, r) => s + r.duration, 0) / list.length).toFixed(2),
      articulated: +(list.reduce((s, r) => s + r.articulated, 0) / list.length).toFixed(1),
    };
  }
  return out;
}

const [unitPath, corpusDir] = process.argv.slice(2);
if (!unitPath || !corpusDir) throw new Error('usage: anim_compare.mjs <unit.glb> <corpus-dir>');

const unit = summarise(await analyse(unitPath));
const corpusRows = [];
const files = fs.readdirSync(corpusDir).filter((f) => f.endsWith('.glb')).sort();
for (const f of files) {
  try { corpusRows.push(...await analyse(path.join(corpusDir, f))); } catch (_) { /* skip unreadable */ }
}
const corpus = summarise(corpusRows);

const families = [...new Set([...Object.keys(unit), ...Object.keys(corpus)])];
console.log(`candidate: ${path.basename(unitPath)}   corpus: ${files.length} units`);
console.log('family       | candidate clips / sec / articulated bones | DoW2 corpus clips / sec / articulated bones');
for (const family of families) {
  const u = unit[family], c = corpus[family];
  const fmt = (x) => x ? `${String(x.count).padStart(2)} / ${x.duration.toFixed(2)}s / ${x.articulated}` : '—';
  console.log(`${family.padEnd(12)} | ${fmt(u).padEnd(44)} | ${fmt(c)}`);
}
