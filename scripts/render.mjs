#!/usr/bin/env node
// Local renderer for LeadCrafters Studio (Remotion + FFmpeg, no cloud render service).
//   node scripts/render.mjs video <CompositionId> <out.mp4> [--props '{"hook":"A"}'] [--frames a-b] [--muted]
//   node scripts/render.mjs still <CompositionId> <out.jpg|png> [--props '{}'] [--frame N]
//   node scripts/render.mjs frames <CompositionId> <outDir> <f1,f2,...> [--props '{}']
// Assets the compositions reference are staged into remotion/public first (see stagePublic()).
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PUB = path.join(ROOT, 'remotion', 'public');
const args = process.argv.slice(2);
const opt = (k, d = null) => { const i = args.indexOf(k); if (i < 0) return d; const v = args[i + 1]; args.splice(i, 2); return v; };
const flag = (k) => { const i = args.indexOf(k); if (i < 0) return false; args.splice(i, 1); return true; };
const props = JSON.parse(opt('--props', '{}'));
const frames = opt('--frames');
const frameArg = opt('--frame');
const muted = flag('--muted');
const [mode, id, out, list] = args;
if (!['video', 'still', 'frames'].includes(mode) || !id || !out) {
  console.error('usage: node scripts/render.mjs video|still|frames <CompositionId> <out> [frames] [--props JSON]');
  process.exit(2);
}

export function findBrowser() {
  if (process.env.LCS_BROWSER && fs.existsSync(process.env.LCS_BROWSER)) return process.env.LCS_BROWSER;
  const roots = [process.env.PLAYWRIGHT_BROWSERS_PATH, '/opt/pw-browsers', path.join(process.env.HOME || '', '.cache/ms-playwright'), path.join(process.env.LOCALAPPDATA || '', 'ms-playwright')].filter(Boolean);
  for (const r of roots) {
    if (!fs.existsSync(r)) continue;
    for (const d of fs.readdirSync(r).filter((x) => x.startsWith('chromium_headless_shell')).sort().reverse()) {
      for (const sub of ['chrome-headless-shell-linux64/chrome-headless-shell', 'chrome-linux/headless_shell', 'chrome-headless-shell-mac-arm64/chrome-headless-shell', 'chrome-headless-shell-mac-x64/chrome-headless-shell', 'chrome-headless-shell-win64/chrome-headless-shell.exe']) {
        const p = path.join(r, d, sub);
        if (fs.existsSync(p)) return p;
      }
    }
  }
  return null; // Remotion will then use/download its own headless shell
}

function copyIfNewer(src, dst) {
  if (!fs.existsSync(src)) return;
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  if (!fs.existsSync(dst) || fs.statSync(src).mtimeMs > fs.statSync(dst).mtimeMs || fs.statSync(src).size !== fs.statSync(dst).size) fs.copyFileSync(src, dst);
}
function stagePublic() {
  const P = path.join(ROOT, 'Studio', 'Projects');
  copyIfNewer(path.join(ROOT, 'Studio/Assets/fonts/Inter-Variable.ttf'), path.join(PUB, 'fonts/Inter-Variable.ttf'));
  copyIfNewer(path.join(P, 'from-enquiry-to-booked/opuscar/driveway-sweep/out/driveway-sweep.mp4'), path.join(PUB, 'pilot/driveway-sweep.mp4'));
  copyIfNewer(path.join(P, 'from-enquiry-to-booked/audio/booking-click.wav'), path.join(PUB, 'pilot/booking-click.wav'));
  copyIfNewer(path.join(P, 'from-enquiry-to-booked/opuscar/driveway-sweep/out/cover-bg.jpg'), path.join(PUB, 'pilot/cover-bg.jpg'));
  copyIfNewer(path.join(P, '_integration/opuscar-study/out/opuscar-study.mp4'), path.join(PUB, 'integration/opuscar-study.mp4'));
}

stagePublic();
const browserExecutable = findBrowser();
const t0 = Date.now();
const serveUrl = await bundle({ entryPoint: path.join(ROOT, 'remotion/src/index.ts'), publicDir: PUB, onProgress: () => {} });
const composition = await selectComposition({ serveUrl, id, inputProps: props, browserExecutable });
fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
const concurrency = Math.max(1, Math.min(6, (await import('node:os')).cpus().length));

if (mode === 'video') {
  let last = -1;
  const range = frames ? frames.split('-').map(Number) : null;
  await renderMedia({
    serveUrl, composition, inputProps: props, codec: 'h264', outputLocation: out, browserExecutable,
    crf: 16, pixelFormat: 'yuv420p', x264Preset: 'slow', audioCodec: 'aac', audioBitrate: '192k', muted,
    imageFormat: 'jpeg', jpegQuality: 95, concurrency, colorSpace: 'bt709',
    frameRange: range ? [range[0], range[1]] : null,
    onProgress: ({ progress }) => { const p = Math.floor(progress * 10); if (p !== last) { last = p; process.stdout.write(`${p * 10}% `); } },
  });
  console.log(`\nrendered ${id} → ${out} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
} else if (mode === 'still') {
  await renderStill({ serveUrl, composition, inputProps: props, output: out, frame: Number(frameArg ?? 0), browserExecutable,
    ...(out.endsWith('.png') ? { imageFormat: 'png' } : { imageFormat: 'jpeg', jpegQuality: 94 }) });
  console.log(`still ${id} → ${out}`);
} else {
  fs.mkdirSync(out, { recursive: true });
  for (const fr of String(list).split(',').map(Number)) {
    const o = path.join(out, `f${String(fr).padStart(4, '0')}.jpg`);
    await renderStill({ serveUrl, composition, inputProps: props, output: o, frame: fr, browserExecutable, imageFormat: 'jpeg', jpegQuality: 90 });
  }
  console.log(`frames ${id} → ${out}`);
}
