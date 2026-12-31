// Mechanical regression checks for the equipped left-lead infantry pilot only.
import assert from 'node:assert/strict';
import {report} from "./stance_probe.mjs";
const {idle,aim,cover_low_l_idle:left,cover_low_r_idle:right}=report;
assert(idle.ankleStaggerM>0.1,'Feet aligned or wrong lead');
assert(idle.hipHeightM-aim.hipHeightM>.02,'No visible knee loading');
assert(aim.estimatedCenter[2]-idle.estimatedCenter[2]>.03,'No forward shift');
assert(left.hipHeightM<aim.hipHeightM-.2,'Insufficient change in cover');
assert(left.estimatedCenter[0]>right.estimatedCenter[0],'Cover sides indistinguishable or swapped');
for(const [name,p] of Object.entries(report)){
 assert(p.maxAnkleShiftM<.005,name+' planted ankle moved over 5 mm');
 assert(p.projectionAlongAnkles>0 && p.projectionAlongAnkles<1,name+' projection outside ankle span');
}
console.log('Mechanical checks only. Review contact and silhouette visually.');
