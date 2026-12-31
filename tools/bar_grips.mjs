// Independent wrist and ankle tracking on actual exported tracks.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>PNG.sync.read(Buffer.from(await blob.arrayBuffer()));
const dir=process.argv[2];
const data=new Uint8Array(fs.readFileSync(dir+'/bar_unit.glb'));
const {scene,animations}=await new GLTFLoader().parseAsync(data.buffer,'');
const mixer=new T.AnimationMixer(scene);
const position=n=>scene.getObjectByName(n).getWorldPosition(new T.Vector3());
const report=[];
for(const clip of animations){
 const action=mixer.clipAction(clip).setLoop(T.LoopOnce,1);
 action.clampWhenFinished=true;
 action.reset().play();
 const steps=Math.ceil(clip.duration*96);
 const row={clip:clip.name,samples:steps+1,wrist:0,ankle:0};
 let start;
 for(let i=0;i<=steps;i++){
  mixer.setTime(clip.duration*i/steps);
  scene.updateMatrixWorld(true);
  const feet=['foot_l','foot_r'].map(position);
  start??=feet;
  for(const [j,[hand,target]] of [['hand_l','SupportTarget'],['hand_r','RearTarget']].entries()){
    row.wrist=Math.max(row.wrist,position(hand).distanceTo(position(target)));
    row.ankle=Math.max(row.ankle,feet[j].distanceTo(start[j]));
  }
 }
 assert(Number.isFinite(row.wrist)&&Number.isFinite(row.ankle));
 report.push(row);
 action.stop();
}
report.sort((a,b)=>b.wrist-a.wrist);
fs.writeFileSync(dir+'/grips.json',JSON.stringify(report,null,2));
console.log(report.slice(0,3),report.find(r=>r.clip==='cover_low_l_idle'));
