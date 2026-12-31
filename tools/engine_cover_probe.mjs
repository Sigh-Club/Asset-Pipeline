// Run the actual game placement helper in Node without booting the combat UI.
import {registerHooks} from 'node:module';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {PNG} from '../../Imperium-of-Ash/node_modules/pngjs/lib/png.js';
import * as T from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../../Imperium-of-Ash/frontend/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import ts from '../../Imperium-of-Ash/frontend/node_modules/typescript/lib/typescript.js';
import {fileURLToPath} from 'node:url';
import {applyCoverAim} from './cover_aim.mjs';
// Run the actual TypeScript methods without constructing a WebGL renderer.
registerHooks({
 resolve(spec,ctx,next){
  if(spec.startsWith('.') && ctx.parentURL?.endsWith('.ts') && fs.existsSync(new URL(spec+'.ts',ctx.parentURL)))spec+='.ts';
  return next(spec,ctx);
 },
 load(url,ctx,next){
  // Node ESM needs an import attribute for JSON; the browser bundle does not. The
  // harness serves JSON as a module so the same sources run in both places.
  if(url.endsWith('.json'))return {source:`export default ${fs.readFileSync(fileURLToPath(url),'utf8')};`,format:'module',shortCircuit:true};
  if(!url.endsWith('.ts'))return next(url,ctx);
  const source=ts.transpileModule(fs.readFileSync(fileURLToPath(url),'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext}}).outputText;
  return {source,format:'module',shortCircuit:true};
 }
});
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>PNG.sync.read(Buffer.from(await blob.arrayBuffer()));
const {ThreeCombatEngine}=await import('../../Imperium-of-Ash/frontend/src/three/ThreeCombatEngine.ts');
const {riseWeight}=await import('../../Imperium-of-Ash/frontend/src/three/coverPresentation.ts');
const {primaryMarker}=await import('../../Imperium-of-Ash/frontend/src/three/clipMarkers.ts');
const bytes=new Uint8Array(fs.readFileSync(process.argv[2]+'/bar_unit.glb'));
const first=(await new GLTFLoader().parseAsync(bytes.buffer.slice(0),'')).scene;
let profile;first.traverse(n=>{if(n.userData.ioaMotionProfile)profile=n.userData.ioaMotionProfile;});
// Profiled assets use the engine's own restoration lifecycle; legacy assets are negative controls.
const modes=profile?['straight','engine-angle','out-of-arc']:['straight','stock-angle','adapter-angle'];
console.log(JSON.stringify({asset:process.argv[2],profile:profile??null}));
for(const side of ['left','right'])for(const mode of modes){
 const {scene:root,animations}=await new GLTFLoader().parseAsync(bytes.buffer.slice(0),'');
 const mixer=new T.AnimationMixer(root);
 const actions=Object.fromEntries(animations.map(c=>[c.name,mixer.clipAction(c)]));
 const engine=Object.create(ThreeCombatEngine.prototype);
 const grid=Array.from({length:5},()=>Array.from({length:5},()=>({})));
 grid[1][2].coverEdge={dx:0,dy:1};
 const view={id:'pilot',root,mixer,actions,cell:{x:2,y:2},coverClaim:{normal:{x:0,y:-1},side,tier:'low',wallYaw:0}};
 root.userData.linePilot=true;
 root.userData.motionProfile=profile; // createUnitView performs this copy on real loads
 const events=[];
 Object.assign(engine,{state:{grid,gridSize:{width:5,height:5},units:{pilot:{}}},units:new Map([['pilot',view]]),recordVisual:(kind,id,data)=>events.push(kind==='clip'?data.clip:kind)});
 engine.applyCoverClip(view);
 mixer.update(.27);
 const target=mode==='straight'?{x:2,y:0}:mode==='out-of-arc'?{x:4,y:2}:{x:3,y:0};
 const peaks=[];
 engine.playActionClip('pilot','fire',target,()=>peaks.push(mixer.time-.27));
 let prev,travel=0,restore,maxResidual=0;
 for(let i=0;i<=312;i++){
  engine.restoreAimOffset?.(view);
  restore?.();
  mixer.update(i?1/96:0);
  engine.applyCoverClip(view);
  if(mode==='adapter-angle' && view.activePose){
   const {from,action}=view.activePose;
   restore=applyCoverAim(root,from,Math.PI,Math.atan2(1,-2),riseWeight(action.time/action.getClip().duration));
  }else restore=null;
  if(view.activePose?.coverAimYaw!==undefined)maxResidual=Math.abs(view.activePose.coverAimYaw);
  root.updateMatrixWorld(true);
  const feet=['foot_l','foot_r'].map(k=>root.getObjectByName(k).getWorldPosition(new T.Vector3()));
  if(prev)travel+=Math.min(...feet.map((p,j)=>p.distanceTo(prev[j])));
  prev=feet;
 }
 console.log(JSON.stringify({side,mode,events,peaks,travel,z:root.position.z,residual:maxResidual}));
 if(mode==='out-of-arc'){
  assert(events.includes('cover-aim-reposition-required'),'out-of-arc must not pass silently');
  assert(travel>.1,'unsupported bearing needs repositioning, not a clamped shot');
  continue;
 }
 assert.deepEqual(events,['idle','fire','idle'].map(k=>'cover_low_'+side[0]+'_'+k));
 // The peak is the authored recoil marker (bar_stance.py frame 75 of 145), not 0.5 s.
 assert.equal(primaryMarker('cover_low_l_fire'),74/144);
 const expectedPeak=74/144*view.actions['cover_low_'+side[0]+'_fire'].getClip().duration;
 assert(peaks.length===1 && Math.abs(peaks[0]-expectedPeak)<.012,
   `peak ${peaks[0]} != authored ${expectedPeak}`);
 assert(Math.abs(root.position.z+.36)<1e-6);
 assert(mode==='stock-angle'?travel>.1:travel<.1);
 if(mode==='engine-angle')assert(maxResidual>0,'profile must aim at the target, not straight ahead');
}
if(profile){
 // The stock failure is preserved as a separate evidence file, never silently skipped.
 console.log('profiled asset: legacy stock-angle expectation remains in reports/engine-integration-21/stock');
}
