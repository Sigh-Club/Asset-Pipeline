// bar_three.mjs — usability proof: load a unit GLB in the game's own Three.js and play every clip.
// Usage: node tools/bar_three.mjs <unit.glb>
// Exit 0 when it loads, skins, every clip produces finite motion, and the model sits on the ground.
import fs from 'node:fs';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
globalThis.self = globalThis;
globalThis.createImageBitmap = async blob => PNG.sync.read(Buffer.from(await blob.arrayBuffer()));

const file = process.argv[2];
if (!file) { console.error('usage: bar_three.mjs <unit.glb>'); process.exit(2); }
const bytes = new Uint8Array(fs.readFileSync(file));
const {scene, animations} = await new GLTFLoader().parseAsync(bytes.buffer, '');

const meshes = [];
scene.traverse(o => { if (o.isMesh) meshes.push(o); });
const skinned = meshes.filter(o => o.isSkinnedMesh);
if (!skinned.length) { console.error('no skinned mesh'); process.exit(1); }
if (!animations.length) { console.error('no animation clips'); process.exit(1); }

const mixer = new T.AnimationMixer(scene);
const v = new T.Vector3();
const errors = [];
const clips = [];

for (const clip of animations) {
  const action = mixer.clipAction(clip);
  action.reset().play();
  const dur = clip.duration;
  let moved = 0;
  let minY = Infinity, maxY = -Infinity, finite = true;
  let first = null;
  const steps = Math.max(2, Math.min(24, Math.round(dur * 12)));
  for (let i = 0; i <= steps; i++) {
    mixer.setTime((dur * i) / steps);
    scene.updateMatrixWorld(true);
    const snap = [];
    for (const mesh of skinned) {
      const attr = mesh.geometry.attributes.position;
      for (let j = 0; j < attr.count; j++) {
        mesh.getVertexPosition(j, v).applyMatrix4(mesh.matrixWorld);
        if (!Number.isFinite(v.x + v.y + v.z)) finite = false;
        minY = Math.min(minY, v.y); maxY = Math.max(maxY, v.y);
        if (j % 37 === 0) snap.push(v.x, v.y, v.z);
      }
    }
    if (first === null) first = snap;
    else for (let k = 0; k < snap.length; k++) moved = Math.max(moved, Math.abs(snap[k] - first[k]));
  }
  action.stop();
  clips.push({name: clip.name, duration: +dur.toFixed(3), moved: +moved.toFixed(4), minY: +minY.toFixed(4), maxY: +maxY.toFixed(4)});
  if (!finite) errors.push(`clip ${clip.name}: non-finite vertex`);
  if (moved < 0.002) errors.push(`clip ${clip.name}: static (${moved})`);
  if (minY < -0.05) errors.push(`clip ${clip.name}: below floor (${minY})`);
}

mixer.stopAllAction();
mixer.setTime(0);
scene.updateMatrixWorld(true);
console.log(JSON.stringify({
  ok: errors.length === 0,
  meshes: meshes.length, skinned: skinned.length, clips: clips.length,
  height: +(Math.max(...clips.map(c => c.maxY)) - Math.min(...clips.map(c => c.minY))).toFixed(3),
  errors,
}));
process.exit(errors.length ? 1 : 0);
