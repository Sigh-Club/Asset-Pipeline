// Isolated playback adapter for the line pilot. Apply after mixer.update,
// restore before the next update. Coordinates use game +Y up and +Z forward.
import {Quaternion,Vector3} from '../../Imperium-of-Ash/frontend/node_modules/three/build/three.module.js';
export function applyCoverAim(scene,from,normalYaw,targetYaw,rise){
 const wrap=x=>Math.atan2(Math.sin(x),Math.cos(x));
 const offset=wrap(targetYaw-normalYaw);
 if(Math.abs(offset)>Math.PI/4+1e-6)throw new RangeError('Reposition for targets beyond 45 degrees');
 scene.rotation.y=from+wrap(normalYaw-from)*rise;
 scene.updateMatrixWorld(true);
 const spine=scene.getObjectByName('spine_01');
 const original=spine.quaternion.clone();
 const localUp=new Vector3(0,1,0).applyQuaternion(spine.parent.getWorldQuaternion(new Quaternion()).invert());
 spine.quaternion.premultiply(new Quaternion().setFromAxisAngle(localUp,offset*rise*rise));
 scene.updateMatrixWorld(true);
 return ()=>spine.quaternion.copy(original);
}
