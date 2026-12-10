// LeadCrafters pilot · "From Enquiry to Booked" · 1080×1920 · 30 fps · exactly 780 frames (26.0 s)
//
// One uninterrupted journey told by one gold line:
//   driveway sweep (Lemo Opuscar shot) → customer taps Send → gold dot carries the service name →
//   [Shotcraft line-carry] the line frames the CRM card → [Shotcraft portal-wipe] the card opens into the chat →
//   consent → slot rechecked → booking saved (click) → Booked → customer confirmed →
//   the line matches back onto the driveway's gold edge → owner notified, still working → tagline.
//
// All copy comes from fixtures/story.json through fill(); statuses come from runFlow(HAPPY_PATH):
// the reel can only show "Booked" because the modelled save succeeded.
import React from 'react';
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from 'remotion';
import story from '../../../Studio/Projects/from-enquiry-to-booked/fixtures/story.json';
import geom from '../../../Studio/Projects/from-enquiry-to-booked/opuscar/driveway-sweep/geometry.json';
import { EASE, T, env, mix, ramp, velocity } from '../lib/motion';
import { SpeedBlur } from '../lib/SpeedBlur';
import { Bubble, C, CONTENT, DemoLabel, KineticLines, Phone, Pill, Run, Stage, TY, Wordmark, label, type, useBrandFont } from '../brand/Brand';
import { HAPPY_PATH, fill, runFlow } from './booking';

export const PILOT_FRAMES = 780;
export type HookId = 'A' | 'B' | 'C';
// Picture only. The click is laid on SAVE_FRAME by engine/lcstudio/mix.py and muxed with FFmpeg (sample-accurate).
export type PilotProps = { hook: HookId; withAudio: boolean };

// ── story data ───────────────────────────────────────────────────────────────────────────
const flow = runFlow(HAPPY_PATH);
if (!flow.booked || flow.status !== 'Booked') throw new Error('pilot must only render the successful save path');
const V = { customer: story.customer.name, day: story.slot.day, time: story.slot.time, timeShort: story.slot.timeShort, price: story.service.pricePounds };
const cp = Object.fromEntries(Object.entries(story.copy).map(([k, v]) => [k, fill(v, V)])) as Record<keyof typeof story.copy, string>;
const DEMO = story.capabilityConfirmed ? story.demoLabelConfirmed : story.demoLabelUnconfirmed;
const SERVICE = story.service.name, PRICE = `£${story.service.pricePounds}`;
// "Your next job, booked while you work." → three deliberate lines, the payoff in gold
const taglineLines = (t: string): (string | Run[])[] => {
  const m = /^(.*?,)\s*(\w+)\s+(while you work\.)$/.exec(t);
  return m ? [m[1], m[2], [{ text: m[3], gold: true }]] : [t];
};

// ── timeline (frames) ────────────────────────────────────────────────────────────────────
export const F = {
  hookOut: 82, cut1: 90,
  rowTap: 104, btnTap: 124, dotOut: 130,
  panA: 140, panB: 174, closeB: 210,
  statusNew: 222, statusContact: 250,
  hover: 270, portal: 282, portalB: 322,
  typing: 330, offer: 344, replyLabel: 396, reply: 398, consent: 430,
  chatOut: 482, chipA: 484, chipB: 506, recheck: 508, save: 524, booked: 528,
  confirm: 540, notifyCard: 556,
  lineA: 590, cut2: 606, ownerBanner: 630, dim: 684, tag: 698, mark: 726, follow: 740, end: 780,
} as const;
export const SAVE_FRAME = F.save;          // the booking-save event; the click sits here (Librosa checks it)

// ── line-carry geometry (world space: two screens side by side) ──────────────────────────
const BY = 1290;                            // button / line y; the CRM card's bottom edge
const X0 = 738;                             // the arrow at the right end of the Send button
const TIP_X = 840;                          // the line's tip is pinned here on screen while the camera pans
const CARD = { x: 1080 + CONTENT.x, y: 730, w: 824, h: 560 };
const SEGS: [number, number, number, number][] = [
  [X0, BY, CARD.x, BY], [CARD.x, BY, CARD.x, CARD.y], [CARD.x, CARD.y, CARD.x + CARD.w, CARD.y],
  [CARD.x + CARD.w, CARD.y, CARD.x + CARD.w, BY], [CARD.x + CARD.w, BY, CARD.x, BY],
];
const LENS = SEGS.map(([a, b, c, d]) => Math.hypot(c - a, d - b));
const TOTAL = LENS.reduce((s, x) => s + x, 0);
const PATH = `M ${X0} ${BY} H ${CARD.x} V ${CARD.y} H ${CARD.x + CARD.w} V ${BY} H ${CARD.x}`;
const LEAD = TIP_X - X0;
const camAt = (f: number) => 1080 * ramp(f, F.panA, F.panB - F.panA, EASE.smooth);
const drawnAt = (f: number) => {
  if (f < F.panA) return LEAD * ramp(f, F.dotOut, F.panA - F.dotOut, EASE.swift);
  if (f < F.panB) return LEAD + camAt(f);                       // the tip moves exactly with the camera
  return mix(LEAD + 1080, TOTAL, ramp(f, F.panB, F.closeB - F.panB, EASE.smooth));
};
const tipAt = (d: number): [number, number] => {
  let r = Math.max(0, Math.min(d, TOTAL));
  for (let i = 0; i < SEGS.length; i++) {
    const [a, b, c, e] = SEGS[i];
    if (r <= LENS[i]) { const t = r / LENS[i]; return [a + (c - a) * t, b + (e - b) * t]; }
    r -= LENS[i];
  }
  return [CARD.x, BY];
};

