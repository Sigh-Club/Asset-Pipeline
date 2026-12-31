// Test-only rendered fixture: actual engine and captured demo map, no shipping hooks.
// @ts-nocheck -- deliberate access to engine internals for deterministic regression sampling.
import * as T from '../../../Imperium-of-Ash/frontend/node_modules/three';
import { ThreeCombatEngine } from '../../../Imperium-of-Ash/frontend/src/three/ThreeCombatEngine';
import { gridToWorld } from '../../../Imperium-of-Ash/frontend/src/three/gridMath';
import { unitModelUrl } from '../../../Imperium-of-Ash/frontend/src/three/unitModels';

const state = await (await fetch('/fixture.json')).json();
const pilot = state.units['pu-1'];
state.units = { 'pu-1': pilot };
state.selectedUnitId = null;
state.highlightedCells = [];
state.targetableUnitIds = [];
sessionStorage.setItem('ioa-reveal', '1');
const engine = new ThreeCombatEngine(document.body, new Proxy({}, { get: () => () => {} }));
cancelAnimationFrame(engine.frameHandle);
await engine.loadUnitModel(unitModelUrl('iron_directorate', 'line_infantry')!);
engine.setState(state);
const view = engine.units.get('pu-1');
let elapsed = 0;
let peaks = [];
let events = [];
let targetPoint;
let clockMs;
let rafQueue=[];
const nativeNow=performance.now.bind(performance);
const originalRecord = engine.recordVisual.bind(engine);
engine.recordVisual = (kind, id, data) => { events.push({ kind, ...data }); originalRecord(kind, id, data); };
function tick(dt) {
  elapsed += dt;
  if(clockMs!==undefined)clockMs+=dt*1000;
  engine.restoreAimOffset(view);
  view.mixer.update(dt);
  engine.applyCoverClip(view);
  engine.advanceFootsteps(view);
  engine.applyAimOffset(view);
  engine.applySupportHandIK(view, dt);
  engine.updateEffects(dt);
  const callbacks=rafQueue;rafQueue=[];
  for(const callback of callbacks)callback(clockMs);
  engine.scene.updateMatrixWorld(true);
}
function frame(camera = 'profile') {
  const p = gridToWorld(view.cell.x, view.cell.y, state.gridSize, 0);
  const target = new T.Vector3(p.x, p.y + .85, p.z - .45);
  const offset = camera === 'tactical' ? new T.Vector3(6, 9, 9)
    : camera === 'front' ? new T.Vector3(1, 1.2, 4.8) : new T.Vector3(4.5, 1.4, 1.8);
  engine.camera.position.copy(target).add(offset);
  engine.camera.lookAt(target);
  engine.camera.updateMatrixWorld(true);
  if (engine.composer) engine.composer.render(1/60);
  else engine.renderer.render(engine.scene, engine.camera);
}
function snapshot() {
  const point = name => view.root.getObjectByName(name).getWorldPosition(new T.Vector3()).toArray();
  return { time: elapsed, current: view.current, feet: ['foot_l','foot_r'].map(point),
    hands: ['hand_l','hand_r'].map(point), root: view.root.position.toArray(),
    yaw: view.root.rotation.y, peak: [...peaks], events: [...events],
    claim: view.coverClaim, profile: view.root.userData.motionProfile, moving:view.moving,
    gait: [...engine.unitLocomotion.entries()],
    contracts: [...(engine.unitContracts?.values() ?? [])],
    audio: [...(engine.audio?.played ?? [])],
    effects: engine.effectGroup.children.length,
    gripError: Math.max(...[['hand_l','SupportTarget'],['hand_r','RearTarget']].map(([a,b]) =>
      new T.Vector3(...point(a)).distanceTo(new T.Vector3(...point(b))))),
  };
}
function reset(side = 'left') {
  engine.restoreAimOffset(view);
  view.mixer.stopAllAction();
  view.activePose = undefined;
  view.pendingBeats = [];
  view.current = null;
  view.moving = false;
  view.coverClaim = engine.coverClaimFor(pilot, state, { side });
  view.coverClaim.side = side;
  engine.applyCoverClip(view);
  tick(.27);
  elapsed = 0; peaks = []; events = [];
}
function wallBounds() {
  return engine.fogBatches.flatMap(({mesh,cells})=>cells.flatMap((cell,i)=>{
    if(cell.x!==10 || cell.y!==21)return [];
    mesh.geometry.computeBoundingBox();
    const matrix=new T.Matrix4();mesh.getMatrixAt(i,matrix);matrix.premultiply(mesh.matrixWorld);
    return [mesh.geometry.boundingBox.clone().applyMatrix4(matrix)];
  }));
}
function collisionProbe() {
  const boxes=wallBounds(); let inside=0,depth=0; const parts={};
  view.root.traverse(mesh=>{
    if(!mesh.isSkinnedMesh)return;
    mesh.skeleton.update();
    const p=new T.Vector3();let count=0;
    for(let i=0;i<mesh.geometry.attributes.position.count;i++) {
      mesh.getVertexPosition(i,p).applyMatrix4(mesh.matrixWorld);
      for(const box of boxes) if(box.containsPoint(p)) {
        count++;depth=Math.max(depth,Math.min(...['x','y','z'].flatMap(k=>[p[k]-box.min[k],box.max[k]-p[k]])));
      }
    }
    if(count)parts[mesh.name]=count; inside+=count;
  });
  return {inside,depth,parts};
}
function weaponProbe() {
  const marker = view.root.getObjectByName('RearTarget');
  // Weapon construction space from field_equipment.py; muzzle is the front cap,
  // not the hand origin. +X is the bore. No replacement proxy geometry.
  const muzzle = marker.localToWorld(new T.Vector3(.707,.011,.085));
  const breech = marker.localToWorld(new T.Vector3(.149,.011,.085));
  const direction = muzzle.clone().sub(breech).normalize();
  const desired = new T.Vector3(targetPoint.x-muzzle.x,0,targetPoint.z-muzzle.z).normalize();
  const planar = new T.Vector3(direction.x,0,direction.z).normalize();
  const ray = new T.Raycaster(breech,direction,0,breech.distanceTo(muzzle)+.1);
  const hits = ray.intersectObject(engine.boardGroup,true).filter(h=>h.object.visible && h.object.material?.opacity !== 0);
  const walls = wallBounds().map(box=>({min:box.min.toArray(),max:box.max.toArray()}));
  return { muzzle:muzzle.toArray(), direction:direction.toArray(),
    targetYawErrorDegrees:Math.acos(T.MathUtils.clamp(planar.dot(desired),-1,1))*180/Math.PI,
    barrelHits:hits.map(h=>({distance:h.distance,point:h.point.toArray(),instance:h.instanceId})), walls };
}
reset();
window.review = { engine, view, state, reset, frame, snapshot, tick, weaponProbe, collisionProbe,
  move(path) {
    if(clockMs===undefined){
      clockMs=nativeNow();
      performance.now=()=>clockMs;
      window.requestAnimationFrame=callback=>{rafQueue.push(callback);return rafQueue.length;};
    }
    const end=path.at(-1);
    engine.queueMovePath('pu-1',path);
    state.units['pu-1']={...state.units['pu-1'],position:{...end,z:0},coverTier:'',coverDirection:undefined};
    engine.setState(state);
  },
  fire(degrees) {
    const a = degrees * Math.PI / 180;
    const target = { x: view.cell.x + Math.sin(a) * 4, y: view.cell.y - Math.cos(a) * 4 };
    targetPoint=gridToWorld(target.x,target.y,state.gridSize,0);
    engine.playActionClip('pu-1','fire', target, () => peaks.push(elapsed));
  },
};
frame();
window.ready = true;
