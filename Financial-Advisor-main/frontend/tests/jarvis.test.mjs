import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const ts = require('typescript');
const __dirname = path.dirname(fileURLToPath(import.meta.url));

async function loadTsModule(relPath, extraRequires = {}) {
  const fullPath = path.resolve(__dirname, relPath);
  const src = await fs.readFile(fullPath, 'utf8');
  const transpiled = ts.transpileModule(src, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      esModuleInterop: true,
    },
  });
  const mod = { exports: {} };
  const fn = new vm.Script(`(function(exports, require, module) {\n${transpiled.outputText}\n})`, { filename: fullPath }).runInThisContext();
  const customRequire = (id) => {
    if (extraRequires[id]) return extraRequires[id];
    return require(id);
  };
  fn(mod.exports, customRequire, mod);
  return mod.exports;
}

function makeSilenceFrame(n = 512, amp = 0.002) {
  const f = new Float32Array(n);
  for (let i = 0; i < n; i++) f[i] = Math.sin(i * 0.1) * amp;
  return f;
}

function makeClapFrame(n = 512, peakAmp = 0.85) {
  // Sharp impulsive spike in center of frame -> high crest factor (>3.5) and high SNR
  const f = new Float32Array(n);
  f[100] = peakAmp;
  f[101] = -peakAmp * 0.7;
  f[102] = peakAmp * 0.45;
  f[103] = -peakAmp * 0.2;
  return f;
}

function makeSustainedNoiseFrame(n = 512, amp = 0.35) {
  // Dense continuous wave -> low crest factor (~1.414) and sustained duration
  const f = new Float32Array(n);
  for (let i = 0; i < n; i++) f[i] = Math.sin(i * 0.35) * amp;
  return f;
}

function makeClippedFrame(n = 512) {
  const f = new Float32Array(n);
  for (let i = 0; i < n; i++) f[i] = i % 2 === 0 ? 0.995 : -0.995;
  return f;
}