// ── driveway geometry shared with the Lemo Opuscar page ──────────────────────────────────
const GA = (geom.angleDeg * Math.PI) / 180, GD = [Math.cos(GA), Math.sin(GA)], GN = [GD[1], -GD[0]];
const gAt = (p: number, off = 0) => [geom.start[0] + GD[0] * p + GN[0] * off, geom.start[1] + GD[1] * p + GN[1] * off];
const pageT = (masterFrame: number) => 3.0 + (masterFrame - 600) / 30;   // segment 2 maps master f600 → page t 3.0
const SEG2_TRIM = 90 + (F.cut2 - 600);                                     // page frame at the second cut

// ── hooks ────────────────────────────────────────────────────────────────────────────────
const HOOKS: Record<HookId, { small: (string | Run[])[]; big: (string | Run[])[] }> = {
  A: { small: ['You’re halfway', 'through a job.'], big: ['Who replies to', [{ text: 'the ' }, { text: 'next lead?', gold: true }]] },
  B: { small: [], big: ['This job came in', 'without picking', [{ text: 'up the ' }, { text: 'phone.', gold: true }]] },
  C: { small: [], big: ['Watch one enquiry', [{ text: 'turn into a ' }, { text: 'booking.', gold: true }]] },
};

// ── scene pieces ─────────────────────────────────────────────────────────────────────────
const Scrim: React.FC<{ top?: boolean; strength: number }> = ({ top = true, strength }) => (
  <AbsoluteFill style={{ opacity: strength, background: top ? 'linear-gradient(180deg, rgba(11,11,11,0.92) 0%, rgba(11,11,11,0.72) 26%, rgba(11,11,11,0) 52%)' : 'linear-gradient(0deg, rgba(11,11,11,0.9), rgba(11,11,11,0) 40%)' }} />
);

const Radio: React.FC<{ on: number }> = ({ on }) => (
  <div style={{ width: 40, height: 40, borderRadius: 99, boxShadow: `inset 0 0 0 3px ${on > 0.5 ? C.gold : C.lineStrong}`, display: 'grid', placeItems: 'center' }}>
    <div style={{ width: 20, height: 20, borderRadius: 99, background: C.gold, transform: `scale(${on.toFixed(3)})` }} />
  </div>
);

const Ripple: React.FC<{ f: number; at: number; x: number; y: number }> = ({ f, at, x, y }) => {
  const k = ramp(f, at, 16, EASE.out);
  if (f < at || k >= 1) return null;
  return <div style={{ position: 'absolute', left: x - 70, top: y - 70, width: 140, height: 140, borderRadius: 99, border: '3px solid rgba(245,245,245,0.55)', opacity: 1 - k, transform: `scale(${mix(0.3, 1, k)})` }} />;
};

