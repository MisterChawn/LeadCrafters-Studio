// Booked While You Work: a LeadCrafters concept demo in the Tabletop App Flythrough style (Lemo Opuscar), vertical 1080×1920, 26 s.
// One enquiry travels the desk as a small voxel house (the "job"): the customer's form → the CRM → the AI booking assistant → the diary,
// where it reverse-pops into a printed booking at 16.0 s (the cue the Earshot click and Librosa check are tied to); a bell then carries the news
// to the owner's phone, lying by a squeegee because the owner is out on a job. Sample business, fictional customer: nothing here is a real account.
// Copy for the screens lives in ../fixtures/story.json and is mirrored here (the page has no fetch at render time); keep the two in step.
import * as THREE from 'three';
import { card, dotPatch, pill, rbox } from './world.js';
import { makeMonster } from './voxel.js';
import * as K from './cards.js';
import { clamp, lerp, seg, ss, eo, ei, eio, back, hash, V, arc, pop, beatBounce, squash, hops } from './anim.js';

export const DUR = 26;
const C = K.COL, TOP = .005, PH = .009, YAX = V(0, 1, 0);

// ── copy (mirrors fixtures/story.json) ──
export const COPY = {
  hook: ['Who replies', 'while you work?'],
  hooks: { A: ['Who replies', 'while you work?'], B: ['Hands full.', 'Who replies?'], C: ['Watch one enquiry', 'turn into a booking.'] },
  business: 'Sample Window Co.',
  customer: 'Alex', service: 'Front windows', price: '£25', message: 'Any day this week?',
  offer: 'Hi Alex! Friday 10am or 2pm?', reply: 'Yes, Friday 10am.',
  slot: 'Alex · 10am', banner: ['New job booked', 'Fri 10am · Alex'],
  steps: ['1  Enquiry', '2  Contacted', '3  Agreed', '4  Booked'],
  title: ['Your next job,', 'booked while you work.'], wordmark: 'LeadCrafters',
};
// alternate openings: ?hook=B or ?hook=C swaps the tent's question (same picture otherwise)
{ const h = new URLSearchParams(location.search).get('hook'); if (h && COPY.hooks[h]) COPY.hook = COPY.hooks[h]; }

// ── timeline (film seconds; 120 BPM: beat .5, bar 2; actions on the 16th grid) ──
export const T = {
  buzz: .5, typing: [1.0, 2.75], send: 4.0, sent: 4.15, jobPop: 5.0, step1: 5.0,
  hop1: [5.5, 5.95], hop2: [6.0, 6.5], lead: 6.25, stamp: 7.5, contacting: 7.5, step2: 7.5,
  hop3: [9.5, 10.0], offer: [10.0, 10.625], envOut: [10.75, 11.25], envTap: 11.25, envBack: [11.5, 12.0], dots: [12.0, 12.25], reply: 12.25, step3: 12.25,
  hop4: [15.0, 15.45], hop5: [15.5, 15.75], rpop: 15.75, click: 16.0, step4: 16.0,
  bellRise: 17.0, bellFly: [18.125, 18.75], taps: [18.75, 18.875], banner: 19.0, stateOut: 18.2,
  bows: 20.75, titleDrop: 21.75, titleLand: 22.0,
};

// ── the desk: a zigzag column, near (+z) to far (−z); card tops point away from the camera ──
export const MAT = [1.44, 2.88];
export const CARDS = {
  cust: { c: V(-.21, 0, .5), w: .26, h: .5, yaw: .06 },
  crm: { c: V(.22, 0, .2), w: .36, h: .26, yaw: -.05 },
  ai: { c: V(-.19, 0, -.2), w: .36, h: .44, yaw: .04 },
  diary: { c: V(.2, 0, -.62), w: .44, h: .32, yaw: -.04 },
  owner: { c: V(-.02, 0, -1.04), w: .26, h: .5, yaw: .03 },
};
export const at = (n, u, v, y = TOP) => { const d = CARDS[n]; return V(u / 1000 - d.w / 2, y, v / 1000 - d.h / 2).applyAxisAngle(YAX, d.yaw).add(d.c); };
// diary grid (canvas px): 3 days × 3 times; Fri 10am is the free slot
const DG = { x0: 84, cw: 116, y0: 118, rh: 64, ch: 56 };
const cell = (c, r) => ({ x: DG.x0 + c * DG.cw + 4, y: DG.y0 + r * DG.rh, w: DG.cw - 8, h: DG.ch });
const SLOT = cell(2, 1), SLOT_C = [SLOT.x + SLOT.w / 2, SLOT.y + SLOT.h / 2];

// ── pixel art ──
const JOB = [
  '.....RR.....', '....RRRR....', '...RRRRRR...', '..RRRRRRRR..', '.RRRRRRRRRR.', 'RRRRRRRRRRRR',
  '.WWWWWWWWWW.', '.WWKWWWWKWW.', '.WWKWWWWKWW.', '.WWWWWWWWWW.', '.WGGWWWDDWW.', '.WGGWWWDDWW.'];
const JPAL = { R: C.accent, W: '#f5f5f5', K: '#0d0d0d', G: '#3a3a3a', D: '#8a5a3c' };   // gold roof: the job is what matters on this desk
const ENV = ['EEEEEEEEE', 'EGEEEEEGE', 'EEGEEEGEE', 'EEEGEGEEE', 'EEEEGEEEE', 'EEEEEEEEE', 'EEEEEEEEE'];
const BELL = ['....y....', '...YYY...', '..YYYYY..', '..YYYYY..', '.YYYYYYY.', '.YYYYYYY.', 'YYYYYYYYY', '....D....'];
const toArt = (rows, pal) => { const cells = []; rows.forEach((r, j) => [...r].forEach((ch, i) => { if (ch !== '.') cells.push([i, j, pal[ch]]); })); return { w: rows[0].length, h: rows.length, cells }; };
function pix(c, rows, pal, x, y, s) { rows.forEach((r, j) => [...r].forEach((ch, i) => { if (ch === '.') return; c.fillStyle = pal[ch]; c.fillRect(x + i * s, y + j * s, s + .6, s + .6); })); }

