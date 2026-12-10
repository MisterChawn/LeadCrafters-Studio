// LeadCrafters brand components for Remotion. Every colour, size, radius and easing comes from
// Studio/Assets/brand/leadcrafters.tokens.json (BrandProfile/v1). Components take typed props,
// wrap long copy instead of overflowing, and render nothing for missing optional data.
import React from 'react';
import { AbsoluteFill, continueRender, delayRender, staticFile } from 'remotion';
import { EASE, T, mix, ramp } from '../lib/motion';

export const C = T.color;
export const TY = T.type;
export const SAFE = T.safeArea.vertical_1080x1920;
export const CONTENT = { x: SAFE.left, w: 1080 - SAFE.left - SAFE.right, top: SAFE.top, bottom: 1920 - SAFE.bottom };
export const FONT = `'LC Inter', 'Inter', system-ui, sans-serif`;

// ── fonts: the licensed local Inter (OFL), loaded before the first frame ─────────────────
let fontPromise: Promise<void> | null = null;
export const useBrandFont = () => {
  const [handle] = React.useState(() => delayRender('Loading Inter'));
  React.useEffect(() => {
    fontPromise ??= (async () => {
      const face = new FontFace('LC Inter', `url(${staticFile('fonts/Inter-Variable.ttf')}) format('truetype')`, { weight: '100 900' });
      await face.load();
      document.fonts.add(face);
      await document.fonts.ready;
    })();
    fontPromise.then(() => continueRender(handle)).catch((e) => { throw e; });
  }, [handle]);
};

export const type = (size: number, weight: number, extra: React.CSSProperties = {}): React.CSSProperties => ({
  fontFamily: FONT, fontSize: size, fontWeight: weight, lineHeight: 1.12,
  letterSpacing: size >= 70 ? TY.tracking.h1 : TY.tracking.body,
  fontVariantNumeric: 'tabular-nums', fontFeatureSettings: '"tnum" 1, "ss01" 0',
  ...extra,
});
export const label = (size = TY.size.label): React.CSSProperties => type(size, TY.weights.semibold, { textTransform: 'uppercase', letterSpacing: TY.tracking.label, lineHeight: 1 });

// ── stage: matte black, one soft lift, a hairline 48 px grid (dark-keynote stage, gold-free) ──
export const Stage: React.FC<{ opacity?: number; liftX?: number; liftY?: number }> = ({ opacity = 1, liftX = 0.42, liftY = 0.28 }) => (
  <AbsoluteFill style={{ opacity, background: C.matte }}>
    <AbsoluteFill style={{ background: `radial-gradient(120% 70% at ${liftX * 100}% ${liftY * 100}%, rgba(245,245,245,0.055), rgba(245,245,245,0) 60%)` }} />
    <AbsoluteFill style={{
      backgroundImage: 'linear-gradient(rgba(245,245,245,0.028) 2px, transparent 2px), linear-gradient(90deg, rgba(245,245,245,0.028) 2px, transparent 2px)',
      backgroundSize: '48px 48px', backgroundPosition: '-1px -1px',
      WebkitMaskImage: 'radial-gradient(90% 70% at 50% 45%, #000 30%, transparent 85%)', maskImage: 'radial-gradient(90% 70% at 50% 45%, #000 30%, transparent 85%)',
    }} />
    <AbsoluteFill style={{ background: 'radial-gradient(120% 90% at 50% 50%, rgba(11,11,11,0) 55%, rgba(11,11,11,0.6) 100%)' }} />
  </AbsoluteFill>
);

// ── kinetic type: each line rises out of its own mask; no bounce, no spin ──────────────────
export type Run = { text: string; gold?: boolean };
export const KineticLines: React.FC<{
  lines: (string | Run[])[]; f: number; start: number; stagger?: number; size: number; weight?: number;
  color?: string; out?: number; align?: React.CSSProperties['textAlign']; maxWidth?: number; lineGap?: number;
}> = ({ lines, f, start, stagger = 6, size, weight = TY.weights.bold, color = C.text1, out, align = 'left', maxWidth = CONTENT.w, lineGap = 0.08 }) => {
  const exit = out == null ? 0 : ramp(f, out, 8, EASE.exit);
  return (
    <div style={{ maxWidth, textAlign: align, opacity: 1 - exit, transform: `translateY(${(-24 * exit).toFixed(2)}px)` }}>
      {lines.map((ln, i) => {
        const k = ramp(f, start + i * stagger, 16, EASE.snappy);
        const runs: Run[] = typeof ln === 'string' ? [{ text: ln }] : ln;
        return (
          <div key={i} style={{ overflow: 'hidden', paddingBottom: size * 0.14, marginBottom: size * (lineGap - 0.14) }}>
            <div style={{ ...type(size, weight), color, transform: `translateY(${((1 - k) * 105).toFixed(2)}%)`, opacity: k > 0 ? 1 : 0, overflowWrap: 'break-word' }}>
              {runs.map((r, j) => <span key={j} style={{ color: r.gold ? C.gold : undefined }}>{r.text}</span>)}
            </div>
          </div>
        );
      })}
    </div>
  );
};

