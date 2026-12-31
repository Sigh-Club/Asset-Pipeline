// Run the actual game placement helper in Node without booting the combat UI.
import {registerHooks} from 'node:module';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
registerHooks({resolve(spec,context,next){
  if(spec==='../utils/coverSystem' && context.parentURL?.endsWith('/coverPresentation.ts'))spec+='.ts';
  return next(spec,context);
}});
const {kneelPose}=await import('../../Imperium-of-Ash/frontend/src/three/coverPresentation.ts');
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>PNG.sync.read(Buffer.from(await blob.arrayBuffer()));
const dir=process.argv[2];
const bytes=new Uint8Array(fs.readFileSync(dir+'/bar_unit.glb'));
const {scene,animations}=await new GLTFLoader().parseAsync(bytes.buffer,'');
const mixer=new T.AnimationMixer(scene), meshes=[], p=new T.Vector3();
scene.traverse(o=>{if(o.isMesh)meshes.push(o)});
const height=JSON.parse(fs.readFileSync('configs/plates/verified_field.json')).wall_height;
const report={};
for(const clip of animations.filter(c=>/^(cover_low_[lr]_idle|walk|run|cover_exit_zero|idle|aim)$/.test(c.name))){
 const action=mixer.clipAction(clip).setLoop(T.LoopOnce,1);
 action.clampWhenFinished=true; action.reset().play();
 const hz=96, n=Math.round(clip.duration*hz);
 const {yaw,distance}=kneelPose({x:0,y:-1},clip.name.includes('_r_')?'right':'left',0);
 let gap=Infinity,top=-Infinity,floor=Infinity,hover=-Infinity;
 const track=[];
 for(let i=0;i<=n;i++){
  mixer.setTime(i*clip.duration/n);scene.updateMatrixWorld(true);
  let bottom=Infinity;
  for(const mesh of meshes)for(let j=0;j<mesh.geometry.attributes.position.count;j++){
   mesh.getVertexPosition(j,p).applyMatrix4(mesh.matrixWorld);
   bottom=Math.min(bottom,p.y);top=Math.max(top,p.y);
   if(p.y<=height)gap=Math.min(gap,distance-.095+p.z*Math.cos(yaw)-p.x*Math.sin(yaw));
  }
  if(clip.name==="run" && process.env.TRACE) console.error(i,(bottom*1000).toFixed(1));
  floor=Math.min(floor,bottom);hover=Math.max(hover,bottom);
  const foot=scene.getObjectByName('foot_l').getWorldPosition(p);
  const sample=[i/hz,foot.y,foot.z];
  scene.getObjectByName('foot_r').getWorldPosition(p);
  track.push([...sample,p.y,p.z,bottom]);
 }
 report[clip.name]={floor,hover,top,...(clip.name.startsWith('cover')?{gap}:{}),...(['walk','run'].includes(clip.name)?{track}:{})};
 action.stop();
}
console.log(JSON.stringify(report,null,2));
if(process.argv.includes('--check')){
 for(const side of ['l','r']){
  const pose=report['cover_low_'+side+'_idle'];
  assert(pose.top<height,side+' hold exposed above rim');
  assert(pose.gap>0,side+' intersects wall');
 }
 for(const [name,pose] of Object.entries(report)){
  assert(pose.floor>-.005,name+' penetrates floor over 5 mm');
  if(name!=='run')assert(pose.hover<.005,name+' lost ground contact');
  else assert(pose.hover>.005 && pose.hover<.10,'Expected a short airborne run phase');
 }
 for(const name of ['walk','run']){
  const {track}=report[name], n=track.length-1;
  assert.equal(n%4,0,name+' exported loop has extra samples');
  // Walking has continuous support. Running has two brief flight intervals.
  const half=name==='run'?3*n/16:n/4;
  const speed=(track[0][2]-track[half][2])/track[half][0];
  assert(speed>0,name+' reversed support');
  for(let i=n/2-half;i<=n/2+half;i++){
   assert(track[i][5]<.005,name+" airborne right support");
   const delta=track[i][4]-track[n/2][4]+speed*(track[i][0]-track[n/2][0]);
   assert(Math.abs(delta)<.005,name+' right support slide');
  }
  for(let i=0;i<=n;i++){
   if(i>half && i<n-half)continue;
   assert(track[i][5]<.005,name+" airborne left support");
   const t=track[i][0]-(i>n/2?track[n][0]:0);
   assert(Math.abs(track[i][2]+speed*t-track[0][2])<.005,name+' support slide');
  }
 }
}
