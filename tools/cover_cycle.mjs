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
const {kneelPose,riseWeight}=await import('../../Imperium-of-Ash/frontend/src/three/coverPresentation.ts');
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>PNG.sync.read(Buffer.from(await blob.arrayBuffer()));
const dir=process.argv[2];
const bytes=new Uint8Array(fs.readFileSync(dir+'/bar_unit.glb'));
const {scene,animations}=await new GLTFLoader().parseAsync(bytes.buffer,'');
const mixer=new T.AnimationMixer(scene), meshes=[], p=new T.Vector3();
scene.traverse(o=>{if(o.isMesh)meshes.push(o)});
const height=JSON.parse(fs.readFileSync('configs/plates/verified_field.json')).wall_height;
const {facingRadians}=await import('../../Imperium-of-Ash/frontend/src/three/gridMath.ts');
const point=name=>scene.getObjectByName(name).getWorldPosition(new T.Vector3());
const {resolveClipName,isLoopingState}=await import('../../Imperium-of-Ash/frontend/src/three/unitLoadouts.ts');
const result={};
const blended=process.argv.includes('--blend');
const corrected=process.argv.includes('--aim-adapter');
const degrees=process.argv.includes('--angle')?Number(process.argv[process.argv.indexOf('--angle')+1]):0;
const bearing=degrees*Math.PI/180;
const {applyCoverAim}=await import('./cover_aim.mjs');
for(const side of ['left','right']){
 const name='cover_low_'+side[0]+'_fire';
 const clip=animations.find(c=>c.name===name);
 assert(clip,'Missing '+name);
 assert.equal(resolveClipName(name,animations.map(a=>a.name)),name);
 assert(!isLoopingState(name));
 const idle=mixer.clipAction(animations.find(c=>c.name===name.replace('_fire','_idle')));
 const action=mixer.clipAction(clip).setLoop(T.LoopOnce,1);
 action.clampWhenFinished=true;action.reset();
 if(blended){
  idle.reset().play();
  mixer.update(.27);
  idle.fadeOut(.18);
  action.fadeIn(.18);
 }
 action.play();
 const n=Math.round(clip.duration*96), normal={x:0,y:-1};
 let gap=Infinity,top=-Infinity,bottom=Infinity,grip=0,peak,critical,travel=0,prev;
 const frames=[];
 for(let i=0;i<=n+(blended?18:0);i++){
  const t=Math.min(1,i/n),pose=kneelPose(normal,side,t);
  const delta=facingRadians(Math.sin(bearing),-Math.cos(bearing))-pose.yaw;
  const yaw=pose.yaw+Math.atan2(Math.sin(delta),Math.cos(delta))*riseWeight(t);
  scene.position.z=pose.distance;
  scene.rotation.y=yaw;
  if(blended){
   if(i===n+1){action.fadeOut(.18);idle.reset().fadeIn(.18).play();}
   mixer.update(i?clip.duration/n:0);
  }else mixer.setTime(t*clip.duration);
  scene.updateMatrixWorld(true);
  const restore=corrected?applyCoverAim(scene,pose.yaw,facingRadians(0,-1),facingRadians(Math.sin(bearing),-Math.cos(bearing)),riseWeight(t)):null;
  let floor=Infinity;
  for(const mesh of meshes)for(let j=0;j<mesh.geometry.attributes.position.count;j++){
   mesh.getVertexPosition(j,p).applyMatrix4(mesh.matrixWorld);
   floor=Math.min(floor,p.y);
   if(i===0||i>=n)top=Math.max(top,p.y);
   if(p.y<=height && p.z-.095<gap){gap=p.z-.095;critical=[t,mesh.name];}
  }
  bottom=Math.min(bottom,floor);
  const feet=['foot_l','foot_r'].map(point);
  if(prev)travel+=Math.min(...feet.map((f,j)=>f.distanceTo(prev[j])));
  prev=feet;
  for(const [hand,target] of [['hand_l','SupportTarget'],['hand_r','RearTarget']])
   grip=Math.max(grip,point(hand).distanceTo(point(target)));
  if(i===n/2)peak=point('SupportTarget').y;
  if(i%4===0 && i<=n)frames.push([scene.rotation.y,pose.distance]);
  restore?.();
 }
 result[side]={gap,critical,bottom,top,peak,grip,travel,frames};
 action.stop();idle.stop();
}
console.log(JSON.stringify(result,null,2));
for(const test of Object.values(result)){
 assert(test.travel<.10,"Excess cumulative movement of the slower ankle");
 assert(test.gap>0 && test.bottom>-.005 && test.top<=height && test.peak>height && test.grip<.005);
}
