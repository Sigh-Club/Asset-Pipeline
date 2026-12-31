"""Build a self-contained WebGL playback page for the field review GLB."""
import json
from pathlib import Path
import sys
from offline_three import imports, lib, encoded

folder=Path(sys.argv[1])
html="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Imperium of Ash · Cover study</title>
<style>
body{background:#101922;color:#eef3f5;font:16px system-ui;max-width:940px;margin:auto;padding:2vh 3vw}
h1{font-size:1.6rem;margin:.3em 0}small{color:#f8ce85;letter-spacing:.12em}
canvas{width:100%;height:65vh;touch-action:none;cursor:grab;border-radius:6px}
button,select{background:#283944;border:1px solid #668492;color:white;padding:.7rem 1rem;border-radius:.3rem}
nav{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin:.8rem 0}
input{flex:1;accent-color:#ffd382}p{color:#b6c6d0}
</style>
<small>IMPERIUM OF ASH / MOTION REVIEW</small>
<h1>Iron Directorate · Low cover</h1>
<nav><select id="clips" aria-label="Animation"></select><button id="stance">Switch wall side</button>
<button id="rear">View from cover</button></nav><canvas></canvas><nav><button id="play">Pause</button><input aria-label="Playback time" type="range" id="time" min="0" max="1" step=".001" value="0">
<button id="wall">Hide wall</button><button id="front">Front</button><button id="side">Side</button></nav>
<p id="state">Loading local Three.js scene. WebGL2 required.</p>
<script type="importmap">IMPORTMAP</script>
<script type="module">
import * as T from 'three';
import {GLTFLoader} from 'loader';
const cfg=RECIPE;const poses=PLACEMENT;
const $=id=>document.getElementById(id);
const canvas=document.querySelector('canvas');
const render=new T.WebGLRenderer({canvas,antialias:true});
render.setPixelRatio(Math.min(devicePixelRatio,2));
render.shadowMap.enabled=true;
render.shadowMap.type=T.PCFSoftShadowMap;
const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.01,20);
scene.background=new T.Color(0x23323e);
const bytes=Uint8Array.from(atob('PAYLOAD'),c=>c.charCodeAt(0));
const unit=await new GLTFLoader().parseAsync(bytes.buffer,'');
unit.scene.traverse(o=>{if(o.isMesh){o.castShadow=o.receiveShadow=true}});
scene.add(unit.scene,new T.HemisphereLight(0xe7f1ff,0xc2cedd,1.55));
const key=new T.DirectionalLight(0xfff1dc,2.25);
key.position.set(3,5,2);key.castShadow=true;key.shadow.mapSize.set(1024,1024);
key.shadow.normalBias=.004;scene.add(key);
const rim=new T.DirectionalLight(0x9ccaff,1.6);rim.position.set(-3,3,-3);scene.add(rim);
const barrier=new T.Group();scene.add(barrier);
function box(parent,x,y,z,w,h,d,color){
 const m=new T.Mesh(new T.BoxGeometry(w,h,d),new T.MeshStandardMaterial({color}));
 m.position.set(x,y,z);m.receiveShadow=m.castShadow=true;parent.add(m);
}
box(scene,0,-.05,0,16,.1,16,0x485560);
for(let x of [-.69,0,.69]){
 box(barrier,x,cfg.wall_height/2,-cfg.wall_y,.68,cfg.wall_height,.155,0x64747c);
 box(barrier,x,cfg.wall_height-.035,-cfg.wall_y,.68,.07,.19,0x27333b);
 box(barrier,x,cfg.wall_height-.106,-cfg.wall_y+.08,.67,.031,.012,0xd79034);
}
const mixer=new T.AnimationMixer(unit.scene);
let clip=unit.animations[0],which=0;
function applySide(){
 if(!poses.length){$('stance').hidden=true;return}
 const p=poses[which];
 unit.scene.rotation.y=p.yaw;
 barrier.position.z=-p.distance+cfg.wall_y;
 $('stance').textContent='Wall side · '+p.side;
}
applySide();
$('stance').onclick=()=>{which=1-which;applySide()};
$('rear').onclick=()=>{yaw=Math.PI;pitch=.065};
for(const a of unit.animations)$('clips').add(new Option(a.name.replaceAll('_',' '),a.name));
$('clips').onchange=()=>{
 mixer.stopAllAction();
 clip=unit.animations[$('clips').selectedIndex];
 if(clip.name.endsWith('_l')||clip.name.includes('_l_idle'))which=0;
 if(clip.name.endsWith('_r')||clip.name.includes('_r_idle'))which=1;
 applySide();
 t=0;
 mixer.clipAction(clip).reset().play();
};
mixer.clipAction(clip).play();
let yaw=-.42,pitch=.26,playing=true,t=0,last=performance.now();
$('play').onclick=()=>{$('play').textContent=(playing=!playing)?'Pause':'Play'};
$('time').oninput=e=>{t=+e.target.value*clip.duration;playing=false;$('play').textContent='Play'};
$('wall').onclick=()=>{$('wall').textContent=(barrier.visible=!barrier.visible)?'Hide wall':'Show wall'};
$('front').onclick=()=>{yaw=0;pitch=.12};$('side').onclick=()=>{yaw=Math.PI/2;pitch=.12};
canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId);
canvas.onpointermove=e=>{if(canvas.hasPointerCapture(e.pointerId)){yaw-=e.movementX*.01;pitch=T.MathUtils.clamp(pitch+e.movementY*.01,0,1.35)}};
function resize(){
 const w=canvas.clientWidth,h=canvas.clientHeight,a=w/h;
 render.setSize(w,h,false);camera.top=Math.max(1.15,1.2/a);camera.right=camera.top*a;
 camera.bottom=-camera.top;camera.left=-camera.right;camera.updateProjectionMatrix();
}
resize();window.addEventListener('resize',resize);
render.setAnimationLoop(now=>{
 if(playing)t=(t+(now-last)/1000)%clip.duration;
 last=now;mixer.setTime(t);$('time').value=t/clip.duration;
 camera.position.set(4*Math.sin(yaw)*Math.cos(pitch),.9+4*Math.sin(pitch),4*Math.cos(yaw)*Math.cos(pitch));
 camera.lookAt(0,.9,0);render.render(scene,camera);
 $('state').textContent='Drag to rotate · '+t.toFixed(2)+' s · '+cfg.wall_height+' m review wall · Isolated animation study';
});
</script></html>"""
bar=(folder/'bar_unit.glb').exists()
if bar:
    html=html.replace("Iron Directorate · Low cover","Iron Directorate · Infantry review").replace(
        "const mixer=new T.AnimationMixer(unit.scene);",
        "unit.animations.sort((a,b)=>Number(b.name==='idle')-Number(a.name==='idle'));barrier.visible=false;$('wall').textContent='Show wall';const mixer=new T.AnimationMixer(unit.scene);")
recipe=Path('configs/plates/verified_field.json') if bar else folder/'recipe.json'
html=html.replace('IMPORTMAP',json.dumps({'imports':imports})).replace('RECIPE',recipe.read_text())
unit=folder/'infantry.glb'
poses=json.loads((folder/'cover-check.json').read_text())['poses'] if unit.exists() and not bar else []
if bar:unit=folder/'bar_unit.glb'
html=html.replace('PLACEMENT',json.dumps(poses)).replace('PAYLOAD',encoded((unit if unit.exists() else folder/'unit.glb').read_bytes()))
with (folder/'review.html').open('x') as f:
    f.write(html+'<!--'+(lib/'LICENSE').read_text()+'-->')