// ── type helpers ──
function fit(c, s, max, size, wt = 800, font = K.SANS) { let z = size; for (; z > 8; z--) { c.font = `${wt} ${z}px ${font}`; if (c.measureText(s).width <= max) break; } return z; }
function wrap(c, s, max, size, wt, font = K.SANS) { c.font = `${wt} ${size}px ${font}`; const out = []; let line = ''; for (const w of s.split(' ')) { const tryL = line ? line + ' ' + w : w; if (c.measureText(tryL).width > max && line) { out.push(line); line = w; } else line = tryL; } if (line) out.push(line); return out; }
// a chat bubble; n = characters shown so far (typewriter); returns its height
function bubble(c, s, x, y, maxW, mine, n = 1e9, size = 22) {
  const lines = wrap(c, s, maxW - 32, size, 600), lh = size * 1.28;
  c.font = `600 ${size}px ${K.SANS}`; const bw = Math.max(...lines.map(l => c.measureText(l).width)) + 32, bh = lines.length * lh + 22;
  const bx = mine ? x + maxW - bw : x;
  c.fillStyle = mine ? C.accent : '#e7e7e4'; K.rr(c, bx, y, bw, bh, 18); c.fill();
  let left = n; lines.forEach((l, i) => { const vis = l.slice(0, Math.max(0, left)); left -= l.length + 1; if (vis) K.txt(c, vis, bx + 16, y + 11 + lh * (i + .5), { size, wt: 600, font: K.SANS, col: C.ink }); });
  return bh;
}
function dotsBubble(c, x, y, ph) { c.fillStyle = '#e7e7e4'; K.rr(c, x, y, 86, 44, 18); c.fill(); for (let i = 0; i < 3; i++) { c.fillStyle = (ph % 3) === i ? C.ink : '#9a9a96'; c.beginPath(); c.arc(x + 24 + i * 19, y + 22, 5.5, 0, 7); c.fill(); } }
function phoneFrame(c, w, h, bg = '#fafaf8') {
  c.clearRect(0, 0, w, h);
  c.fillStyle = C.ink; K.rr(c, 0, 0, w, h, 34); c.fill();
  c.fillStyle = bg; K.rr(c, 10, 10, w - 20, h - 20, 25); c.fill();
  c.fillStyle = C.ink; K.rr(c, w / 2 - 32, 19, 64, 13, 6.5); c.fill();
}

