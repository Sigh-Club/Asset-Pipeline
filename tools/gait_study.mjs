import fs from 'node:fs';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>PNG.sync.read(Buffer.from(await blob.arrayBuffer()));
// Study aggregate motion only. No reference tracks or geometry exported.
for(const path of process.argv.slice(2)){
 const {scene,animations}=await new GLTFLoader().parseAsync(new Uint8Array(fs.readFileSync(path)).buffer,'');
 const mixer=new T.AnimationMixer(scene);
 const ref=!!scene.getObjectByName('bip01_pelvis');
 const point=(bone,s='')=>scene.getObjectByName(ref?'bip01_'+(s?s+'_':'')+bone:bone+(s?'_'+s:'')).getWorldPosition(new T.Vector3());
 console.log(path);
 for(const name of ['walk','run']){
  const clip=animations.find(a=>a.name===name);
  const action=mixer.clipAction(clip).play();
  const rows=[];
  for(let i=0;i<100;i++){
   mixer.setTime(clip.duration*i/100);scene.updateMatrixWorld(true);
   const hip=point('pelvis'),head=point('head'),l=point('foot','l'),r=point('foot','r');
   const leg=point('thigh','l').distanceTo(point('calf','l'))+point('calf','l').distanceTo(l);
   const arm=point('hand','l').sub(hip);
   const dir=head.sub(hip);
   rows.push([Math.abs(l.z-r.z)/leg,l.y/leg,hip.y/leg,hip.x/leg,Math.atan2(dir.z,dir.y)*180/Math.PI,arm.y/leg,arm.z/leg,Math.min(l.y,r.y)/leg]);
  }
  console.log(name,clip.duration.toFixed(3),rows[0].map((_,i)=>{
   const col=rows.map(r=>r[i]);return [Math.min(...col),Math.max(...col)].map(v=>v.toFixed(3)).join('..');
  }).join(' '));
  action.stop();
 }
}