// Customer's enquiry form (phone screen content, phone-local coordinates)
const PHONE = { x: 188, y: 300, w: 640, h: 1110 };
const ROW = (i: number) => ({ x: 40, y: 452 + i * 146, w: 540, h: 128 });
const EnquiryForm: React.FC<{ f: number }> = ({ f }) => {
  const sel = ramp(f, F.rowTap + 3, 10, EASE.snappy);
  const press = f >= F.btnTap && f < F.btnTap + 8 ? 0.97 : 1;
  const arrow = 1 - ramp(f, F.dotOut - 2, 4, EASE.linear);
  const services = [{ name: SERVICE, price: PRICE }, ...story.otherServices.map((s) => ({ name: s.name, price: `£${s.pricePounds}` }))];
  return (
    <div style={{ position: 'absolute', inset: 0, padding: 0 }}>
      <div style={{ position: 'absolute', left: 40, top: 82, ...label(24), color: C.text3 }}>{story.business.label}</div>
      <div style={{ position: 'absolute', left: 40, top: 124, ...type(62, TY.weights.bold), color: C.text1 }}>Book a clean</div>
      <div style={{ position: 'absolute', left: 40, top: 238, ...type(28, TY.weights.regular), color: C.text3 }}>Your name</div>
      <div style={{ position: 'absolute', left: 40, top: 280, width: 540, height: 100, borderRadius: 22, background: C.surface2, boxShadow: `inset 0 0 0 2px ${C.line}`, display: 'flex', alignItems: 'center', paddingLeft: 30, ...type(42, TY.weights.semibold), color: C.text1, boxSizing: 'border-box' }}>{story.customer.name}</div>
      <div style={{ position: 'absolute', left: 40, top: 410, ...type(28, TY.weights.regular), color: C.text3 }}>Choose a service</div>
      {services.slice(0, 2).map((s, i) => {
        const r = ROW(i), on = i === 0 ? sel : 0;
        return (
          <div key={s.name} style={{ position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: 24, boxSizing: 'border-box', padding: '0 30px', display: 'flex', alignItems: 'center', gap: 24,
            background: on > 0 ? `rgba(232,163,61,${0.08 * on})` : 'transparent', boxShadow: `inset 0 0 0 2px ${on > 0.5 ? 'rgba(232,163,61,0.7)' : C.line}` }}>
            <Radio on={on} />
            <div style={{ flex: 1, ...type(38, TY.weights.semibold), color: i === 0 ? C.text1 : C.text2, lineHeight: 1.15, opacity: i === 0 ? 1 - 0.85 * ramp(f, F.dotOut, 8, EASE.out) : 1 }}>{s.name}</div>
            <div style={{ ...type(40, TY.weights.bold), color: i === 0 ? C.text1 : C.text2, opacity: i === 0 ? 1 - ramp(f, F.dotOut, 6, EASE.out) : 1 }}>{s.price}</div>
          </div>
        );
      })}
      <div style={{ position: 'absolute', left: PHONE.w - 20 - 40 - 540, top: BY - PHONE.y - 10 - 56, width: 540, height: 112, borderRadius: 28, background: C.offWhite, display: 'flex', alignItems: 'center', boxSizing: 'border-box', padding: '0 44px', transform: `scale(${press})` }}>
        <div style={{ flex: 1, ...type(42, TY.weights.bold), color: C.matte }}>{cp.sendButton}</div>
        <svg width={44} height={44} viewBox="0 0 44 44" style={{ opacity: arrow }}><path d="M8 22h26M24 12l10 10-10 10" stroke={C.matte} strokeWidth={4} fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </div>
    </div>
  );
};

const StatusSwap: React.FC<{ f: number; from: string; to: string; at: number; toTone?: 'gold' | 'goldFill'; size?: number; pulseFrom?: number }> = ({ f, from, to, at, toTone = 'gold', size = 30, pulseFrom }) => {
  const k = ramp(f, at, 12, EASE.snappy);
  const pulse = pulseFrom != null && f > pulseFrom ? ((f - pulseFrom) % 36) / 36 : 0;
  return (
    <div style={{ position: 'relative', height: size * 1.9 }}>
      <div style={{ position: 'absolute', left: 0, top: 0, opacity: 1 - k, transform: `translateY(${(-18 * k).toFixed(2)}px)` }}><Pill text={from} dot size={size} /></div>
      <div style={{ position: 'absolute', left: 0, top: 0, opacity: k, transform: `translateY(${(18 * (1 - k)).toFixed(2)}px)` }}><Pill text={to} tone={toTone} dot size={size} dotPulse={pulse} /></div>
    </div>
  );
};