// ── screens and cards (canvas px = mm on the card) ──
function drawCust(c, st) {
  const w = 260, h = 500; phoneFrame(c, w, h);
  K.txt(c, '16:40', 26, 28, { size: 14, wt: 600 });
  if (st.mode === 'form') {
    K.txt(c, 'Book a clean', 24, 72, { size: 27, wt: 800, font: K.SANS });
    K.txt(c, COPY.business, 25, 101, { size: 15, wt: 500, font: K.SANS, col: C.mute });
    const field = (lab, val, y, tall) => {
      K.txt(c, lab, 25, y, { size: 11, wt: 600, col: C.mute, ls: 1.5 });
      c.fillStyle = '#ffffff'; K.rr(c, 22, y + 10, w - 44, tall ? 52 : 40, 10); c.fill(); c.strokeStyle = C.line; c.lineWidth = 2; K.rr(c, 22, y + 10, w - 44, tall ? 52 : 40, 10); c.stroke();
      if (val) K.txt(c, val, 34, y + 30, { size: 18, wt: 600, font: K.SANS });
    };
    field('NAME', COPY.customer, 128); field('SERVICE', COPY.service, 190); field('PRICE (EST.)', COPY.price, 252);
    field('MESSAGE', COPY.message.slice(0, st.typed), 314, true);
    if (st.typed < COPY.message.length && st.caret) { c.font = `600 18px ${K.SANS}`; const x = 34 + c.measureText(COPY.message.slice(0, st.typed)).width + 2; c.fillStyle = C.accent; c.fillRect(x, 334, 2.5, 22); }
    c.fillStyle = st.press ? C.accentDeep : C.accent; K.rr(c, 22, 404, w - 44, 56, 16); c.fill();
    K.txt(c, 'Send', w / 2, 433, { size: 21, wt: 800, font: K.SANS, align: 'center' });
  } else if (st.mode === 'sent') {
    c.fillStyle = C.accent; c.beginPath(); c.arc(w / 2, 84, 36, 0, 7); c.fill(); K.tick(c, w / 2, 86, 32, C.ink, 7);
    c.globalAlpha = st.txt ?? 1;   // the words step aside as the job pops up out of the screen (its pill takes over)
    K.txt(c, 'Request sent', w / 2, 150, { size: 24, wt: 800, font: K.SANS, align: 'center' });
    K.txt(c, 'Thanks, Alex.', w / 2, 178, { size: 17, wt: 500, font: K.SANS, col: C.mute, align: 'center' });
    c.globalAlpha = 1;
  } else {   // chat with the business
    K.txt(c, '‹', 22, 66, { size: 30, wt: 600, col: C.accentDeep });
    c.fillStyle = C.accent; c.beginPath(); c.arc(56, 66, 14, 0, 7); c.fill();
    K.txt(c, COPY.business, 78, 67, { size: 16, wt: 800, font: K.SANS });
    c.fillStyle = C.line; c.fillRect(18, 90, w - 36, 2);
    let y = 108; y += bubble(c, COPY.offer, 18, y, 190, false, 1e9, 17) + 12;
    if (st.reply) y += bubble(c, COPY.reply, w - 18 - 190, y, 190, true, 1e9, 17) + 12;
    if (st.booked) { c.fillStyle = C.faint; K.rr(c, 30, y + 6, w - 60, 34, 17); c.fill(); K.txt(c, 'Booked · Fri 10am ✓', w / 2, y + 23, { size: 14, wt: 600, col: C.ink, align: 'center' }); }
  }
}
function drawCrm(c, st) {
  const w = 360, h = 260;
  K.cardBase(c, w, h, 'CRM · new leads', 'Today', { headH: 88, cnSize: 18 });
  c.fillStyle = C.faint; K.rr(c, 16, 102, w - 32, 140, 16); c.fill();
  c.save(); c.setLineDash([6, 5]); c.strokeStyle = '#c4c4c0'; c.lineWidth = 2.5; c.beginPath(); c.arc(70, 172, 36, 0, 7); c.stroke(); c.restore();
  K.txt(c, COPY.customer, 124, 134, { size: 28, wt: 800, font: K.SANS });
  K.txt(c, `${COPY.service} · ${COPY.price}`, 124, 166, { size: 17, wt: 500, font: K.SANS, col: C.mute });
  K.txt(c, st.lead ? 'just now' : '', w - 30, 134, { size: 13, wt: 500, col: C.mute, align: 'right' });
  if (st.status) {
    const [txt, bg, fg] = st.status === 'new' ? ['New lead', C.ink, C.card] : st.status === 'ai' ? ['AI contacting…', C.accent, C.ink] : ['Booked · Fri 10am', C.accent, C.ink];
    c.font = `700 17px ${K.SANS}`; const pw = c.measureText(txt).width + 30;
    c.fillStyle = bg; K.rr(c, 124, 190, pw, 34, 17); c.fill(); K.txt(c, txt, 139, 208, { size: 17, wt: 700, font: K.SANS, col: fg });
  }
}
function drawAi(c, st) {
  const w = 360, h = 440;
  K.cardBase(c, w, h, 'AI booking assistant', COPY.business, { headH: 88, cnSize: 18 });
  let y = 106;
  if (st.offer > 0) y += bubble(c, COPY.offer, 104, y, 236, true, Math.ceil(st.offer * COPY.offer.length)) + 14;
  if (st.dots >= 0) dotsBubble(c, 20, y, st.dots);
  else if (st.reply) y += bubble(c, COPY.reply, 20, y, 236, false) + 14;
  if (st.agreed) { K.txt(c, 'CONSENT RECEIVED', 22, y + 14, { size: 12, wt: 600, col: C.accentDeep, ls: 2 }); }
}
function drawDiary(c, st) {
  const w = 440, h = 320;
  K.cardBase(c, w, h, 'Diary · this week', '', { headH: 66 });
  ['Wed', 'Thu', 'Fri'].forEach((d, i) => K.txt(c, d, DG.x0 + i * DG.cw + DG.cw / 2, 94, { size: 18, wt: 700, font: K.SANS, align: 'center', col: i === 2 ? C.ink : C.mute }));
  ['9am', '10am', '11am'].forEach((s, r) => K.txt(c, s, 22, DG.y0 + r * DG.rh + DG.ch / 2, { size: 14, wt: 600, col: C.mute }));
  const busy = { '0,0': 1, '0,2': 1, '1,0': 1, '1,1': 1, '2,0': 1, '2,2': 1 };
  for (let ci = 0; ci < 3; ci++) for (let r = 0; r < 3; r++) {
    const b = cell(ci, r);
    if (busy[ci + ',' + r]) { c.fillStyle = C.busy; K.rr(c, b.x, b.y, b.w, b.h, 10); c.fill(); K.txt(c, 'Job', b.x + 12, b.y + b.h / 2, { size: 14, wt: 600, col: '#8d9096' }); continue; }
    if (ci === 2 && r === 1 && st.booked) {
      c.fillStyle = C.accent; K.rr(c, b.x, b.y, b.w, b.h, 10); c.fill();
      const z = fit(c, COPY.slot, b.w - 14, 19, 800); K.txt(c, COPY.slot, b.x + b.w / 2, b.y + b.h / 2 + 1, { size: z, wt: 800, font: K.SANS, align: 'center' });
      continue;
    }
    c.save(); c.setLineDash([6, 5]); c.strokeStyle = ci === 2 && r === 1 && st.glow ? C.accentDeep : '#c4c4c0'; c.lineWidth = 2.5; K.rr(c, b.x + 1, b.y + 1, b.w - 2, b.h - 2, 10); c.stroke(); c.restore();
    K.txt(c, 'Free', b.x + b.w / 2, b.y + b.h / 2, { size: 14, wt: 600, col: '#a3a5a8', align: 'center' });
  }
}
function drawOwner(c, st) {
  const w = 260, h = 500; phoneFrame(c, w, h, '#e9e7e3');
  K.txt(c, '16:42', w / 2, 118, { size: 60, wt: 700, font: K.SANS, align: 'center' });
  K.txt(c, 'Thursday', w / 2, 160, { size: 17, wt: 500, font: K.SANS, col: C.mute, align: 'center' });
  if (st.banner > 0) {
    const y = 196 - 26 * (1 - st.banner);
    c.globalAlpha = Math.min(1, st.banner * 1.4);
    c.fillStyle = 'rgba(11,11,11,.95)'; K.rr(c, 14, y, w - 28, 98, 18); c.fill();
    c.fillStyle = C.accent; K.rr(c, 26, y + 18, 42, 42, 11); c.fill(); K.tick(c, 47, y + 40, 22, C.ink, 4.5);
    K.txt(c, COPY.banner[0], 80, y + 32, { size: 18, wt: 800, font: K.SANS, col: '#f5f5f5' });
    K.txt(c, COPY.banner[1], 80, y + 60, { size: 16, wt: 600, font: K.SANS, col: '#d6d6d2' });
    c.globalAlpha = 1;
  }
  c.fillStyle = 'rgba(11,11,11,.35)'; K.rr(c, w / 2 - 50, h - 30, 100, 6, 3); c.fill();
}

