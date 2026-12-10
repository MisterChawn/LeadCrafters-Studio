// Technical fixtures for `lcs doctor --integrations` (not editorial content).
import React from 'react';
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from 'remotion';
import { EASE, mix, ramp, velocity } from '../lib/motion';
import { SpeedBlur } from '../lib/SpeedBlur';
import { C, Stage, TY, type, useBrandFont } from '../brand/Brand';

// Remotion + FFmpeg smoke: 45 frames, a known frame counter and a moving bar.
export const IntegrationRemotionSmoke: React.FC = () => {
  useBrandFont();
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.matte }}>
      <div style={{ position: 'absolute', left: 96, top: 900, width: 824 * ((f + 1) / 45), height: 16, background: C.gold }} />
      <div style={{ position: 'absolute', left: 96, top: 700, ...type(120, TY.weights.bold), color: C.text1 }}>{String(f).padStart(3, '0')}</div>
    </AbsoluteFill>
  );
};

// Video Shotcraft fixture: card `line-carry-transition` (demos/transition/line-carry-transition) adapted to a phone-first
// VERTICAL carry: a progress bar fills, its end runs down out of frame, the camera follows the line one screen down,
// and the line turns right-angle corners to frame the next card; content only after the frame closes (card rule).
// Kept from the card: tip pinned on screen during the move (drawn = lead + cam), zero-speed hand-offs, sharp line
// outside the motion blur, frame-before-content. Changed: axis (vertical), palette (LeadCrafters tokens), 120 f budget.
const BAR = { x: 148, y: 760, w: 600 };
const BOX = { x: 148, y: 1920 + 620, w: 784, h: 520 };
const PATH = `M ${BAR.x} ${BAR.y} H ${BAR.x + BAR.w} V ${BOX.y} H ${BOX.x + BOX.w} V ${BOX.y + BOX.h} H ${BOX.x} V ${BOX.y}`;
const L1 = BAR.w, L2 = BOX.y - BAR.y, L3 = BOX.w, L4 = BOX.h, L5 = BOX.w, L6 = BOX.h;
const TOTAL = L1 + L2 + L3 + L4 + L5 + L6;
const TIP_Y = 1380;
const cam = (f: number) => 1920 * ramp(f, 34, 34, EASE.smooth);
const LEAD = L1 + (TIP_Y - BAR.y);
const drawn = (f: number) => f < 24 ? L1 * ramp(f, 2, 22, EASE.out) : f < 34 ? mix(L1, LEAD, ramp(f, 24, 10, EASE.swift)) : f < 68 ? LEAD + cam(f) : mix(LEAD + 1920, TOTAL, ramp(f, 68, 26, EASE.smooth));
export const SHOTCRAFT_FRAMES = { before: 30, during: 52, after: 100 };
export const IntegrationShotcraft: React.FC = () => {
  useBrandFont();
  const f = useCurrentFrame(), c = cam(f), d = drawn(f), vy = -velocity(cam, f);
  const closed = f >= 94, pct = Math.min(100, Math.round((Math.min(d, L1) / L1) * 100));
  return (
    <AbsoluteFill style={{ background: C.matte, overflow: 'hidden' }}>
      <Stage />
      <SpeedBlur vx={0} vy={vy} amount={0.28} max={16}>
        <div style={{ position: 'absolute', left: 0, top: 0, width: 1080, height: 3840, transform: `translateY(${-c}px)` }}>
          <div style={{ position: 'absolute', left: BAR.x, top: BAR.y - 200, ...type(110, TY.weights.bold), color: C.text1 }}>{pct}%</div>
          <div style={{ position: 'absolute', left: BAR.x, top: BAR.y - 4, width: BAR.w, height: 8, background: 'rgba(245,245,245,0.1)' }} />
          {closed && (
            <div style={{ position: 'absolute', left: BOX.x + 48, top: BOX.y + 60, opacity: ramp(f, 94, 12, EASE.out), ...type(72, TY.weights.bold), color: C.text1 }}>Framed.</div>
          )}
        </div>
      </SpeedBlur>
      <div style={{ position: 'absolute', left: 0, top: 0, width: 1080, height: 3840, transform: `translateY(${-c}px)` }}>
        <svg width={1080} height={3840} style={{ position: 'absolute', inset: 0 }}>
          <path d={PATH} fill="none" stroke={C.gold} strokeWidth={8} strokeLinecap="square" strokeDasharray={`${d.toFixed(2)} ${TOTAL + 20}`} />
        </svg>
      </div>
    </AbsoluteFill>
  );
};

// Lemo Opuscar seam fixture: frames 0–29 play the Opuscar motion study; frames 30–59 are drawn by Remotion as the
// study's final state with the same geometry. `lcs doctor` measures the difference across the cut (frames 29 | 30).
export const IntegrationOpuscarSeam: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.matte }}>
      <Sequence from={0} durationInFrames={30}><OffthreadVideo src={staticFile('integration/opuscar-study.mp4')} muted /></Sequence>
      {f >= 30 && (
        <svg width={1080} height={1920} style={{ position: 'absolute', inset: 0 }}>
          <rect x={0} y={0} width={1080} height={1920} fill="#0B0B0B" />
          <polygon points="0,1500 1080,594 1080,894 0,1800" fill="#1E1C19" />
          <line x1={0} y1={1500} x2={1080} y2={594} stroke="#E8A33D" strokeWidth={6} />
        </svg>
      )}
    </AbsoluteFill>
  );
};