// CRM card face (screen coordinates after the pan: x = 96)
const CrmFace: React.FC<{ f: number; showService: boolean }> = ({ f, showService }) => {
  const a = ramp(f, F.closeB - 4, 14, EASE.out), b = ramp(f, F.closeB + 2, 14, EASE.out);
  return (
    <div style={{ position: 'absolute', inset: 0, padding: '44px 52px', boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', opacity: a }}>
        <span style={{ ...label(24), color: C.text3 }}>{cp.crmName}</span>
        <span style={{ ...type(26, TY.weights.regular), color: C.text3 }}>Just now</span>
      </div>
      <div style={{ ...type(92, TY.weights.bold), color: C.text1, marginTop: 36, opacity: a, transform: `translateY(${mix(16, 0, a)}px)` }}>{story.customer.name}</div>
      <div style={{ ...type(44, TY.weights.semibold), color: C.text1, marginTop: 18, opacity: showService ? 1 : 0, whiteSpace: 'nowrap' }}>
        {SERVICE}<span style={{ color: C.text2, fontWeight: TY.weights.regular }}> · {PRICE}</span>
      </div>
      <div style={{ height: 2, background: C.line, marginTop: 44, opacity: b }} />
      <div style={{ display: 'flex', alignItems: 'center', gap: 24, marginTop: 34, opacity: b }}>
        <span style={{ ...label(22), color: C.text3, width: 120 }}>Status</span>
        <StatusSwap f={f} from={cp.statusNew} to={cp.statusContacting} at={F.statusContact} pulseFrom={F.statusContact + 6} />
      </div>
    </div>
  );
};

// Chat world (portal destination), chat-rect coordinates 824 × 1200
const CHAT = { x: CONTENT.x, y: 360, w: 824, h: 880 };
const Spark: React.FC<{ s: number }> = ({ s }) => (
  <svg width={s} height={s} viewBox="0 0 24 24"><path d="M12 2.5 13.9 10.1 21.5 12 13.9 13.9 12 21.5 10.1 13.9 2.5 12 10.1 10.1Z" fill={C.gold} /></svg>
);
const ChatWorld: React.FC<{ f: number }> = ({ f }) => {
  const typing = env(f, F.typing, F.offer + 2, 6, 4);
  return (
    <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 28, padding: '44px 48px 36px' }}>
        <div style={{ width: 84, height: 84, borderRadius: 99, background: C.surface3, boxShadow: `inset 0 0 0 3px ${C.gold}`, display: 'grid', placeItems: 'center' }}><Spark s={38} /></div>
        <div>
          <div style={{ ...type(44, TY.weights.bold), color: C.text1 }}>{cp.assistantLabel}</div>
          <div style={{ ...type(28, TY.weights.regular), color: C.text3, marginTop: 8 }}>{cp.crmName} · for {story.business.label.toLowerCase()}</div>
        </div>
      </div>
      <div style={{ height: 2, background: C.line, margin: '0 48px' }} />
      <div style={{ padding: '30px 48px 0' }}><Pill text={`${story.customer.name} · ${SERVICE} · ${PRICE}`} tone="dark" size={26} /></div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 26, padding: '40px 48px' }}>
        {typing > 0.01 && f < F.offer + 2 && (
          <div style={{ alignSelf: 'flex-start', display: 'flex', gap: 12, padding: '30px 34px', borderRadius: 36, borderBottomLeftRadius: 10, background: C.surface3, opacity: typing }}>
            {[0, 1, 2].map((i) => <span key={i} style={{ width: 16, height: 16, borderRadius: 99, background: C.text2, opacity: 0.35 + 0.65 * (0.5 + 0.5 * Math.sin((f - F.typing) / 3 - i * 1.1)) }} />)}
          </div>
        )}
        {f >= F.offer && (
          <Bubble side="left" k={ramp(f, F.offer, 12, EASE.out)} maxWidth={728}>
            Hi {story.customer.name}, <span style={{ color: C.gold, fontWeight: TY.weights.semibold }}>{story.slot.day} at {story.slot.time}</span> is free for {PRICE}. Shall I book you in?
          </Bubble>
        )}
        {f >= F.replyLabel && <div style={{ alignSelf: 'flex-end', ...type(26, TY.weights.regular), color: C.text3, opacity: ramp(f, F.replyLabel, 10, EASE.out), marginBottom: -12 }}>{story.customer.name}</div>}
        {f >= F.reply && <Bubble side="right" k={ramp(f, F.reply, 12, EASE.out)} maxWidth={728}>{cp.customerReply}</Bubble>}
        {f >= F.consent && (
          <div style={{ alignSelf: 'flex-end', opacity: ramp(f, F.consent, 10, EASE.out), transform: `translateY(${mix(10, 0, ramp(f, F.consent, 12, EASE.snappy))}px)` }}>
            <Pill text={`✓ ${cp.consentTag}`} tone="gold" size={28} />
          </div>
        )}
      </div>
    </div>
  );
};

