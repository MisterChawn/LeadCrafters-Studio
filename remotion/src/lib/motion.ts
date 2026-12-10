// Frame-based motion helpers. bezier/ramp/mix/velocity/EASE are adapted from video-shotcraft
// demos/_fixtures/Polish.tsx (Apache-2.0, https://github.com/Vincentwei1021/video-shotcraft @ 24243ef), keeping its tuned curves.
import tokens from '../../../Studio/Assets/brand/leadcrafters.tokens.json';

const clamp01 = (t: number) => Math.max(0, Math.min(1, t));
export const bezier = (x1: number, y1: number, x2: number, y2: number) => {
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
  const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const sx = (t: number) => ((ax * t + bx) * t + cx) * t;
  const sy = (t: number) => ((ay * t + by) * t + cy) * t;
  const dx = (t: number) => (3 * ax * t + 2 * bx) * t + cx;
  return (x: number) => {
    x = clamp01(x);
    let t = x;
    for (let i = 0; i < 8; i++) { const e = sx(t) - x; const d = dx(t); if (Math.abs(e) < 1e-6 || Math.abs(d) < 1e-6) break; t -= e / d; }
    let lo = 0, hi = 1; t = clamp01(t);
    if (Math.abs(sx(t) - x) > 1e-4) { for (let i = 0; i < 30; i++) { t = (lo + hi) / 2; if (sx(t) < x) lo = t; else hi = t; } }
    return sy(t);
  };
};
const e = tokens.motion.easing as unknown as Record<string, [number, number, number, number]>;
export const EASE = {
  snappy: bezier(...e.snappy),
  out: bezier(...e.out),
  smooth: bezier(...e.smooth),
  swift: bezier(...e.swift),
  portal: bezier(...e.portal),
  exit: bezier(0.7, 0, 0.84, 0),
  linear: (t: number) => clamp01(t),
};
export const ramp = (frame: number, start: number, dur: number, ease: (t: number) => number = EASE.snappy) =>
  ease(clamp01((frame - start) / Math.max(1e-6, dur)));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const velocity = (f: (frame: number) => number, frame: number) => f(frame + 0.5) - f(frame - 0.5);
// in → hold → out envelope (frames)
export const env = (f: number, a: number, b: number, fin = 10, fout = 8) => Math.min(ramp(f, a, fin, EASE.out), 1 - ramp(f, b - fout, fout, EASE.swift));
export const T = tokens;
