// GPU frame-time gate for the combat renderer.
//
// The headless review harness runs on SwiftShader (software, ~6 fps) — fine for
// correctness, useless for the 60 fps contract. This script launches Chromium with
// hardware GL, records the real renderer string so a software result can never be
// mistaken for a GPU measurement, and measures steady-state frame times at 1920x1080
// on the captured demo board.
//
// Usage (from asset-pipeline):
//   node tools/engine_perf.mjs output/stance-22 reports/perf-NEW \
//     --fixture reports/engine-integration-21/demo-state.json
// On a GPU host: xvfb-run -a -s "-screen 0 1920x1080x24" node tools/engine_perf.mjs ... --headed
// Add --allow-software to record a software baseline without failing (exit 0, hardware:false).
// Exit codes: 0 pass (or allowed software baseline), 1 budget fail, 2 no hardware GPU.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '../../Imperium-of-Ash/node_modules/playwright/index.mjs';
import { buildReviewBundle, startStaticServer } from './lib/review_server.mjs';

async function main() {
  const args = process.argv.slice(2);
  const [candidate, destination] = args.filter((a) => !a.startsWith('--'));
  assert(candidate && destination, 'candidate directory and fresh report directory required');
  const out = path.resolve(destination);
  assert(!fs.existsSync(out), 'preserve evidence: destination must be new');
  fs.mkdirSync(out, { recursive: true });
  const fixture = args[args.indexOf('--fixture') + 1];
  assert(args.includes('--fixture') && fs.existsSync(fixture), '--fixture demo-state.json required');
  fs.copyFileSync(fixture, path.join(out, 'fixture.json'));
  const allowSoftware = args.includes('--allow-software');

  await buildReviewBundle(out);
  const { server, url } = await startStaticServer(out);

  // Budget from docs/3D_COMBAT_MIGRATION.md §5: 60 fps at 1920x1080, ≤ 200 draw calls.
  const MIN_FPS = 55;
  const MAX_DRAW_CALLS = 200;
  const argValue = (name, fallback) => {
    const i = args.indexOf(name);
    const n = i >= 0 ? Number(args[i + 1]) : NaN;
    return Number.isFinite(n) && n >= 0 ? n : fallback;
  };
  // Software rendering takes seconds per 1080p frame: a short baseline keeps the run bounded.
  const WARMUP_FRAMES = argValue('--warmup', allowSoftware ? 3 : 120);
  const MEASURED_FRAMES = argValue('--frames', allowSoftware ? 10 : 300);
  const viewportArg = args.includes('--viewport') ? args[args.indexOf('--viewport') + 1] : (allowSoftware ? '1280x720' : '1920x1080');
  const [VIEW_W, VIEW_H] = viewportArg.split('x').map(Number);

  let browser;
  const exit = (code, payload) => {
    fs.writeFileSync(path.join(out, 'perf.json'), JSON.stringify(payload, null, 2));
    console.log(JSON.stringify(payload, null, 2));
    return code;
  };
  try {
    // No SwiftShader flags: if hardware GL is unavailable the launch or the WebGL context fails.
    browser = await chromium.launch({
      // Hardware GL needs a headed browser on an isolated display (xvfb-run): headless
      // Chromium falls back to SwiftShader even on a GPU host.
      headless: !args.includes('--headed'),
      args: allowSoftware
        ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
        : ['--use-gl=angle', '--use-angle=gl', '--enable-gpu', '--ignore-gpu-blocklist'],
    });
    const page = await browser.newPage({ viewport: { width: VIEW_W, height: VIEW_H } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.route('**/assets/models/units/ioa_line_11.glb*', (r) =>
      r.fulfill({ path: path.resolve(candidate, 'bar_unit.glb'), contentType: 'model/gltf-binary' }));
    await page.goto(url);
    try {
      await page.waitForFunction(() => window.ready, undefined, { timeout: allowSoftware ? 60000 : 20000 });
    } catch (_) {
      if (!allowSoftware) {
        return exit(2, {
          verdict: 'NO-GPU', hardware: false, errors,
          reason: 'the hardware-GL launch never produced a running WebGL scene; run on the host with a display/GPU, or pass --allow-software for a baseline',
        });
      }
      throw _;
    }

    const renderer = await page.evaluate(() => {
      const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl');
      if (!gl) return null;
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    });
    const software = !renderer || /swiftshader|llvmpipe|software/i.test(String(renderer));
    if (software && !allowSoftware) {
      return exit(2, {
        verdict: 'NO-GPU', hardware: false, renderer: renderer ?? null, errors,
        reason: 'no hardware WebGL available to this browser; run on the host with a display/GPU, or pass --allow-software for a baseline',
      });
    }

    // Drive the real engine render loop through the review fixture and timestamp rAF frames.
    const sample = await page.evaluate(async ({ warmup, frames }) => {
      const r = window.review;
      r.reset('left');
      r.frame('tactical'); // whole-board tactical framing at 1920x1080
      const times = [];
      const works = [];
      await new Promise((resolve) => {
        let last = performance.now();
        let n = 0;
        const step = (now) => {
          times.push(now - last);
          last = now;
          n += 1;
          if (n < warmup + frames) {
            // Render every frame: the fixture engine's own loop is stopped, so the
            // timestamp only means something if this callback does the work.
            const t0 = performance.now();
            r.frame('tactical');
            // Force the driver to finish the frame: without this the timestamp only
            // measures command submission, not the GPU work (SwiftShader proved it by
            // reporting 60 fps for a scene it renders at ~6).
            r.engine.renderer.getContext().finish();
            works.push(performance.now() - t0);
            requestAnimationFrame(step);
          } else resolve();
        };
        requestAnimationFrame(step);
      });
      const measured = times.slice(warmup).sort((a, b) => a - b);
      const work = works.slice(warmup).sort((a, b) => a - b);
      const stats = r.engine.stats();
      return {
        medianMs: measured[Math.floor(measured.length * 0.5)],
        p95Ms: measured[Math.floor(measured.length * 0.95)],
        worstMs: measured.at(-1),
        workMedianMs: work[Math.floor(work.length * 0.5)] ?? 0,
        workP95Ms: work[Math.floor(work.length * 0.95)] ?? 0,
        drawCalls: stats.drawCalls,
        triangles: stats.triangles,
        units: stats.units,
      };
    }, { warmup: WARMUP_FRAMES, frames: MEASURED_FRAMES });

    const fpsMedian = 1000 / sample.medianMs;
    const fpsP95 = 1000 / sample.p95Ms;
    const checks = [
      { name: `median fps ≥ ${MIN_FPS} at ${VIEW_W}x${VIEW_H}`, ok: fpsMedian >= MIN_FPS, detail: fpsMedian.toFixed(1) },
      { name: `95th-percentile frame ≥ 30 fps`, ok: 1000 / sample.p95Ms >= 30, detail: (1000 / sample.p95Ms).toFixed(1) },
      { name: `draw calls ≤ ${MAX_DRAW_CALLS}`, ok: sample.drawCalls <= MAX_DRAW_CALLS, detail: String(sample.drawCalls) },
      { name: 'no browser errors', ok: errors.length === 0, detail: errors.join('; ') },
    ];
    const pass = checks.every((c) => c.ok);
    const payload = {
      verdict: software ? 'SOFTWARE-BASELINE' : pass ? 'PASS' : 'FAIL',
      hardware: !software, renderer, fixture: path.basename(fixture),
      medianMs: Number(sample.medianMs.toFixed(2)), p95Ms: Number(sample.p95Ms.toFixed(2)),
      fpsMedian: Number(fpsMedian.toFixed(1)), fpsP95: Number(fpsP95.toFixed(1)),
      workMedianMs: Number(sample.workMedianMs.toFixed(2)), workP95Ms: Number(sample.workP95Ms.toFixed(2)),
      capacityFpsP95: Number((1000 / Math.max(0.01, sample.workP95Ms)).toFixed(1)),
      workMedianMs: Number(sample.workMedianMs.toFixed(2)), workP95Ms: Number(sample.workP95Ms.toFixed(2)),
      capacityFpsP95: Number((1000 / Math.max(0.01, sample.workP95Ms)).toFixed(1)),
      drawCalls: sample.drawCalls, triangles: sample.triangles, units: sample.units,
      checks, errors,
    };
    console.log(checks.map((c) => `${c.ok ? 'PASS' : 'FAIL'}  ${c.name}  (${c.detail})`).join('\n'));
    return exit(software ? 0 : pass ? 0 : 1, payload);
  } catch (error) {
    return exit(2, { verdict: 'LAUNCH-FAILED', hardware: false, error: String(error?.message ?? error) });
  } finally {
    await browser?.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

process.exitCode = await main();