// Diary panel
const DIARY = { x: CONTENT.x, y: 420, w: 824, h: 940 };
const DAYS = ['Wed', 'Thu', 'Fri'], TIMES = ['9am', '10am', '11am'];
const BUSY = new Set(['Wed-9am', 'Wed-11am', 'Thu-10am', 'Fri-9am']);
const GRID = { left: 48 + 110, top: 300, colW: (824 - 48 - 110 - 48) / 3, rowH: 150 };
const slotRect = (d: number, t: number) => ({ x: GRID.left + d * GRID.colW + 8, y: GRID.top + 70 + t * GRID.rowH + 8, w: GRID.colW - 16, h: GRID.rowH - 16 });
const TARGET = slotRect(2, 1);
const Diary: React.FC<{ f: number }> = ({ f }) => {
  const landed = ramp(f, F.chipB - 2, 6, EASE.out);
  const checking = f >= F.recheck && f < F.save;
  const saved = ramp(f, F.save, 10, EASE.snappy);
  const statusLine = f < F.recheck ? '' : f < F.save ? `${cp.recheck}…` : '✓ Booking saved';
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '40px 48px 34px' }}>
        <div style={{ ...type(34, TY.weights.semibold), color: C.text1 }}>{story.customer.name} · {SERVICE}</div>
      </div>
      <div style={{ position: 'absolute', left: 48, top: 112 }}>
        <StatusSwap f={f} from={cp.statusContacting} to={cp.statusBooked} at={F.booked} toTone="goldFill" />
      </div>
      <div style={{ position: 'absolute', left: 48, right: 48, top: 196, height: 2, background: C.line }} />
      <div style={{ position: 'absolute', left: 48, top: 226, ...type(52, TY.weights.bold), color: C.text1 }}>Diary</div>
      <div style={{ position: 'absolute', right: 48, top: 246, ...type(26, TY.weights.regular), color: C.text3 }}>Sample availability</div>
      {DAYS.map((d, i) => (
        <div key={d} style={{ position: 'absolute', left: GRID.left + i * GRID.colW, width: GRID.colW, top: GRID.top + 16, textAlign: 'center', ...label(26), color: d === story.slot.day.slice(0, 3) ? C.text1 : C.text3 }}>{d}</div>
      ))}
      {TIMES.map((t, j) => (
        <div key={t} style={{ position: 'absolute', left: 48, top: GRID.top + 70 + j * GRID.rowH + 52, ...type(30, TY.weights.regular), color: C.text3 }}>{t}</div>
      ))}
      {DAYS.map((d, i) => TIMES.map((t, j) => {
        const r = slotRect(i, j), busy = BUSY.has(`${d}-${t}`), target = i === 2 && j === 1;
        if (target) {
          return (
            <div key={d + t} style={{ position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: T.radius.tile, overflow: 'hidden',
              boxShadow: `inset 0 0 0 ${landed > 0.5 ? 3 : 2}px ${landed > 0.5 ? C.gold : 'rgba(245,245,245,0.28)'}`, background: 'rgba(245,245,245,0.03)' }}>
              <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', ...type(28, TY.weights.semibold), color: C.text2, opacity: (1 - landed) }}>Free</div>
              {checking && (
                <svg width={44} height={44} viewBox="0 0 44 44" style={{ position: 'absolute', left: r.w / 2 - 22, top: r.h / 2 - 22 }}>
                  <circle cx={22} cy={22} r={17} stroke="rgba(245,245,245,0.15)" strokeWidth={4} fill="none" />
                  <circle cx={22} cy={22} r={17} stroke={C.gold} strokeWidth={4} fill="none" strokeDasharray="30 200" strokeLinecap="round" transform={`rotate(${((f - F.recheck) * 22) % 360} 22 22)`} />
                </svg>
              )}
              <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: `${(saved * 100).toFixed(2)}%`, background: C.gold }} />
              <div style={{ position: 'absolute', inset: 0, padding: '0 18px', display: 'flex', flexDirection: 'column', justifyContent: 'center', opacity: ramp(f, F.save + 4, 8, EASE.out) }}>
                <div style={{ ...type(30, TY.weights.bold), color: C.matte }}>{story.customer.name}</div>
                <div style={{ ...type(22, TY.weights.semibold), color: 'rgba(11,11,11,0.72)', marginTop: 4 }}>{story.slot.time}</div>
              </div>
            </div>
          );
        }
        return (
          <div key={d + t} style={{ position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: T.radius.tile,
            background: busy ? C.surface3 : 'transparent', boxShadow: `inset 0 0 0 2px ${C.line}`, display: 'grid', placeItems: 'center', ...type(26, TY.weights.regular), color: C.text3 }}>
            {busy ? 'Busy' : ''}
          </div>
        );
      }))}
      <div style={{ position: 'absolute', left: 48, top: GRID.top + 70 + 3 * GRID.rowH + 36, ...type(32, TY.weights.semibold), color: f >= F.save ? C.gold : C.text2 }}>{statusLine}</div>
    </div>
  );
};