// ── pills and labels ─────────────────────────────────────────────────────────────────────
export const Pill: React.FC<{ text: string; tone?: 'neutral' | 'gold' | 'goldFill' | 'dark'; size?: number; dot?: boolean; dotPulse?: number; style?: React.CSSProperties }> = ({ text, tone = 'neutral', size = 30, dot, dotPulse = 0, style }) => {
  const bg = tone === 'goldFill' ? C.gold : tone === 'gold' ? C.goldSoft : tone === 'dark' ? C.surface3 : 'rgba(245,245,245,0.06)';
  const fg = tone === 'goldFill' ? C.matte : tone === 'gold' ? C.gold : C.text1;
  const bd = tone === 'gold' ? 'rgba(232,163,61,0.55)' : tone === 'goldFill' ? C.gold : C.lineStrong;
  return (
    <div style={{ display: 'inline-flex', alignItems: 'center', gap: size * 0.42, padding: `${size * 0.42}px ${size * 0.8}px`, borderRadius: 999, background: bg, boxShadow: `inset 0 0 0 2px ${bd}`, whiteSpace: 'nowrap', ...style }}>
      {dot && (
        <span style={{ position: 'relative', width: size * 0.4, height: size * 0.4 }}>
          <span style={{ position: 'absolute', inset: 0, borderRadius: 99, background: tone === 'goldFill' ? C.matte : C.gold }} />
          {dotPulse > 0 && <span style={{ position: 'absolute', inset: -size * 0.4 * dotPulse, borderRadius: 99, border: `2px solid ${C.gold}`, opacity: 1 - dotPulse }} />}
        </span>
      )}
      <span style={{ ...type(size, TY.weights.semibold), color: fg, lineHeight: 1 }}>{text}</span>
    </div>
  );
};

// Concept/Workflow demo label: always on while illustrative UI is on screen.
export const DemoLabel: React.FC<{ text: string; opacity: number }> = ({ text, opacity }) => (
  <div style={{ position: 'absolute', left: CONTENT.x, top: SAFE.top - 2, opacity, display: 'flex', alignItems: 'center', gap: 14 }}>
    <span style={{ width: 14, height: 14, borderRadius: 99, boxShadow: `inset 0 0 0 2px ${C.gold}` }} />
    <span style={{ ...label(30), color: C.text2 }}>{text}</span>
    <span style={{ ...type(30, TY.weights.regular), color: C.text3 }}>· illustrative screens</span>
  </div>
);

// ── LeadCrafters wordmark: the diagonal sweep as the mark, then the name ─────────────────
export const Wordmark: React.FC<{ f: number; start: number; size?: number }> = ({ f, start, size = 84 }) => {
  const bar = ramp(f, start, 14, EASE.snappy), word = ramp(f, start + 6, 18, EASE.snappy);
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: size * 0.34 }}>
      <svg width={size * 0.62} height={size * 0.9} viewBox="0 0 62 90" style={{ overflow: 'visible' }}>
        <path d="M 6 84 L 56 6" stroke={C.gold} strokeWidth={13} strokeLinecap="butt" strokeDasharray={`${(bar * 94).toFixed(2)} 200`} />
      </svg>
      <div style={{ overflow: 'hidden', paddingBottom: 8 }}>
        <div style={{ ...type(size, TY.weights.bold, { letterSpacing: '-0.035em' }), color: C.text1, transform: `translateX(${mix(-36, 0, word).toFixed(2)}px)`, opacity: word }}>
          LeadCrafters
        </div>
      </div>
    </div>
  );
};

// ── phone frame: a plain device silhouette, no real OS chrome ─────────────────────────────
export const Phone: React.FC<{ w: number; h: number; children?: React.ReactNode; style?: React.CSSProperties; glow?: number }> = ({ w, h, children, style, glow = 0 }) => (
  <div style={{
    position: 'absolute', width: w, height: h, borderRadius: T.radius.phone, background: '#050505',
    boxShadow: `0 0 0 2px rgba(245,245,245,0.14), inset 0 0 0 10px #111, 0 60px 120px rgba(0,0,0,0.65)${glow > 0 ? `, 0 0 ${180 * glow}px rgba(232,163,61,${0.22 * glow})` : ''}`,
    overflow: 'hidden', ...style,
  }}>
    <div style={{ position: 'absolute', inset: 10, borderRadius: T.radius.phone - 10, overflow: 'hidden', background: C.surface1 }}>{children}</div>
  </div>
);

// ── chat bubble ───────────────────────────────────────────────────────────────────────────
export const Bubble: React.FC<{ side: 'left' | 'right'; children: React.ReactNode; k: number; maxWidth?: number; size?: number }> = ({ side, children, k, maxWidth = 640, size = 46 }) => (
  <div style={{
    alignSelf: side === 'left' ? 'flex-start' : 'flex-end', maxWidth, padding: `${size * 0.6}px ${size * 0.72}px`,
    borderRadius: T.radius.bubble, borderBottomLeftRadius: side === 'left' ? 10 : T.radius.bubble, borderBottomRightRadius: side === 'right' ? 10 : T.radius.bubble,
    background: side === 'left' ? C.surface3 : C.offWhite, color: side === 'left' ? C.text1 : C.matte,
    boxShadow: side === 'left' ? `inset 0 0 0 2px ${C.line}` : 'none',
    ...type(size, side === 'left' ? TY.weights.regular : TY.weights.semibold, { lineHeight: 1.24 }),
    opacity: k, transform: `translateY(${mix(28, 0, k).toFixed(2)}px) scale(${mix(0.96, 1, k).toFixed(4)})`, transformOrigin: side === 'left' ? 'left bottom' : 'right bottom',
  }}>{children}</div>
);