test('DoubleClapDetector synthetic PCM suite handles all edge cases cleanly', async () => {
  const { DoubleClapDetector } = await loadTsModule('../src/lib/jarvis/audio/clapDetector.ts');

  const runFrames = (frames) => {
    const det = new DoubleClapDetector({ sensitivity: 0.65, minClapIntervalMs: 150, maxClapIntervalMs: 700, cooldownMs: 2000, debounceMs: 130, maxTransientDurationMs: 95 });
    const wakes = [];
    const transients = [];
    for (const { samples, tsMs } of frames) {
      const out = det.processFrame(samples, tsMs);
      if (out.wakeTriggered) wakes.push(out);
      if (out.transient) transients.push(out.transient);
    }
    return { det, wakes, transients };
  };

  // Warm up 10 quiet frames (0..100ms)
  const warmup = Array.from({ length: 10 }, (_, i) => ({ samples: makeSilenceFrame(), tsMs: i * 10 }));

  // 1. Silence only -> 0 wakes
  const silenceRes = runFrames([...warmup, ...Array.from({ length: 20 }, (_, i) => ({ samples: makeSilenceFrame(), tsMs: 100 + i * 10 }))]);
  assert.equal(silenceRes.wakes.length, 0);

  // 2. Single clap -> transitions to FIRST_CLAP, 0 wakes
  const singleRes = runFrames([
    ...warmup,
    { samples: makeClapFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
    { samples: makeSilenceFrame(), tsMs: 150 },
  ]);
  assert.equal(singleRes.wakes.length, 0);
  assert.equal(singleRes.det.getState(), 'FIRST_CLAP');

  // 3. Single clap + room echo within 90ms debounce -> ignored, 0 wakes
  const echoRes = runFrames([
    ...warmup,
    { samples: makeClapFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
    { samples: makeClapFrame(512, 0.5), tsMs: 190 }, // 80ms gap < 130ms debounce
    { samples: makeSilenceFrame(), tsMs: 210 },
  ]);
  assert.equal(echoRes.wakes.length, 0);
  assert.ok(echoRes.transients.some((t) => t.reason === 'debounce_echo_ignored'));

  // 4. Valid double clap at 320ms gap -> exactly 1 wake event
  const validRes = runFrames([
    ...warmup,
    { samples: makeClapFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
    { samples: makeClapFrame(), tsMs: 430 },
    { samples: makeSilenceFrame(), tsMs: 450 },
  ]);
  assert.equal(validRes.wakes.length, 1);
  assert.equal(validRes.wakes[0].elapsedPairMs, 320);
  assert.ok(validRes.wakes[0].wakeConfidence >= 0.5);

  // 5. Slow pair (900ms > 700ms max) -> 0 wakes
  const slowRes = runFrames([
    ...warmup,
    { samples: makeClapFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
    { samples: makeClapFrame(), tsMs: 1010 },
    { samples: makeSilenceFrame(), tsMs: 1030 },
  ]);
  assert.equal(slowRes.wakes.length, 0);

  // 6. Too-fast pair (135ms gap >= 130ms debounce, < 150ms minClapInterval) -> rejected, 0 wakes
  const fastRes = runFrames([
    ...warmup,
    { samples: makeClapFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
    { samples: makeClapFrame(), tsMs: 245 },
    { samples: makeSilenceFrame(), tsMs: 265 },
  ]);
  assert.equal(fastRes.wakes.length, 0);
  assert.ok(fastRes.transients.some((t) => t.reason === 'pair_too_fast'));

  // 7. Sustained noise / speech (160ms continuous loud sine) -> rejected, 0 wakes
  const sustainedFrames = [
    ...warmup,
    ...Array.from({ length: 16 }, (_, i) => ({ samples: makeSustainedNoiseFrame(), tsMs: 110 + i * 10 })),
    { samples: makeSilenceFrame(), tsMs: 280 },
  ];
  const sustainedRes = runFrames(sustainedFrames);
  assert.equal(sustainedRes.wakes.length, 0);
  assert.ok(sustainedRes.transients.some((t) => t.reason === 'sustained_sound_rejected'));

  // 8. Clipped mic input -> rejected, 0 wakes
  const clipRes = runFrames([
    ...warmup,
    { samples: makeClippedFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
  ]);
  assert.equal(clipRes.wakes.length, 0);
  assert.ok(clipRes.transients.some((t) => t.reason === 'clipped_input_rejected'));

  // 9. Second double-clap during 2000ms cooldown -> still only 1 wake
  const cooldownRes = runFrames([
    ...warmup,
    { samples: makeClapFrame(), tsMs: 110 },
    { samples: makeSilenceFrame(), tsMs: 130 },
    { samples: makeClapFrame(), tsMs: 410 },
    { samples: makeSilenceFrame(), tsMs: 430 },
    // Repeated double clap 500ms later during cooldown:
    { samples: makeClapFrame(), tsMs: 900 },
    { samples: makeSilenceFrame(), tsMs: 920 },
    { samples: makeClapFrame(), tsMs: 1200 },
    { samples: makeSilenceFrame(), tsMs: 1220 },
  ]);
  assert.equal(cooldownRes.wakes.length, 1);

  // 10. Gated while TTS speaking -> 0 wakes
  const gatedDet = new DoubleClapDetector();
  gatedDet.setGated(true);
  for (const { samples, tsMs } of warmup) gatedDet.processFrame(samples, tsMs);
  assert.equal(gatedDet.processFrame(makeClapFrame(), 110).wakeTriggered, false);
  assert.equal(gatedDet.processFrame(makeClapFrame(), 410).wakeTriggered, false);
});

test('UI Action Dispatcher enforces route allowlists, adapter readiness, and safe downloads', async () => {
  const routesMod = await loadTsModule('../src/lib/jarvis/routes.ts');
  const { dispatchUIAction } = await loadTsModule('../src/lib/jarvis/actions.ts', {
    './routes': routesMod,
  });

  const navigated = [];
  const applied = [];
  const deps = {
    navigate: (u) => navigated.push(u),
    activePageKey: 'expenses',
    getAdapter: (k) => (k === 'expenses' ? {
      pageKey: 'expenses',
      applyFilter: (f) => { applied.push(f); return true; },
    } : undefined),
    downloadReport: async () => {},
  };

  const navOk = await dispatchUIAction({
    action_id: 'a1',
    tool: 'ui.navigate',
    params: { page_key: 'expenses', query_params: { category: 'FOOD' } },
  }, deps);
  assert.equal(navOk.status, 'SUCCEEDED');
  assert.equal(navigated[0], '/individual/expenses?category=FOOD');

  const navBad = await dispatchUIAction({
    action_id: 'a2',
    tool: 'ui.navigate',
    params: { page_key: 'arbitrary_external', path: 'https://evil.example.com' },
  }, deps);
  assert.equal(navBad.status, 'FAILED');

  const filtOk = await dispatchUIAction({
    action_id: 'a3',
    tool: 'ui.set_filter',
    params: { page_key: 'expenses', category: 'FOOD', start_date: '2026-11-01' },
  }, deps);
  assert.equal(filtOk.status, 'SUCCEEDED');
  assert.equal(applied[0].category, 'FOOD');

  const dlBad = await dispatchUIAction({
    action_id: 'a4',
    tool: 'ui.download_report',
    params: { url: 'https://evil.example.com/steal', filename: 'x.pdf' },
  }, deps);
  assert.equal(dlBad.status, 'FAILED');
});