export function build(ctx) {
  const { world, ev } = ctx, scene = world.scene;
  ctx.fx = { flash: 0 };
  const mat = (col, r = .5, extra = {}) => new THREE.MeshStandardMaterial({ color: col, roughness: r, ...extra });

  // cards
  const cv = {}, cd = {}, state = {};
  const mk = (n, draw, init, thick) => { const d = CARDS[n], [c, x] = K.canvas(d.w * 1000, d.h * 1000, 3.4); cv[n] = x; draw(x, init); state[n] = JSON.stringify(init); const g = card(world, c, d.w, d.h, thick); g.position.copy(d.c); g.rotation.y = d.yaw; scene.add(g); cd[n] = g; };
  const re = (n, draw, st) => { const k = JSON.stringify(st); if (k === state[n]) return; state[n] = k; draw(cv[n], st); cd[n].userData.redraw(); };
  mk('cust', drawCust, { mode: 'form', typed: 0 }, PH); mk('owner', drawOwner, {}, PH);
  mk('crm', drawCrm, {}); mk('ai', drawAi, { offer: 0, dots: -1 }); mk('diary', drawDiary, {});

  // name plates printed on the mat beside each stop (wide shots only)
  const plates = [];
  const plate = (s, p, yaw) => { const [c, x] = K.canvas(320, 40, 2); K.txt(x, s, 2, 20, { size: 22, wt: 600, col: C.mute, ls: 4 });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(.32, .04), new THREE.MeshStandardMaterial({ map: world.tex(c), transparent: true, roughness: .9 })); m.rotation.set(-Math.PI / 2, 0, yaw); m.position.copy(p); m.position.y = .0004; scene.add(m); plates.push(m); };
  plate('CUSTOMER', at('cust', 0, 530, 0), -CARDS.cust.yaw);
  plate('CRM', at('crm', 0, 290, 0), -CARDS.crm.yaw);
  plate('AI ASSISTANT', at('ai', 0, 470, 0), -CARDS.ai.yaw);
  plate('DIARY', at('diary', 0, 350, 0), -CARDS.diary.yaw);
  plate('YOU, ON A JOB', at('owner', 0, 530, 0), -CARDS.owner.yaw);

  // the hook: a paper tent card standing beside the customer's phone
  const tent = new THREE.Group(); scene.add(tent);
  const TENT = { w: .3, h: .11, lean: .2 };
  { const [c, x] = K.canvas(900, 330, 1); x.fillStyle = C.card; x.fillRect(0, 0, 900, 330); K.grain(x, 900, 330, 9, 5000); x.fillStyle = C.accent; x.fillRect(0, 0, 20, 330);
    const z = Math.min(fit(x, COPY.hook[0], 820, 100), fit(x, COPY.hook[1], 820, 100));
    K.txt(x, COPY.hook[0], 56, 112, { size: z, wt: 800, font: K.SANS, ls: -1 }); K.txt(x, COPY.hook[1], 56, 222, { size: z, wt: 800, font: K.SANS, ls: -1, col: C.ink });
    x.fillStyle = C.accent; x.fillRect(58, 282, 120, 8);
    const face = new THREE.MeshStandardMaterial({ map: world.tex(x.canvas), roughness: .8 }), plain = new THREE.MeshStandardMaterial({ color: C.card, roughness: .85 });
    const f = new THREE.Mesh(new THREE.BoxGeometry(TENT.w, TENT.h, .0012), [plain, plain, plain, plain, face, plain]), b = new THREE.Mesh(new THREE.BoxGeometry(TENT.w, TENT.h, .0012), plain);
    const dz = Math.sin(TENT.lean) * TENT.h / 2, hy = Math.cos(TENT.lean) * TENT.h / 2;
    f.position.set(0, hy, dz); f.rotation.x = -TENT.lean; b.position.set(0, hy, -dz); b.rotation.x = TENT.lean; f.castShadow = b.castShadow = f.receiveShadow = true; tent.add(f, b);
    tent.position.set(.07, 0, .87); tent.rotation.y = -.22; }

  // props: the owner is out on a job (squeegee, folded cloth by their phone); a mug and a pen mid-desk
  {
    const sq = new THREE.Group();
    const handle = new THREE.Mesh(new THREE.CylinderGeometry(.009, .009, .17, 20), mat('#1c1c1c', .4)); handle.rotation.z = Math.PI / 2; handle.position.set(-.09, .011, 0); sq.add(handle);
    const grip = new THREE.Mesh(new THREE.CylinderGeometry(.0105, .0105, .06, 20), mat(C.accent, .5)); grip.rotation.z = Math.PI / 2; grip.position.set(-.15, .011, 0); sq.add(grip);
    const chan = new THREE.Mesh(rbox(.012, .016, .16, .003), mat('#b9bcc2', .25, { metalness: .7 })); chan.position.set(.0, .01, 0); sq.add(chan);
    const rub = new THREE.Mesh(rbox(.006, .008, .165, .002), mat('#111111', .7)); rub.position.set(.008, .004, 0); sq.add(rub);
    sq.position.set(.26, 0, -1.0); sq.rotation.y = -.55; sq.traverse(o => o.castShadow = o.receiveShadow = true); scene.add(sq);
    const cloth = new THREE.Group();
    for (let i = 0; i < 3; i++) { const m = new THREE.Mesh(rbox(.15 - i * .004, .007, .11 - i * .003, .003), mat(['#6f8fae', '#7898b6', '#6a89a8'][i], .95)); m.position.set(i * .002, .0035 + i * .007, i * .002); m.rotation.y = i * .03; cloth.add(m); }
    cloth.position.set(-.31, 0, -1.12); cloth.rotation.y = .35; cloth.traverse(o => o.castShadow = o.receiveShadow = true); scene.add(cloth);
    const mug = new THREE.Group(); const cup = new THREE.Mesh(new THREE.CylinderGeometry(.05, .046, .095, 40, 1, true), mat('#1b1b1b', .45, { side: THREE.DoubleSide })); cup.position.y = .0475; mug.add(cup);
    const bottom = new THREE.Mesh(new THREE.CircleGeometry(.046, 40), mat('#1b1b1b', .45)); bottom.rotation.x = -Math.PI / 2; bottom.position.y = .002; mug.add(bottom);
    const tea = new THREE.Mesh(new THREE.CircleGeometry(.047, 40), mat('#8a5a3c', .25)); tea.rotation.x = -Math.PI / 2; tea.position.y = .08; mug.add(tea);
    const hdl = new THREE.Mesh(new THREE.TorusGeometry(.024, .0065, 12, 24, Math.PI), mat('#1b1b1b', .45)); hdl.rotation.z = -Math.PI / 2; hdl.position.set(.05, .0475, 0); mug.add(hdl);
    mug.position.set(.5, 0, -.2); mug.rotation.y = 2.2; mug.traverse(o => o.castShadow = o.receiveShadow = true); scene.add(mug);
    const pen = new THREE.Group(); const body = new THREE.Mesh(new THREE.CylinderGeometry(.006, .006, .14, 20), mat(C.ink, .35)); body.rotation.z = Math.PI / 2; pen.add(body);
    const tip = new THREE.Mesh(new THREE.ConeGeometry(.006, .018, 20), mat('#c9a15c', .3, { metalness: .6 })); tip.rotation.z = -Math.PI / 2; tip.position.x = .079; pen.add(tip);
    pen.position.set(-.5, .006, .02); pen.rotation.y = .9; pen.traverse(o => o.castShadow = true); scene.add(pen);
  }

  // warm late-afternoon window light on the mat (additive, under the cards)
  { const [c, x] = K.canvas(512, 512, 1); x.filter = 'blur(26px)'; x.fillStyle = 'rgba(255,226,186,1)';
    for (const [a, b] of [[60, 60], [270, 60], [60, 270], [270, 270]]) x.fillRect(a, b, 180, 180); x.filter = 'none';
    const lm = new THREE.MeshBasicMaterial({ map: world.tex(c), transparent: true, opacity: .2, blending: THREE.AdditiveBlending, depthWrite: false, fog: false });
    for (const [px, pz, s, r] of [[.05, .55, 1.0, .5], [-.1, -.7, .9, .45]]) { const m = new THREE.Mesh(new THREE.PlaneGeometry(s, s * .8), lm); m.rotation.set(-Math.PI / 2, 0, r); m.position.set(px, .0003, pz); m.renderOrder = 1; scene.add(m); } }

  // the route: gold dots printed behind the job as it travels (and behind the bell on the last leg)
  const under = (x, z, pad = .012) => Object.values(CARDS).some(d => { const q = V(x - d.c.x, 0, z - d.c.z).applyAxisAngle(YAX, -d.yaw); return Math.abs(q.x) < d.w / 2 + pad && Math.abs(q.z) < d.h / 2 + pad; });
  const LEGS = [
    { pts: [at('cust', 260, 250, 0), V(-.02, 0, .45), at('crm', 0, 130, 0)], t: [5.5, 6.5] },
    { pts: [at('crm', 60, 260, 0), V(-.02, 0, .02), at('ai', 300, 0, 0)], t: [9.5, 10.0] },
    { pts: [at('ai', 360, 300, 0), V(.08, 0, -.4), at('diary', 0, 160, 0)], t: [15.0, 15.75] },
    { pts: [at('diary', 200, 320, 0), V(.1, 0, -.82), at('owner', 260, 300, 0)], t: [17.875, 18.625] },
  ];
  const routeDots = [];
  for (const L of LEGS) { const cu = new THREE.CatmullRomCurve3(L.pts.map(p => V(p.x, .0016, p.z))); const n = Math.round(cu.getLength() / .028); for (let k = 0; k <= n; k++) { const p = cu.getPointAt(k / n); if (!under(p.x, p.z)) routeDots.push({ p, t: lerp(L.t[0], L.t[1], k / n) }); } }
  const routeMesh = new THREE.InstancedMesh(new THREE.CylinderGeometry(.0062, .0062, .0024, 18), new THREE.MeshStandardMaterial({ color: C.accent, roughness: .45, emissive: C.accent, emissiveIntensity: 0 }), routeDots.length); routeMesh.castShadow = true; scene.add(routeMesh);

  // impact rings
  const RIP = [{ t: T.send, n: 'cust', a: .4 }, { t: T.hop2[1], n: 'crm', a: .4 }, { t: T.click, n: 'diary', a: .7 }, { t: T.banner, n: 'owner', a: .5 }];
  const rings = RIP.map(r => { const p = CARDS[r.n].c; const m = new THREE.Mesh(new THREE.RingGeometry(.97, 1, 96), new THREE.MeshBasicMaterial({ color: C.accent, transparent: true, depthWrite: false, fog: false })); m.rotation.x = -Math.PI / 2; m.position.set(p.x, .0006, p.z); m.renderOrder = 2; scene.add(m); return { m, r }; });

  // step pills (camera-facing)
  // the job's state rides above it as a pill and flips as it travels: Enquiry → Contacted → Agreed → Booked (the camera follows the job, so it stays in frame)
  const steps = [[COPY.steps[0], T.step1, T.step2], [COPY.steps[1], T.step2, T.step3], [COPY.steps[2], T.step3, T.hop5[0]], [COPY.steps[3], T.step4, T.stateOut]]
    .map(([s, t0, t1]) => { const m = pill(world, s, { h: .03, size: 44, font: K.SANS, wt: 800, bg: C.ink, fg: C.card }); m.renderOrder = 3; m.visible = false; return { m, t0, t1, s }; });

  // cast
  const job = makeMonster(toArt(JOB, JPAL), .0068, 'job', .9), env = makeMonster(toArt(ENV, { E: C.card, G: C.accent }), .0062, 'env', .6), bell = makeMonster(toArt(BELL, { Y: C.accent, y: C.accentDeep, D: '#7a5a3a' }), .0066, 'bell');
  for (const m of [job, env, bell]) scene.add(m.root);

  // places
  const PL = {
    jobStart: at('cust', 130, 440, PH), crmSpot: at('crm', 70, 172, TOP), aiSpot: at('ai', 180, 392, TOP),
    slot: at('diary', SLOT_C[0], SLOT_C[1], TOP), envAi: at('ai', 300, 150, .03), envCust: at('cust', 130, 150, PH + .02),
    bellUp: at('diary', SLOT_C[0] - 130, SLOT_C[1] + 20, .12), bellOwner: at('owner', 232, 60, PH + .07),
  };
  const jobHops = [
    { t0: T.hop1[0], t1: T.hop1[1], from: PL.jobStart, to: V(-.02, 0, .45), h: .09 },
    { t0: T.hop2[0], t1: T.hop2[1], from: V(-.02, 0, .45), to: PL.crmSpot, h: .07 },
    { t0: T.hop3[0], t1: T.hop3[1], from: PL.crmSpot, to: PL.aiSpot, h: .16 },
    { t0: T.hop4[0], t1: T.hop4[1], from: PL.aiSpot, to: V(.08, 0, -.4), h: .08 },
    { t0: T.hop5[0], t1: T.hop5[1], from: V(.08, 0, -.4), to: PL.slot, h: .07 },
  ];

  // the closing title card: drops into the open space at the front of the desk
  const BIG = { w: .9, h: .36, c: V(0, 0, 1.0), yaw: 0 };
  const bigTitle = new THREE.Group(); scene.add(bigTitle);
  { const [c, x] = K.canvas(900, 360, 3); x.fillStyle = C.card; K.rr(x, 0, 0, 900, 360, 22); x.fill(); K.grain(x, 900, 360, 13, 6000);
    x.fillStyle = C.accent; x.fillRect(0, 0, 22, 360);
    const z = Math.min(fit(x, COPY.title[0], 800, 70), fit(x, COPY.title[1], 800, 70));
    K.txt(x, COPY.title[0], 62, 92, { size: z, wt: 800, font: K.SANS, ls: -1 }); K.txt(x, COPY.title[1], 62, 176, { size: z, wt: 800, font: K.SANS, ls: -1 });
    x.fillStyle = C.line; x.fillRect(62, 236, 776, 3);
    x.fillStyle = C.accent; K.rr(x, 62, 272, 40, 40, 10); x.fill(); K.txt(x, COPY.wordmark, 118, 293, { size: 40, wt: 800, font: K.SANS, ls: -.5 });
    const g = card(world, c, BIG.w, BIG.h, .007); bigTitle.add(g); bigTitle.position.copy(BIG.c); }
  const bigAt = (u, v, y = .0075) => V(u / 1000 - BIG.w / 2, y, v / 1000 - BIG.h / 2).add(BIG.c);

  // ── text in the world meant to be read: [id, text, t0, t1, corners(), pass?] ──
  const uv = (n, u0, v0, u1, v1, y = TOP) => () => [at(n, u0, v0, y), at(n, u1, v0, y), at(n, u0, v1, y), at(n, u1, v1, y)];
  const tentBox = (y0, y1) => () => { const f = tent.children[0]; tent.updateMatrixWorld(true); return [[-.47, y0], [.47, y0], [-.47, y1], [.47, y1]].map(([x, y]) => V(x * TENT.w, (.5 - y) * TENT.h, .0007).applyMatrix4(f.matrixWorld)); };
  const pillBox = m => () => { m.updateMatrixWorld(true); const hw = m.w / 2, hh = m.geometry.parameters.height / 2; return [[-hw, -hh], [hw, -hh], [-hw, hh], [hw, hh]].map(([x, y]) => V(x, y, 0).applyMatrix4(m.matrixWorld)); };
  ctx.read.push(
    ['hook', COPY.hook.join(' '), 0, 3.3, tentBox(.12, .76)],
    ['form', `${COPY.customer} ${COPY.service} ${COPY.price}`, 0, T.send, uv('cust', 22, 128, 238, 302, PH), true],   // supporting detail: the form is glanced, not read
    ['lead', `${COPY.customer} · ${COPY.service} · ${COPY.price}`, T.lead + .15, 9.45, uv('crm', 120, 112, 330, 176)],
    ['offer', COPY.offer, T.offer[0] + .2, 15.0, uv('ai', 104, 106, 340, 186)],
    ['reply', COPY.reply, T.reply, 15.1, uv('ai', 20, 200, 256, 254)],
    ['slot', COPY.slot, T.click, T.stateOut - .1, uv('diary', SLOT.x, SLOT.y, SLOT.x + SLOT.w, SLOT.y + SLOT.h)],
    ['banner', COPY.banner.join(' · '), T.banner + .2, DUR + 1, uv('owner', 14, 196, 246, 294, PH), true],
    ['title', COPY.title.join(' '), T.titleLand, DUR + 1, () => [bigAt(60, 50), bigAt(860, 50), bigAt(60, 210), bigAt(860, 210)]],
    ['wordmark', COPY.wordmark, T.titleLand, DUR + 1, () => [bigAt(60, 268), bigAt(400, 268), bigAt(60, 318), bigAt(400, 318)]],
    ...steps.map((s, i) => ['step' + i, s.s, s.t0 + .2, s.t1, pillBox(s.m)]),
  );

  // ── sound events (foley reads these) ──
  ev.push({ t: T.buzz, type: 'buzz' },
    ...[...Array(COPY.message.length)].map((_, i) => ({ t: T.typing[0] + i * (T.typing[1] - T.typing[0]) / COPY.message.length, type: 'key', k: i })),
    { t: T.send, type: 'press' }, { t: T.step1, type: 'badge', k: 0 }, { t: T.jobPop, type: 'pop', k: 0 },
    ...jobHops.flatMap((h, i) => [{ t: h.t0, type: 'hop', k: i }, { t: h.t1, type: 'land', v: i === 4 ? .5 : .4 }]),
    { t: T.lead, type: 'card', k: 0 }, { t: T.stamp, type: 'stamp' }, { t: T.step2, type: 'badge', k: 1 },
    ...[...Array(10)].map((_, i) => ({ t: T.offer[0] + i * .075, type: 'type', k: i })),
    { t: T.envOut[0], type: 'fly' }, { t: T.envTap, type: 'tap' }, { t: T.envBack[0], type: 'fly' }, { t: T.envBack[1], type: 'land', v: .3 },
    ...[0, 1].map(i => ({ t: T.dots[0] + i * .125, type: 'type', k: 10 + i })), { t: T.reply, type: 'bubble' }, { t: T.step3, type: 'badge', k: 2 },
    { t: T.rpop, type: 'rpop' }, { t: T.click, type: 'click' }, { t: T.click, type: 'thump' }, { t: T.step4, type: 'badge', k: 3 },
    { t: T.bellRise, type: 'pop', k: 4 }, { t: T.bellFly[0], type: 'fly' }, ...T.taps.map(t => ({ t, type: 'tap' })), { t: T.banner, type: 'ding' },
    ...[0, 1, 2, 3, 4].map(k => ({ t: T.bows + k * .25, type: 'land', v: .35 })), { t: T.titleDrop, type: 'drop' }, { t: T.titleLand, type: 'titleLand' });

  // subjects for the camera
  Object.assign(ctx.subj, {
    hook: () => tent.position.clone().setY(.05),
    cust: () => at('cust', 130, 260, .02), job: () => job.root.position.clone().add(V(0, .035, 0)),
    crm: () => at('crm', 172, 175, .02), ai: () => at('ai', 250, 200, .02), ai2: () => at('ai', 195, 210, .02), aiWide: () => at('ai', 180, 300, 0).lerp(at('cust', 130, 150, 0), .5),
    slot: () => at('diary', SLOT_C[0] - 10, SLOT_C[1], .02), diary: () => at('diary', 265, 190, .02),
    bell: () => bell.root.position.clone().add(V(0, .02, 0)), owner: () => at('owner', 130, 240, .02), final: () => V(0, 0, .3),
  });

  // ── per frame ──
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion();
  return t => {
    // the customer's phone: form (typing) → press → sent → the business's offer arrives → reply → booked
    const typed = Math.floor(seg(t, ...T.typing) * COPY.message.length + 1e-6);
    re('cust', drawCust, t < T.sent ? { mode: 'form', typed, caret: typed < COPY.message.length && Math.floor(t * 4) % 2 === 0 && t > .5, press: t > T.send - .05 && t < T.send + .15 ? 1 : 0 }
      : t < T.envTap ? { mode: 'sent', txt: Math.round((1 - seg(t, T.jobPop - .1, T.jobPop + .15)) * 8) / 8 } : { mode: 'chat', reply: t >= T.envBack[0] - .1 ? 1 : 0, booked: t >= T.click ? 1 : 0 });
    re('crm', drawCrm, { lead: t >= T.lead ? 1 : 0, status: t < T.lead ? '' : t < T.contacting ? 'new' : t < T.click ? 'ai' : 'booked' });
    re('ai', drawAi, { offer: Math.round(seg(t, ...T.offer) * 40) / 40, dots: t >= T.dots[0] && t < T.reply ? Math.floor((t - T.dots[0]) * 8) : -1, reply: t >= T.reply ? 1 : 0, agreed: t >= T.step3 ? 1 : 0 });
    re('diary', drawDiary, { booked: t >= T.click ? 1 : 0, glow: t > T.hop4[0] && t < T.click ? 1 : 0 });
    re('owner', drawOwner, { banner: Math.round(eo(seg(t, T.banner, T.banner + .3)) * 12) / 12 });

    // plates in the wide shots only
    { const a = Math.max(seg(t, 10.9, 11.3) * (1 - seg(t, 11.9, 12.3)), seg(t, 20.3, 20.9)); plates.forEach(m => { m.visible = a > .01; m.material.opacity = a; }); }

    // route dots
    routeDots.forEach((d, j) => { const s = back(seg(t, d.t, d.t + .15), 2); m4.compose(d.p, q.identity(), V(1, 1, 1).multiplyScalar(Math.max(1e-4, s))); routeMesh.setMatrixAt(j, m4); });
    routeMesh.instanceMatrix.needsUpdate = true;
    routeMesh.material.emissiveIntensity = .5 * Math.max(0, 1 - Math.abs(t - (T.bows + .5)) / 1.0);


    // the job: a flat sticker on the sent screen → pops into a toy → hops CRM → assistant → diary → reverse-pops into the printed booking
    {
      const P0 = pop(t, T.jobPop, .45, .05), h = hops(t, jobHops, PL.jobStart);
      const R = pop(2 * T.rpop + .25 - t, T.rpop, .25, 0);   // the pop run backwards: toy → flat sticker, finishing on the click
      const pos = h.pos.clone(); pos.y += P0.y;
      const idle = t > T.lead + .2 && t < T.hop3[0] - .05 ? beatBounce(t, T.lead + .2, T.hop3[0] - .05, .01)  : t > T.hop3[1] + .2 && t < T.hop4[0] - .05 ? beatBounce(t, T.hop3[1] + .2, T.hop4[0] - .05, .01) : { y: 0, sq: 1 };
      // the stamp at T.stamp: a little squash in place, as if the CRM card thumped it
      const st = t > T.stamp && t < T.stamp + .25 ? 1 - .22 * Math.sin(Math.PI * seg(t, T.stamp, T.stamp + .25)) : 1;
      pos.y += idle.y;
      const sticker = seg(t, T.sent + .05, T.sent + .3);
      const dir = h.dir && h.air !== null ? clamp(Math.atan2(h.dir.x, h.dir.z) * .3, -.5, .5) : .35;
      const e = t < T.rpop ? P0.e : R.e, hinge = t < T.rpop ? P0.hinge : R.hinge;
      job.set({ pos, vis: t >= T.sent + .05 && t < T.click + .02, e, hinge, scale: Math.max(.001, sticker), sq: Math.max(.3, squash(t, h.lands, h.takeoffs, h.air) * P0.sq * idle.sq * st * (t >= T.rpop ? R.sq : 1)), yaw: dir });
      job.blink((t % 2.3) < .12);
    }
    // the state pill: above the job (above the printed slot once it is booked); a pop on each flip
    { const base = t < T.click ? job.root.position.clone() : PL.slot.clone();
      for (const st of steps) { const on = t >= st.t0 && t < st.t1, p = back(seg(t, st.t0, st.t0 + .2), 2.2), out = st === steps[3] ? ss(seg(t, st.t1 - .25, st.t1)) : 0;
        st.m.visible = on; if (!on) continue; st.m.scale.setScalar(Math.max(.001, p * (1 - out))); st.m.position.copy(base).add(V(0, .106, 0)); st.m.face(ctx.camera); } }
    // the envelope: out of the assistant card to the customer's phone with the offer, back with the reply
    {
      let pos = PL.envAi.clone(), vis = false, tilt = 0;
      if (t >= T.envOut[0] && t < T.envBack[1] + .05) {
        vis = true;
        if (t < T.envOut[1]) { const f = seg(t, ...T.envOut); pos = PL.envAi.clone().lerp(PL.envCust, eio(f)); pos.y += .16 * arc(f); tilt = .3 * Math.sin(f * Math.PI); }
        else if (t < T.envBack[0]) { pos = PL.envCust.clone(); const d = t - T.envTap; if (d > 0 && d < .2) pos.y -= .02 * Math.sin(Math.PI * d / .2); pos.y += .006 * Math.sin(t * 9); }
        else { const f = seg(t, ...T.envBack); pos = PL.envCust.clone().lerp(PL.envAi, eio(f)); pos.y += .16 * arc(f); tilt = -.3 * Math.sin(f * Math.PI); }
      }
      const P0 = pop(t, T.envOut[0] - .25, .25, .02), gone = ss(seg(t, T.envBack[1] - .1, T.envBack[1] + .05));
      env.set({ pos, vis, e: P0.e, hinge: P0.hinge, sq: P0.sq, tiltZ: tilt, scale: Math.max(.001, 1 - gone) });
    }
    // the bell: rises out of the booked slot, flies to the owner's phone, taps twice, swings on the banner, leaves
    {
      const P0 = pop(t, T.bellRise, .4, .05);
      let pos = PL.slot.clone().lerp(PL.bellUp, eo(seg(t, T.bellRise, T.bellRise + .5)));
      pos.y += .006 * Math.sin(t * 6) * seg(t, T.bellRise + .5, T.bellFly[0]);
      const f = seg(t, ...T.bellFly);
      if (t >= T.bellFly[0]) { pos = PL.bellUp.clone().lerp(PL.bellOwner, eio(f)); pos.y += .2 * arc(f); }
      for (const tp of T.taps) { const d = t - tp; if (d > 0 && d < .2) pos.y -= .03 * Math.sin(Math.PI * d / .2); }
      if (t > T.bellFly[1]) pos.y += .005 * Math.sin(t * 5);
      const swing = t > T.banner && t < T.banner + 1.2 ? .5 * Math.sin((t - T.banner) * 22) * Math.exp(-(t - T.banner) * 2.5) : 0;
      const gone = ss(seg(t, T.banner + 1.0, T.banner + 1.3));
      bell.set({ pos, vis: t >= T.bellRise && gone < 1, e: P0.e, hinge: P0.hinge, sq: P0.sq, tiltZ: swing + (f > 0 && f < 1 ? .3 * Math.sin(f * Math.PI) : 0), scale: Math.max(.001, 1 - gone) });
    }
    // the booking print: a flash and a press on the diary card at the click
    { const d = t - T.click; ctx.fx.flash = d > 0 && d < .25 ? .035 * (1 - d / .25) : 0;
      cd.diary.position.y = d > 0 && d < .2 ? -.002 * Math.sin(Math.PI * d / .2) : 0; }
    // the owner's phone jolts on the ding
    { const d = t - T.banner; cd.owner.position.x = CARDS.owner.c.x + (d > 0 && d < .3 ? .003 * Math.sin(d * 60) * (1 - d / .3) : 0); }
    // curtain call: every stop hops once, near to far, on 8ths; the title drops and the tent folds away
    { const stations = [cd.cust, cd.crm, cd.ai, cd.diary, cd.owner];
      stations.forEach((g, k) => { const d = t - (T.bows + k * .25); g.position.y = d > 0 && d < .4 ? .028 * arc(d / .4) : (g === cd.diary ? g.position.y : 0); });
      const p = seg(t, T.titleDrop, T.titleLand), d = t - T.titleLand;
      bigTitle.visible = t >= T.titleDrop; bigTitle.position.y = (1 - ei(p)) * .6 + (d > 0 && d < .35 ? .012 * Math.sin(Math.PI * d / .35) * (1 - d / .35) : 0);
      const sq = d > 0 && d < .2 ? 1 - .25 * Math.sin(Math.PI * d / .2) : 1; bigTitle.scale.set(1 / Math.sqrt(sq), sq, 1 / Math.sqrt(sq));
      tent.scale.setScalar(Math.max(.001, 1 - ss(seg(t, T.titleLand, T.titleLand + .3)))); tent.visible = t < T.titleLand + .3; }
    rings.forEach(({ m, r }) => { const d = t - r.t, on = d > 0 && d < 1.1; m.visible = on; if (on) { m.scale.setScalar(.15 + d * .5 * (r.a + .3)); m.material.opacity = r.a * (1 - d / 1.1); } });
  };
}
