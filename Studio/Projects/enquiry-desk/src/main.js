// Booked While You Work: one take over a cool paper mat on a walnut desk, vertical 1080×1920. Page contract: render(t), DUR, EV, TEXTS, READY.
// Adapted from the Tabletop App Flythrough engine (Lemo Opuscar): no voice-over and no subtitles, so there is no caption layer; a DOM honesty label instead.
import * as THREE from 'three';
import { makeWorld, W, H } from './world.js';
import { makePost } from './post.js';
import { makeRig } from './camera.js';
import { KEYS, SHAKES } from './shots.js';
import * as F from './film.js';

const FPS = 30, SHUTTER = .3;
const Q = new URLSearchParams(location.search);
window.DUR = Q.has('dur') ? Math.min(F.DUR, +Q.get('dur')) : F.DUR;   // ?dur=4 renders just the opening (alternate hooks)
await Promise.all([document.fonts.load('500 20px JM'), document.fonts.load('600 20px JM'), document.fonts.load('800 40px IN'), document.fonts.load('600 40px IN'), document.fonts.load('400 40px IN')]);
if (Q.has('nolabel')) document.getElementById('demo').style.display = 'none';

const world = makeWorld({ mat: F.MAT, haze: '#cfc6bb', wood: [124, 84, 58], sun: 0xffd6a8, sunI: 3.9, sunDir: [-2.0, .82, -1.35] }), { renderer, scene, camera, sun, SUNDIR } = world;
const ev = [];
const ctx = { world, subj: {}, ev, camera, read: [] };
const update = F.build(ctx);
const rig = makeRig(ctx, camera, KEYS, SHAKES);
const post = makePost(renderer, scene, camera, W, H);
post.grade.uniforms.amt.value = .2; post.grade.uniforms.warm.value = .07; post.grade.uniforms.lift.value.set(.004, .002, 0); post.grade.uniforms.contrast.value = .12; post.grade.uniforms.sat.value = 1.06;
post.bloom.strength = .12; post.bloom.threshold = 1.1;

function applyAt(t, jx, jy) {
  update(t);
  const { tg, d } = rig.apply(t, jx, jy);
  sun.target.position.copy(tg); sun.position.copy(tg).addScaledVector(SUNDIR, 4);
  const hs = Math.min(4, Math.max(.35, d * 1.1));
  Object.assign(sun.shadow.camera, { left: -hs, right: hs, top: hs, bottom: -hs, near: .1, far: 10 }); sun.shadow.camera.updateProjectionMatrix();
  const fp = tg.clone().applyMatrix4(camera.matrixWorldInverse); post.dof.focus = Math.max(.05, -fp.z) * 1.25; post.dof.aper = 2.0; post.dof.maxCoc = 5;
  renderer.toneMappingExposure = 1 + 1.6 * ctx.fx.flash;
}
const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };
let TC = 0;
// sub-frames per output frame follow the motion: enough that the blur streak is built from steps of about 1 px,
// never fewer than NMIN (jitter anti-aliasing and the hopping cast) or more than NMAX (?n= sets the ceiling; ?nmin= the floor)
const NMAX = Math.max(1, +(Q.get('n') || 16)), NMIN = Math.min(NMAX, +(Q.get('nmin') || 6));
post.accum.N = NMAX;
let SH = SHUTTER;
const q0 = new THREE.Quaternion(), p0 = new THREE.Vector3();
function shutterAt(t) {
  const h = .02; applyAt(t - h, 0, 0); q0.copy(camera.quaternion); p0.copy(camera.position); const d0 = rig.target(t - h).distanceTo(p0);
  applyAt(t + h, 0, 0); const ang = q0.angleTo(camera.quaternion) + camera.position.distanceTo(p0) / Math.max(.05, d0);
  const pxPerSec = ang / (2 * h) * H / (camera.fov * Math.PI / 180);
  const sh = Math.max(.02, Math.min(SHUTTER, 8 * FPS / Math.max(1, pxPerSec)));
  return { sh, blurPx: pxPerSec * sh / FPS };
}
post.accum.setSub = (i, n) => (post.dof.rot = halton(i + 1, 5) * 6.2832, applyAt(TC + ((i + .5) / n - .5) * SH / FPS, halton(i + 1, 2) - .5, halton(i + 1, 3) - .5));

