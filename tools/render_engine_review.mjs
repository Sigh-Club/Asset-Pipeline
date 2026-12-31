// Isolated WebGL review. Never builds frontend/dist or overwrites a public asset.
// Usage: node tools/render_engine_review.mjs output/stance-20 reports/NEW --fixture reports/engine-integration-21/demo-state.json
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '../../Imperium-of-Ash/node_modules/playwright/index.mjs';
import { buildReviewBundle, gameRoot as game, repoRoot as repo, startStaticServer } from './lib/review_server.mjs';
const [candidate, destination] = process.argv.slice(2);
assert(candidate && destination, 'candidate directory and fresh report directory required');
const out = path.resolve(destination);
assert(!fs.existsSync(out), 'preserve evidence: destination must be new');
fs.mkdirSync(out, { recursive: true });
const fixture = process.argv[process.argv.indexOf('--fixture') + 1];
assert(process.argv.includes('--fixture') && fs.existsSync(fixture), '--fixture demo-state.json required');
fs.copyFileSync(fixture, path.join(out, 'fixture.json'));
await buildReviewBundle(out);
const { server, url } = await startStaticServer(out);
let browser;
try {
  browser = await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  const page = await browser.newPage({viewport:{width:1100,height:760}});
  if (process.argv.includes('--audio')) {
    await page.addInitScript(() => window.localStorage.setItem('ioa_audio_enabled', 'true'));
  }
  if (process.argv.includes('--postfx')) {
    await page.addInitScript(() => window.localStorage.setItem('ioa_post_fx', '1'));
  }
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/assets/models/units/ioa_line_11.glb*',r=>r.fulfill({path:path.resolve(candidate,'bar_unit.glb'),contentType:'model/gltf-binary'}));
  await page.goto(url);
  await page.waitForFunction(()=>window.ready,undefined,{timeout:60000});
  await page.waitForTimeout(2000); // allow the real asynchronous cover batches to arrive
  const phasesArg=process.argv.indexOf('--phases');
  const phases=phasesArg>0?process.argv[phasesArg+1].split(',').map(Number):[0,.75,1.5,2.25,3.25];
  const rows=[];
  await page.evaluate((count)=>{
    window.sheet=document.createElement('canvas');window.sheet.width=280*count;window.sheet.height=700;
  },phases.length);
  for (const side of process.argv.includes('--move') ? [] : ['left','right']) for (const angle of [-60,-45,-30,-15,0,15,30,45,60]) {
    const frames=await page.evaluate(({side,angle})=>{
      const r=window.review; r.reset(side); r.fire(angle);
      const samples=[r.snapshot()];
      for(let i=1;i<=312;i++){
        r.tick(1/96); const sample=r.snapshot();
        if(i===144) sample.weapon=r.weaponProbe();
        if(i%6===0) sample.collision=r.collisionProbe();
        samples.push(sample);
      }
      return samples;
    },{side,angle});
    let travel=0;
    for(let i=1;i<frames.length;i++) travel+=Math.min(...frames[i].feet.map((p,j)=>Math.hypot(...p.map((x,k)=>x-frames[i-1].feet[j][k]))));
    rows.push({side,angle,travel,final:frames.at(-1),frames});
    if (!process.argv.includes('--no-images') && [0,30,60].includes(angle)) for (const phase of angle===30 ? phases : [1.5]) {
      await page.evaluate(({side,angle,phase,phases})=>{
        const r=window.review; r.reset(side); r.fire(angle);
        for(let i=0;i<Math.round(phase*96);i++) r.tick(1/96);
        r.frame();
        if(angle===30){
          const context=window.sheet.getContext('2d');
          const x=phases.indexOf(phase)*280,y=side==='left'?0:350;
          context.fillStyle='#111';context.fillRect(x,y,280,350);
          context.drawImage(r.engine.renderer.domElement,300,160,520,520,x,y+24,280,280);
          context.fillStyle='white';context.fillText(`${side} 30 deg / ${phase}s`,x+8,y+15);
        }
      },{side,angle,phase,phases});
      if (!process.argv.includes('--sheet-only')) await page.screenshot({path:path.join(out,`${side}-${angle}-${phase}.jpg`),type:'jpeg',quality:85});
    }
  }
  if (process.argv.includes('--move')) {
    const movement=await page.evaluate(()=>{
      const r=window.review;r.reset('left');
      const samples=[r.snapshot()];
      r.move([{x:10,y:22},{x:10,y:23}]); samples.push(r.snapshot());
      const cuts=[0,12,24,48,72,96,144,192,288,384];
      for(let i=0;i<=480;i++){
        if(i)r.tick(1/96);samples.push(r.snapshot());
        if(cuts.includes(i)){
          // Track the actual rendered root during movement, not the destination cell.
          const p=r.view.root.position;const camera=r.engine.camera;
          camera.position.set(p.x+4.5,p.y+2.2,p.z+1.8);camera.lookAt(p.x,p.y+.85,p.z);
          if(r.engine.composer)r.engine.composer.render(1/60);else r.engine.renderer.render(r.engine.scene,camera);
          const k=cuts.indexOf(i),x=(k%5)*280,y=Math.floor(k/5)*350,c=window.sheet.getContext('2d');
          c.fillStyle='#111';c.fillRect(x,y,280,350);
          c.drawImage(r.engine.renderer.domElement,300,160,520,520,x,y+24,280,280);
          c.fillStyle='white';c.fillText(`${(i/96).toFixed(2)}s ${r.view.current}`,x+8,y+15);
        }
      }
      return samples;
    });
    fs.writeFileSync(path.join(out,'movement.json'),JSON.stringify(movement));
  }
  if (!process.argv.includes('--no-images')) {
    const sheet=await page.evaluate(()=>window.sheet.toDataURL('image/jpeg',.88));
    fs.writeFileSync(path.join(out,'sheet.jpg'),Buffer.from(sheet.split(',')[1],'base64'));
  }
  await page.evaluate(()=>{window.review.frame('tactical');});
  if (!process.argv.includes('--no-images') && !process.argv.includes('--move')) await page.screenshot({path:path.join(out,'tactical.jpg'),type:'jpeg',quality:85});
  fs.writeFileSync(path.join(out,'samples.json'),JSON.stringify({errors,rows}));
  console.log(JSON.stringify({errors,cases:rows.map(({side,angle,travel,final})=>({side,angle,travel,peaks:final.peak,events:final.events}))},null,2));
  assert.equal(errors.length,0,'browser execution errors');

  if (process.argv.includes('--assert')) {
    const checks=[];
    const check=(name,ok,detail='')=>checks.push({name,ok:!!ok,detail:String(detail)});
    const audioOn=process.argv.includes('--audio');
    check('no browser errors', errors.length===0, errors.join('; '));
    const peakExpected=74/144*3.0;
    for (const {side,angle,travel,final,frames} of rows) {
      const inArc=Math.abs(angle)<=45;
      const tag=`${side} ${angle}deg`;
      check(`${tag} travel ${inArc?'<':'≥'} 0.10 m`, inArc?travel<0.10:travel>0.10, travel.toFixed(4));
      if(!inArc)check(`${tag} records reposition-required`, final.events.some(e=>e.limitDegrees), 'missing');
      const collisions=frames.filter(f=>f.collision).map(f=>f.collision.inside);
      check(`${tag} no wall-intersecting vertices`, collisions.every(v=>v===0), `max ${Math.max(0,...collisions)}`);
      const weapon=frames[144]?.weapon;
      if(inArc&&weapon){
        check(`${tag} muzzle yaw error ≤ 4°`, weapon.targetYawErrorDegrees<=4, weapon.targetYawErrorDegrees.toFixed(2));
        check(`${tag} bore ray clear of wall`, weapon.barrelHits.length===0, weapon.barrelHits.length);
      }
      const grips=frames.filter(f=>f.gripError!==undefined).map(f=>f.gripError);
      check(`${tag} grip error ≤ 2 mm`, Math.max(0,...grips)<=0.002, Math.max(0,...grips).toFixed(5));
      if(inArc){
        check(`${tag} one peak at authored marker`, final.peak.length===1&&Math.abs(final.peak[0]-peakExpected)<=0.02, JSON.stringify(final.peak));
        check(`${tag} shot clip played`, final.events.some(e=>e.kind==='clip'&&/cover_low_[lr]_fire/.test(e.clip||'')));
      }
      check(`${tag} effects retired`, final.effects===0, final.effects);
      const cues=(final.audio||[]).map(c=>c.cue);
      check(`${tag} audio ${audioOn?'fires fire cue':'silent when disabled'}`, audioOn?cues.includes('directorate_fire'):cues.length===0, cues.join(',')||'none');
      const contracts=final.contracts||[];
      if(contracts.length)check(`${tag} asset contract OK`, contracts.every(c=>c.ok&&c.missingRequired.length===0), JSON.stringify(contracts.map(c=>c.missingRequired)));
    }
    for (const angle of [-45,-30,-15,0,15,30,45]) {
      const l=rows.find(r=>r.side==='left'&&r.angle===angle), r=rows.find(r=>r.side==='right'&&r.angle===angle);
      if(l&&r)check(`left/right travel symmetry at ${angle}°`, Math.abs(l.travel-r.travel)<=0.02, `${l.travel.toFixed(4)} vs ${r.travel.toFixed(4)}`);
    }
    if (process.argv.includes('--move')) {
      const m=JSON.parse(fs.readFileSync(path.join(out,'movement.json'),'utf8'));
      const kinds=m.at(-1).events.reduce((acc,e)=>{acc[e.kind]=(acc[e.kind]||0)+1;return acc;},{});
      check('walk with footsteps', (kinds.step||0)>=2&&(kinds.clip||0)>=2, JSON.stringify(kinds));
      const first=m[0];let drift=0;
      for (const f of m.slice(1)) { if (f.time>0.5) break; drift=Math.max(drift, ...f.feet.map((p,j)=>Math.hypot(p[0]-first.feet[j][0], p[2]-first.feet[j][2]))); }
      check('cover-exit foot drift ≤ 10 mm in the 0.5 s fade', drift<=0.010, drift.toFixed(4));
      check('ends idle at destination', m.at(-1).current==='idle', m.at(-1).current);
    }
    const text=checks.map(c=>`${c.ok?'PASS':'FAIL'}  ${c.name}${c.detail?`  (${c.detail})`:''}`).join('\n')+'\n';
    fs.writeFileSync(path.join(out,'verdict.txt'),text);
    console.log(text);
    assert(checks.every(c=>c.ok), 'engine review assertions failed; see verdict.txt');
  }
} finally {
  await browser?.close();
  await new Promise(resolve=>server.close(resolve));
}
