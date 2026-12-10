// Cover for "From Enquiry to Booked": the diagonal driveway sweep (a still of the Opuscar shot) + one booking card.
import React from 'react';
import { AbsoluteFill, Img, staticFile } from 'remotion';
import story from '../../../Studio/Projects/from-enquiry-to-booked/fixtures/story.json';
import { C, CONTENT, KineticLines, Pill, TY, label, type, useBrandFont } from '../brand/Brand';

export const Cover: React.FC<{ line: string }> = ({ line }) => {
  useBrandFont();
  const [a, b] = line.includes('|') ? line.split('|') : [line, ''];
  const DEMO = story.capabilityConfirmed ? story.demoLabelConfirmed : story.demoLabelUnconfirmed;
  return (
    <AbsoluteFill style={{ background: C.matte }}>
      <Img src={staticFile('pilot/cover-bg.jpg')} style={{ width: 1080, height: 1920 }} />
      <AbsoluteFill style={{ background: 'linear-gradient(180deg, rgba(11,11,11,0.94) 0%, rgba(11,11,11,0.7) 30%, rgba(11,11,11,0.1) 56%)' }} />
      <div style={{ position: 'absolute', left: CONTENT.x, top: 300 }}>
        <KineticLines lines={[a, [{ text: b, gold: true }]]} f={999} start={0} size={104} />
      </div>
      <div style={{ position: 'absolute', left: CONTENT.x, top: 1060, width: 600, borderRadius: 36, overflow: 'hidden', background: 'rgba(22,22,22,0.96)',
        boxShadow: `inset 0 0 0 2px ${C.lineStrong}, 0 40px 100px rgba(0,0,0,0.6)`, padding: '36px 40px 36px 52px', boxSizing: 'border-box' }}>
        <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 10, background: C.gold }} />
        <div style={{ ...label(22), color: C.text3 }}>{story.copy.crmName}</div>
        <div style={{ ...type(60, TY.weights.bold), color: C.text1, marginTop: 18 }}>{story.customer.name}</div>
        <div style={{ ...type(34, TY.weights.semibold), color: C.text2, marginTop: 8 }}>{story.service.name} · £{story.service.pricePounds}</div>
        <div style={{ marginTop: 26 }}><Pill text={`${story.copy.statusBooked} · ${story.slot.day} ${story.slot.time}`} tone="goldFill" dot size={30} /></div>
      </div>
      <div style={{ position: 'absolute', left: CONTENT.x, top: 1500, ...type(26, TY.weights.regular), color: C.text3 }}>{DEMO} · illustrative screens</div>
    </AbsoluteFill>
  );
};