window.SUBS_AT = t => { const s = shutterAt(t); return Math.max(NMIN, Math.min(NMAX, Math.ceil(s.blurPx))); };
window.render = t => { placeLabel(t); TC = t; const s = shutterAt(t); SH = s.sh; post.accum.N = Math.max(NMIN, Math.min(NMAX, Math.ceil(s.blurPx))); window.SUBS = post.accum.N; post.composer.render(); };
// what the viewer is meant to read: the honesty label plus the in-world text listed in ctx.read, projected to screen boxes
const proj = new THREE.Vector3(), label = document.getElementById('demo');
window.TEXTS = t => {
  const out = [];
  placeLabel(t);
  if (!Q.has('nolabel')) { const r = label.getBoundingClientRect(); out.push({ id: 'label', text: label.innerText.trim(), x0: r.left, y0: r.top, x1: r.right, y1: r.bottom }); }
  applyAt(t, 0, 0); camera.updateMatrixWorld();
  for (const [id, text, t0, t1, corners, pass] of ctx.read) {
    if (t < t0 || t >= t1) continue;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, behind = false;
    for (const p of corners()) { proj.copy(p).project(camera); if (proj.z > 1) behind = true; const x = (proj.x + 1) / 2 * W, y = (1 - proj.y) / 2 * H; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    if (!behind) out.push({ id, text, x0, y0, x1, y1, ...(pass ? { pass: true } : {}) });
  }
  return out;
};
window.EV = ev;
// the honesty label stays out of the way: it sits top-left unless that spot covers text the viewer is reading
// or a phone, in which case it moves to the bottom-left safe spot. Positions are worked out once per 0.1 s, short
// runs are absorbed, and each move is a brief opacity dip (deterministic per t).
const LBL = { top: 232, bot: 1560 - 61 }, STEP = .05;
const LPOS = [], LSW = [], HA = [], HB = [];
{ const lh = label.offsetHeight || 61, lw = label.offsetWidth || 667; LBL.bot = 1560 - lh;
  const phones = ['cust', 'owner', 'ai', 'crm', 'diary'].map(n => { const d = F.CARDS[n]; return () => [[0, 0], [d.w * 1000, 0], [0, d.h * 1000], [d.w * 1000, d.h * 1000]].map(([u, v]) => F.at(n, u, v, .009)); });
  const box = cs => { let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; for (const p of cs) { proj.copy(p).project(camera); if (proj.z > 1) return null; const x = (proj.x + 1) / 2 * W, y = (1 - proj.y) / 2 * H; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } return [x0, y0, x1, y1]; };
  const hit = (y, bs) => bs.reduce((a, b) => { if (!b) return a; const ox = Math.max(0, Math.min(96 + lw, b[2]) - Math.max(96 - 16, b[0])), oy = Math.max(0, Math.min(y + lh + 16, b[3]) - Math.max(y - 16, b[1])); return a + ox * oy * (b.w || 3); }, 0);
  for (let i = 0; i * STEP <= window.DUR + 1e-6; i++) { const t = i * STEP; applyAt(t, 0, 0); camera.updateMatrixWorld();
    const bs = [...phones, ...(ctx.avoid || [])].map((f, k) => { const b = box(f()); if (b) b.w = k < 2 ? 6 : 1; return b; });   // the two phones carry the key lines: weight them
    for (const [, , t0, t1, corners] of ctx.read) if (t >= t0 && t < t1) bs.push(box(corners()));
    HA.push(hit(LBL.top, bs)); HB.push(hit(LBL.bot, bs)); }
  // look 0.5 s either side, so the label has moved before anything arrives under it
  const win = (A, i) => Math.max(...A.slice(Math.max(0, i - 10), i + 11));   // ±0.5 s
  for (let i = 0; i < HA.length; i++) { const a = win(HA, i), b = win(HB, i); LPOS.push(a > 0 && b < a ? 1 : 0); }
  // absorb runs shorter than 0.8 s (keep the label still)
  for (let pass = 0; pass < 2; pass++) { let i = 0; while (i < LPOS.length) { let j = i; while (j < LPOS.length && LPOS[j] === LPOS[i]) j++; if (i > 0 && j < LPOS.length && (j - i) * STEP < .8) for (let k = i; k < j; k++) LPOS[k] = LPOS[i - 1]; i = j; } }
  for (let i = 1; i < LPOS.length; i++) if (LPOS[i] !== LPOS[i - 1]) LSW.push((i - .5) * STEP);
  window.LABEL_PLAN = { pos: LPOS.join(''), switches: LSW }; }
function placeLabel(t) {
  const i = Math.max(0, Math.min(LPOS.length - 1, Math.round(t / STEP))); label.style.top = (LPOS[i] ? LBL.bot : LBL.top) + 'px';
  label.style.opacity = 1;   // moves are one-frame cuts: a half-faded label over text reads as a ghost
}
applyAt(0, 0, 0); renderer.compile(scene, camera);
window.READY = true;
window.DBG = (t, names = []) => { applyAt(t, 0, 0); const r = { cam: camera.position.toArray().map(v => +v.toFixed(3)), tg: rig.target(t).toArray().map(v => +v.toFixed(3)) }; for (const n of names) r[n] = ctx.subj[n](t).toArray().map(v => +v.toFixed(3)); return r; };