// ── the film ─────────────────────────────────────────────────────────────────────────────
export const FromEnquiryToBooked: React.FC<PilotProps> = ({ hook, withAudio }) => {
  useBrandFont();
  const f = useCurrentFrame();
  const H = HOOKS[hook];

  // world / camera for the line-carry
  const cam = camAt(f), vx = -velocity(camAt, f), drawn = drawnAt(f);
  const [tx, ty] = tipAt(drawn);
  const tipO = f < F.dotOut ? 0 : 1 - ramp(f, F.closeB, 6, EASE.linear);
  const closed = f >= F.closeB;

  // carried service label: lifts out of the selected row, rides with the camera, lands in the CRM card
  const r0 = ROW(0), lift = ramp(f, F.dotOut, 10, EASE.out), land = ramp(f, F.panA + 4, F.closeB - F.panA - 4, EASE.smooth);
  const carryFrom = { x: PHONE.x + 10 + r0.x + 94, y: PHONE.y + 10 + r0.y + 38 }, carryTo = { x: CONTENT.x + 52, y: CARD.y + 44 + 25 + 36 + 104 + 18 };
  const carry = { x: mix(carryFrom.x - 24 * lift, carryTo.x, land), y: mix(carryFrom.y - 6 * lift, carryTo.y, land) - Math.sin(land * Math.PI) * 90 };
  const carrying = f >= F.dotOut && f < F.closeB + 2;

  // portal
  const hover = ramp(f, F.hover, 12, EASE.snappy) * (1 - ramp(f, F.portal, 20, EASE.out));
  const pt = ramp(f, F.portal, F.portalB - F.portal, EASE.portal);
  const win = { x: CONTENT.x, y: mix(CARD.y, CHAT.y, pt) - 10 * hover, w: CARD.w, h: mix(CARD.h, CHAT.h, pt) };
  const inner = mix(0.42, 1, pt);
  const chatExit = ramp(f, F.chatOut - 4, 10, EASE.swift);
  const push = 1 + 0.035 * ramp(f, F.portalB, F.chatOut - F.portalB, EASE.linear);   // slow push through the reading holds

  // diary + chip
  const diaryIn = ramp(f, F.chatOut + 6, 18, EASE.snappy), diaryDim = ramp(f, F.confirm - 2, 14, EASE.out);
  const chipK = ramp(f, F.chipA, F.chipB - F.chipA, EASE.smooth);
  const chipFrom = { x: CHAT.x + 48 + 34 + 210, y: CHAT.y + 300 + 30 }, chipTo = { x: DIARY.x + TARGET.x + TARGET.w / 2 - 84, y: DIARY.y + TARGET.y + TARGET.h / 2 - 28 };
  const chip = { x: mix(chipFrom.x, chipTo.x, chipK), y: mix(chipFrom.y, chipTo.y, chipK) - Math.sin(chipK * Math.PI) * 90 };

  // confirm phone
  const phoneUp = ramp(f, F.confirm, 20, EASE.snappy), note = ramp(f, F.notifyCard, 14, EASE.snappy);

  // line back to the driveway: the exact gold edge of the Opuscar strip at the cut frame
  const edge0 = gAt(-400, geom.stripWidth / 2), edge1 = gAt(geom.p0 + geom.speed * pageT(F.cut2), geom.stripWidth / 2);
  const edgeLen = Math.hypot(edge1[0] - edge0[0], edge1[1] - edge0[1]);
  const backDraw = ramp(f, F.lineA, F.cut2 - F.lineA, EASE.swift), backFade = 1 - ramp(f, F.cut2 + 2, 10, EASE.out);

  const uiOn = f >= F.cut1 && f < F.cut2;
  const uiFade = 1 - ramp(f, F.lineA - 4, 14, EASE.swift);   // UI clears to matte under the returning line
  const demoLabel = env(f, F.cut1 + 4, F.dim + 10, 10, 10);   // stays on while any mock UI (incl. the owner banner) is visible
  const banner = env(f, F.ownerBanner, F.dim + 10, 12, 10);
  const dim = ramp(f, F.dim, 20, EASE.smooth);

  return (
    <AbsoluteFill style={{ background: C.matte, overflow: 'hidden' }}>
      {/* 1 · driveway, opening (Lemo Opuscar shot, page t 0–3 s) */}
      <Sequence from={0} durationInFrames={F.cut1} name="Driveway · open (Opuscar)">
        <OffthreadVideo src={staticFile('pilot/driveway-sweep.mp4')} muted />
      </Sequence>
      {f < F.cut1 && (
        <>
          <Scrim strength={1} />
          <div style={{ position: 'absolute', left: CONTENT.x, top: 286 }}>
            {H.small.length > 0 && <KineticLines lines={H.small} f={f} start={4} size={60} weight={TY.weights.regular} color={C.text2} out={F.hookOut} />}
            <div style={{ height: H.small.length ? 18 : 0 }} />
            <KineticLines lines={H.big} f={f} start={H.small.length ? 26 : 6} size={96} out={F.hookOut} />
          </div>
        </>
      )}

      {/* 2–6 · the illustrative UI journey */}
      {uiOn && (
        <AbsoluteFill>
          <Stage />
          <AbsoluteFill style={{ opacity: uiFade }}>
          {/* world: phone (screen 1) and CRM card (screen 2), panned by the camera */}
          {f < F.portal + 4 && (
            <>
              <SpeedBlur vx={vx} amount={0.28} max={16}>
                <div style={{ position: 'absolute', left: 0, top: 0, width: 2160, height: 1920, transform: `translateX(${(-cam).toFixed(2)}px) translateY(${(-10 * hover).toFixed(2)}px)` }}>
                  {f < F.panB + 2 && (
                    <div style={{ position: 'absolute', left: PHONE.x, top: PHONE.y, opacity: ramp(f, F.cut1, 10, EASE.out), transform: `translateY(${mix(70, 0, ramp(f, F.cut1, 16, EASE.snappy)).toFixed(2)}px)` }}>
                      <Phone w={PHONE.w} h={PHONE.h}><EnquiryForm f={f} /></Phone>
                    </div>
                  )}
                  {f < F.panB + 2 && <Ripple f={f} at={F.rowTap} x={PHONE.x + 10 + 40 + 50} y={PHONE.y + 10 + 452 + 64} />}
                  {f < F.panB + 2 && <Ripple f={f} at={F.btnTap} x={X0 - 60} y={BY} />}
                  {closed && pt <= 0 && (
                    <div style={{ position: 'absolute', left: CARD.x, top: CARD.y, width: CARD.w, height: CARD.h, borderRadius: 4, transform: `scale(${mix(1, 1.03, hover)})`,
                      background: `linear-gradient(180deg, ${C.surface2}, ${C.surface1})`, opacity: ramp(f, F.closeB - 2, 10, EASE.out),
                      boxShadow: `inset 0 0 0 2px ${C.lineStrong}, 0 ${30 + 30 * hover}px ${80 + 40 * hover}px rgba(0,0,0,0.55)` }}>
                      <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 8, background: C.gold }} />
                      <CrmFace f={f} showService={f >= F.closeB + 2} />
                    </div>
                  )}
                </div>
              </SpeedBlur>
              {/* the gold line (outside the blur: always sharp) */}
              {f >= F.dotOut && pt <= 0 && (
                <div style={{ position: 'absolute', left: 0, top: 0, width: 2160, height: 1920, transform: `translateX(${(-cam).toFixed(2)}px) translateY(${(-10 * hover).toFixed(2)}px)` }}>
                  <svg width={2160} height={1920} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
                    <path d={PATH} fill="none" stroke={C.gold} strokeWidth={8} strokeLinecap="square" strokeLinejoin="miter"
                      strokeDasharray={`${drawn.toFixed(2)} ${TOTAL + 40}`} opacity={1 - ramp(f, F.closeB + 2, 14, EASE.out)} />
                    {tipO > 0.001 && (
                      <g opacity={tipO}>
                        <circle cx={tx} cy={ty} r={34} fill={C.gold} opacity={0.18} />
                        <circle cx={tx} cy={ty} r={15} fill={C.gold} />
                      </g>
                    )}
                  </svg>
                </div>
              )}
              {carrying && (
                <div style={{ position: 'absolute', left: carry.x, top: carry.y, transformOrigin: 'left center',
                  transform: `scale(${mix(0.9, 1, lift)})`, opacity: lift }}>
                  <div style={{ ...type(mix(38, 44, land), TY.weights.semibold), color: C.text1, whiteSpace: 'nowrap',
                    padding: `${mix(14, 0, land)}px ${mix(24, 0, land)}px`, borderRadius: 99,
                    background: `rgba(26,26,26,${(0.95 * (1 - land)).toFixed(3)})`, boxShadow: `inset 0 0 0 2px rgba(232,163,61,${(0.75 * (1 - land)).toFixed(3)})` }}>
                    {SERVICE}
                  </div>
                </div>
              )}
            </>
          )}

          {/* portal-wipe: the CRM card becomes the chat window */}
          {pt > 0 && f < F.chatOut + 16 && (
            <div style={{ position: 'absolute', left: win.x, top: win.y, width: win.w, height: win.h, borderRadius: 40 * pt + 4 * (1 - pt), overflow: 'hidden',
              background: `linear-gradient(180deg, ${C.surface2}, ${C.surface1})`, boxShadow: `inset 0 0 0 2px ${C.lineStrong}, 0 40px 110px rgba(0,0,0,0.6)`,
              opacity: 1 - chatExit, transform: `translateY(${(-40 * chatExit).toFixed(2)}px) scale(${(mix(1, 0.97, chatExit) * push).toFixed(4)})` }}>
              <div style={{ position: 'absolute', left: 0, top: 0, width: CHAT.w, height: CHAT.h, transformOrigin: 'top center', transform: `scale(${inner.toFixed(4)})` }}>
                <ChatWorld f={f} />
              </div>
              <div style={{ position: 'absolute', left: 0, top: 0, width: CARD.w, height: CARD.h, opacity: Math.max(0, 1 - pt * 3.6) }}>
                <div style={{ position: 'absolute', inset: 0, background: `linear-gradient(180deg, ${C.surface2}, ${C.surface1})` }} />
                <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 8, background: C.gold }} />
                <CrmFace f={f} showService />
              </div>
            </div>
          )}

          {/* diary: the slot locks only after the recheck and a successful save */}
          {f >= F.chatOut && (
            <div style={{ position: 'absolute', left: DIARY.x, top: DIARY.y, width: DIARY.w, height: DIARY.h, borderRadius: 40, overflow: 'hidden',
              background: `linear-gradient(180deg, ${C.surface2}, ${C.surface1})`, boxShadow: `inset 0 0 0 2px ${C.lineStrong}, 0 40px 110px rgba(0,0,0,0.6)`,
              opacity: diaryIn * mix(1, 0.1, diaryDim), transform: `translateY(${mix(50, 0, diaryIn) - 36 * diaryDim}px) scale(${mix(1, 0.95, diaryDim)})` }}>
              <Diary f={f} />
            </div>
          )}
          {f >= F.chipA && f < F.chipB + 4 && (
            <div style={{ position: 'absolute', left: chip.x, top: chip.y, opacity: 1 - ramp(f, F.chipB, 4, EASE.linear) }}>
              <Pill text={`${story.slot.day.slice(0, 3)} · ${story.slot.time}`} tone="goldFill" size={28} />
            </div>
          )}

          {/* the customer's phone: confirmation arrives after the save */}
          {f >= F.confirm && (
            <div style={{ position: 'absolute', left: 508 - 290, top: mix(1920, 600, phoneUp) }}>
              <Phone w={580} h={1200} glow={note}>
                <div style={{ position: 'absolute', left: 0, right: 0, top: 110, textAlign: 'center', ...type(132, 300, { letterSpacing: '-0.04em' }), color: 'rgba(245,245,245,0.5)' }}>11:24</div>
                <div style={{ position: 'absolute', left: 30, right: 30, top: 330, borderRadius: 34, padding: '30px 34px', background: 'rgba(245,245,245,0.95)', opacity: note,
                  transform: `translateY(${mix(-30, 0, note)}px) scale(${mix(0.96, 1, note)})` }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                    <span style={{ width: 16, height: 16, borderRadius: 99, background: C.gold }} />
                    <span style={{ ...label(22), color: 'rgba(11,11,11,0.55)' }}>{story.business.label}</span>
                  </div>
                  <div style={{ ...type(44, TY.weights.bold), color: C.matte, marginTop: 16, lineHeight: 1.15 }}>{cp.customerConfirm}</div>
                  <div style={{ ...type(30, TY.weights.regular), color: 'rgba(11,11,11,0.6)', marginTop: 10 }}>{SERVICE} · {PRICE}</div>
                </div>
              </Phone>
            </div>
          )}

          </AbsoluteFill>
          {/* the gold line leaves the confirmation and lands on the driveway's edge */}
          {f >= F.lineA && (
            <svg width={1080} height={1920} style={{ position: 'absolute', inset: 0 }}>
              <line x1={edge0[0]} y1={edge0[1]} x2={edge1[0]} y2={edge1[1]} stroke={C.gold} strokeWidth={5} strokeDasharray={`${(backDraw * edgeLen).toFixed(2)} ${edgeLen + 10}`} />
            </svg>
          )}
          <DemoLabel text={DEMO} opacity={demoLabel} />
        </AbsoluteFill>
      )}

      {/* 7–8 · back on the driveway: the owner is still working */}
      <Sequence from={F.cut2} durationInFrames={F.end - F.cut2} name="Driveway · return (Opuscar)">
        <OffthreadVideo src={staticFile('pilot/driveway-sweep.mp4')} trimBefore={SEG2_TRIM} muted />
      </Sequence>
      {f >= F.cut2 && (
        <>
          {backFade > 0 && (
            <svg width={1080} height={1920} style={{ position: 'absolute', inset: 0, opacity: backFade }}>
              <line x1={edge0[0]} y1={edge0[1]} x2={edge1[0]} y2={edge1[1]} stroke={C.gold} strokeWidth={5} />
            </svg>
          )}
          <Scrim strength={banner} />
          <div style={{ position: 'absolute', left: CONTENT.x, top: 300, width: CONTENT.w, opacity: banner, transform: `translateY(${mix(-24, 0, ramp(f, F.ownerBanner, 14, EASE.snappy))}px)` }}>
            <div style={{ display: 'flex', gap: 26, alignItems: 'center', padding: '30px 36px', borderRadius: 34, background: 'rgba(26,26,26,0.94)', boxShadow: `inset 0 0 0 2px ${C.lineStrong}, 0 30px 80px rgba(0,0,0,0.5)` }}>
              <span style={{ width: 20, height: 20, borderRadius: 99, background: C.gold, flex: 'none' }} />
              <div>
                <div style={{ ...type(44, TY.weights.semibold), color: C.text1 }}>{cp.ownerNotify}</div>
                <div style={{ ...type(30, TY.weights.regular), color: C.text2, marginTop: 8 }}>{SERVICE} · {story.customer.name}</div>
              </div>
            </div>
          </div>
          <DemoLabel text={DEMO} opacity={demoLabel} />
          <AbsoluteFill style={{ background: C.matte, opacity: 0.78 * dim }} />
          {f >= F.tag && (
            <div style={{ position: 'absolute', left: CONTENT.x, top: 600 }}>
              <KineticLines lines={taglineLines(cp.tagline)} f={f} start={F.tag} size={100} stagger={5} />
            </div>
          )}
          {f >= F.mark && <div style={{ position: 'absolute', left: CONTENT.x, top: 1020 }}><Wordmark f={f} start={F.mark} size={80} /></div>}
          {f >= F.follow && (
            <div style={{ position: 'absolute', left: CONTENT.x, top: 1150, width: 760, opacity: ramp(f, F.follow, 14, EASE.out), ...type(42, TY.weights.regular, { lineHeight: 1.3 }), color: C.text2 }}>{cp.follow}</div>
          )}
          {f >= F.follow + 4 && !story.capabilityConfirmed && (
            <div style={{ position: 'absolute', left: CONTENT.x, top: 1450, width: CONTENT.w, opacity: ramp(f, F.follow + 4, 14, EASE.out) * 0.9, ...type(32, TY.weights.regular), color: C.text3 }}>{DEMO} · a proposed workflow shown with illustrative screens</div>
          )}
        </>
      )}

    </AbsoluteFill>
  );
};
